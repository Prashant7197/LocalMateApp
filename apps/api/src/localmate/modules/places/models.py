from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class CurationState(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class Destination(Base):
    __tablename__ = "destinations"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(160))
    slug: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    country_code: Mapped[str] = mapped_column(String(2), index=True)
    center: Mapped[object] = mapped_column(Geography("POINT", srid=4326))
    bounds: Mapped[object | None] = mapped_column(Geography("POLYGON", srid=4326))
    summary: Mapped[str | None] = mapped_column(Text)
    published: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class DestinationKnowledge(Base):
    """Structured, sourced travel information for a destination (one topic per row)."""

    __tablename__ = "destination_knowledge"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    destination_id: Mapped[UUID] = mapped_column(
        ForeignKey("destinations.id", ondelete="CASCADE"), index=True
    )
    topic: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(160))
    content: Mapped[str] = mapped_column(Text)
    sources_json: Mapped[str] = mapped_column(Text, default="[]")
    verification_status: Mapped[str] = mapped_column(String(30))
    sort_order: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DestinationMedia(Base):
    __tablename__ = "destination_media"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    destination_id: Mapped[UUID] = mapped_column(
        ForeignKey("destinations.id", ondelete="CASCADE"), index=True
    )
    media_type: Mapped[str] = mapped_column(String(20), default="image")
    url: Mapped[str] = mapped_column(String(1000))
    alt_text: Mapped[str] = mapped_column(String(240))
    attribution_text: Mapped[str | None] = mapped_column(String(500))
    attribution_url: Mapped[str | None] = mapped_column(String(1000))
    sort_order: Mapped[int] = mapped_column(default=0)
    # Video only: poster frame, length and playable transcodes ([{url, type, height}]).
    poster_url: Mapped[str | None] = mapped_column(String(1000))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    sources_json: Mapped[str | None] = mapped_column(Text)


class PlaceCategory(Base):
    __tablename__ = "place_categories"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    icon: Mapped[str | None] = mapped_column(String(80))


class Place(Base):
    __tablename__ = "places"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    destination_id: Mapped[UUID] = mapped_column(
        ForeignKey("destinations.id", ondelete="CASCADE"), index=True
    )
    category_id: Mapped[UUID] = mapped_column(ForeignKey("place_categories.id"), index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    slug: Mapped[str] = mapped_column(String(240), unique=True, index=True)
    coordinates: Mapped[object] = mapped_column(Geography("POINT", srid=4326))
    address: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(40))
    website: Mapped[str | None] = mapped_column(String(500))
    opening_hours_json: Mapped[str] = mapped_column(Text, default="{}")
    hidden_gem: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    hidden_gem_reason: Mapped[str | None] = mapped_column(Text)
    curation_state: Mapped[str] = mapped_column(
        String(20), default=CurationState.DRAFT.value, index=True
    )
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PlaceMedia(Base):
    __tablename__ = "place_media"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    place_id: Mapped[UUID] = mapped_column(ForeignKey("places.id", ondelete="CASCADE"), index=True)
    media_type: Mapped[str] = mapped_column(String(30))
    url: Mapped[str] = mapped_column(String(1000))
    attribution_text: Mapped[str | None] = mapped_column(String(500))
    attribution_url: Mapped[str | None] = mapped_column(String(1000))
    sort_order: Mapped[int] = mapped_column(default=0)
    caption: Mapped[str | None] = mapped_column(String(300))
    # Video only: poster frame, length and playable transcodes ([{url, type, height}]).
    poster_url: Mapped[str | None] = mapped_column(String(1000))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    sources_json: Mapped[str | None] = mapped_column(Text)


class ProviderPlaceReference(Base):
    __tablename__ = "provider_place_references"
    __table_args__ = (UniqueConstraint("provider", "provider_place_id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    provider: Mapped[str] = mapped_column(String(30))
    provider_place_id: Mapped[str] = mapped_column(String(500))
    place_id: Mapped[UUID | None] = mapped_column(ForeignKey("places.id", ondelete="SET NULL"))
    refreshed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PlaceCollection(Base):
    __tablename__ = "place_collections"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SavedPlace(Base):
    __tablename__ = "saved_places"
    __table_args__ = (
        UniqueConstraint("collection_id", "place_id", name="uq_saved_local_place"),
        UniqueConstraint(
            "collection_id", "provider", "provider_place_id", name="uq_saved_provider_place"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    collection_id: Mapped[UUID] = mapped_column(
        ForeignKey("place_collections.id", ondelete="CASCADE"), index=True
    )
    place_id: Mapped[UUID | None] = mapped_column(ForeignKey("places.id", ondelete="CASCADE"))
    provider: Mapped[str | None] = mapped_column(String(30))
    provider_place_id: Mapped[str | None] = mapped_column(String(500))
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
