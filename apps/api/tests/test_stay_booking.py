from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from localmate.main import app
from localmate.modules.accommodations.models import InventoryUnit, PropertyFee
from localmate.modules.stay_bookings.models import StayBookingStatus
from localmate.modules.stay_bookings.schemas import (
    AvailabilityRequest,
    ConfirmBooking,
    GuestDetail,
    RedirectCreate,
    RefundCreate,
)
from localmate.modules.stay_bookings.service import StayBookingError, StayBookingService
from localmate.modules.stay_bookings.state_machine import (
    TRANSITIONS,
    InvalidStayBookingTransition,
    ensure_transition,
)


def future(days: int) -> date:
    return date.today() + timedelta(days=days)


def test_date_and_occupancy_schema_validation() -> None:
    with pytest.raises(ValidationError):
        AvailabilityRequest(
            inventory_unit_id=uuid4(),
            check_in=future(2),
            check_out=future(1),
            adults=1,
        )
    unit = InventoryUnit(quantity=2, adult_capacity=2, child_capacity=1)
    with pytest.raises(StayBookingError, match="Adult"):
        StayBookingService._validate_occupancy(unit, 1, 3, 0)
    with pytest.raises(StayBookingError, match="Child"):
        StayBookingService._validate_occupancy(unit, 1, 2, 2)


def test_guest_details_must_match_quote() -> None:
    body = ConfirmBooking(
        quote_id=uuid4(),
        guests=[
            GuestDetail(
                first_name="A",
                last_name="Guest",
                email="a@example.test",
                age_group="adult",
            )
        ],
    )
    StayBookingService._validate_guests(body, 1, 0)
    with pytest.raises(StayBookingError):
        StayBookingService._validate_guests(body, 2, 0)


@pytest.mark.parametrize(
    ("current", "target"),
    [(current, target) for current, targets in TRANSITIONS.items() for target in targets],
)
def test_declared_stay_booking_transitions(
    current: StayBookingStatus, target: StayBookingStatus
) -> None:
    ensure_transition(current, target)


@pytest.mark.parametrize(
    "terminal",
    [
        StayBookingStatus.REJECTED,
        StayBookingStatus.CANCELLED,
        StayBookingStatus.CHECKED_OUT,
        StayBookingStatus.NO_SHOW,
    ],
)
def test_terminal_states_reject_transitions(terminal: StayBookingStatus) -> None:
    for target in StayBookingStatus:
        with pytest.raises(InvalidStayBookingTransition):
            ensure_transition(terminal, target)


def test_idempotency_hash_is_stable_and_sensitive() -> None:
    payload = {"quote_id": str(uuid4()), "reason": None}
    assert StayBookingService._hash(payload) == StayBookingService._hash(
        {"reason": None, "quote_id": payload["quote_id"]}
    )
    assert StayBookingService._hash(payload) != StayBookingService._hash(
        {**payload, "reason": "changed"}
    )


def test_minor_unit_fee_calculation() -> None:
    percentage = PropertyFee(fee_type="tax", amount=Decimal("0"), basis_points=1800, included=False)
    fixed = PropertyFee(fee_type="tax", amount=Decimal("25.00"), basis_points=0, included=False)
    assert StayBookingService._fee_minor(100_000, "INR", [percentage, fixed], "tax") == 20_500


def test_refund_and_external_redirect_validation() -> None:
    with pytest.raises(ValidationError):
        RefundCreate(amount_minor=0, reason="invalid")
    redirect = RedirectCreate(
        provider="approved-provider",
        provider_property_id="p-1",
        redirect_url="https://provider.example/book/p-1",
    )
    assert redirect.redirect_url.host == "provider.example"


def test_booking_commands_require_authentication() -> None:
    client = TestClient(app)
    assert client.post("/api/v1/stay-bookings/quotes", json={}).status_code == 401
    assert client.post("/api/v1/stay-bookings/confirm", json={}).status_code == 401


def test_availability_validation_precedes_database() -> None:
    response = TestClient(app).post(
        "/api/v1/stay-bookings/availability",
        json={
            "inventory_unit_id": str(uuid4()),
            "check_in": future(3).isoformat(),
            "check_out": future(2).isoformat(),
            "adults": 1,
        },
    )
    assert response.status_code == 422
