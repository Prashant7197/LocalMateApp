from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class RequestKind(StrEnum):
    INSTANT = "instant"
    SCHEDULED = "scheduled"


class RequestStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class ConsultationStatus(StrEnum):
    SCHEDULED = "scheduled"
    READY = "ready"
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BillingKind(StrEnum):
    PER_MINUTE = "per_minute"
    FIXED = "fixed"


class GuidePresence(Base):
    __tablename__ = "guide_consultation_presence"
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    online: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    destination_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("cities.id", ondelete="SET NULL"), index=True
    )
    specialities_json: Mapped[str] = mapped_column(Text, default="[]")
    available_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConsultationRequest(Base):
    __tablename__ = "consultation_requests"
    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="ck_consultation_request_expiry"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    traveller_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    requested_guide_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="RESTRICT"), index=True
    )
    accepted_guide_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="RESTRICT"), index=True
    )
    destination_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("cities.id", ondelete="RESTRICT"), index=True
    )
    speciality: Mapped[str] = mapped_column(String(120), index=True)
    kind: Mapped[RequestKind] = mapped_column(String(20))
    status: Mapped[RequestStatus] = mapped_column(String(20), index=True)
    billing_kind: Mapped[BillingKind] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(3))
    rate_minor: Mapped[int]
    fixed_minutes: Mapped[int]
    scheduled_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Consultation(Base):
    __tablename__ = "consultations"
    __table_args__ = (
        CheckConstraint("rate_minor >= 0", name="ck_consultation_rate_nonnegative"),
        CheckConstraint("fixed_minutes > 0", name="ck_consultation_fixed_minutes_positive"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(
        ForeignKey("consultation_requests.id", ondelete="RESTRICT"), unique=True
    )
    traveller_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[ConsultationStatus] = mapped_column(String(20), index=True)
    provider: Mapped[str] = mapped_column(String(30))
    provider_room_id: Mapped[str] = mapped_column(String(255), unique=True)
    billing_kind: Mapped[BillingKind] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(3))
    rate_minor: Mapped[int]
    fixed_minutes: Mapped[int]
    scheduled_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    terminate_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    billed_minor: Mapped[int] = mapped_column(default=0)
    refund_minor: Mapped[int] = mapped_column(default=0)
    failure_reason: Mapped[str | None] = mapped_column(String(160))
    recording_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConsultationParticipantEvent(Base):
    __tablename__ = "consultation_participant_events"
    __table_args__ = (UniqueConstraint("provider", "provider_event_id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    consultation_id: Mapped[UUID] = mapped_column(
        ForeignKey("consultations.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(30))
    provider_event_id: Mapped[str] = mapped_column(String(255))
    participant_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    event_type: Mapped[str] = mapped_column(String(20))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConsultationRating(Base):
    __tablename__ = "consultation_ratings"
    __table_args__ = (
        UniqueConstraint("consultation_id", "rater_id"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_consultation_rating_range"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    consultation_id: Mapped[UUID] = mapped_column(
        ForeignKey("consultations.id", ondelete="CASCADE"), index=True
    )
    rater_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    rating: Mapped[int]
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ConsultationAbuseReport(Base):
    __tablename__ = "consultation_abuse_reports"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    consultation_id: Mapped[UUID] = mapped_column(
        ForeignKey("consultations.id", ondelete="RESTRICT"), index=True
    )
    reporter_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    category: Mapped[str] = mapped_column(String(80), index=True)
    details: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="open", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
