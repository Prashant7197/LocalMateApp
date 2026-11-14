from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from sqlalchemy import DateTime, Enum, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class VerificationState(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUSPENDED = "suspended"


class GuideProfile(Base):
    __tablename__ = "guide_profiles"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    bio: Mapped[str] = mapped_column(Text, default="")
    profile_photo_key: Mapped[str | None] = mapped_column(String(500))
    languages: Mapped[str] = mapped_column(Text, default="[]")
    specialities: Mapped[str] = mapped_column(Text, default="[]")
    experience_years: Mapped[int] = mapped_column(default=0)
    hourly_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    hourly_instant_confirmation: Mapped[bool] = mapped_column(default=False)
    verification_state: Mapped[VerificationState] = mapped_column(
        Enum(VerificationState), default=VerificationState.DRAFT, index=True
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class City(Base):
    __tablename__ = "cities"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120))
    country_code: Mapped[str] = mapped_column(String(2))
    slug: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    location: Mapped[object] = mapped_column(Geography("POINT", srid=4326))


class GuideCity(Base):
    __tablename__ = "guide_cities"
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    city_id: Mapped[UUID] = mapped_column(
        ForeignKey("cities.id", ondelete="CASCADE"), primary_key=True
    )


class GuideServiceArea(Base):
    __tablename__ = "guide_service_areas"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(120))
    boundary: Mapped[object] = mapped_column(Geography("POLYGON", srid=4326))


class VerificationDocument(Base):
    __tablename__ = "verification_documents"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), index=True
    )
    document_type: Mapped[str] = mapped_column(String(80))
    object_key: Mapped[str] = mapped_column(String(500), unique=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int]
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VerificationReview(Base):
    __tablename__ = "verification_reviews"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), index=True
    )
    reviewer_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    decision: Mapped[VerificationState] = mapped_column(Enum(VerificationState))
    comments: Mapped[str | None] = mapped_column(Text)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VerificationAuditLog(Base):
    __tablename__ = "verification_audit_logs"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="RESTRICT"), index=True
    )
    actor_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    from_state: Mapped[VerificationState | None] = mapped_column(Enum(VerificationState))
    to_state: Mapped[VerificationState] = mapped_column(Enum(VerificationState))
    event_type: Mapped[str] = mapped_column(String(80))
    metadata_json: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"
    __table_args__ = (UniqueConstraint("id", "occurred_at"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    action: Mapped[str] = mapped_column(String(100), index=True)
    target_type: Mapped[str] = mapped_column(String(80))
    target_id: Mapped[UUID]
    details_json: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
