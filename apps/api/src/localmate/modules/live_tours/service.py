import hashlib
import json
import math
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.bookings.models import Booking, BookingStatus
from localmate.modules.guides.models import GuideProfile
from localmate.modules.identity.models import User
from localmate.modules.live_tours.models import (
    ArrivalStatus,
    LiveTourStatus,
    LocationAccessAudit,
    LocationSession,
    LocationUpdate,
    TrustedContactShare,
)
from localmate.modules.live_tours.schemas import (
    LiveTourResponse,
    LocationWrite,
    ParticipantLocation,
    SessionCreate,
    TrustedContactResponse,
)


class LiveTourError(ValueError):
    pass


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class LiveTourService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    async def create(self, booking_id: UUID, user: User, body: SessionCreate) -> LiveTourResponse:
        booking, _ = await self._participant(booking_id, user.id)
        if booking.status != BookingStatus.CONFIRMED:
            raise LiveTourError("Only confirmed bookings can start location sharing")
        if self._utc(booking.ends_at) <= datetime.now(UTC):
            raise LiveTourError("Booking has already ended")
        existing = await self.session.scalar(
            select(LocationSession).where(LocationSession.booking_id == booking.id)
        )
        if existing:
            return await self.response(existing, user.id)
        now = datetime.now(UTC)
        expiry = min(
            booking.ends_at + timedelta(hours=1),
            now + timedelta(hours=self.settings.location_session_max_hours),
        )
        item = LocationSession(
            booking_id=booking.id,
            status=LiveTourStatus.CONSENT_PENDING,
            meeting_label=body.meeting_label,
            meeting_latitude=body.meeting_latitude,
            meeting_longitude=body.meeting_longitude,
            expires_at=expiry,
            created_at=now,
        )
        self.session.add(item)
        await self.session.flush()
        await self._audit(item.id, user.id, "session.created")
        return await self.response(item, user.id)

    async def consent(self, session_id: UUID, user: User, granted: bool) -> LiveTourResponse:
        item, booking, role = await self._authorized(session_id, user.id, lock=True)
        if self._expired(item, booking):
            raise LiveTourError("Location session has expired")
        now = datetime.now(UTC)
        if role == "traveller":
            item.traveller_consented_at = now if granted else None
        else:
            item.guide_consented_at = now if granted else None
        item.status = (
            LiveTourStatus.READY
            if item.traveller_consented_at and item.guide_consented_at
            else LiveTourStatus.CONSENT_PENDING
        )
        await self._audit(
            item.id, user.id, "consent.granted" if granted else "consent.withdrawn", {"role": role}
        )
        if not granted:
            await self.session.execute(
                delete(LocationUpdate).where(
                    LocationUpdate.session_id == item.id, LocationUpdate.actor_id == user.id
                )
            )
        return await self.response(item, user.id)

    async def start(self, session_id: UUID, user: User) -> LiveTourResponse:
        item, booking, _ = await self._authorized(session_id, user.id, lock=True)
        if self._expired(item, booking):
            raise LiveTourError("Location session has expired")
        if not item.traveller_consented_at or not item.guide_consented_at:
            raise LiveTourError("Both participants must consent")
        item.status = LiveTourStatus.ACTIVE
        item.started_at = datetime.now(UTC)
        await self._audit(item.id, user.id, "tour.started")
        return await self.response(item, user.id)

    async def complete(self, session_id: UUID, user: User) -> LiveTourResponse:
        item, _, _ = await self._authorized(session_id, user.id, lock=True)
        if item.status != LiveTourStatus.ACTIVE:
            raise LiveTourError("Tour is not active")
        now = datetime.now(UTC)
        item.status = LiveTourStatus.COMPLETED
        item.completed_at = now
        item.expires_at = now
        await self._revoke_shares(item.id, now)
        await self._audit(item.id, user.id, "tour.completed")
        return await self.response(item, user.id, include_locations=False)

    async def arrival(
        self, session_id: UUID, user: User, status: ArrivalStatus
    ) -> LiveTourResponse:
        item, booking, role = await self._authorized(session_id, user.id, lock=True)
        if self._expired(item, booking):
            raise LiveTourError("Location session has expired")
        if role == "traveller":
            item.traveller_arrival = status
        else:
            item.guide_arrival = status
        await self._audit(item.id, user.id, "arrival.updated", {"status": status})
        return await self.response(item, user.id)

    async def update_location(
        self, session_id: UUID, user: User, body: LocationWrite
    ) -> LiveTourResponse:
        item, booking, _ = await self._authorized(session_id, user.id)
        if self._expired(item, booking) or item.status != LiveTourStatus.ACTIVE:
            raise LiveTourError("Location session is not active")
        if not item.traveller_consented_at or not item.guide_consented_at:
            raise LiveTourError("Location consent is required")
        now = datetime.now(UTC)
        last = await self.session.scalar(
            select(LocationUpdate)
            .where(LocationUpdate.session_id == item.id, LocationUpdate.actor_id == user.id)
            .order_by(LocationUpdate.recorded_at.desc())
            .limit(1)
        )
        if (
            last
            and (now - self._utc(last.recorded_at)).total_seconds()
            < self.settings.location_update_min_seconds
        ):
            raise LiveTourError("Location update throttled")
        indicators: list[str] = []
        if body.accuracy_metres and body.accuracy_metres > 200:
            indicators.append("low_accuracy")
        if abs((now - body.client_recorded_at.astimezone(UTC)).total_seconds()) > 300:
            indicators.append("stale_client_time")
        if last:
            seconds = max(
                1,
                (body.client_recorded_at - self._utc(last.client_recorded_at)).total_seconds(),
            )
            if (
                self._distance(
                    float(last.latitude), float(last.longitude), body.latitude, body.longitude
                )
                / seconds
                > 60
            ):
                indicators.append("implausible_speed")
        self.session.add(
            LocationUpdate(
                session_id=item.id,
                actor_id=user.id,
                latitude=body.latitude,
                longitude=body.longitude,
                accuracy_metres=body.accuracy_metres,
                client_recorded_at=body.client_recorded_at,
                recorded_at=now,
                expires_at=min(
                    self._utc(item.expires_at),
                    now + timedelta(hours=self.settings.location_retention_hours),
                ),
                background=body.background,
                spoofing_indicators=json.dumps(indicators),
            )
        )
        await self._audit(
            item.id,
            user.id,
            "location.updated",
            {"background": body.background, "indicators": indicators},
        )
        await self.session.flush()
        return await self.response(item, user.id)

    async def trusted_share(
        self, session_id: UUID, user: User, contact_name: str
    ) -> TrustedContactResponse:
        item, booking, _ = await self._authorized(session_id, user.id)
        if self._expired(item, booking):
            raise LiveTourError("Location session has expired")
        raw = secrets.token_urlsafe(48)
        now = datetime.now(UTC)
        share = TrustedContactShare(
            session_id=item.id,
            created_by=user.id,
            contact_name=contact_name,
            token_hash=token_hash(raw),
            expires_at=item.expires_at,
            created_at=now,
        )
        self.session.add(share)
        await self.session.flush()
        await self._audit(item.id, user.id, "trusted_share.created", share_id=share.id)
        return TrustedContactResponse(
            id=share.id, url=f"/api/v1/live-tours/trusted/{raw}", expires_at=share.expires_at
        )

    async def trusted_view(self, raw: str) -> LiveTourResponse:
        now = datetime.now(UTC)
        share = await self.session.scalar(
            select(TrustedContactShare).where(
                TrustedContactShare.token_hash == token_hash(raw),
                TrustedContactShare.revoked_at.is_(None),
                TrustedContactShare.expires_at > now,
            )
        )
        if not share:
            raise LiveTourError("Trusted-contact share not found")
        item = await self.session.get(LocationSession, share.session_id)
        if not item or item.status != LiveTourStatus.ACTIVE or self._utc(item.expires_at) <= now:
            raise LiveTourError("Trusted-contact share not found")
        await self._audit(item.id, None, "trusted_share.accessed", share_id=share.id)
        return await self._response(item)

    async def revoke_share(self, session_id: UUID, share_id: UUID, user: User) -> None:
        item, _, _ = await self._authorized(session_id, user.id)
        share = await self.session.get(TrustedContactShare, share_id)
        if not share or share.session_id != item.id:
            raise LiveTourError("Share not found")
        share.revoked_at = datetime.now(UTC)
        await self._audit(item.id, user.id, "trusted_share.revoked", share_id=share.id)

    async def response(
        self, item: LocationSession, actor_id: UUID, include_locations: bool = True
    ) -> LiveTourResponse:
        await self._authorized(item.id, actor_id)
        await self._audit(item.id, actor_id, "location.viewed")
        return await self._response(item, include_locations)

    async def purge_expired(self) -> int:
        result = await self.session.execute(
            delete(LocationUpdate).where(LocationUpdate.expires_at <= datetime.now(UTC))
        )
        return int(result.rowcount or 0)  # type: ignore[attr-defined]

    async def maintain(self) -> int:
        now = datetime.now(UTC)
        changed = 0
        sessions = list(
            await self.session.scalars(
                select(LocationSession).where(
                    LocationSession.status.in_(
                        [
                            LiveTourStatus.CONSENT_PENDING,
                            LiveTourStatus.READY,
                            LiveTourStatus.ACTIVE,
                        ]
                    )
                )
            )
        )
        for item in sessions:
            booking = await self.session.get(Booking, item.booking_id)
            if (
                not booking
                or self._utc(item.expires_at) <= now
                or booking.status
                in {
                    BookingStatus.COMPLETED,
                    BookingStatus.CANCELLED_BY_GUIDE,
                    BookingStatus.CANCELLED_BY_TRAVELLER,
                    BookingStatus.NO_SHOW,
                }
            ):
                item.status = LiveTourStatus.EXPIRED
                item.expires_at = now
                await self._revoke_shares(item.id, now)
                changed += 1
        return changed + await self.purge_expired()

    async def _response(
        self, item: LocationSession, include_locations: bool = True
    ) -> LiveTourResponse:
        locations: list[ParticipantLocation] = []
        if include_locations and item.status == LiveTourStatus.ACTIVE:
            rows = list(
                await self.session.scalars(
                    select(LocationUpdate)
                    .where(LocationUpdate.session_id == item.id)
                    .order_by(LocationUpdate.recorded_at.desc())
                )
            )
            seen: set[UUID] = set()
            for row in rows:
                if row.actor_id in seen:
                    continue
                seen.add(row.actor_id)
                locations.append(
                    ParticipantLocation(
                        actor_id=row.actor_id,
                        latitude=float(row.latitude),
                        longitude=float(row.longitude),
                        accuracy_metres=float(row.accuracy_metres)
                        if row.accuracy_metres is not None
                        else None,
                        recorded_at=row.recorded_at,
                        background=row.background,
                        spoofing_indicators=json.loads(row.spoofing_indicators),
                    )
                )
        return LiveTourResponse(
            id=item.id,
            booking_id=item.booking_id,
            status=item.status,
            meeting_label=item.meeting_label,
            meeting_latitude=float(item.meeting_latitude),
            meeting_longitude=float(item.meeting_longitude),
            traveller_consented=bool(item.traveller_consented_at),
            guide_consented=bool(item.guide_consented_at),
            traveller_arrival=item.traveller_arrival,
            guide_arrival=item.guide_arrival,
            expires_at=item.expires_at,
            locations=locations,
        )

    async def _authorized(
        self, session_id: UUID, actor_id: UUID, lock: bool = False
    ) -> tuple[LocationSession, Booking, str]:
        query = select(LocationSession).where(LocationSession.id == session_id)
        if lock:
            query = query.with_for_update()
        item = await self.session.scalar(query)
        if not item:
            raise LiveTourError("Location session not found")
        booking, role = await self._participant(item.booking_id, actor_id)
        return item, booking, role

    async def _participant(self, booking_id: UUID, actor_id: UUID) -> tuple[Booking, str]:
        booking = await self.session.get(Booking, booking_id)
        if not booking:
            raise LiveTourError("Booking not found")
        if booking.traveller_id == actor_id:
            return booking, "traveller"
        guide = await self.session.get(GuideProfile, booking.guide_id)
        if guide and guide.user_id == actor_id:
            return booking, "guide"
        raise LiveTourError("Location session not found")

    def _expired(self, item: LocationSession, booking: Booking) -> bool:
        now = datetime.now(UTC)
        terminal = booking.status in {
            BookingStatus.COMPLETED,
            BookingStatus.CANCELLED_BY_GUIDE,
            BookingStatus.CANCELLED_BY_TRAVELLER,
            BookingStatus.NO_SHOW,
        }
        if self._utc(item.expires_at) <= now or terminal:
            item.status = LiveTourStatus.EXPIRED
            item.expires_at = now
            return True
        return False

    async def _revoke_shares(self, session_id: UUID, now: datetime) -> None:
        shares = list(
            await self.session.scalars(
                select(TrustedContactShare).where(
                    TrustedContactShare.session_id == session_id,
                    TrustedContactShare.revoked_at.is_(None),
                )
            )
        )
        for share in shares:
            share.revoked_at = now

    async def _audit(
        self,
        session_id: UUID,
        actor_id: UUID | None,
        action: str,
        details: dict[str, object] | None = None,
        share_id: UUID | None = None,
    ) -> None:
        self.session.add(
            LocationAccessAudit(
                session_id=session_id,
                actor_id=actor_id,
                share_id=share_id,
                action=action,
                occurred_at=datetime.now(UTC),
                details=json.dumps(details or {}, default=str),
            )
        )

    @staticmethod
    def _distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp = math.radians(lat2 - lat1)
        dl = math.radians(lon2 - lon1)
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 6_371_000 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    @staticmethod
    def _utc(value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
