# ruff: noqa: E501
from datetime import date, time
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, model_validator

from localmate.modules.accommodations.models import (
    InventoryType,
    PricingKind,
    PropertyState,
    VerificationState,
)
from localmate.modules.places.schemas import Coordinates

Money = Decimal


class OwnerOnboarding(BaseModel):
    legal_name: str = Field(min_length=2, max_length=200)
    business_name: str | None = Field(default=None, max_length=200)
    phone: str = Field(min_length=5, max_length=40)
    tax_identifier: str | None = Field(default=None, max_length=100)


class OwnerResponse(OwnerOnboarding):
    id: UUID
    verification_state: VerificationState


class MediaInput(BaseModel):
    media_type: str = Field(pattern="^(image|video)$")
    url: str = Field(max_length=1000)
    alt_text: str = Field(min_length=1, max_length=240)
    attribution: str | None = Field(default=None, max_length=500)


class PropertyCreate(BaseModel):
    destination_id: UUID
    category_slug: str = Field(pattern=r"^[a-z0-9-]+$", max_length=80)
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(pattern=r"^[a-z0-9-]+$", max_length=240)
    description: str = Field(min_length=20, max_length=10000)
    address_line1: str = Field(min_length=2, max_length=240)
    address_line2: str | None = Field(default=None, max_length=240)
    locality: str = Field(min_length=1, max_length=160)
    region: str = Field(min_length=1, max_length=160)
    postal_code: str = Field(min_length=1, max_length=30)
    country_code: str = Field(pattern=r"^[A-Z]{2}$")
    coordinates: Coordinates
    timezone: str
    amenities: list[str] = Field(default_factory=list, max_length=100)
    policies: str = Field(default="", max_length=10000)
    house_rules: str = Field(default="", max_length=10000)
    cancellation_policy: str = Field(default="", max_length=10000)
    owner_confirmation_required: bool = False
    minimum_stay: int = Field(default=1, ge=1, le=365)
    maximum_stay: int = Field(default=30, ge=1, le=730)
    check_in_from: time
    check_in_until: time
    check_out_until: time
    media: list[MediaInput] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def valid_rules(self) -> "PropertyCreate":
        if self.minimum_stay > self.maximum_stay:
            raise ValueError("minimum_stay must not exceed maximum_stay")
        if self.check_in_from >= self.check_in_until:
            raise ValueError("check-in start must precede check-in end")
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone must be a valid IANA identifier") from exc
        return self


class PropertySummary(BaseModel):
    id: UUID
    name: str
    slug: str
    category: str
    state: PropertyState
    coordinates: Coordinates
    locality: str
    region: str
    amenities: list[str]
    rating: Decimal
    from_price: Decimal | None = None
    currency: str | None = None
    saved: bool = False


class InventoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    inventory_type: InventoryType
    quantity: int = Field(ge=1, le=10000)
    adult_capacity: int = Field(ge=1, le=100)
    child_capacity: int = Field(default=0, ge=0, le=100)
    bed_configuration: list[str] = Field(default_factory=list, max_length=50)
    amenities: list[str] = Field(default_factory=list, max_length=100)


class RecurringAvailabilityWrite(BaseModel):
    weekday: int = Field(ge=0, le=6)
    available_quantity: int = Field(ge=0, le=10000)


class DateAvailabilityWrite(BaseModel):
    stay_date: date
    available_quantity: int = Field(ge=0, le=10000)
    closed: bool = False


class PricingRuleCreate(BaseModel):
    kind: PricingKind
    amount: Money = Field(ge=0, max_digits=12, decimal_places=2)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    starts_on: date | None = None
    ends_on: date | None = None
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    minimum_stay: int | None = Field(default=None, ge=1, le=365)
    maximum_stay: int | None = Field(default=None, ge=1, le=730)
    priority: int = Field(default=0, ge=0, le=10000)

    @model_validator(mode="after")
    def valid_range(self) -> "PricingRuleCreate":
        if (self.starts_on is None) != (self.ends_on is None):
            raise ValueError("pricing date range requires both dates")
        if self.starts_on and self.ends_on and self.starts_on > self.ends_on:
            raise ValueError("pricing start must not follow end")
        if any(day < 0 or day > 6 for day in self.weekdays):
            raise ValueError("weekdays must be between 0 and 6")
        return self


class FeeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    fee_type: str = Field(pattern="^(tax|platform_fee|property_fee)$")
    amount: Money = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2)
    basis_points: int = Field(default=0, ge=0, le=10000)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    included: bool = False

    @model_validator(mode="after")
    def exactly_one_value(self) -> "FeeCreate":
        if (self.amount > 0) == (self.basis_points > 0):
            raise ValueError("provide either a fixed amount or basis points")
        return self


class PropertySearch(BaseModel):
    q: str | None = Field(default=None, max_length=200)
    categories: list[str] = Field(default_factory=list)
    check_in: date | None = None
    check_out: date | None = None
    adults: int = Field(default=1, ge=1, le=100)
    children: int = Field(default=0, ge=0, le=100)
    rooms: int = Field(default=1, ge=1, le=100)
    min_price: Money | None = Field(default=None, ge=0)
    max_price: Money | None = Field(default=None, ge=0)
    min_rating: Decimal | None = Field(default=None, ge=0, le=5)
    amenities: list[str] = Field(default_factory=list)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_meters: int | None = Field(default=None, ge=100, le=100000)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    sort: str = Field(
        default="relevance", pattern="^(relevance|distance|rating|price_asc|price_desc)$"
    )

    @model_validator(mode="after")
    def combinations(self) -> "PropertySearch":
        if (self.check_in is None) != (self.check_out is None):
            raise ValueError("check-in and check-out must be provided together")
        if self.check_in and self.check_out and self.check_in >= self.check_out:
            raise ValueError("check-out must follow check-in")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("minimum price must not exceed maximum price")
        return self


class SearchResponse(BaseModel):
    results: list[PropertySummary]
    total: int
    page: int
    page_size: int
    has_more: bool


class ReservationCreate(BaseModel):
    inventory_unit_id: UUID
    check_in: date
    check_out: date
    quantity: int = Field(default=1, ge=1, le=100)
    adults: int = Field(ge=1, le=100)
    children: int = Field(default=0, ge=0, le=100)

    @model_validator(mode="after")
    def dates(self) -> "ReservationCreate":
        if self.check_in >= self.check_out:
            raise ValueError("check-out must follow check-in")
        return self


class ReservationResponse(BaseModel):
    id: UUID
    status: str
    subtotal: Decimal
    taxes: Decimal
    platform_fees: Decimal
    total: Decimal
    currency: str


class ModerationDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected|suspended)$")
    notes: str | None = Field(default=None, max_length=5000)


class ProviderMappingCreate(BaseModel):
    provider: str = Field(min_length=1, max_length=40)
    provider_property_id: str = Field(min_length=1, max_length=500)
    sync_enabled: bool = True


class ComparisonResponse(BaseModel):
    properties: list[PropertySummary] = Field(max_length=5)
