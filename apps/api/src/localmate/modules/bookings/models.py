from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class BookingKind(StrEnum):
    HOURLY = "hourly"
    EXPERIENCE = "experience"


class BookingStatus(StrEnum):
    REQUESTED = "requested"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    RESCHEDULE_PENDING = "reschedule_pending"
    CANCELLED_BY_TRAVELLER = "cancelled_by_traveller"
    CANCELLED_BY_GUIDE = "cancelled_by_guide"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


class BookingQuote(Base):
    __tablename__ = "booking_quotes"
    __table_args__ = (CheckConstraint("starts_at < ends_at", name="ck_quote_times"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    traveller_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[BookingKind] = mapped_column(String(20))
    experience_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("experiences.id", ondelete="RESTRICT"), index=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    timezone: Mapped[str] = mapped_column(String(64))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    participant_count: Mapped[int]
    participants_json: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (CheckConstraint("starts_at < ends_at", name="ck_booking_times"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    quote_id: Mapped[UUID] = mapped_column(
        ForeignKey("booking_quotes.id", ondelete="RESTRICT"), unique=True
    )
    traveller_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[BookingKind] = mapped_column(String(20), index=True)
    experience_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("experiences.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[BookingStatus] = mapped_column(String(40), index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    timezone: Mapped[str] = mapped_column(String(64))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    participant_count: Mapped[int]
    participants_json: Mapped[str] = mapped_column(Text)
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    request_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    no_show_reporter_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BookingReschedule(Base):
    __tablename__ = "booking_reschedules"
    __table_args__ = (CheckConstraint("starts_at < ends_at", name="ck_reschedule_times"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    booking_id: Mapped[UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), index=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    timezone: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BookingScheduleBlock(Base):
    __tablename__ = "booking_schedule_blocks"
    __table_args__ = (
        CheckConstraint("starts_at < ends_at", name="ck_booking_block_times"),
        ExcludeConstraint(
            ("guide_id", "="),
            (text("tstzrange(starts_at, ends_at, '[)')"), "&&"),
            where=text("active"),
            using="gist",
            name="excl_active_guide_booking_overlap",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), index=True
    )
    quote_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("booking_quotes.id", ondelete="CASCADE"), unique=True
    )
    booking_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), unique=True
    )
    reschedule_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("booking_reschedules.id", ondelete="CASCADE"), unique=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class BookingStatusHistory(Base):
    __tablename__ = "booking_status_history"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    booking_id: Mapped[UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    from_status: Mapped[str | None] = mapped_column(String(40))
    to_status: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class BookingIdempotencyRecord(Base):
    __tablename__ = "booking_idempotency_records"
    __table_args__ = (
        UniqueConstraint(
            "actor_id", "operation", "idempotency_key", name="uq_booking_idempotency_scope"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    operation: Mapped[str] = mapped_column(String(80))
    idempotency_key: Mapped[str] = mapped_column(String(200))
    request_hash: Mapped[str] = mapped_column(String(64))
    resource_type: Mapped[str] = mapped_column(String(20))
    resource_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
