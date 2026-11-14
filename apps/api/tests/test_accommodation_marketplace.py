# ruff: noqa: E501
from datetime import date, time
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from localmate.main import app
from localmate.modules.accommodations.models import PropertyFee
from localmate.modules.accommodations.schemas import (
    FeeCreate,
    PricingRuleCreate,
    PropertyCreate,
    PropertySearch,
    ReservationCreate,
)
from localmate.modules.accommodations.service import AccommodationService
from localmate.modules.places.schemas import Coordinates


def test_marketplace_money_is_decimal() -> None:
    rule = PricingRuleCreate(kind="nightly", amount="123.45", currency="INR")
    assert rule.amount == Decimal("123.45")
    assert isinstance(rule.amount, Decimal)
    with pytest.raises(ValidationError):
        PricingRuleCreate(kind="nightly", amount="1.001", currency="INR")


def test_fee_requires_fixed_or_percentage_not_both() -> None:
    with pytest.raises(ValidationError):
        FeeCreate(name="Tax", fee_type="tax", amount="10.00", basis_points=500, currency="INR")
    fee = FeeCreate(name="Tax", fee_type="tax", basis_points=1800, currency="INR")
    assert fee.amount == Decimal("0.00")


def test_property_and_search_validation() -> None:
    common = dict(
        destination_id="7a926775-ea57-4583-9477-9f65191c2538",
        category_slug="villa",
        name="River Villa",
        slug="river-villa",
        description="A sufficiently detailed property description.",
        address_line1="1 River Road",
        locality="Panjim",
        region="Goa",
        postal_code="403001",
        country_code="IN",
        coordinates=Coordinates(latitude=15.49, longitude=73.82),
        timezone="Asia/Kolkata",
        check_in_from=time(15),
        check_in_until=time(12),
        check_out_until=time(11),
    )
    with pytest.raises(ValidationError):
        PropertyCreate(**common)
    with pytest.raises(ValidationError):
        PropertySearch(check_in=date(2030, 1, 1))
    with pytest.raises(ValidationError):
        PropertySearch(min_price="200", max_price="100")
    with pytest.raises(ValidationError):
        ReservationCreate(
            inventory_unit_id="7a926775-ea57-4583-9477-9f65191c2538",
            check_in=date(2030, 1, 2),
            check_out=date(2030, 1, 1),
            adults=1,
        )


def test_fee_calculation_never_uses_float() -> None:
    percentage = PropertyFee(fee_type="tax", amount=Decimal("0"), basis_points=1800, included=False)
    fixed = PropertyFee(fee_type="tax", amount=Decimal("25.00"), basis_points=0, included=False)
    assert AccommodationService._fees(Decimal("1000.00"), [percentage, fixed], "tax") == Decimal(
        "205.00"
    )


def test_owner_and_admin_routes_require_authentication() -> None:
    client = TestClient(app)
    assert client.get("/api/v1/owner/accommodations/dashboard").status_code == 401
    assert client.get("/api/v1/admin/accommodations/verification-queue").status_code == 401
    assert client.post("/api/v1/property-reservations", json={}).status_code == 401


def test_public_search_validation_precedes_database() -> None:
    client = TestClient(app)
    assert client.get("/api/v1/properties/search?check_in=2030-01-01").status_code == 422
    assert client.get("/api/v1/properties/search?latitude=10").status_code == 422
