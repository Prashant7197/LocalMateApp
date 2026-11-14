from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from localmate.core.config import Settings
from localmate.db.base import Base
from localmate.modules.bookings.models import Booking, BookingKind, BookingStatus
from localmate.modules.guides.models import GuideProfile, VerificationState
from localmate.modules.identity.models import AccountStatus, User
from localmate.modules.live_tours.models import (
    LocationAccessAudit,
    LocationSession,
    LocationUpdate,
    TrustedContactShare,
)
from localmate.modules.live_tours.schemas import LocationWrite, SessionCreate
from localmate.modules.live_tours.service import LiveTourError, LiveTourService


@pytest.mark.asyncio
async def test_private_consent_throttle_trusted_share_and_expiration() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        GuideProfile.__table__,
        Booking.__table__,
        LocationSession.__table__,
        LocationUpdate.__table__,
        TrustedContactShare.__table__,
        LocationAccessAudit.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    traveller = User(
        id=uuid4(),
        email="traveller@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    guide_user = User(
        id=uuid4(),
        email="guide@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    outsider = User(
        id=uuid4(),
        email="outsider@example.com",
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
        starts_at=now - timedelta(minutes=5),
        ends_at=now + timedelta(hours=2),
        timezone="Asia/Kolkata",
        amount=Decimal("1000"),
        currency="INR",
        participant_count=1,
        participants_json="[]",
        created_at=now,
        updated_at=now,
    )
    settings = Settings(environment="test", location_update_min_seconds=5)
    async with factory() as session:
        session.add_all([traveller, guide_user, outsider, guide, booking])
        await session.flush()
        service = LiveTourService(session, settings)
        live = await service.create(
            booking.id,
            traveller,
            SessionCreate(
                meeting_label="Hawa Mahal gate", meeting_latitude=26.9239, meeting_longitude=75.8267
            ),
        )
        with pytest.raises(LiveTourError, match="not found"):
            await service.response(await session.get_one(LocationSession, live.id), outsider.id)
        live = await service.consent(live.id, traveller, True)
        assert live.traveller_consented and not live.guide_consented
        live = await service.consent(live.id, guide_user, True)
        live = await service.start(live.id, guide_user)
        assert live.status == "active"
        body = LocationWrite(
            latitude=26.924,
            longitude=75.827,
            accuracy_metres=12,
            client_recorded_at=now,
            background=False,
        )
        live = await service.update_location(live.id, traveller, body)
        assert len(live.locations) == 1
        with pytest.raises(LiveTourError, match="throttled"):
            await service.update_location(live.id, traveller, body)
        share = await service.trusted_share(live.id, traveller, "Family")
        token = share.url.rsplit("/", 1)[-1]
        assert (await service.trusted_view(token)).locations
        await service.complete(live.id, guide_user)
        with pytest.raises(LiveTourError, match="not found"):
            await service.trusted_view(token)
        assert await session.scalar(select(func.count()).select_from(LocationAccessAudit)) >= 8
    await engine.dispose()


def test_live_tour_openapi_is_documented() -> None:
    from localmate.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/live-tours/bookings/{booking_id}" in paths
    assert "/api/v1/live-tours/{session_id}/locations" in paths
    assert "/api/v1/live-tours/trusted/{token}" in paths
