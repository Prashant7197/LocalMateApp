import hashlib
import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.modules.accommodations.models import (
    InventoryCalendar,
    InventoryUnit,
    Property,
    PropertyFee,
    PropertyOwnerProfile,
    PropertyState,
)
from localmate.modules.accommodations.repository import AccommodationRepository
from localmate.modules.accommodations.service import AccommodationService
from localmate.modules.payments.service import decimal_to_minor
from localmate.modules.stay_bookings.models import (
    AffiliateClick,
    InventoryHold,
    ProviderBookingReference,
    StayBooking,
    StayBookingCommand,
    StayBookingHistory,
    StayBookingStatus,
    StayQuote,
    StayRefund,
)
from localmate.modules.stay_bookings.schemas import (
    AvailabilityRequest,
    AvailabilityResponse,
    BookingResponse,
    ConfirmBooking,
    ModifyBooking,
    ProviderReferenceCreate,
    QuoteCreate,
    QuoteResponse,
    RedirectCreate,
    RedirectResponse,
    RefundCreate,
    RefundResponse,
)
from localmate.modules.stay_bookings.state_machine import (
    InvalidStayBookingTransition,
    ensure_transition,
)


class StayBookingError(ValueError):
    pass


class StayBookingConflict(StayBookingError):
    pass


TERMINAL = {
    StayBookingStatus.REJECTED,
    StayBookingStatus.CANCELLED,
    StayBookingStatus.CHECKED_OUT,
    StayBookingStatus.NO_SHOW,
}


