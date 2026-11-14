# ruff: noqa: E501
from datetime import date, datetime, time
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class VerificationState(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUSPENDED = "suspended"


class PropertyState(StrEnum):
    DRAFT = "draft"
    PENDING_VERIFICATION = "pending_verification"
    PUBLISHED = "published"
    REJECTED = "rejected"
    SUSPENDED = "suspended"


class InventoryType(StrEnum):
    ROOM = "room"
    BED = "bed"
    TENT = "tent"
    COTTAGE = "cottage"
    WHOLE_PROPERTY = "whole_property"


class PricingKind(StrEnum):
    NIGHTLY = "nightly"
    WEEKEND = "weekend"
    SEASONAL = "seasonal"
    PROMOTIONAL = "promotional"


class AccommodationCategory(Base):
    __tablename__ = "accommodation_categories"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    sort_order: Mapped[int] = mapped_column(default=0)


class PropertyOwnerProfile(Base):
    __tablename__ = "property_owner_profiles"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    legal_name: Mapped[str] = mapped_column(String(200))
    business_name: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(40))
    tax_identifier: Mapped[str | None] = mapped_column(String(100))
    verification_state: Mapped[VerificationState] = mapped_column(
        String(24), default=VerificationState.DRAFT, index=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Property(Base):
    __tablename__ = "properties"
    __table_args__ = (
        CheckConstraint(
            "minimum_stay >= 1 AND maximum_stay >= minimum_stay", name="ck_property_stay_limits"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("property_owner_profiles.id", ondelete="CASCADE"), index=True
    )
    destination_id: Mapped[UUID] = mapped_column(
        ForeignKey("destinations.id", ondelete="RESTRICT"), index=True
    )
    category_id: Mapped[UUID] = mapped_column(
        ForeignKey("accommodation_categories.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(200), index=True)
    slug: Mapped[str] = mapped_column(String(240), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text)
    address_line1: Mapped[str] = mapped_column(String(240))
    address_line2: Mapped[str | None] = mapped_column(String(240))
    locality: Mapped[str] = mapped_column(String(160))
    region: Mapped[str] = mapped_column(String(160))
    postal_code: Mapped[str] = mapped_column(String(30))
    country_code: Mapped[str] = mapped_column(String(2), index=True)
    coordinates: Mapped[object] = mapped_column(Geography("POINT", srid=4326))
    timezone: Mapped[str] = mapped_column(String(64))
    state: Mapped[PropertyState] = mapped_column(
        String(30), default=PropertyState.DRAFT, index=True
    )
    amenities_json: Mapped[str] = mapped_column(Text, default="[]")
    policies: Mapped[str] = mapped_column(Text, default="")
    house_rules: Mapped[str] = mapped_column(Text, default="")
    cancellation_policy: Mapped[str] = mapped_column(Text, default="")
    owner_confirmation_required: Mapped[bool] = mapped_column(Boolean, default=False)
    minimum_stay: Mapped[int] = mapped_column(default=1)
    maximum_stay: Mapped[int] = mapped_column(default=30)
    check_in_from: Mapped[time] = mapped_column(Time)
    check_in_until: Mapped[time] = mapped_column(Time)
    check_out_until: Mapped[time] = mapped_column(Time)
    rating: Mapped[Decimal] = mapped_column(Numeric(3, 2), default=0, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PropertyMedia(Base):
    __tablename__ = "property_media"
    __table_args__ = (
        UniqueConstraint("property_id", "sort_order", name="uq_property_media_order"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), index=True
    )
    media_type: Mapped[str] = mapped_column(String(20))
    url: Mapped[str] = mapped_column(String(1000))
    alt_text: Mapped[str] = mapped_column(String(240))
    attribution: Mapped[str | None] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(default=0)


class InventoryUnit(Base):
    __tablename__ = "property_inventory_units"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_inventory_quantity"),
        CheckConstraint(
            "adult_capacity >= 1 AND child_capacity >= 0", name="ck_inventory_occupancy"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    inventory_type: Mapped[InventoryType] = mapped_column(String(30), index=True)
    quantity: Mapped[int]
    adult_capacity: Mapped[int]
    child_capacity: Mapped[int] = mapped_column(default=0)
    bed_configuration_json: Mapped[str] = mapped_column(Text, default="[]")
    amenities_json: Mapped[str] = mapped_column(Text, default="[]")
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class RecurringAvailability(Base):
    __tablename__ = "property_recurring_availability"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_property_availability_weekday"),
        UniqueConstraint("inventory_unit_id", "weekday"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    inventory_unit_id: Mapped[UUID] = mapped_column(
        ForeignKey("property_inventory_units.id", ondelete="CASCADE"), index=True
    )
    weekday: Mapped[int]
    available_quantity: Mapped[int]


class InventoryCalendar(Base):
    __tablename__ = "property_inventory_calendar"
    __table_args__ = (
        CheckConstraint(
            "available_quantity >= 0 AND reserved_quantity >= 0 AND reserved_quantity <= available_quantity",
            name="ck_property_calendar_capacity",
        ),
        UniqueConstraint("inventory_unit_id", "stay_date", name="uq_property_inventory_date"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    inventory_unit_id: Mapped[UUID] = mapped_column(
        ForeignKey("property_inventory_units.id", ondelete="CASCADE"), index=True
    )
    stay_date: Mapped[date] = mapped_column(Date, index=True)
    available_quantity: Mapped[int]
    reserved_quantity: Mapped[int] = mapped_column(default=0)
    closed: Mapped[bool] = mapped_column(Boolean, default=False)


class PricingRule(Base):
    __tablename__ = "property_pricing_rules"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_property_price_amount"),
        CheckConstraint("priority >= 0", name="ck_property_price_priority"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    inventory_unit_id: Mapped[UUID] = mapped_column(
        ForeignKey("property_inventory_units.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[PricingKind] = mapped_column(String(24), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    weekdays_json: Mapped[str] = mapped_column(Text, default="[]")
    minimum_stay: Mapped[int | None]
    maximum_stay: Mapped[int | None]
    priority: Mapped[int] = mapped_column(default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class PropertyFee(Base):
    __tablename__ = "property_fees"
    __table_args__ = (
        CheckConstraint(
            "amount >= 0 AND basis_points BETWEEN 0 AND 10000", name="ck_property_fee_value"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    fee_type: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    basis_points: Mapped[int] = mapped_column(default=0)
    currency: Mapped[str] = mapped_column(String(3))
    included: Mapped[bool] = mapped_column(Boolean, default=False)


class PropertyReservation(Base):
    __tablename__ = "property_reservations"
    __table_args__ = (
        CheckConstraint("check_in < check_out", name="ck_property_reservation_dates"),
        CheckConstraint(
            "quantity >= 1 AND adults >= 1 AND children >= 0", name="ck_property_reservation_party"
        ),
        CheckConstraint(
            "subtotal >= 0 AND taxes >= 0 AND platform_fees >= 0 AND total >= 0",
            name="ck_property_reservation_money",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    traveller_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    property_id: Mapped[UUID] = mapped_column(
        ForeignKey("properties.id", ondelete="RESTRICT"), index=True
    )
    inventory_unit_id: Mapped[UUID] = mapped_column(
        ForeignKey("property_inventory_units.id", ondelete="RESTRICT"), index=True
    )
    check_in: Mapped[date] = mapped_column(Date, index=True)
    check_out: Mapped[date] = mapped_column(Date, index=True)
    quantity: Mapped[int]
    adults: Mapped[int]
    children: Mapped[int]
    status: Mapped[str] = mapped_column(String(30), index=True)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    taxes: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    platform_fees: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SavedProperty(Base):
    __tablename__ = "saved_properties"
    __table_args__ = (UniqueConstraint("user_id", "property_id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    property_id: Mapped[UUID] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), index=True
    )
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ExternalPropertyMapping(Base):
    __tablename__ = "external_property_mappings"
    __table_args__ = (
        UniqueConstraint("provider", "provider_property_id"),
        UniqueConstraint("property_id", "provider"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(40))
    provider_property_id: Mapped[str] = mapped_column(String(500))
    sync_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PropertyModeration(Base):
    __tablename__ = "property_moderation"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    property_id: Mapped[UUID] = mapped_column(
        ForeignKey("properties.id", ondelete="CASCADE"), index=True
    )
    reviewer_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    decision: Mapped[str] = mapped_column(String(30))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
