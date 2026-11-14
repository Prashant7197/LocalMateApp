import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.bookings.models import Booking, BookingStatus
from localmate.modules.chat.models import UserBlock
from localmate.modules.guides.models import GuideProfile
from localmate.modules.guides.storage import PrivateObjectStore
from localmate.modules.identity.models import User
from localmate.modules.notifications.models import NotificationOutbox
from localmate.modules.safety.models import (
    CaseKind,
    CaseStatus,
    EscalationLevel,
    SafetyAuditEvent,
    SafetyCase,
    SafetyCaseNote,
    SafetyCheckIn,
    SafetyEvidence,
    TrustedContact,
)
from localmate.modules.safety.schemas import (
    CaseCreate,
    CaseResponse,
    CheckInResponse,
    DashboardItem,
    EmergencyInfoResponse,
    SosCreate,
    SosResponse,
    TrustedContactCreate,
    TrustedContactResponse,
)

DISCLAIMER = (
    "LocalMate AI is not an emergency-response provider and cannot directly dispatch police, "
    "fire, or medical services. Contact local emergency services now if anyone is in immediate "
    "danger."
)
EMERGENCY_NUMBERS: dict[str, dict[str, str]] = {
    "IN": {"all_emergencies": "112", "police": "112", "ambulance": "112"},
    "US": {"all_emergencies": "911"},
    "GB": {"all_emergencies": "999", "alternative": "112"},
    "AU": {"all_emergencies": "000"},
    "EU": {"all_emergencies": "112"},
}


class SafetyError(ValueError):
    pass


