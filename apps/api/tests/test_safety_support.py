from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from localmate.core.config import Settings
from localmate.db.base import Base
from localmate.modules.bookings.models import Booking, BookingKind, BookingStatus
from localmate.modules.chat.models import UserBlock
from localmate.modules.guides.models import GuideProfile, VerificationState
from localmate.modules.guides.storage import PrivateObjectStore
from localmate.modules.identity.models import AccountStatus, User
from localmate.modules.notifications.models import NotificationOutbox
from localmate.modules.safety.models import (
    CaseKind,
    EscalationLevel,
    SafetyAuditEvent,
    SafetyCase,
    SafetyCaseNote,
    SafetyCheckIn,
    SafetyEvidence,
    TrustedContact,
)
from localmate.modules.safety.schemas import CaseCreate, SosCreate, TrustedContactCreate
from localmate.modules.safety.service import DISCLAIMER, SafetyError, SafetyService, emergency_info


class FakeStore(PrivateObjectStore):
    def __init__(self) -> None:
        self.values: dict[str, bytes] = {}

    async def put(self, key: str, content: bytes, content_type: str) -> None:
        self.values[key] = content

    async def delete(self, key: str) -> None:
        self.values.pop(key, None)

    async def signed_get_url(self, key: str, expires_seconds: int) -> str:
        return f"https://private.test/{key}?expires={expires_seconds}"


@pytest.mark.asyncio
async def test_sos_check_in_incident_evidence_and_restricted_access() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        GuideProfile.__table__,
        Booking.__table__,
        UserBlock.__table__,
        SafetyCase.__table__,
        TrustedContact.__table__,
        SafetyCheckIn.__table__,
        SafetyEvidence.__table__,
        SafetyCaseNote.__table__,
        SafetyAuditEvent.__table__,
        NotificationOutbox.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    traveller = User(
        id=uuid4(),
        email="safe@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide_user = User(
        id=uuid4(),
        email="safe-guide@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    outsider = User(
        id=uuid4(),
        email="unsafe-outsider@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    agent = User(
        id=uuid4(),
        email="safety-agent@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide = GuideProfile(
        id=uuid4(),
        user_id=guide_user.id,
        verification_state=VerificationState.APPROVED,
        created_at=now,
        updated_at=now,
    )
    booking = Booking(
        id=uuid4(),
        quote_id=uuid4(),
        traveller_id=traveller.id,
        guide_id=guide.id,
        kind=BookingKind.HOURLY,
        status=BookingStatus.CONFIRMED,
        starts_at=now - timedelta(minutes=10),
        ends_at=now + timedelta(hours=2),
        timezone="UTC",
        amount=Decimal("100"),
        currency="USD",
        participant_count=1,
        participants_json="[]",
        created_at=now,
        updated_at=now,
    )
    store = FakeStore()
    settings = Settings(environment="test", signed_url_seconds=60)
    async with factory() as session:
        session.add_all([traveller, guide_user, outsider, agent, guide, booking])
        await session.flush()
        service = SafetyService(session, settings, store)
        contact = await service.add_contact(
            traveller,
            TrustedContactCreate(name="Mum", channel="sms", contact_value="+919876543210"),
        )
        assert (
            contact.masked_contact.endswith("3210")
            and "+919876543210" not in contact.masked_contact
        )
        check = await service.schedule_check_in(traveller, booking.id, now + timedelta(minutes=5))
        database_check = await session.get_one(SafetyCheckIn, check.id)
        database_check.due_at = now - timedelta(minutes=1)
        assert await service.maintain() == 1
        assert database_check.status == "missed" and database_check.escalated_case_id
        sos = await service.sos(
            traveller,
            SosCreate(
                booking_id=booking.id,
                message="I feel unsafe near the meeting point",
                country_code="IN",
                latitude=26.9,
                longitude=75.8,
            ),
        )
        assert sos.local_emergency_numbers["all_emergencies"] == "112"
        assert "not an emergency-response provider" in sos.disclaimer
        evidence = await service.upload_evidence(
            sos.case.id, traveller, "photo.jpg", "image/jpeg", b"private-evidence", False
        )
        with pytest.raises(SafetyError, match="not found"):
            await service.upload_evidence(sos.case.id, outsider, "x.jpg", "image/jpeg", b"x", False)
        url = await service.evidence_url(sos.case.id, evidence.id, agent)
        assert url.startswith("https://private.test/")
        await service.note(sos.case.id, agent, "Contacted user; advised local emergency services.")
        case = await service.escalate(
            sos.case.id, agent, EscalationLevel.LEVEL_4, "Immediate safety concern"
        )
        assert case.assigned_to == agent.id
        assert await session.scalar(select(func.count()).select_from(SafetyAuditEvent)) >= 9
        assert await session.scalar(select(func.count()).select_from(NotificationOutbox)) >= 2
    await engine.dispose()


@pytest.mark.asyncio
async def test_booking_dispute_refund_is_recommendation_only_and_blocking_works() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        GuideProfile.__table__,
        Booking.__table__,
        UserBlock.__table__,
        SafetyCase.__table__,
        TrustedContact.__table__,
        SafetyCheckIn.__table__,
        SafetyEvidence.__table__,
        SafetyCaseNote.__table__,
        SafetyAuditEvent.__table__,
        NotificationOutbox.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    traveller = User(
        id=uuid4(),
        email="dispute@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide_user = User(
        id=uuid4(),
        email="dispute-guide@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    agent = User(
        id=uuid4(),
        email="dispute-agent@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide = GuideProfile(
        id=uuid4(),
        user_id=guide_user.id,
        verification_state=VerificationState.APPROVED,
        created_at=now,
        updated_at=now,
    )
    booking = Booking(
        id=uuid4(),
        quote_id=uuid4(),
        traveller_id=traveller.id,
        guide_id=guide.id,
        kind=BookingKind.HOURLY,
        status=BookingStatus.COMPLETED,
        starts_at=now - timedelta(hours=2),
        ends_at=now - timedelta(hours=1),
        timezone="UTC",
        amount=Decimal("125"),
        currency="USD",
        participant_count=1,
        participants_json="[]",
        created_at=now,
        updated_at=now,
    )
    async with factory() as session:
        session.add_all([traveller, guide_user, agent, guide, booking])
        await session.flush()
        service = SafetyService(session, Settings(environment="test"), FakeStore())
        dispute = await service.create_case(
            traveller,
            CaseKind.BOOKING_DISPUTE,
            CaseCreate(
                booking_id=booking.id,
                subject="Service substantially differed",
                description="The delivered itinerary omitted the advertised activity.",
            ),
        )
        result = await service.recommend_refund(
            dispute.id, agent, "partial", 2500, "Recommend a partial refund after evidence review"
        )
        assert result.refund_recommendation == "partial" and result.refund_amount_minor == 2500
        assert booking.amount == Decimal("125")
        await service.block(traveller, guide_user.id)
        assert await session.scalar(
            select(UserBlock.id).where(
                UserBlock.blocker_id == traveller.id, UserBlock.blocked_id == guide_user.id
            )
        )
        unknown = emergency_info("ZZ")
        assert "official local emergency-services" in unknown.numbers["guidance"]
        assert DISCLAIMER == unknown.disclaimer
    await engine.dispose()


def test_safety_openapi_routes() -> None:
    from localmate.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/safety/sos" in paths
    assert "/api/v1/safety/booking-disputes" in paths
    assert "/api/v1/admin/safety/dashboard" in paths
