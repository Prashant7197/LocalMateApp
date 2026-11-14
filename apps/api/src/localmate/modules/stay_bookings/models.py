from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class StayBookingStatus(StrEnum):
    PENDING_OWNER = "pending_owner"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    CHECKED_IN = "checked_in"
    CHECKED_OUT = "checked_out"
    NO_SHOW = "no_show"


class StayQuote(Base):
    __tablename__ = "stay_booking_quotes"
    __table_args__ = (
        CheckConstraint("check_in < check_out", name="ck_stay_quote_dates"),
        CheckConstraint(
            "quantity >= 1 AND adults >= 1 AND children >= 0", name="ck_stay_quote_party"
        ),
        CheckConstraint(
            "subtotal_minor >= 0 AND tax_minor >= 0 AND fee_minor >= 0 AND total_minor >= 0",
            name="ck_stay_quote_money",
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
    check_in: Mapped[date] = mapped_column(Date)
    check_out: Mapped[date] = mapped_column(Date)
    quantity: Mapped[int]
    adults: Mapped[int]
    children: Mapped[int]
    currency: Mapped[str] = mapped_column(String(3))
    nightly_prices_json: Mapped[str] = mapped_column(Text)
    subtotal_minor: Mapped[int]
    tax_minor: Mapped[int]
    fee_minor: Mapped[int]
    total_minor: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InventoryHold(Base):
    __tablename__ = "stay_inventory_holds"
    __table_args__ = (UniqueConstraint("quote_id", "stay_date"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    quote_id: Mapped[UUID] = mapped_column(
        ForeignKey("stay_booking_quotes.id", ondelete="CASCADE"), index=True
    )
    inventory_unit_id: Mapped[UUID] = mapped_column(
        ForeignKey("property_inventory_units.id", ondelete="CASCADE"), index=True
    )
    stay_date: Mapped[date] = mapped_column(Date, index=True)
    quantity: Mapped[int]
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class StayBooking(Base):
    __tablename__ = "stay_bookings"
    __table_args__ = (
        CheckConstraint("check_in < check_out", name="ck_stay_booking_dates"),
        CheckConstraint(
            "quantity >= 1 AND adults >= 1 AND children >= 0", name="ck_stay_booking_party"
        ),
        UniqueConstraint("quote_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    quote_id: Mapped[UUID] = mapped_column(
        ForeignKey("stay_booking_quotes.id", ondelete="RESTRICT")
    )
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
    status: Mapped[StayBookingStatus] = mapped_column(String(30), index=True)
    owner_confirmation_required: Mapped[bool] = mapped_column(Boolean)
    guest_details_json: Mapped[str] = mapped_column(Text)
    special_requests: Mapped[str | None] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(3))
    subtotal_minor: Mapped[int]
    tax_minor: Mapped[int]
    fee_minor: Mapped[int]
    total_minor: Mapped[int]
    refunded_minor: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StayBookingHistory(Base):
    __tablename__ = "stay_booking_status_history"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    booking_id: Mapped[UUID] = mapped_column(
        ForeignKey("stay_bookings.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class StayBookingCommand(Base):
    __tablename__ = "stay_booking_commands"
    __table_args__ = (UniqueConstraint("actor_id", "operation", "idempotency_key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    operation: Mapped[str] = mapped_column(String(60))
    idempotency_key: Mapped[str] = mapped_column(String(200))
    request_hash: Mapped[str] = mapped_column(String(64))
    resource_type: Mapped[str] = mapped_column(String(30))
    resource_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StayRefund(Base):
    __tablename__ = "stay_booking_refunds"
    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="ck_stay_refund_positive"),
        UniqueConstraint("booking_id", "idempotency_key"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    booking_id: Mapped[UUID] = mapped_column(
        ForeignKey("stay_bookings.id", ondelete="RESTRICT"), index=True
    )
    amount_minor: Mapped[int]
    currency: Mapped[str] = mapped_column(String(3))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), index=True)
    provider_refund_id: Mapped[str | None] = mapped_column(String(255))
    idempotency_key: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AffiliateClick(Base):
    __tablename__ = "stay_affiliate_clicks"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    property_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("properties.id", ondelete="SET NULL"), index=True
    )
    provider: Mapped[str] = mapped_column(String(40), index=True)
    provider_property_id: Mapped[str] = mapped_column(String(500))
    campaign: Mapped[str | None] = mapped_column(String(120))
    redirect_url: Mapped[str] = mapped_column(String(1500))
    clicked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ProviderBookingReference(Base):
    __tablename__ = "stay_provider_booking_references"
    __table_args__ = (UniqueConstraint("provider", "provider_booking_reference"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    click_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("stay_affiliate_clicks.id", ondelete="SET NULL"), index=True
    )
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    provider: Mapped[str] = mapped_column(String(40))
    provider_booking_reference: Mapped[str] = mapped_column(String(500))
    status: Mapped[str | None] = mapped_column(String(50))
    booked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
