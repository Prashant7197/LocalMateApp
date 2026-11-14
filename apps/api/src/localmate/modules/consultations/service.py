import json
import math
from datetime import UTC, datetime, timedelta
from decimal import ROUND_UP, Decimal
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.consultations.models import (
    BillingKind,
    Consultation,
    ConsultationAbuseReport,
    ConsultationParticipantEvent,
    ConsultationRating,
    ConsultationRequest,
    ConsultationStatus,
    GuidePresence,
    RequestKind,
    RequestStatus,
)
from localmate.modules.consultations.provider import ConsultationProvider, RoomToken
from localmate.modules.consultations.schemas import (
    ConsultationRequestCreate,
    ConsultationResponse,
    PresenceRequest,
    ProviderWebhook,
)
from localmate.modules.guides.models import GuideProfile, VerificationState
from localmate.modules.identity.models import User
from localmate.modules.notifications.models import NotificationOutbox


class ConsultationError(ValueError):
    pass


class ConsultationService:
    def __init__(
        self, session: AsyncSession, settings: Settings, provider: ConsultationProvider
    ) -> None:
        self.session = session
        self.settings = settings
        self.provider = provider

    async def guide_for(self, user_id: UUID) -> GuideProfile:
        guide = await self.session.scalar(
            select(GuideProfile).where(GuideProfile.user_id == user_id)
        )
        if not guide or guide.verification_state != VerificationState.APPROVED:
            raise ConsultationError("Approved guide profile required")
        return guide

    async def set_presence(self, user: User, body: PresenceRequest) -> GuidePresence:
        guide = await self.guide_for(user.id)
        now = datetime.now(UTC)
        presence = await self.session.get(GuidePresence, guide.id)
        if not presence:
            presence = GuidePresence(guide_id=guide.id, updated_at=now)
            self.session.add(presence)
        presence.online = body.online
        presence.destination_id = body.destination_id
        presence.specialities_json = json.dumps(sorted(set(body.specialities)))
        presence.available_until = (
            now + timedelta(minutes=body.available_minutes) if body.online else None
        )
        presence.updated_at = now
        await self.session.flush()
        return presence

    async def matching_guides(
        self, destination_id: UUID | None, speciality: str, requested: UUID | None = None
    ) -> list[UUID]:
        now = datetime.now(UTC)
        statement = select(GuidePresence).where(
            GuidePresence.online.is_(True), GuidePresence.available_until > now
        )
        if destination_id:
            statement = statement.where(GuidePresence.destination_id == destination_id)
        if requested:
            statement = statement.where(GuidePresence.guide_id == requested)
        presences = list(await self.session.scalars(statement))
        needle = speciality.casefold()
        return [
            item.guide_id
            for item in presences
            if needle in {str(value).casefold() for value in json.loads(item.specialities_json)}
        ]

    async def create_request(
        self, traveller: User, body: ConsultationRequestCreate
    ) -> tuple[ConsultationRequest, list[UUID]]:
        now = datetime.now(UTC)
        if body.scheduled_start and body.scheduled_start <= now + timedelta(minutes=5):
            raise ConsultationError("Scheduled consultation must be at least five minutes ahead")
        ttl = self.settings.consultation_request_seconds
        request = ConsultationRequest(
            traveller_id=traveller.id,
            requested_guide_id=body.requested_guide_id,
            destination_id=body.destination_id,
            speciality=body.speciality.strip(),
            kind=body.kind,
            status=RequestStatus.PENDING,
            billing_kind=body.billing_kind,
            currency="XXX",
            rate_minor=0,
            fixed_minutes=body.fixed_minutes,
            scheduled_start=body.scheduled_start,
            expires_at=now + timedelta(seconds=ttl),
            created_at=now,
        )
        self.session.add(request)
        await self.session.flush()
        matches = await self.matching_guides(
            body.destination_id, body.speciality, body.requested_guide_id
        )
        for guide_id in matches:
            guide = await self.session.get(GuideProfile, guide_id)
            if guide:
                self._notify(
                    guide.user_id,
                    "consultation.requested",
                    {
                        "request_id": str(request.id),
                        "deep_link": f"localmate://consultations/requests/{request.id}",
                    },
                )
        return request, matches

    async def accept(self, request_id: UUID, user: User) -> Consultation:
        guide = await self.guide_for(user.id)
        now = datetime.now(UTC)
        accepted = await self.session.scalar(
            update(ConsultationRequest)
            .where(
                ConsultationRequest.id == request_id,
                ConsultationRequest.status == RequestStatus.PENDING,
                ConsultationRequest.expires_at > now,
                (ConsultationRequest.requested_guide_id.is_(None))
                | (ConsultationRequest.requested_guide_id == guide.id),
            )
            .values(status=RequestStatus.ACCEPTED, accepted_guide_id=guide.id, accepted_at=now)
            .returning(ConsultationRequest)
        )
        if not accepted:
            raise ConsultationError("Request is unavailable or was accepted by another guide")
        if guide.hourly_price is None or not guide.currency:
            raise ConsultationError("Guide consultation pricing is not configured")
        currency = guide.currency.upper()
        billing_kind = accepted.billing_kind
        fixed_minutes = accepted.fixed_minutes
        hourly_minor = guide.hourly_price * Decimal(100)
        if billing_kind == BillingKind.FIXED:
            price = hourly_minor * Decimal(fixed_minutes) / Decimal(60)
        else:
            price = hourly_minor / Decimal(60)
        rate_minor = int(price.to_integral_value(rounding=ROUND_UP))
        duration = (
            fixed_minutes
            if billing_kind == BillingKind.FIXED
            else self.settings.consultation_max_minutes
        )
        start = accepted.scheduled_start or now
        terminate_at = start + timedelta(minutes=duration)
        consultation = Consultation(
            request_id=accepted.id,
            traveller_id=accepted.traveller_id,
            guide_id=guide.id,
            status=(
                ConsultationStatus.SCHEDULED
                if accepted.kind == RequestKind.SCHEDULED
                else ConsultationStatus.READY
            ),
            provider=self.provider.name,
            provider_room_id="pending",
            billing_kind=billing_kind,
            currency=currency,
            rate_minor=rate_minor,
            fixed_minutes=fixed_minutes,
            scheduled_start=accepted.scheduled_start,
            terminate_at=terminate_at,
            recording_enabled=False,
            created_at=now,
            updated_at=now,
        )
        self.session.add(consultation)
        await self.session.flush()
        room = await self.provider.create_room(consultation.id, terminate_at)
        consultation.provider_room_id = room.id
        self._notify(
            accepted.traveller_id,
            "consultation.accepted",
            {
                "consultation_id": str(consultation.id),
                "deep_link": f"localmate://consultations/{consultation.id}",
            },
        )
        await self.session.flush()
        return consultation

    async def require_participant(self, consultation_id: UUID, user: User) -> Consultation:
        consultation = await self.session.get(Consultation, consultation_id)
        if not consultation:
            raise ConsultationError("Consultation not found")
        guide_user = await self.session.scalar(
            select(GuideProfile.user_id).where(GuideProfile.id == consultation.guide_id)
        )
        if user.id not in {consultation.traveller_id, guide_user}:
            raise ConsultationError("Consultation not found")
        return consultation

    async def join(self, consultation_id: UUID, user: User) -> RoomToken:
        consultation = await self.require_participant(consultation_id, user)
        now = datetime.now(UTC)
        if (
            consultation.status
            not in {
                ConsultationStatus.SCHEDULED,
                ConsultationStatus.READY,
                ConsultationStatus.ACTIVE,
            }
            or consultation.terminate_at <= now
        ):
            raise ConsultationError("Consultation cannot be joined")
        if consultation.scheduled_start and now < consultation.scheduled_start - timedelta(
            minutes=10
        ):
            raise ConsultationError("Room opens ten minutes before the scheduled start")
        expires = min(now + timedelta(minutes=10), consultation.terminate_at)
        return await self.provider.participant_token(
            consultation.provider_room_id, user.id, expires
        )

    async def webhook(self, event: ProviderWebhook) -> Consultation | None:
        existing = await self.session.scalar(
            select(ConsultationParticipantEvent.id).where(
                ConsultationParticipantEvent.provider == self.provider.name,
                ConsultationParticipantEvent.provider_event_id == event.event_id,
            )
        )
        if existing:
            return None
        consultation = await self.session.scalar(
            select(Consultation).where(Consultation.provider_room_id == event.room_id)
        )
        if not consultation:
            raise ConsultationError("Unknown room")
        guide_user = await self.session.scalar(
            select(GuideProfile.user_id).where(GuideProfile.id == consultation.guide_id)
        )
        if event.participant_id not in {consultation.traveller_id, guide_user}:
            raise ConsultationError("Unknown participant")
        self.session.add(
            ConsultationParticipantEvent(
                consultation_id=consultation.id,
                provider=self.provider.name,
                provider_event_id=event.event_id,
                participant_id=event.participant_id,
                event_type=event.event_type,
                occurred_at=event.occurred_at,
            )
        )
        if event.event_type == "joined" and consultation.starts_at is None:
            consultation.starts_at = event.occurred_at
            consultation.status = ConsultationStatus.ACTIVE
        if event.event_type == "left":
            await self.session.flush()
            left_count = await self.session.scalar(
                select(
                    func.count(func.distinct(ConsultationParticipantEvent.participant_id))
                ).where(
                    ConsultationParticipantEvent.consultation_id == consultation.id,
                    ConsultationParticipantEvent.event_type == "left",
                )
            )
            if left_count == 2 and consultation.status == ConsultationStatus.ACTIVE:
                consultation.status = ConsultationStatus.COMPLETED
                consultation.ends_at = event.occurred_at
                self._settle(consultation)
                await self.provider.end_room(consultation.provider_room_id)
        consultation.updated_at = datetime.now(UTC)
        return consultation

    async def fail(self, consultation_id: UUID, user: User, reason: str) -> Consultation:
        consultation = await self.require_participant(consultation_id, user)
        if consultation.status not in {ConsultationStatus.READY, ConsultationStatus.ACTIVE}:
            raise ConsultationError("Consultation cannot be failed")
        consultation.status = ConsultationStatus.FAILED
        consultation.failure_reason = reason
        consultation.ends_at = datetime.now(UTC)
        self._settle(consultation, connection_failure=True)
        await self.provider.end_room(consultation.provider_room_id)
        return consultation

    async def terminate_due(self) -> int:
        now = datetime.now(UTC)
        items = list(
            await self.session.scalars(
                select(Consultation).where(
                    Consultation.status.in_((ConsultationStatus.READY, ConsultationStatus.ACTIVE)),
                    Consultation.terminate_at <= now,
                )
            )
        )
        for consultation in items:
            consultation.status = ConsultationStatus.COMPLETED
            consultation.ends_at = now
            self._settle(consultation)
            await self.provider.end_room(consultation.provider_room_id)
        return len(items)

    async def expire_requests(self) -> int:
        result = await self.session.execute(
            update(ConsultationRequest)
            .where(
                ConsultationRequest.status == RequestStatus.PENDING,
                ConsultationRequest.expires_at <= datetime.now(UTC),
            )
            .values(status=RequestStatus.EXPIRED)
        )
        return int(result.rowcount)  # type: ignore[attr-defined]

    def _settle(self, consultation: Consultation, connection_failure: bool = False) -> None:
        seconds = 0
        if consultation.starts_at and consultation.ends_at:
            seconds = max(0, int((consultation.ends_at - consultation.starts_at).total_seconds()))
        if consultation.billing_kind == BillingKind.FIXED:
            amount = consultation.rate_minor
        else:
            amount = math.ceil(seconds / 60) * consultation.rate_minor
        refund = amount if connection_failure and seconds < 60 else 0
        consultation.billed_minor = amount
        consultation.refund_minor = refund
        consultation.updated_at = datetime.now(UTC)
        self._notify(
            consultation.traveller_id,
            "consultation.billing.finalize",
            {
                "consultation_id": str(consultation.id),
                "amount_minor": amount,
                "refund_minor": refund,
                "currency": consultation.currency,
            },
        )

    async def rate(
        self, consultation_id: UUID, user: User, rating: int, comment: str | None
    ) -> None:
        consultation = await self.require_participant(consultation_id, user)
        if consultation.status != ConsultationStatus.COMPLETED:
            raise ConsultationError("Only completed consultations can be rated")
        self.session.add(
            ConsultationRating(
                consultation_id=consultation.id,
                rater_id=user.id,
                rating=rating,
                comment=comment,
                created_at=datetime.now(UTC),
            )
        )

    async def report(self, consultation_id: UUID, user: User, category: str, details: str) -> None:
        consultation = await self.require_participant(consultation_id, user)
        self.session.add(
            ConsultationAbuseReport(
                consultation_id=consultation.id,
                reporter_id=user.id,
                category=category,
                details=details,
                status="open",
                created_at=datetime.now(UTC),
            )
        )

    async def history(self, user: User, limit: int) -> list[Consultation]:
        guide_id = await self.session.scalar(
            select(GuideProfile.id).where(GuideProfile.user_id == user.id)
        )
        return list(
            await self.session.scalars(
                select(Consultation)
                .where((Consultation.traveller_id == user.id) | (Consultation.guide_id == guide_id))
                .order_by(Consultation.created_at.desc())
                .limit(limit)
            )
        )

    def response(self, item: Consultation) -> ConsultationResponse:
        remaining = max(0, int((item.terminate_at - datetime.now(UTC)).total_seconds()))
        return ConsultationResponse(
            id=item.id,
            request_id=item.request_id,
            status=item.status,
            traveller_id=item.traveller_id,
            guide_id=item.guide_id,
            scheduled_start=item.scheduled_start,
            terminate_at=item.terminate_at,
            billing_kind=item.billing_kind,
            currency=item.currency,
            rate_minor=item.rate_minor,
            fixed_minutes=item.fixed_minutes,
            billed_minor=item.billed_minor,
            refund_minor=item.refund_minor,
            seconds_remaining=remaining,
            recording_enabled=False,
        )

    def _notify(self, user_id: UUID, event_type: str, payload: dict[str, object]) -> None:
        self.session.add(
            NotificationOutbox(
                event_type=event_type,
                user_id=user_id,
                payload_json=json.dumps(payload),
                created_at=datetime.now(UTC),
            )
        )
