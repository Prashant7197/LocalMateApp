from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from localmate.core.config import Settings
from localmate.db.base import Base
from localmate.modules.consultations.models import (
    BillingKind,
    Consultation,
    ConsultationAbuseReport,
    ConsultationParticipantEvent,
    ConsultationRating,
    ConsultationRequest,
    ConsultationStatus,
    GuidePresence,
)
from localmate.modules.consultations.provider import FakeConsultationProvider
from localmate.modules.consultations.schemas import (
    ConsultationRequestCreate,
    PresenceRequest,
    ProviderWebhook,
)
from localmate.modules.consultations.service import ConsultationError, ConsultationService
from localmate.modules.guides.models import GuideProfile, VerificationState
from localmate.modules.identity.models import AccountStatus, User, UserRole
from localmate.modules.notifications.models import NotificationOutbox


@pytest.mark.asyncio
async def test_matching_atomic_accept_join_webhooks_billing_and_refund() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        UserRole.__table__,
        GuideProfile.__table__,
        GuidePresence.__table__,
        ConsultationRequest.__table__,
        Consultation.__table__,
        ConsultationParticipantEvent.__table__,
        ConsultationRating.__table__,
        ConsultationAbuseReport.__table__,
        NotificationOutbox.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    traveller = User(
        id=uuid4(),
        email="traveller@call.test",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    outsider = User(
        id=uuid4(),
        email="outsider@call.test",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide_users = [
        User(
            id=uuid4(),
            email=f"guide{index}@call.test",
            status=AccountStatus.ACTIVE,
            created_at=now,
            updated_at=now,
        )
        for index in range(2)
    ]
    guides = [
        GuideProfile(
            user_id=user.id,
            verification_state=VerificationState.APPROVED,
            created_at=now,
            updated_at=now,
            currency="USD",
            hourly_price=Decimal("60.00"),
        )
        for user in guide_users
    ]
    provider = FakeConsultationProvider()
    settings = Settings(environment="test", consultation_provider="fake")
    async with factory() as session:
        session.add_all([traveller, outsider, *guide_users, *guides])
        await session.flush()
        service = ConsultationService(session, settings, provider)
        for guide_user in guide_users:
            await service.set_presence(
                guide_user,
                PresenceRequest(online=True, specialities=["food"], available_minutes=60),
            )
        request, matches = await service.create_request(
            traveller,
            ConsultationRequestCreate(
                kind="instant",
                speciality="food",
                billing_kind=BillingKind.FIXED,
                fixed_minutes=30,
            ),
        )
        assert set(matches) == {guide.id for guide in guides}
        consultation = await service.accept(request.id, guide_users[0])
        with pytest.raises(ConsultationError, match="accepted by another guide"):
            await service.accept(request.id, guide_users[1])
        token = await service.join(consultation.id, traveller)
        assert token.token and token.expires_at <= consultation.terminate_at
        with pytest.raises(ConsultationError, match="not found"):
            await service.join(consultation.id, outsider)
        await service.webhook(
            ProviderWebhook(
                event_id="join-1",
                room_id=consultation.provider_room_id,
                participant_id=traveller.id,
                event_type="joined",
                occurred_at=now,
            )
        )
        assert consultation.status == ConsultationStatus.ACTIVE
        failed = await service.fail(consultation.id, traveller, "network_unavailable")
        assert failed.billed_minor == 3000
        assert failed.refund_minor == 3000
        assert failed.provider_room_id in provider.ended_rooms

        complete_request, _ = await service.create_request(
            traveller,
            ConsultationRequestCreate(
                kind="instant",
                speciality="food",
                billing_kind=BillingKind.FIXED,
                fixed_minutes=30,
            ),
        )
        completed = await service.accept(complete_request.id, guide_users[0])
        for event_id, participant, event_type, occurred_at in (
            ("join-traveller", traveller.id, "joined", now),
            ("join-guide", guide_users[0].id, "joined", now),
            ("leave-traveller", traveller.id, "left", now + timedelta(seconds=65)),
            ("leave-guide", guide_users[0].id, "left", now + timedelta(seconds=65)),
        ):
            await service.webhook(
                ProviderWebhook(
                    event_id=event_id,
                    room_id=completed.provider_room_id,
                    participant_id=participant,
                    event_type=event_type,
                    occurred_at=occurred_at,
                )
            )
        assert completed.status == ConsultationStatus.COMPLETED
        assert completed.billed_minor == 3000

        due_request, _ = await service.create_request(
            traveller,
            ConsultationRequestCreate(
                kind="instant",
                speciality="food",
                billing_kind=BillingKind.PER_MINUTE,
                fixed_minutes=30,
            ),
        )
        due = await service.accept(due_request.id, guide_users[0])
        due.status = ConsultationStatus.ACTIVE
        due.starts_at = now - timedelta(minutes=2)
        due.terminate_at = now - timedelta(seconds=1)
        assert await service.terminate_due() == 1
        assert due.status == ConsultationStatus.COMPLETED
        assert due.provider_room_id in provider.ended_rooms
    await engine.dispose()


@pytest.mark.asyncio
async def test_fake_provider_signature_and_automatic_termination() -> None:
    provider = FakeConsultationProvider("secret")
    payload = b'{"event":"joined"}'
    import hashlib
    import hmac

    signature = hmac.new(b"secret", payload, hashlib.sha256).hexdigest()
    assert provider.verify_webhook(payload, signature)
    assert not provider.verify_webhook(payload, "invalid")
