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
)
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class ExperienceType(StrEnum):
    PRIVATE_TOUR = "private_tour"
    FOOD_TOUR = "food_tour"
    HERITAGE_TOUR = "heritage_tour"
    SHOPPING_ASSISTANCE = "shopping_assistance"
    PHOTOGRAPHY_TOUR = "photography_tour"
    RELIGIOUS_TOUR = "religious_tour"
    NIGHTLIFE_TOUR = "nightlife_tour"
    REMOTE_CONSULTATION = "remote_consultation"
    CUSTOM_SERVICE = "custom_service"


class PublicationState(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class Experience(Base):
    __tablename__ = "experiences"
    __table_args__ = (
        CheckConstraint("duration_minutes BETWEEN 15 AND 1440", name="ck_experience_duration"),
        CheckConstraint("capacity BETWEEN 1 AND 100", name="ck_experience_capacity"),
        CheckConstraint("base_price >= 0", name="ck_experience_price"),
        CheckConstraint("rating >= 0 AND rating <= 5", name="ck_experience_rating"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), index=True
    )
    destination_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("destinations.id", ondelete="RESTRICT"), index=True
    )
    type: Mapped[ExperienceType] = mapped_column(String(40), index=True)
    state: Mapped[PublicationState] = mapped_column(
        String(20), default=PublicationState.DRAFT, index=True
    )
    title: Mapped[str] = mapped_column(String(160), index=True)
    summary: Mapped[str] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text)
    duration_minutes: Mapped[int]
    capacity: Mapped[int]
    languages_json: Mapped[str] = mapped_column(Text, default="[]")
    specialities_json: Mapped[str] = mapped_column(Text, default="[]")
    inclusions_json: Mapped[str] = mapped_column(Text, default="[]")
    exclusions_json: Mapped[str] = mapped_column(Text, default="[]")
    meeting_point: Mapped[str | None] = mapped_column(Text)
    remote: Mapped[bool] = mapped_column(Boolean, default=False)
    instant_confirmation: Mapped[bool] = mapped_column(Boolean, default=False)
    base_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    cancellation_policy: Mapped[str] = mapped_column(Text)
    rating: Mapped[Decimal] = mapped_column(Numeric(3, 2), default=0)
    rating_count: Mapped[int] = mapped_column(default=0)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ExperienceMedia(Base):
    __tablename__ = "experience_media"
    __table_args__ = (
        UniqueConstraint("experience_id", "sort_order", name="uq_experience_media_order"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    experience_id: Mapped[UUID] = mapped_column(
        ForeignKey("experiences.id", ondelete="CASCADE"), index=True
    )
    url: Mapped[str] = mapped_column(String(1000))
    media_type: Mapped[str] = mapped_column(String(30), default="image")
    alt_text: Mapped[str] = mapped_column(String(240))
    sort_order: Mapped[int] = mapped_column(default=0)
