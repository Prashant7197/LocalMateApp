# ruff: noqa: E501
import json
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKTElement
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.modules.accommodations.models import (
    ExternalPropertyMapping,
    InventoryCalendar,
    InventoryUnit,
    PricingRule,
    Property,
    PropertyFee,
    PropertyMedia,
    PropertyModeration,
    PropertyOwnerProfile,
    PropertyReservation,
    PropertyState,
    RecurringAvailability,
    SavedProperty,
    VerificationState,
)
from localmate.modules.accommodations.repository import AccommodationRepository
from localmate.modules.accommodations.schemas import (
    DateAvailabilityWrite,
    FeeCreate,
    InventoryCreate,
    ModerationDecision,
    OwnerOnboarding,
    PricingRuleCreate,
    PropertyCreate,
    PropertySearch,
    PropertySummary,
    ProviderMappingCreate,
    RecurringAvailabilityWrite,
    ReservationCreate,
    ReservationResponse,
    SearchResponse,
)

CENT = Decimal("0.01")


class AccommodationError(ValueError):
    pass


class AccommodationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AccommodationRepository(session)

    async def onboard(self, user_id: UUID, data: OwnerOnboarding) -> PropertyOwnerProfile:
        owner = await self.repo.owner_for_user(user_id, lock=True)
        now = datetime.now(UTC)
        if owner is None:
            owner = PropertyOwnerProfile(
                user_id=user_id,
                created_at=now,
                verification_state=VerificationState.DRAFT,
                **data.model_dump(),
            )
            self.session.add(owner)
        else:
            for key, value in data.model_dump().items():
                setattr(owner, key, value)
        owner.updated_at = now
        await self.session.flush()
        return owner

    async def submit_owner(self, user_id: UUID) -> PropertyOwnerProfile:
        owner = await self.repo.owner_for_user(user_id, lock=True)
        if not owner:
            raise AccommodationError("Complete owner onboarding first")
        owner.verification_state = VerificationState.SUBMITTED
        owner.submitted_at = datetime.now(UTC)
        await self.session.flush()
        return owner

    async def create_property(self, user_id: UUID, data: PropertyCreate) -> Property:
        owner = await self.repo.owner_for_user(user_id)
        if not owner:
            raise AccommodationError("Complete owner onboarding first")
        category = await self.repo.category(data.category_slug)
        if not category:
            raise AccommodationError("Accommodation category is unavailable")
        now = datetime.now(UTC)
        values = data.model_dump(exclude={"category_slug", "coordinates", "amenities", "media"})
        prop = Property(
            owner_id=owner.id,
            category_id=category.id,
            coordinates=WKTElement(
                f"POINT({data.coordinates.longitude} {data.coordinates.latitude})", srid=4326
            ),
            amenities_json=json.dumps(data.amenities),
            state=PropertyState.DRAFT,
            rating=Decimal("0"),
            created_at=now,
            updated_at=now,
            **values,
        )
        self.session.add(prop)
        await self.session.flush()
        self.session.add_all(
            [
                PropertyMedia(property_id=prop.id, sort_order=index, **item.model_dump())
                for index, item in enumerate(data.media)
            ]
        )
        return prop

    async def submit_property(self, property_id: UUID, user_id: UUID) -> Property:
        prop = await self._owned(property_id, user_id, lock=True)
        if prop.state not in {PropertyState.DRAFT, PropertyState.REJECTED}:
            raise AccommodationError("Property cannot be submitted in its current state")
        prop.state = PropertyState.PENDING_VERIFICATION
        prop.updated_at = datetime.now(UTC)
        await self.session.flush()
        return prop

    async def add_inventory(
        self, property_id: UUID, user_id: UUID, data: InventoryCreate
    ) -> InventoryUnit:
        await self._owned(property_id, user_id)
        value = InventoryUnit(
            property_id=property_id,
            bed_configuration_json=json.dumps(data.bed_configuration),
            amenities_json=json.dumps(data.amenities),
            active=True,
            **data.model_dump(exclude={"bed_configuration", "amenities"}),
        )
        self.session.add(value)
        await self.session.flush()
        return value

    async def replace_availability(
        self,
        inventory_id: UUID,
        user_id: UUID,
        recurring: list[RecurringAvailabilityWrite],
        dates: list[DateAvailabilityWrite],
    ) -> None:
        unit = await self._owned_inventory(inventory_id, user_id, lock=True)
        if any(item.available_quantity > unit.quantity for item in [*recurring, *dates]):
            raise AccommodationError("Availability cannot exceed inventory quantity")
        await self.session.execute(
            delete(RecurringAvailability).where(
                RecurringAvailability.inventory_unit_id == inventory_id
            )
        )
        self.session.add_all(
            [
                RecurringAvailability(inventory_unit_id=inventory_id, **item.model_dump())
                for item in recurring
            ]
        )
        for item in dates:
            row = await self.session.scalar(
                select(InventoryCalendar)
                .where(
                    InventoryCalendar.inventory_unit_id == inventory_id,
                    InventoryCalendar.stay_date == item.stay_date,
                )
                .with_for_update()
            )
            if row and row.reserved_quantity > item.available_quantity:
                raise AccommodationError(
                    "Availability cannot be reduced below existing reservations"
                )
            if row is None:
                row = InventoryCalendar(
                    inventory_unit_id=inventory_id, stay_date=item.stay_date, reserved_quantity=0
                )
                self.session.add(row)
            row.available_quantity = item.available_quantity
            row.closed = item.closed
        await self.session.flush()

    async def add_pricing(
        self, inventory_id: UUID, user_id: UUID, data: PricingRuleCreate
    ) -> PricingRule:
        await self._owned_inventory(inventory_id, user_id)
        value = PricingRule(
            inventory_unit_id=inventory_id,
            weekdays_json=json.dumps(data.weekdays),
            active=True,
            **data.model_dump(exclude={"weekdays"}),
        )
        self.session.add(value)
        await self.session.flush()
        return value

    async def add_fee(self, property_id: UUID, user_id: UUID, data: FeeCreate) -> PropertyFee:
        await self._owned(property_id, user_id)
        value = PropertyFee(property_id=property_id, **data.model_dump())
        self.session.add(value)
        await self.session.flush()
        return value

    async def search(self, query: PropertySearch, user_id: UUID | None = None) -> SearchResponse:
        rows = (await self.session.execute(self.repo.search_statement(query))).all()
        values: list[PropertySummary] = []
        for prop, category in rows:
            amenities = json.loads(prop.amenities_json)
            if query.amenities and not set(query.amenities).issubset(amenities):
                continue
            units = list(
                await self.session.scalars(
                    select(InventoryUnit).where(
                        InventoryUnit.property_id == prop.id,
                        InventoryUnit.active.is_(True),
                        InventoryUnit.adult_capacity >= query.adults,
                        InventoryUnit.child_capacity >= query.children,
                    )
                )
            )
            quotes = [
                await self._nightly_price(unit.id, query.check_in or date.today()) for unit in units
            ]
            quotes = [item for item in quotes if item is not None]
            if not quotes:
                continue
            price, currency = min(quotes, key=lambda item: item[0])
            if query.min_price is not None and price < query.min_price:
                continue
            if query.max_price is not None and price > query.max_price:
                continue
            if (
                query.check_in
                and query.check_out
                and not await self._available(units, query.check_in, query.check_out, query.rooms)
            ):
                continue
            lon, lat = (
                await self.session.execute(
                    select(
                        func.ST_X(Property.coordinates.cast(Geometry)),
                        func.ST_Y(Property.coordinates.cast(Geometry)),
                    ).where(Property.id == prop.id)
                )
            ).one()
            saved = bool(
                user_id
                and await self.session.scalar(
                    select(SavedProperty.id).where(
                        SavedProperty.user_id == user_id, SavedProperty.property_id == prop.id
                    )
                )
            )
            values.append(
                PropertySummary(
                    id=prop.id,
                    name=prop.name,
                    slug=prop.slug,
                    category=category,
                    state=prop.state,
                    coordinates={"latitude": lat, "longitude": lon},
                    locality=prop.locality,
                    region=prop.region,
                    amenities=amenities,
                    rating=prop.rating,
                    from_price=price,
                    currency=currency,
                    saved=saved,
                )
            )
        reverse = query.sort in {"rating", "price_desc"}
        if query.sort == "rating":
            values.sort(key=lambda x: x.rating, reverse=True)
        if query.sort.startswith("price_"):
            values.sort(key=lambda x: x.from_price or Decimal("Infinity"), reverse=reverse)
        total = len(values)
        start = (query.page - 1) * query.page_size
        return SearchResponse(
            results=values[start : start + query.page_size],
            total=total,
            page=query.page,
            page_size=query.page_size,
            has_more=start + query.page_size < total,
        )

    async def reserve(self, traveller_id: UUID, data: ReservationCreate) -> ReservationResponse:
        # Locking the unit serializes calendar materialization and capacity updates.
        unit = await self.repo.inventory(data.inventory_unit_id, lock=True)
        if not unit:
            raise AccommodationError("Inventory is unavailable")
        prop = await self.session.get(Property, unit.property_id)
        if not prop or prop.state != PropertyState.PUBLISHED:
            raise AccommodationError("Property is unavailable")
        nights = (data.check_out - data.check_in).days
        if nights < prop.minimum_stay or nights > prop.maximum_stay:
            raise AccommodationError("Stay length violates property rules")
        if (
            data.adults > unit.adult_capacity * data.quantity
            or data.children > unit.child_capacity * data.quantity
        ):
            raise AccommodationError("Occupancy exceeds inventory capacity")
        days = [data.check_in + timedelta(days=i) for i in range(nights)]
        calendar = await self._calendar_rows(unit, days)
        if any(
            row.closed or row.available_quantity - row.reserved_quantity < data.quantity
            for row in calendar
        ):
            raise AccommodationError("Inventory is no longer available")
        prices = [await self._nightly_price(unit.id, day) for day in days]
        if any(item is None for item in prices):
            raise AccommodationError("Pricing is unavailable for one or more nights")
        currencies = {item[1] for item in prices if item}
        if len(currencies) != 1:
            raise AccommodationError("Nightly prices must use one currency")
        currency = currencies.pop()
        subtotal = sum((item[0] for item in prices if item), Decimal("0")) * data.quantity
        fees = list(
            await self.session.scalars(
                select(PropertyFee).where(PropertyFee.property_id == prop.id)
            )
        )
        taxes = self._fees(subtotal, fees, "tax")
        platform = self._fees(subtotal, fees, "platform_fee")
        for row in calendar:
            row.reserved_quantity += data.quantity
        reservation = PropertyReservation(
            traveller_id=traveller_id,
            property_id=prop.id,
            inventory_unit_id=unit.id,
            check_in=data.check_in,
            check_out=data.check_out,
            quantity=data.quantity,
            adults=data.adults,
            children=data.children,
            status="confirmed",
            subtotal=subtotal.quantize(CENT),
            taxes=taxes,
            platform_fees=platform,
            total=(subtotal + taxes + platform).quantize(CENT),
            currency=currency,
            created_at=datetime.now(UTC),
        )
        self.session.add(reservation)
        await self.session.flush()
        return ReservationResponse.model_validate(reservation, from_attributes=True)

    async def save(self, user_id: UUID, property_id: UUID) -> SavedProperty:
        if not await self.session.get(Property, property_id):
            raise AccommodationError("Property not found")
        value = SavedProperty(user_id=user_id, property_id=property_id, saved_at=datetime.now(UTC))
        self.session.add(value)
        await self.session.flush()
        return value

    async def moderate(
        self, property_id: UUID, reviewer_id: UUID, data: ModerationDecision
    ) -> Property:
        prop = await self.session.get(Property, property_id, with_for_update=True)
        if not prop:
            raise AccommodationError("Property not found")
        prop.state = {
            "approved": PropertyState.PUBLISHED,
            "rejected": PropertyState.REJECTED,
            "suspended": PropertyState.SUSPENDED,
        }[data.decision]
        prop.updated_at = datetime.now(UTC)
        self.session.add(
            PropertyModeration(
                property_id=property_id,
                reviewer_id=reviewer_id,
                decision=data.decision,
                notes=data.notes,
                created_at=datetime.now(UTC),
            )
        )
        await self.session.flush()
        return prop

    async def map_provider(
        self, property_id: UUID, user_id: UUID, data: ProviderMappingCreate
    ) -> ExternalPropertyMapping:
        await self._owned(property_id, user_id)
        value = ExternalPropertyMapping(property_id=property_id, **data.model_dump())
        self.session.add(value)
        await self.session.flush()
        return value

    async def _calendar_rows(
        self, unit: InventoryUnit, days: list[date]
    ) -> list[InventoryCalendar]:
        recurring = {
            row.weekday: row.available_quantity
            for row in await self.session.scalars(
                select(RecurringAvailability).where(
                    RecurringAvailability.inventory_unit_id == unit.id
                )
            )
        }
        rows = []
        for day in days:
            row = await self.session.scalar(
                select(InventoryCalendar)
                .where(
                    InventoryCalendar.inventory_unit_id == unit.id,
                    InventoryCalendar.stay_date == day,
                )
                .with_for_update()
            )
            if row is None:
                row = InventoryCalendar(
                    inventory_unit_id=unit.id,
                    stay_date=day,
                    available_quantity=recurring.get(day.weekday(), unit.quantity),
                    reserved_quantity=0,
                    closed=False,
                )
                self.session.add(row)
                await self.session.flush()
            rows.append(row)
        return rows

    async def _available(
        self, units: list[InventoryUnit], check_in: date, check_out: date, quantity: int
    ) -> bool:
        days = [check_in + timedelta(days=i) for i in range((check_out - check_in).days)]
        for unit in units:
            rows = list(
                await self.session.scalars(
                    select(InventoryCalendar).where(
                        InventoryCalendar.inventory_unit_id == unit.id,
                        InventoryCalendar.stay_date.in_(days),
                    )
                )
            )
            by_day = {row.stay_date: row for row in rows}
            recurring = {
                row.weekday: row.available_quantity
                for row in await self.session.scalars(
                    select(RecurringAvailability).where(
                        RecurringAvailability.inventory_unit_id == unit.id
                    )
                )
            }
            if all(
                (day not in by_day and recurring.get(day.weekday(), unit.quantity) >= quantity)
                or (
                    day in by_day
                    and not by_day[day].closed
                    and by_day[day].available_quantity - by_day[day].reserved_quantity >= quantity
                )
                for day in days
            ):
                return True
        return False

    async def _nightly_price(self, inventory_id: UUID, day: date) -> tuple[Decimal, str] | None:
        rules = list(
            await self.session.scalars(
                select(PricingRule)
                .where(
                    PricingRule.inventory_unit_id == inventory_id,
                    PricingRule.active.is_(True),
                    (PricingRule.starts_on.is_(None) | (PricingRule.starts_on <= day)),
                    (PricingRule.ends_on.is_(None) | (PricingRule.ends_on >= day)),
                )
                .order_by(PricingRule.priority.desc())
            )
        )
        applicable = [
            rule
            for rule in rules
            if not json.loads(rule.weekdays_json) or day.weekday() in json.loads(rule.weekdays_json)
        ]
        if not applicable:
            return None
        rule = applicable[0]
        return Decimal(rule.amount), rule.currency

    @staticmethod
    def _fees(subtotal: Decimal, fees: list[PropertyFee], fee_type: str) -> Decimal:
        total = sum(
            (
                Decimal(fee.amount) + subtotal * Decimal(fee.basis_points) / Decimal(10000)
                for fee in fees
                if fee.fee_type == fee_type and not fee.included
            ),
            Decimal("0"),
        )
        return total.quantize(CENT, rounding=ROUND_HALF_UP)

    async def _owned(self, property_id: UUID, user_id: UUID, lock: bool = False) -> Property:
        value = await self.repo.owned_property(property_id, user_id, lock)
        if not value:
            raise AccommodationError("Property not found")
        return value

    async def _owned_inventory(
        self, inventory_id: UUID, user_id: UUID, lock: bool = False
    ) -> InventoryUnit:
        unit = await self.repo.inventory(inventory_id, lock)
        if not unit or not await self.repo.owned_property(unit.property_id, user_id):
            raise AccommodationError("Inventory not found")
        return unit
