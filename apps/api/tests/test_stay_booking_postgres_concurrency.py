import asyncio
import os
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import uuid4

import asyncpg
import pytest
from geoalchemy2.elements import WKTElement
from sqlalchemy import select

from localmate.core.config import get_settings
from localmate.db.session import async_session_factory
from localmate.modules.accommodations.models import (
    AccommodationCategory,
    InventoryCalendar,
    InventoryType,
    InventoryUnit,
    PricingKind,
    PricingRule,
    Property,
    PropertyOwnerProfile,
    PropertyState,
    VerificationState,
)
from localmate.modules.identity.models import AccountStatus, User
from localmate.modules.places.models import Destination
from localmate.modules.stay_bookings.models import StayBookingStatus
from localmate.modules.stay_bookings.schemas import ConfirmBooking, GuestDetail, QuoteCreate
from localmate.modules.stay_bookings.service import StayBookingService

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_INTEGRATION") != "1",
    reason="set RUN_POSTGRES_INTEGRATION=1 to exercise stay holds",
)


@pytest.mark.asyncio
async def test_concurrent_holds_and_expiry_release_capacity() -> None:
    database_url = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    schema = f"stay_booking_test_{uuid4().hex}"
    admin = await asyncpg.connect(database_url)
    await admin.execute(f'CREATE SCHEMA "{schema}"')
    await admin.execute(
        f'''CREATE TABLE "{schema}".calendar (
            inventory_id uuid NOT NULL, stay_date date NOT NULL, available integer NOT NULL,
            reserved integer NOT NULL DEFAULT 0, PRIMARY KEY(inventory_id,stay_date),
            CHECK(reserved BETWEEN 0 AND available))'''
    )
    inventory_id = uuid4()
    await admin.execute(
        f"INSERT INTO \"{schema}\".calendar VALUES($1,'2031-01-01',1,0)", inventory_id
    )

    async def hold() -> bool:
        connection = await asyncpg.connect(database_url)
        try:
            result = await connection.execute(
                f'''UPDATE "{schema}".calendar SET reserved=reserved+1
                    WHERE inventory_id=$1 AND stay_date='2031-01-01'
                    AND reserved+1<=available''',
                inventory_id,
            )
            return result == "UPDATE 1"
        finally:
            await connection.close()

    try:
        winners = await asyncio.gather(hold(), hold())
        assert winners.count(True) == 1
        await admin.execute(
            f'''UPDATE "{schema}".calendar SET reserved=reserved-1
                WHERE inventory_id=$1 AND stay_date='2031-01-01' AND reserved>=1''',
            inventory_id,
        )
        assert await hold() is True
    finally:
        await admin.execute(f'DROP SCHEMA "{schema}" CASCADE')
        await admin.close()


@pytest.mark.asyncio
async def test_quote_hold_confirmation_lifecycle() -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    async with async_session_factory() as session:
        user = User(
            email=f"stay-{uuid4()}@example.test",
            password_hash=None,
            email_verified=True,
            status=AccountStatus.ACTIVE,
            created_at=now,
            updated_at=now,
        )
        session.add(user)
        destination = Destination(
            name=f"Stay test {uuid4()}",
            slug=f"stay-test-{uuid4()}",
            country_code="IN",
            center=WKTElement("POINT(73.82 15.49)", srid=4326),
            summary="Test destination",
            published=True,
        )
        session.add(destination)
        await session.flush()
        category = await session.scalar(
            select(AccommodationCategory).where(AccommodationCategory.slug == "hotel")
        )
        assert category
        owner = PropertyOwnerProfile(
            user_id=user.id,
            legal_name="Test Owner",
            phone="1234567890",
            verification_state=VerificationState.APPROVED,
            created_at=now,
            updated_at=now,
        )
        session.add(owner)
        await session.flush()
        prop = Property(
            owner_id=owner.id,
            destination_id=destination.id,
            category_id=category.id,
            name="Lifecycle Hotel",
            slug=f"lifecycle-hotel-{uuid4()}",
            description="Integration test property",
            address_line1="1 Test Road",
            locality="Panjim",
            region="Goa",
            postal_code="403001",
            country_code="IN",
            coordinates=WKTElement("POINT(73.82 15.49)", srid=4326),
            timezone="Asia/Kolkata",
            state=PropertyState.PUBLISHED,
            amenities_json="[]",
            policies="",
            house_rules="",
            cancellation_policy="",
            owner_confirmation_required=False,
            minimum_stay=1,
            maximum_stay=30,
            check_in_from=time(14),
            check_in_until=time(22),
            check_out_until=time(11),
            rating=Decimal("0"),
            created_at=now,
            updated_at=now,
        )
        session.add(prop)
        await session.flush()
        unit = InventoryUnit(
            property_id=prop.id,
            name="Standard room",
            inventory_type=InventoryType.ROOM,
            quantity=1,
            adult_capacity=2,
            child_capacity=1,
            bed_configuration_json="[]",
            amenities_json="[]",
            active=True,
        )
        session.add(unit)
        await session.flush()
        session.add(
            PricingRule(
                inventory_unit_id=unit.id,
                kind=PricingKind.NIGHTLY,
                amount=Decimal("1000.00"),
                currency="INR",
                weekdays_json="[]",
                priority=0,
                active=True,
            )
        )
        await session.flush()
        check_in = date.today() + timedelta(days=10)
        check_out = check_in + timedelta(days=2)
        booking_service = StayBookingService(session, settings)
        quote = await booking_service.quote(
            user.id,
            QuoteCreate(
                inventory_unit_id=unit.id,
                check_in=check_in,
                check_out=check_out,
                quantity=1,
                adults=1,
                children=0,
            ),
            "quote-key-integration",
        )
        booking = await booking_service.confirm(
            user.id,
            ConfirmBooking(
                quote_id=quote.id,
                guests=[
                    GuestDetail(
                        first_name="Test",
                        last_name="Guest",
                        email="guest@example.test",
                        age_group="adult",
                    )
                ],
            ),
            "confirm-key-integration",
        )
        assert booking.status == StayBookingStatus.CONFIRMED
        rows = list(
            await session.scalars(
                select(InventoryCalendar).where(InventoryCalendar.inventory_unit_id == unit.id)
            )
        )
        assert len(rows) == 2
        assert all(row.reserved_quantity == 1 for row in rows)
        cancelled = await booking_service.command(
            user.id,
            booking.id,
            StayBookingStatus.CANCELLED,
            "Test cancellation",
            "cancel-key-integration",
        )
        assert cancelled.status == StayBookingStatus.CANCELLED
        await session.flush()
        assert all(row.reserved_quantity == 0 for row in rows)
        expiring_quote = await booking_service.quote(
            user.id,
            QuoteCreate(
                inventory_unit_id=unit.id,
                check_in=check_in,
                check_out=check_out,
                quantity=1,
                adults=1,
                children=0,
            ),
            "expiring-quote-key",
        )
        assert all(row.reserved_quantity == 1 for row in rows)
        assert await booking_service.expire(expiring_quote.expires_at + timedelta(seconds=1)) == 1
        assert all(row.reserved_quantity == 0 for row in rows)
        await session.rollback()
