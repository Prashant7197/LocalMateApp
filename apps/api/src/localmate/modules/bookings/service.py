import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.availability.models import AvailabilitySettings
from localmate.modules.availability.service import AvailabilityService
from localmate.modules.bookings.models import (
    Booking,
    BookingIdempotencyRecord,
    BookingKind,
    BookingQuote,
    BookingReschedule,
    BookingScheduleBlock,
    BookingStatus,
    BookingStatusHistory,
)
from localmate.modules.bookings.schemas import (
    BookingResponse,
    Participant,
    QuoteCreate,
    QuoteResponse,
)
from localmate.modules.bookings.state_machine import ensure_transition
from localmate.modules.experiences.models import Experience, PublicationState
from localmate.modules.guides.models import GuideProfile, VerificationState
from localmate.modules.notifications.models import NotificationOutbox


class BookingError(ValueError):
    pass


class BookingConflict(BookingError):
    pass


class BookingService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def create_quote(self, traveller_id: UUID, body: QuoteCreate, key: str) -> QuoteResponse:
        replay = await self._replay(traveller_id, "create_quote", key, body)
        if replay:
            quote = await self.session.get(BookingQuote, replay.resource_id)
            if quote:
                return self.quote_response(quote)
        now = datetime.now(UTC)
        if body.starts_at.astimezone(UTC) <= now:
            raise BookingError("Booking must start in the future")
        guide, experience, duration, amount, currency, instant = await self._offering(body)
        if guide.verification_state != VerificationState.APPROVED:
            raise BookingError("Guide is not approved")
        ends_at = body.starts_at + timedelta(minutes=duration)
        slots = await AvailabilityService(self.session).slots(
            guide.id, body.starts_at.astimezone(ZoneInfo(body.timezone)).date(), duration, now
        )
        if not any(
            slot.starts_at.astimezone(UTC) == body.starts_at.astimezone(UTC) for slot in slots
        ):
            raise BookingConflict("Requested time is unavailable")
        expires = now + timedelta(minutes=self.settings.booking_quote_minutes)
        quote = BookingQuote(
            traveller_id=traveller_id,
            guide_id=guide.id,
            kind=body.kind,
            experience_id=experience.id if experience else None,
            starts_at=body.starts_at,
            ends_at=ends_at,
            timezone=body.timezone,
            amount=amount,
            currency=currency,
            participant_count=len(body.participants),
            participants_json=json.dumps([x.model_dump() for x in body.participants]),
            expires_at=expires,
            created_at=now,
        )
        if experience and len(body.participants) > experience.capacity:
            raise BookingError("Participant count exceeds experience capacity")
        self.session.add(quote)
        await self.session.flush()
        await self._lock_guide(guide.id)
        await self._expire_blocks(now)
        buffer = (
            await self.session.scalar(
                select(AvailabilitySettings.buffer_minutes).where(
                    AvailabilitySettings.guide_id == guide.id
                )
            )
            or 0
        )
        block = BookingScheduleBlock(
            guide_id=guide.id,
            quote_id=quote.id,
            starts_at=body.starts_at - timedelta(minutes=buffer),
            ends_at=ends_at + timedelta(minutes=buffer),
            active=True,
            expires_at=expires,
        )
        try:
            async with self.session.begin_nested():
                self.session.add(block)
                await self.session.flush()
        except IntegrityError as exc:
            raise BookingConflict("Guide already has a held or confirmed booking") from exc
        await self._remember(traveller_id, "create_quote", key, body, "quote", quote.id)
        return self.quote_response(quote)

    async def request(self, traveller_id: UUID, quote_id: UUID, key: str) -> BookingResponse:
        payload = {"quote_id": str(quote_id)}
        replay = await self._replay(traveller_id, "request_booking", key, payload)
        if replay:
            item = await self.session.get(Booking, replay.resource_id)
            if item:
                return self.booking_response(item)
        now = datetime.now(UTC)
        quote = await self.session.scalar(
            select(BookingQuote).where(BookingQuote.id == quote_id).with_for_update()
        )
        if not quote or quote.traveller_id != traveller_id:
            raise BookingError("Quote not found")
        if quote.consumed_at or quote.expires_at <= now:
            await self._deactivate_quote(quote.id)
            raise BookingError("Quote has expired or was already consumed")
        guide = await self.session.get(GuideProfile, quote.guide_id)
        experience = (
            await self.session.get(Experience, quote.experience_id) if quote.experience_id else None
        )
        instant = bool(
            experience.instant_confirmation
            if experience
            else guide and guide.hourly_instant_confirmation
        )
        status = BookingStatus.CONFIRMED if instant else BookingStatus.REQUESTED
        item = Booking(
            quote_id=quote.id,
            traveller_id=traveller_id,
            guide_id=quote.guide_id,
            kind=quote.kind,
            experience_id=quote.experience_id,
            status=status,
            starts_at=quote.starts_at,
            ends_at=quote.ends_at,
            timezone=quote.timezone,
            amount=quote.amount,
            currency=quote.currency,
            participant_count=quote.participant_count,
            participants_json=quote.participants_json,
            request_expires_at=None
            if instant
            else now + timedelta(hours=self.settings.booking_request_hours),
            created_at=now,
            updated_at=now,
        )
        self.session.add(item)
        await self.session.flush()
        block = await self.session.scalar(
            select(BookingScheduleBlock)
            .where(BookingScheduleBlock.quote_id == quote.id)
            .with_for_update()
        )
        if not block or not block.active:
            raise BookingConflict("Quote no longer holds this time")
        block.quote_id = None
        block.booking_id = item.id
        block.expires_at = item.request_expires_at
        quote.consumed_at = now
        await self._history(item, None, status, traveller_id, None)
        await self._notify_guide(item, "booking.confirmed" if instant else "booking.requested")
        await self._remember(traveller_id, "request_booking", key, payload, "booking", item.id)
        return self.booking_response(item)

    async def transition(
        self,
        actor_id: UUID,
        booking_id: UUID,
        target: BookingStatus,
        operation: str,
        key: str,
        reason: str | None = None,
    ) -> BookingResponse:
        payload = {"booking_id": str(booking_id), "target": target, "reason": reason}
        replay = await self._replay(actor_id, operation, key, payload)
        if replay:
            existing = await self.session.get(Booking, replay.resource_id)
            if existing:
                return self.booking_response(existing)
        item = await self.session.scalar(
            select(Booking).where(Booking.id == booking_id).with_for_update()
        )
        if not item:
            raise BookingError("Booking not found")
        guide = await self.session.get(GuideProfile, item.guide_id)
        is_guide = bool(guide and guide.user_id == actor_id)
        is_traveller = item.traveller_id == actor_id
        self._authorize(target, is_traveller, is_guide)
        current = BookingStatus(item.status)
        ensure_transition(current, target)
        now = datetime.now(UTC)
        if (
            current in {BookingStatus.REQUESTED, BookingStatus.RESCHEDULE_PENDING}
            and item.request_expires_at
            and item.request_expires_at <= now
        ):
            target = BookingStatus.EXPIRED
        if target in {BookingStatus.COMPLETED, BookingStatus.NO_SHOW} and now < item.ends_at:
            raise BookingError("Booking cannot be completed or reported as no-show before it ends")
        if current == BookingStatus.RESCHEDULE_PENDING and target in {
            BookingStatus.CONFIRMED,
            BookingStatus.REJECTED,
            BookingStatus.EXPIRED,
        }:
            await self._resolve_reschedule(item, target == BookingStatus.CONFIRMED)
            resolved = BookingStatus.CONFIRMED
            item.status = resolved
            item.request_expires_at = None
            item.updated_at = now
            await self._history(item, current, resolved, actor_id, reason)
            event = (
                "booking.reschedule_accepted"
                if target == BookingStatus.CONFIRMED
                else "booking.reschedule_rejected"
            )
            await self._notify_other(
                item,
                actor_id,
                event,
            )
            await self._remember(actor_id, operation, key, payload, "booking", item.id)
            return self.booking_response(item)
        item.status = target
        item.updated_at = now
        if target in {BookingStatus.CANCELLED_BY_GUIDE, BookingStatus.CANCELLED_BY_TRAVELLER}:
            item.cancellation_reason = reason
        if target == BookingStatus.NO_SHOW:
            item.no_show_reporter_id = actor_id
        if target in self._terminal_releasing():
            await self._deactivate_booking(item.id)
        await self._history(item, current, target, actor_id, reason)
        await self._notify_other(item, actor_id, f"booking.{target.value}")
        await self._remember(actor_id, operation, key, payload, "booking", item.id)
        return self.booking_response(item)

    async def reschedule(
        self,
        traveller_id: UUID,
        booking_id: UUID,
        starts_at: datetime,
        timezone: str,
        key: str,
    ) -> BookingResponse:
        payload = {
            "booking_id": str(booking_id),
            "starts_at": starts_at.isoformat(),
            "timezone": timezone,
        }
        replay = await self._replay(traveller_id, "reschedule", key, payload)
        if replay:
            existing = await self.session.get(Booking, replay.resource_id)
            if existing:
                return self.booking_response(existing)
        item = await self.session.scalar(
            select(Booking).where(Booking.id == booking_id).with_for_update()
        )
        if not item or item.traveller_id != traveller_id:
            raise BookingError("Booking not found")
        current = BookingStatus(item.status)
        ensure_transition(current, BookingStatus.RESCHEDULE_PENDING)
        duration = item.ends_at - item.starts_at
        new_end = starts_at + duration
        now = datetime.now(UTC)
        slots = await AvailabilityService(self.session).slots(
            item.guide_id,
            starts_at.astimezone(ZoneInfo(timezone)).date(),
            int(duration.total_seconds() // 60),
            now,
        )
        if not any(slot.starts_at.astimezone(UTC) == starts_at.astimezone(UTC) for slot in slots):
            raise BookingConflict("Requested reschedule time is unavailable")
        await self._lock_guide(item.guide_id)
        config = await self.session.get(AvailabilitySettings, item.guide_id)
        buffer = timedelta(minutes=config.buffer_minutes if config else 0)
        expires = now + timedelta(hours=self.settings.booking_request_hours)
        proposal = BookingReschedule(
            booking_id=item.id,
            starts_at=starts_at,
            ends_at=new_end,
            timezone=timezone,
            expires_at=expires,
            active=True,
            created_at=now,
        )
        self.session.add(proposal)
        await self.session.flush()
        try:
            async with self.session.begin_nested():
                self.session.add(
                    BookingScheduleBlock(
                        guide_id=item.guide_id,
                        reschedule_id=proposal.id,
                        starts_at=starts_at - buffer,
                        ends_at=new_end + buffer,
                        active=True,
                        expires_at=expires,
                    )
                )
                await self.session.flush()
        except IntegrityError as exc:
            raise BookingConflict("Requested reschedule overlaps another booking") from exc
        item.status = BookingStatus.RESCHEDULE_PENDING
        item.request_expires_at = expires
        item.updated_at = now
        await self._history(item, current, BookingStatus.RESCHEDULE_PENDING, traveller_id, None)
        await self._notify_guide(item, "booking.reschedule_requested")
        await self._remember(traveller_id, "reschedule", key, payload, "booking", item.id)
        return self.booking_response(item)

    async def history(self, actor_id: UUID, booking_id: UUID) -> list[BookingStatusHistory]:
        item = await self.session.get(Booking, booking_id)
        if not item:
            raise BookingError("Booking not found")
        guide = await self.session.get(GuideProfile, item.guide_id)
        if item.traveller_id != actor_id and (not guide or guide.user_id != actor_id):
            raise BookingError("Booking not found")
        return list(
            await self.session.scalars(
                select(BookingStatusHistory)
                .where(BookingStatusHistory.booking_id == booking_id)
                .order_by(BookingStatusHistory.occurred_at)
            )
        )

    async def expire_requests(self, now: datetime | None = None) -> int:
        current = now or datetime.now(UTC)
        items = list(
            await self.session.scalars(
                select(Booking)
                .where(
                    Booking.status.in_([BookingStatus.REQUESTED, BookingStatus.RESCHEDULE_PENDING]),
                    Booking.request_expires_at <= current,
                )
                .with_for_update(skip_locked=True)
            )
        )
        for item in items:
            previous = BookingStatus(item.status)
            if previous == BookingStatus.RESCHEDULE_PENDING:
                await self._resolve_reschedule(item, False)
                item.status = BookingStatus.CONFIRMED
                item.request_expires_at = None
                target = BookingStatus.CONFIRMED
            else:
                item.status = BookingStatus.EXPIRED
                await self._deactivate_booking(item.id)
                target = BookingStatus.EXPIRED
            item.updated_at = current
            await self._history(item, previous, target, None, "Request expired")
            await self._notify_other(item, UUID(int=0), "booking.expired")
        return len(items)

    async def _resolve_reschedule(self, item: Booking, accept: bool) -> None:
        proposal = await self.session.scalar(
            select(BookingReschedule)
            .where(
                BookingReschedule.booking_id == item.id,
                BookingReschedule.active.is_(True),
            )
            .order_by(BookingReschedule.created_at.desc())
            .with_for_update()
        )
        if not proposal:
            raise BookingError("Active reschedule request not found")
        proposed_block = await self.session.scalar(
            select(BookingScheduleBlock)
            .where(BookingScheduleBlock.reschedule_id == proposal.id)
            .with_for_update()
        )
        if not proposed_block:
            raise BookingError("Reschedule hold not found")
        proposal.active = False
        if not accept:
            proposed_block.active = False
            return
        original = await self.session.scalar(
            select(BookingScheduleBlock)
            .where(BookingScheduleBlock.booking_id == item.id)
            .with_for_update()
        )
        if not original:
            raise BookingError("Original booking hold not found")
        await self.session.delete(original)
        await self.session.flush()
        proposed_block.reschedule_id = None
        proposed_block.booking_id = item.id
        proposed_block.expires_at = None
        item.starts_at = proposal.starts_at
        item.ends_at = proposal.ends_at
        item.timezone = proposal.timezone

    async def _offering(
        self, body: QuoteCreate
    ) -> tuple[GuideProfile, Experience | None, int, Decimal, str, bool]:
        if body.kind == BookingKind.EXPERIENCE:
            experience = await self.session.get(Experience, body.experience_id)
            if not experience or experience.state != PublicationState.PUBLISHED:
                raise BookingError("Published experience not found")
            guide = await self.session.get(GuideProfile, experience.guide_id)
            if not guide:
                raise BookingError("Guide not found")
            return (
                guide,
                experience,
                experience.duration_minutes,
                experience.base_price,
                experience.currency,
                experience.instant_confirmation,
            )
        guide = await self.session.get(GuideProfile, body.guide_id)
        if not guide or guide.hourly_price is None or guide.currency is None:
            raise BookingError("Guide hourly offering not found")
        assert body.duration_minutes is not None
        amount = guide.hourly_price * Decimal(body.duration_minutes) / Decimal(60)
        return (
            guide,
            None,
            body.duration_minutes,
            amount.quantize(Decimal("0.01")),
            guide.currency,
            guide.hourly_instant_confirmation,
        )

    async def _lock_guide(self, guide_id: UUID) -> None:
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:guide_id))"), {"guide_id": str(guide_id)}
        )

    async def _expire_blocks(self, now: datetime) -> None:
        await self.session.execute(
            update(BookingScheduleBlock)
            .where(
                BookingScheduleBlock.active.is_(True),
                BookingScheduleBlock.expires_at.is_not(None),
                BookingScheduleBlock.expires_at <= now,
            )
            .values(active=False)
        )

    async def _deactivate_quote(self, quote_id: UUID) -> None:
        await self.session.execute(
            update(BookingScheduleBlock)
            .where(BookingScheduleBlock.quote_id == quote_id)
            .values(active=False)
        )

    async def _deactivate_booking(self, booking_id: UUID) -> None:
        await self.session.execute(
            update(BookingScheduleBlock)
            .where(BookingScheduleBlock.booking_id == booking_id)
            .values(active=False)
        )

    async def _history(
        self,
        item: Booking,
        previous: BookingStatus | None,
        target: BookingStatus,
        actor: UUID | None,
        reason: str | None,
    ) -> None:
        self.session.add(
            BookingStatusHistory(
                booking_id=item.id,
                actor_id=actor,
                from_status=previous.value if previous else None,
                to_status=target.value,
                reason=reason,
                occurred_at=datetime.now(UTC),
            )
        )

    async def _notify_guide(self, item: Booking, event: str) -> None:
        guide = await self.session.get(GuideProfile, item.guide_id)
        if guide:
            self._notify(guide.user_id, event, item.id)

    async def _notify_other(self, item: Booking, actor: UUID, event: str) -> None:
        guide = await self.session.get(GuideProfile, item.guide_id)
        recipient = guide.user_id if guide and actor == item.traveller_id else item.traveller_id
        self._notify(recipient, event, item.id)

    def _notify(self, user_id: UUID, event: str, booking_id: UUID) -> None:
        self.session.add(
            NotificationOutbox(
                user_id=user_id,
                event_type=event,
                payload_json=json.dumps({"booking_id": str(booking_id)}),
                created_at=datetime.now(UTC),
            )
        )

    async def _replay(
        self, actor: UUID, operation: str, key: str, payload: object
    ) -> BookingIdempotencyRecord | None:
        # Serialize identical mutation scopes so simultaneous retries replay instead of
        # racing the unique constraint at transaction commit.
        scope = f"{actor}:{operation}:{key}"
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:scope))"), {"scope": scope}
        )
        record = await self.session.scalar(
            select(BookingIdempotencyRecord).where(
                BookingIdempotencyRecord.actor_id == actor,
                BookingIdempotencyRecord.operation == operation,
                BookingIdempotencyRecord.idempotency_key == key,
            )
        )
        if record and record.request_hash != self._hash(payload):
            raise BookingError("Idempotency key was already used with a different request")
        return record

    async def _remember(
        self,
        actor: UUID,
        operation: str,
        key: str,
        payload: object,
        resource_type: str,
        resource_id: UUID,
    ) -> None:
        self.session.add(
            BookingIdempotencyRecord(
                actor_id=actor,
                operation=operation,
                idempotency_key=key,
                request_hash=self._hash(payload),
                resource_type=resource_type,
                resource_id=resource_id,
                created_at=datetime.now(UTC),
            )
        )

    @staticmethod
    def _hash(payload: object) -> str:
        if isinstance(payload, BaseModel):
            raw = payload.model_dump_json()
        else:
            raw = json.dumps(payload, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    @staticmethod
    def _authorize(target: BookingStatus, traveller: bool, guide: bool) -> None:
        traveller_targets = {
            BookingStatus.CANCELLED_BY_TRAVELLER,
            BookingStatus.COMPLETED,
            BookingStatus.NO_SHOW,
        }
        guide_targets = {
            BookingStatus.CONFIRMED,
            BookingStatus.REJECTED,
            BookingStatus.CANCELLED_BY_GUIDE,
            BookingStatus.COMPLETED,
            BookingStatus.NO_SHOW,
        }
        if not ((traveller and target in traveller_targets) or (guide and target in guide_targets)):
            raise BookingError("Actor is not authorized for this transition")

    @staticmethod
    def _terminal_releasing() -> set[BookingStatus]:
        return {
            BookingStatus.REJECTED,
            BookingStatus.EXPIRED,
            BookingStatus.CANCELLED_BY_TRAVELLER,
            BookingStatus.CANCELLED_BY_GUIDE,
        }

    @staticmethod
    def quote_response(item: BookingQuote) -> QuoteResponse:
        return QuoteResponse(
            id=item.id,
            kind=item.kind,
            guide_id=item.guide_id,
            experience_id=item.experience_id,
            starts_at=item.starts_at,
            ends_at=item.ends_at,
            timezone=item.timezone,
            amount=item.amount,
            currency=item.currency,
            participant_count=item.participant_count,
            participants=[
                Participant.model_validate(x) for x in json.loads(item.participants_json)
            ],
            expires_at=item.expires_at,
        )

    @staticmethod
    def booking_response(item: Booking) -> BookingResponse:
        return BookingResponse(
            id=item.id,
            quote_id=item.quote_id,
            traveller_id=item.traveller_id,
            guide_id=item.guide_id,
            kind=item.kind,
            experience_id=item.experience_id,
            status=item.status,
            starts_at=item.starts_at,
            ends_at=item.ends_at,
            timezone=item.timezone,
            amount=item.amount,
            currency=item.currency,
            participants=[
                Participant.model_validate(x) for x in json.loads(item.participants_json)
            ],
            cancellation_reason=item.cancellation_reason,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
