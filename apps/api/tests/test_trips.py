from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from localmate.db.base import Base
from localmate.modules.identity.models import AccountStatus, User
from localmate.modules.notifications.models import NotificationOutbox
from localmate.modules.trips.models import (
    Trip,
    TripDay,
    TripItem,
    TripParticipant,
    TripSavedPlace,
    TripShareLink,
    TripVersion,
)
from localmate.modules.trips.schemas import (
    ItemMove,
    ItemWrite,
    ParticipantInvite,
    TripCreate,
    TripUpdate,
)
from localmate.modules.trips.service import TripError, TripService


@pytest.mark.asyncio
async def test_collaboration_versions_exports_and_revocable_share() -> None:
    engine = create_async_engine("sqlite+aiosqlite://")
    tables = [
        User.__table__,
        Trip.__table__,
        TripDay.__table__,
        TripItem.__table__,
        TripParticipant.__table__,
        TripSavedPlace.__table__,
        TripVersion.__table__,
        TripShareLink.__table__,
        NotificationOutbox.__table__,
    ]
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: Base.metadata.create_all(sync, tables=tables))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    owner = User(
        id=uuid4(),
        email="owner@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    editor = User(
        id=uuid4(),
        email="editor@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    outsider = User(
        id=uuid4(),
        email="outside@example.com",
        status=AccountStatus.ACTIVE,
        created_at=now,
        updated_at=now,
    )
    async with factory() as session:
        session.add_all([owner, editor, outsider])
        await session.flush()
        service = TripService(session)
        trip = await service.create(
            owner,
            TripCreate(
                title="Jaipur weekend",
                start_date=date(2026, 11, 2),
                end_date=date(2026, 11, 3),
                timezone="Asia/Kolkata",
                budget_minor=50_000,
                currency="INR",
                traveller_notes="Vegetarian",
            ),
        )
        invitation = await service.invite(trip.id, owner, ParticipantInvite(email=editor.email))
        assert invitation.invitation_token
        trip = await service.accept_invitation(invitation.invitation_token, editor)
        trip = await service.add_item(
            trip.id,
            editor,
            ItemWrite(
                expected_version=trip.current_version,
                day_id=trip.days[0].id,
                kind="custom",
                title="Amber Fort",
                starts_at=None,
                ends_at=None,
                sort_order=0,
                travel_minutes_from_previous=25,
                estimated_cost_minor=1200,
            ),
        )
        trip = await service.move_item(
            trip.id,
            trip.items[0].id,
            editor,
            ItemMove(
                expected_version=trip.current_version,
                day_id=trip.days[1].id,
                starts_at=None,
                ends_at=None,
                sort_order=0,
                travel_minutes_from_previous=40,
            ),
        )
        assert trip.spent_minor == 1200 and trip.remaining_minor == 48_800
        assert len(await service.versions(trip.id, owner)) >= 3
        assert b"BEGIN:VCALENDAR" in await service.calendar(trip.id, owner)
        assert (await service.pdf(trip.id, owner)).startswith(b"%PDF")
        share = await service.create_share(trip.id, owner, 7)
        token = share.url.rsplit("/", 1)[-1]
        assert (await service.shared(token)).title == trip.title
        await service.revoke_share(trip.id, share.id, owner)
        with pytest.raises(TripError, match="not found"):
            await service.shared(token)
        with pytest.raises(TripError, match="not found"):
            await service.require(trip.id, outsider)
        with pytest.raises(TripError, match="changed"):
            await service.update(trip.id, owner, TripUpdate(expected_version=1, title="Stale"))
    await engine.dispose()


def test_trip_openapi_routes_are_documented() -> None:
    from localmate.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/trips" in paths
    assert "/api/v1/trips/{trip_id}/itinerary.pdf" in paths
    assert "/api/v1/shared/trips/{token}" in paths