class StayBookingService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.accommodations = AccommodationService(session)
        self.repo = AccommodationRepository(session)

    async def availability(self, data: AvailabilityRequest) -> AvailabilityResponse:
        unit = await self.repo.inventory(data.inventory_unit_id, lock=True)
        if not unit:
            return AvailabilityResponse(available=False, unavailable_dates=[])
        self._validate_occupancy(unit, data.quantity, data.adults, data.children)
        days = self._days(data.check_in, data.check_out)
        rows = await self.accommodations._calendar_rows(unit, days)
        unavailable = [
            row.stay_date
            for row in rows
            if row.closed or row.available_quantity - row.reserved_quantity < data.quantity
        ]
        return AvailabilityResponse(available=not unavailable, unavailable_dates=unavailable)

    async def quote(self, actor_id: UUID, data: QuoteCreate, key: str) -> QuoteResponse:
        replay = await self._replay(actor_id, "quote", key, data.model_dump(mode="json"))
        if replay:
            quote = await self.session.get(StayQuote, replay.resource_id)
            if quote:
                return self._quote_response(quote)
        unit = await self.repo.inventory(data.inventory_unit_id, lock=True)
        if not unit:
            raise StayBookingError("Inventory is unavailable")
        prop = await self.session.get(Property, unit.property_id)
        if not prop or prop.state != PropertyState.PUBLISHED:
            raise StayBookingError("Property is unavailable")
        self._validate_stay(prop, data.check_in, data.check_out)
        self._validate_occupancy(unit, data.quantity, data.adults, data.children)
        days = self._days(data.check_in, data.check_out)
        rows = await self.accommodations._calendar_rows(unit, days)
        if any(
            row.closed or row.available_quantity - row.reserved_quantity < data.quantity
            for row in rows
        ):
            raise StayBookingConflict("Inventory is no longer available")
        price = await self._price(unit.id, prop.id, days, data.quantity)
        now = datetime.now(UTC)
        quote = StayQuote(
            traveller_id=actor_id,
            property_id=prop.id,
            inventory_unit_id=unit.id,
            check_in=data.check_in,
            check_out=data.check_out,
            quantity=data.quantity,
            adults=data.adults,
            children=data.children,
            expires_at=now + timedelta(minutes=self.settings.stay_hold_minutes),
            created_at=now,
            **price,
        )
        self.session.add(quote)
        await self.session.flush()
        for row in rows:
            row.reserved_quantity += data.quantity
            self.session.add(
                InventoryHold(
                    quote_id=quote.id,
                    inventory_unit_id=unit.id,
                    stay_date=row.stay_date,
                    quantity=data.quantity,
                    active=True,
                    expires_at=quote.expires_at,
                )
            )
        await self._remember(
            actor_id, "quote", key, data.model_dump(mode="json"), "quote", quote.id
        )
        await self.session.flush()
        return self._quote_response(quote)

    async def confirm(self, actor_id: UUID, data: ConfirmBooking, key: str) -> BookingResponse:
        replay = await self._replay(actor_id, "confirm", key, data.model_dump(mode="json"))
        if replay:
            booking = await self.session.get(StayBooking, replay.resource_id)
            if booking:
                return self._response(booking)
        quote = await self.session.scalar(
            select(StayQuote).where(StayQuote.id == data.quote_id).with_for_update()
        )
        now = datetime.now(UTC)
        if not quote or quote.traveller_id != actor_id:
            raise StayBookingError("Quote not found")
        if quote.consumed_at:
            existing = await self.session.scalar(
                select(StayBooking).where(StayBooking.quote_id == quote.id)
            )
            if existing:
                return self._response(existing)
            raise StayBookingError("Quote has already been consumed")
        if quote.expires_at <= now:
            await self._release_quote(quote)
            raise StayBookingConflict("Quote and inventory hold have expired")
        self._validate_guests(data, quote.adults, quote.children)
        holds = list(
            await self.session.scalars(
                select(InventoryHold)
                .where(InventoryHold.quote_id == quote.id, InventoryHold.active.is_(True))
                .with_for_update()
            )
        )
        if len(holds) != (quote.check_out - quote.check_in).days:
            raise StayBookingConflict("Inventory hold is unavailable")
        prop = await self.session.get(Property, quote.property_id)
        assert prop
        status = (
            StayBookingStatus.PENDING_OWNER
            if prop.owner_confirmation_required
            else StayBookingStatus.CONFIRMED
        )
        booking = StayBooking(
            quote_id=quote.id,
            traveller_id=actor_id,
            property_id=quote.property_id,
            inventory_unit_id=quote.inventory_unit_id,
            check_in=quote.check_in,
            check_out=quote.check_out,
            quantity=quote.quantity,
            adults=quote.adults,
            children=quote.children,
            status=status,
            owner_confirmation_required=prop.owner_confirmation_required,
            guest_details_json=json.dumps([item.model_dump() for item in data.guests]),
            special_requests=data.special_requests,
            currency=quote.currency,
            subtotal_minor=quote.subtotal_minor,
            tax_minor=quote.tax_minor,
            fee_minor=quote.fee_minor,
            total_minor=quote.total_minor,
            refunded_minor=0,
            created_at=now,
            updated_at=now,
        )
        self.session.add(booking)
        await self.session.flush()
        quote.consumed_at = now
        for hold in holds:
            hold.active = False
        await self._history(booking, actor_id, None, status, "Quote confirmed")
        await self._remember(
            actor_id, "confirm", key, data.model_dump(mode="json"), "booking", booking.id
        )
        return self._response(booking)

    async def owner_decision(
        self, actor_id: UUID, booking_id: UUID, accept: bool, reason: str | None, key: str
    ) -> BookingResponse:
        operation = "owner_accept" if accept else "owner_reject"
        replay = await self._replay(
            actor_id, operation, key, {"booking_id": str(booking_id), "reason": reason}
        )
        if replay:
            booking = await self.session.get(StayBooking, replay.resource_id)
            assert booking
            return self._response(booking)
        booking = await self._booking(booking_id, lock=True)
        await self._require_owner(actor_id, booking.property_id)
        if booking.status != StayBookingStatus.PENDING_OWNER:
            raise StayBookingConflict("Booking is not awaiting owner confirmation")
        target = StayBookingStatus.CONFIRMED if accept else StayBookingStatus.REJECTED
        if not accept:
            await self._release_booking(booking)
        await self._transition(booking, actor_id, target, reason)
        await self._remember(
            actor_id,
            operation,
            key,
            {"booking_id": str(booking_id), "reason": reason},
            "booking",
            booking.id,
        )
        return self._response(booking)

    async def modify(
        self, actor_id: UUID, booking_id: UUID, data: ModifyBooking, key: str
    ) -> BookingResponse:
        replay = await self._replay(actor_id, "modify", key, data.model_dump(mode="json"))
        if replay:
            booking = await self.session.get(StayBooking, replay.resource_id)
            assert booking
            return self._response(booking)
        booking = await self._owned_booking(actor_id, booking_id, lock=True)
        if booking.status not in {StayBookingStatus.CONFIRMED, StayBookingStatus.PENDING_OWNER}:
            raise StayBookingConflict("Booking cannot be modified")
        new_unit = await self.repo.inventory(data.inventory_unit_id, lock=True)
        if not new_unit or new_unit.property_id != booking.property_id:
            raise StayBookingError("Replacement inventory is unavailable")
        prop = await self.session.get(Property, booking.property_id)
        assert prop
        self._validate_stay(prop, data.check_in, data.check_out)
        self._validate_occupancy(new_unit, data.quantity, data.adults, data.children)
        await self._release_booking(booking)
        new_days = self._days(data.check_in, data.check_out)
        rows = await self.accommodations._calendar_rows(new_unit, new_days)
        if any(
            row.closed or row.available_quantity - row.reserved_quantity < data.quantity
            for row in rows
        ):
            raise StayBookingConflict("Replacement inventory is unavailable")
        for row in rows:
            row.reserved_quantity += data.quantity
        price = await self._price(new_unit.id, prop.id, new_days, data.quantity)
        old = booking.status
        booking.inventory_unit_id = new_unit.id
        booking.check_in = data.check_in
        booking.check_out = data.check_out
        booking.quantity = data.quantity
        booking.adults = data.adults
        booking.children = data.children
        for field in ("currency", "subtotal_minor", "tax_minor", "fee_minor", "total_minor"):
            setattr(booking, field, price[field])
        booking.updated_at = datetime.now(UTC)
        await self._history(booking, actor_id, old, old, data.reason or "Booking modified")
        await self._remember(
            actor_id, "modify", key, data.model_dump(mode="json"), "booking", booking.id
        )
        return self._response(booking)

    async def command(
        self,
        actor_id: UUID,
        booking_id: UUID,
        target: StayBookingStatus,
        reason: str | None,
        key: str,
    ) -> BookingResponse:
        operation = target.value
        replay = await self._replay(
            actor_id, operation, key, {"booking_id": str(booking_id), "reason": reason}
        )
        if replay:
            booking = await self.session.get(StayBooking, replay.resource_id)
            assert booking
            return self._response(booking)
        booking = await self._booking(booking_id, lock=True)
        owner = await self._is_owner(actor_id, booking.property_id)
        if booking.traveller_id != actor_id and not owner:
            raise StayBookingError("Booking not found")
        allowed = {
            StayBookingStatus.CANCELLED: {
                StayBookingStatus.PENDING_OWNER,
                StayBookingStatus.CONFIRMED,
            },
            StayBookingStatus.CHECKED_IN: {StayBookingStatus.CONFIRMED},
            StayBookingStatus.CHECKED_OUT: {StayBookingStatus.CHECKED_IN},
            StayBookingStatus.NO_SHOW: {StayBookingStatus.CONFIRMED},
        }
        if booking.status not in allowed.get(target, set()):
            raise StayBookingConflict(f"Cannot transition from {booking.status} to {target}")
        if (
            target
            in {
                StayBookingStatus.CHECKED_IN,
                StayBookingStatus.CHECKED_OUT,
                StayBookingStatus.NO_SHOW,
            }
            and not owner
        ):
            raise StayBookingError("Property owner access required")
        if target == StayBookingStatus.CANCELLED:
            await self._release_booking(booking)
        await self._transition(booking, actor_id, target, reason)
        await self._remember(
            actor_id,
            operation,
            key,
            {"booking_id": str(booking_id), "reason": reason},
            "booking",
            booking.id,
        )
        return self._response(booking)

    async def refund(
        self, actor_id: UUID, booking_id: UUID, data: RefundCreate, key: str
    ) -> RefundResponse:
        booking = await self._booking(booking_id, lock=True)
        await self._require_owner(actor_id, booking.property_id)
        existing = await self.session.scalar(
            select(StayRefund).where(
                StayRefund.booking_id == booking.id, StayRefund.idempotency_key == key
            )
        )
        if existing:
            if (
                existing.amount_minor != (data.amount_minor or existing.amount_minor)
                or existing.reason != data.reason
            ):
                raise StayBookingConflict(
                    "Idempotency key was already used with another refund request"
                )
            return RefundResponse.model_validate(existing, from_attributes=True)
        refundable = booking.total_minor - booking.refunded_minor
        amount = data.amount_minor or refundable
        if amount <= 0 or amount > refundable:
            raise StayBookingError("Refund exceeds refundable amount")
        refund = StayRefund(
            booking_id=booking.id,
            amount_minor=amount,
            currency=booking.currency,
            reason=data.reason,
            status="succeeded",
            idempotency_key=key,
            created_at=datetime.now(UTC),
        )
        booking.refunded_minor += amount
        booking.updated_at = datetime.now(UTC)
        self.session.add(refund)
        await self.session.flush()
        return RefundResponse.model_validate(refund, from_attributes=True)

    async def history(self, actor_id: UUID, booking_id: UUID) -> list[StayBookingHistory]:
        booking = await self._booking(booking_id)
        if booking.traveller_id != actor_id and not await self._is_owner(
            actor_id, booking.property_id
        ):
            raise StayBookingError("Booking not found")
        return list(
            await self.session.scalars(
                select(StayBookingHistory)
                .where(StayBookingHistory.booking_id == booking.id)
                .order_by(StayBookingHistory.occurred_at)
            )
        )

    async def redirect(self, user_id: UUID | None, data: RedirectCreate) -> RedirectResponse:
        value = AffiliateClick(
            user_id=user_id,
            property_id=data.property_id,
            provider=data.provider,
            provider_property_id=data.provider_property_id,
            campaign=data.campaign,
            redirect_url=str(data.redirect_url),
            clicked_at=datetime.now(UTC),
        )
        self.session.add(value)
        await self.session.flush()
        return RedirectResponse(click_id=value.id, redirect_url=value.redirect_url)

    async def provider_reference(
        self, user_id: UUID | None, data: ProviderReferenceCreate
    ) -> ProviderBookingReference:
        value = ProviderBookingReference(
            user_id=user_id,
            created_at=datetime.now(UTC),
            **data.model_dump(),
        )
        self.session.add(value)
        await self.session.flush()
        return value

    async def expire(self, now: datetime | None = None) -> int:
        current = now or datetime.now(UTC)
        quotes = list(
            await self.session.scalars(
                select(StayQuote)
                .where(StayQuote.consumed_at.is_(None), StayQuote.expires_at <= current)
                .with_for_update(skip_locked=True)
            )
        )
        for quote in quotes:
            await self._release_quote(quote)
        pending_cutoff = current - timedelta(hours=self.settings.stay_owner_confirmation_hours)
        pending = list(
            await self.session.scalars(
                select(StayBooking)
                .where(
                    StayBooking.status == StayBookingStatus.PENDING_OWNER,
                    StayBooking.created_at <= pending_cutoff,
                )
                .with_for_update(skip_locked=True)
            )
        )
        for booking in pending:
            await self._release_booking(booking)
            await self._transition(
                booking, None, StayBookingStatus.REJECTED, "Owner confirmation expired"
            )
        return len(quotes) + len(pending)

    async def _release_quote(self, quote: StayQuote) -> None:
        holds = list(
            await self.session.scalars(
                select(InventoryHold)
                .where(InventoryHold.quote_id == quote.id, InventoryHold.active.is_(True))
                .with_for_update()
            )
        )
        await self._decrement(
            quote.inventory_unit_id, [(item.stay_date, item.quantity) for item in holds]
        )
        for hold in holds:
            hold.active = False
        quote.consumed_at = datetime.now(UTC)

    async def _release_booking(self, booking: StayBooking) -> None:
        days = [(day, booking.quantity) for day in self._days(booking.check_in, booking.check_out)]
        await self._decrement(booking.inventory_unit_id, days)

    async def _decrement(self, inventory_id: UUID, values: list[tuple[date, int]]) -> None:
        for day, quantity in values:
            row = await self.session.scalar(
                select(InventoryCalendar)
                .where(
                    InventoryCalendar.inventory_unit_id == inventory_id,
                    InventoryCalendar.stay_date == day,
                )
                .with_for_update()
            )
            if not row or row.reserved_quantity < quantity:
                raise StayBookingConflict("Inventory ledger is inconsistent")
            row.reserved_quantity -= quantity

    async def _price(
        self, inventory_id: UUID, property_id: UUID, days: list[date], quantity: int
    ) -> dict[str, object]:
        nightly = []
        currency: str | None = None
        subtotal = 0
        for day in days:
            value = await self.accommodations._nightly_price(inventory_id, day)
            if value is None:
                raise StayBookingError("Pricing is unavailable for one or more nights")
            amount, night_currency = value
            if currency and currency != night_currency:
                raise StayBookingError("Nightly prices must use one currency")
            currency = night_currency
            amount_minor = decimal_to_minor(amount, night_currency) * quantity
            nightly.append({"date": day.isoformat(), "amount_minor": amount_minor})
            subtotal += amount_minor
        assert currency
        fees = list(
            await self.session.scalars(
                select(PropertyFee).where(PropertyFee.property_id == property_id)
            )
        )
        tax = self._fee_minor(subtotal, currency, fees, "tax")
        platform = self._fee_minor(subtotal, currency, fees, "platform_fee")
        return {
            "currency": currency,
            "nightly_prices_json": json.dumps(nightly),
            "subtotal_minor": subtotal,
            "tax_minor": tax,
            "fee_minor": platform,
            "total_minor": subtotal + tax + platform,
        }

    @staticmethod
    def _fee_minor(subtotal: int, currency: str, fees: list[PropertyFee], kind: str) -> int:
        return sum(
            decimal_to_minor(Decimal(fee.amount), currency)
            + (subtotal * fee.basis_points + 5000) // 10000
            for fee in fees
            if fee.fee_type == kind and not fee.included
        )

    @staticmethod
    def _days(check_in: date, check_out: date) -> list[date]:
        return [check_in + timedelta(days=index) for index in range((check_out - check_in).days)]

    @staticmethod
    def _validate_stay(prop: Property, check_in: date, check_out: date) -> None:
        if check_in < date.today() or check_in >= check_out:
            raise StayBookingError("Invalid stay dates")
        nights = (check_out - check_in).days
        if nights < prop.minimum_stay or nights > prop.maximum_stay:
            raise StayBookingError("Stay length violates property rules")

    @staticmethod
    def _validate_occupancy(unit: InventoryUnit, quantity: int, adults: int, children: int) -> None:
        if adults < 1 or quantity < 1 or adults > unit.adult_capacity * quantity:
            raise StayBookingError("Adult occupancy exceeds capacity")
        if children < 0 or children > unit.child_capacity * quantity:
            raise StayBookingError("Child occupancy exceeds capacity")

    @staticmethod
    def _validate_guests(data: ConfirmBooking, adults: int, children: int) -> None:
        actual_adults = sum(item.age_group == "adult" for item in data.guests)
        actual_children = sum(item.age_group == "child" for item in data.guests)
        if actual_adults != adults or actual_children != children:
            raise StayBookingError("Guest details must match quoted occupancy")

    async def _booking(self, booking_id: UUID, lock: bool = False) -> StayBooking:
        statement = select(StayBooking).where(StayBooking.id == booking_id)
        if lock:
            statement = statement.with_for_update()
        value = await self.session.scalar(statement)
        if not value:
            raise StayBookingError("Booking not found")
        return value

    async def _owned_booking(
        self, actor_id: UUID, booking_id: UUID, lock: bool = False
    ) -> StayBooking:
        value = await self._booking(booking_id, lock)
        if value.traveller_id != actor_id:
            raise StayBookingError("Booking not found")
        return value

    async def _is_owner(self, actor_id: UUID, property_id: UUID) -> bool:
        return bool(
            await self.session.scalar(
                select(Property.id)
                .join(PropertyOwnerProfile)
                .where(Property.id == property_id, PropertyOwnerProfile.user_id == actor_id)
            )
        )

    async def _require_owner(self, actor_id: UUID, property_id: UUID) -> None:
        if not await self._is_owner(actor_id, property_id):
            raise StayBookingError("Property owner access required")

    async def _transition(
        self,
        booking: StayBooking,
        actor_id: UUID | None,
        target: StayBookingStatus,
        reason: str | None,
    ) -> None:
        previous = StayBookingStatus(booking.status)
        try:
            ensure_transition(previous, target)
        except InvalidStayBookingTransition as exc:
            raise StayBookingConflict(str(exc)) from exc
        booking.status = target
        booking.updated_at = datetime.now(UTC)
        await self._history(booking, actor_id, previous, target, reason)

    async def _history(
        self,
        booking: StayBooking,
        actor_id: UUID | None,
        previous: StayBookingStatus | None,
        target: StayBookingStatus,
        reason: str | None,
    ) -> None:
        self.session.add(
            StayBookingHistory(
                booking_id=booking.id,
                actor_id=actor_id,
                from_status=previous.value if previous else None,
                to_status=target.value,
                reason=reason,
                occurred_at=datetime.now(UTC),
            )
        )

    async def _replay(
        self, actor_id: UUID, operation: str, key: str, payload: dict[str, object]
    ) -> StayBookingCommand | None:
        record = await self.session.scalar(
            select(StayBookingCommand).where(
                StayBookingCommand.actor_id == actor_id,
                StayBookingCommand.operation == operation,
                StayBookingCommand.idempotency_key == key,
            )
        )
        if record and record.request_hash != self._hash(payload):
            raise StayBookingConflict("Idempotency key was already used with another request")
        return record

    async def _remember(
        self,
        actor_id: UUID,
        operation: str,
        key: str,
        payload: dict[str, object],
        resource_type: str,
        resource_id: UUID,
    ) -> None:
        self.session.add(
            StayBookingCommand(
                actor_id=actor_id,
                operation=operation,
                idempotency_key=key,
                request_hash=self._hash(payload),
                resource_type=resource_type,
                resource_id=resource_id,
                created_at=datetime.now(UTC),
            )
        )

    @staticmethod
    def _hash(payload: dict[str, object]) -> str:
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()

    @staticmethod
    def _quote_response(quote: StayQuote) -> QuoteResponse:
        return QuoteResponse(
            id=quote.id,
            check_in=quote.check_in,
            check_out=quote.check_out,
            currency=quote.currency,
            subtotal_minor=quote.subtotal_minor,
            tax_minor=quote.tax_minor,
            fee_minor=quote.fee_minor,
            total_minor=quote.total_minor,
            nightly_prices=json.loads(quote.nightly_prices_json),
            expires_at=quote.expires_at,
        )

    @staticmethod
    def _response(booking: StayBooking) -> BookingResponse:
        return BookingResponse.model_validate(booking, from_attributes=True)