class SafetyService:
    def __init__(
        self, session: AsyncSession, settings: Settings, store: PrivateObjectStore
    ) -> None:
        self.session, self.settings, self.store = session, settings, store

    async def add_contact(self, user: User, body: TrustedContactCreate) -> TrustedContactResponse:
        item = TrustedContact(
            owner_id=user.id,
            name=body.name,
            channel=body.channel,
            contact_value=body.contact_value,
            created_at=datetime.now(UTC),
        )
        self.session.add(item)
        await self.session.flush()
        await self._audit(
            None,
            user.id,
            "trusted_contact.created",
            {"contact_id": str(item.id), "channel": body.channel},
        )
        return self._contact_response(item)

    async def contacts(self, user: User) -> list[TrustedContactResponse]:
        rows = list(
            await self.session.scalars(
                select(TrustedContact).where(TrustedContact.owner_id == user.id)
            )
        )
        return [self._contact_response(x) for x in rows]

    async def schedule_check_in(
        self, user: User, booking_id: UUID, due_at: datetime
    ) -> CheckInResponse:
        booking, _ = await self._participant(booking_id, user.id)
        now = datetime.now(UTC)
        if (
            booking.status != BookingStatus.CONFIRMED
            or due_at.astimezone(UTC) <= now
            or due_at > booking.ends_at + timedelta(hours=1)
        ):
            raise SafetyError("Check-in must be during a confirmed booking")
        item = SafetyCheckIn(
            booking_id=booking.id,
            participant_id=user.id,
            due_at=due_at,
            status="pending",
            created_at=now,
        )
        self.session.add(item)
        await self.session.flush()
        await self._audit(
            None,
            user.id,
            "check_in.scheduled",
            {"check_in_id": str(item.id), "booking_id": str(booking.id)},
        )
        return self._check_response(item)

    async def check_in(self, check_id: UUID, user: User) -> CheckInResponse:
        item = await self.session.get(SafetyCheckIn, check_id)
        if not item or item.participant_id != user.id:
            raise SafetyError("Check-in not found")
        if item.status != "pending":
            raise SafetyError("Check-in is no longer pending")
        item.status, item.checked_in_at = "checked_in", datetime.now(UTC)
        await self._audit(None, user.id, "check_in.completed", {"check_in_id": str(item.id)})
        return self._check_response(item)

    async def sos(self, user: User, body: SosCreate) -> SosResponse:
        await self._participant(body.booking_id, user.id)
        case = await self._create_case(
            user.id,
            CaseKind.SOS,
            body.booking_id,
            "SOS during active trip",
            body.message,
            True,
            EscalationLevel.LEVEL_4,
            body.latitude,
            body.longitude,
        )
        await self._notify_booking(case, "safety.sos")
        contacts = list(
            await self.session.scalars(
                select(TrustedContact).where(TrustedContact.owner_id == user.id)
            )
        )
        await self._audit(
            case.id,
            user.id,
            "sos.activated",
            {"trusted_contacts_available": len(contacts), "dispatch_promised": False},
        )
        info = emergency_info(body.country_code)
        return SosResponse(
            case=self.case_response(case),
            local_emergency_numbers=info.numbers,
            disclaimer=DISCLAIMER,
        )

    async def create_case(self, user: User, kind: CaseKind, body: CaseCreate) -> CaseResponse:
        if body.booking_id:
            await self._participant(body.booking_id, user.id)
        level = (
            EscalationLevel.LEVEL_3
            if kind in {CaseKind.INCIDENT, CaseKind.ACTIVE_TRIP_ALERT}
            else EscalationLevel.LEVEL_1
        )
        case = await self._create_case(
            user.id, kind, body.booking_id, body.subject, body.description, body.sensitive, level
        )
        if body.booking_id and kind == CaseKind.ACTIVE_TRIP_ALERT:
            await self._notify_booking(case, "safety.active_trip_alert")
        return self.case_response(case)

    async def block(self, user: User, blocked_id: UUID) -> None:
        if user.id == blocked_id:
            raise SafetyError("Cannot block yourself")
        if not await self.session.get(User, blocked_id):
            raise SafetyError("User not found")
        exists = await self.session.scalar(
            select(UserBlock.id).where(
                UserBlock.blocker_id == user.id, UserBlock.blocked_id == blocked_id
            )
        )
        if not exists:
            self.session.add(
                UserBlock(blocker_id=user.id, blocked_id=blocked_id, created_at=datetime.now(UTC))
            )
        await self._audit(None, user.id, "user.blocked", {"blocked_id": str(blocked_id)})

    async def upload_evidence(
        self,
        case_id: UUID,
        user: User,
        filename: str,
        content_type: str,
        content: bytes,
        privileged: bool,
    ) -> SafetyEvidence:
        case = await self._case_access(case_id, user.id, privileged)
        if len(content) > self.settings.max_safety_evidence_bytes:
            raise SafetyError("Evidence is too large")
        if content_type not in {
            "image/jpeg",
            "image/png",
            "application/pdf",
            "video/mp4",
            "audio/mpeg",
        }:
            raise SafetyError("Unsupported evidence type")
        key = f"safety/{case.id}/{uuid4()}{Path(filename).suffix.lower()}"
        await self.store.put(key, content, content_type)
        item = SafetyEvidence(
            case_id=case.id,
            uploaded_by=user.id,
            object_key=key,
            filename=Path(filename).name,
            content_type=content_type,
            size_bytes=len(content),
            retention_until=datetime.now(UTC)
            + timedelta(days=self.settings.safety_evidence_retention_days),
            created_at=datetime.now(UTC),
        )
        self.session.add(item)
        await self.session.flush()
        await self._audit(
            case.id,
            user.id,
            "evidence.uploaded",
            {"evidence_id": str(item.id), "content_type": content_type, "size_bytes": len(content)},
        )
        return item

    async def evidence_url(self, case_id: UUID, evidence_id: UUID, agent: User) -> str:
        await self._case_access(case_id, agent.id, True)
        item = await self.session.get(SafetyEvidence, evidence_id)
        if not item or item.case_id != case_id:
            raise SafetyError("Evidence not found")
        await self._audit(
            case_id, agent.id, "sensitive_evidence.accessed", {"evidence_id": str(item.id)}
        )
        return await self.store.signed_get_url(item.object_key, self.settings.signed_url_seconds)

    async def dashboard(self, agent: User) -> list[DashboardItem]:
        rows = list(
            await self.session.scalars(
                select(SafetyCase)
                .where(
                    SafetyCase.status.in_(
                        [CaseStatus.OPEN, CaseStatus.INVESTIGATING, CaseStatus.WAITING_USER]
                    )
                )
                .order_by(SafetyCase.escalation_level.desc(), SafetyCase.created_at)
            )
        )
        await self._audit(None, agent.id, "safety_dashboard.viewed", {"case_count": len(rows)})
        result: list[DashboardItem] = []
        for case in rows:
            evidence = int(
                await self.session.scalar(
                    select(func.count()).where(SafetyEvidence.case_id == case.id)
                )
                or 0
            )
            notes = int(
                await self.session.scalar(
                    select(func.count()).where(SafetyCaseNote.case_id == case.id)
                )
                or 0
            )
            result.append(
                DashboardItem(
                    **self.case_response(case).model_dump(),
                    evidence_count=evidence,
                    note_count=notes,
                )
            )
        return result

    async def escalate(
        self, case_id: UUID, agent: User, level: EscalationLevel, reason: str
    ) -> CaseResponse:
        case = await self._case_access(case_id, agent.id, True, lock=True)
        old = str(case.escalation_level)
        case.escalation_level, case.assigned_to, case.status, case.updated_at = (
            level,
            agent.id,
            CaseStatus.INVESTIGATING,
            datetime.now(UTC),
        )
        await self._audit(
            case.id, agent.id, "case.escalated", {"from": old, "to": level, "reason": reason}
        )
        return self.case_response(case)

    async def note(self, case_id: UUID, agent: User, body: str) -> None:
        case = await self._case_access(case_id, agent.id, True)
        self.session.add(
            SafetyCaseNote(
                case_id=case.id, author_id=agent.id, body=body, created_at=datetime.now(UTC)
            )
        )
        await self._audit(case.id, agent.id, "internal_note.added", {"length": len(body)})

    async def recommend_refund(
        self, case_id: UUID, agent: User, recommendation: str, amount: int | None, reason: str
    ) -> CaseResponse:
        case = await self._case_access(case_id, agent.id, True, lock=True)
        if case.kind != CaseKind.BOOKING_DISPUTE or not case.booking_id:
            raise SafetyError("Refund recommendations require a booking dispute")
        (
            case.refund_recommendation,
            case.refund_amount_minor,
            case.refund_reason,
            case.updated_at,
        ) = recommendation, amount, reason, datetime.now(UTC)
        await self._audit(
            case.id,
            agent.id,
            "refund.recommended",
            {"recommendation": recommendation, "amount_minor": amount, "payment_mutated": False},
        )
        return self.case_response(case)

    async def maintain(self) -> int:
        now = datetime.now(UTC)
        changed = 0
        checks = list(
            await self.session.scalars(
                select(SafetyCheckIn).where(
                    SafetyCheckIn.status == "pending", SafetyCheckIn.due_at <= now
                )
            )
        )
        for check in checks:
            case = await self._create_case(
                check.participant_id,
                CaseKind.MISSED_CHECK_IN,
                check.booking_id,
                "Missed safety check-in",
                "The scheduled safety check-in was not completed.",
                True,
                EscalationLevel.LEVEL_3,
            )
            check.status, check.escalated_case_id = "missed", case.id
            await self._notify_booking(case, "safety.check_in_missed")
            changed += 1
        evidence = list(
            await self.session.scalars(
                select(SafetyEvidence).where(SafetyEvidence.retention_until <= now)
            )
        )
        for item in evidence:
            await self.store.delete(item.object_key)
            await self.session.delete(item)
            changed += 1
        cases = list(
            await self.session.scalars(
                select(SafetyCase).where(
                    SafetyCase.retention_until <= now,
                    SafetyCase.status.in_([CaseStatus.RESOLVED, CaseStatus.CLOSED]),
                )
            )
        )
        for case in cases:
            case.description, case.latitude, case.longitude = (
                "[expired under retention policy]",
                None,
                None,
            )
            await self.session.execute(
                delete(SafetyCaseNote).where(SafetyCaseNote.case_id == case.id)
            )
            changed += 1
        return changed

    async def _create_case(
        self,
        actor: UUID,
        kind: CaseKind,
        booking_id: UUID | None,
        subject: str,
        description: str,
        sensitive: bool,
        level: EscalationLevel,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> SafetyCase:
        now = datetime.now(UTC)
        case = SafetyCase(
            kind=kind,
            booking_id=booking_id,
            opened_by=actor,
            subject=subject,
            description=description,
            status=CaseStatus.OPEN,
            escalation_level=level,
            sensitive=sensitive,
            latitude=str(latitude) if latitude is not None else None,
            longitude=str(longitude) if longitude is not None else None,
            retention_until=now + timedelta(days=self.settings.safety_case_retention_days),
            created_at=now,
            updated_at=now,
        )
        self.session.add(case)
        await self.session.flush()
        await self._audit(case.id, actor, "case.opened", {"kind": kind, "level": level})
        return case

    async def _participant(self, booking_id: UUID, actor: UUID) -> tuple[Booking, str]:
        booking = await self.session.get(Booking, booking_id)
        if not booking:
            raise SafetyError("Booking not found")
        if booking.traveller_id == actor:
            return booking, "traveller"
        guide = await self.session.get(GuideProfile, booking.guide_id)
        if guide and guide.user_id == actor:
            return booking, "guide"
        raise SafetyError("Booking not found")

    async def _case_access(
        self, case_id: UUID, actor: UUID, privileged: bool, lock: bool = False
    ) -> SafetyCase:
        query = select(SafetyCase).where(SafetyCase.id == case_id)
        if lock:
            query = query.with_for_update()
        case = await self.session.scalar(query)
        if not case or (not privileged and case.opened_by != actor):
            raise SafetyError("Case not found")
        if case.sensitive and not privileged and case.opened_by != actor:
            raise SafetyError("Case not found")
        await self._audit(
            case.id, actor, "case.accessed", {"privileged": privileged, "sensitive": case.sensitive}
        )
        return case

    async def _notify_booking(self, case: SafetyCase, event: str) -> None:
        if not case.booking_id:
            return
        booking = await self.session.get(Booking, case.booking_id)
        if not booking:
            return
        guide = await self.session.get(GuideProfile, booking.guide_id)
        recipients = {booking.traveller_id, guide.user_id if guide else booking.traveller_id}
        for user_id in recipients:
            self.session.add(
                NotificationOutbox(
                    user_id=user_id,
                    event_type=event,
                    payload_json=json.dumps(
                        {
                            "case_id": str(case.id),
                            "booking_id": str(booking.id),
                            "disclaimer": DISCLAIMER,
                        }
                    ),
                    created_at=datetime.now(UTC),
                )
            )

    async def _audit(
        self, case_id: UUID | None, actor: UUID | None, action: str, details: dict[str, object]
    ) -> None:
        self.session.add(
            SafetyAuditEvent(
                case_id=case_id,
                actor_id=actor,
                action=action,
                details_json=json.dumps(details, default=str),
                occurred_at=datetime.now(UTC),
            )
        )

    @staticmethod
    def case_response(case: SafetyCase) -> CaseResponse:
        return CaseResponse.model_validate(case, from_attributes=True)

    @staticmethod
    def _check_response(item: SafetyCheckIn) -> CheckInResponse:
        return CheckInResponse.model_validate(item, from_attributes=True)

    @staticmethod
    def _contact_response(item: TrustedContact) -> TrustedContactResponse:
        value = item.contact_value
        masked = (
            re.sub(r"(?<=.).(?=[^@]*@)", "*", value)
            if "@" in value
            else "*" * max(0, len(value) - 4) + value[-4:]
        )
        return TrustedContactResponse(
            id=item.id, name=item.name, channel=item.channel, masked_contact=masked
        )


def emergency_info(country_code: str) -> EmergencyInfoResponse:
    code = country_code.upper()
    numbers = EMERGENCY_NUMBERS.get(
        code,
        {
            "guidance": (
                "Check the official local emergency-services number for your current location"
            )
        },
    )
    return EmergencyInfoResponse(country_code=code, numbers=numbers, disclaimer=DISCLAIMER)
