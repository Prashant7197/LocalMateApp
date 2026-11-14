from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class Image(BaseModel):
    url: str
    alt: str
    attribution: str | None = None
    attribution_url: str | None = None


class VideoSource(BaseModel):
    url: str
    # MIME type of the transcode (e.g. ``video/webm``, ``video/quicktime``); clients
    # pick the first one their player supports.
    type: str
    height: int | None = None


class Video(BaseModel):
    title: str
    sources: list[VideoSource]
    poster_url: str | None = None
    duration_seconds: int | None = None
    attribution: str | None = None
    attribution_url: str | None = None
    # The attraction the clip shows, when it belongs to one.
    place_name: str | None = None


class SourceReference(BaseModel):
    title: str
    url: str


class KnowledgeItem(BaseModel):
    topic: str
    title: str
    content: str
    sources: list[SourceReference] = Field(default_factory=list)
    verification_status: str
    updated_at: datetime
    is_demo: bool = False


class DestinationRef(BaseModel):
    id: UUID
    slug: str
    name: str


class DestinationSummary(BaseModel):
    id: UUID
    slug: str
    name: str
    country_code: str
    country: str
    summary: str | None
    cover: Image | None = None
    attraction_count: int = 0
    guide_count: int = 0
    stay_count: int = 0
    is_demo: bool = False


class AttractionCard(BaseModel):
    id: UUID
    name: str
    category: str
    category_slug: str
    area: str | None
    address: str | None
    description: str | None
    latitude: float
    longitude: float
    image: Image | None = None
    # Further photos after ``image`` and short clips, in display order.
    gallery: list[Image] = Field(default_factory=list)
    videos: list[Video] = Field(default_factory=list)
    hidden_gem: bool = False
    hidden_gem_reason: str | None = None
    source_url: str | None = None
    destination: DestinationRef
    is_demo: bool = False


class GuideCard(BaseModel):
    id: UUID
    name: str
    bio: str
    languages: list[str]
    specialities: list[str]
    experience_years: int
    hourly_price: str | None
    currency: str | None
    cities: list[str]
    destinations: list[DestinationRef]
    profile_photo_url: str | None = None
    # Derived from published reviews only; ``None`` when there are none.
    rating: str | None = None
    review_count: int = 0
    verification_state: str
    is_demo: bool = False


class ExperienceCard(BaseModel):
    id: UUID
    title: str
    summary: str
    type: str
    duration_minutes: int
    languages: list[str]
    base_price: str
    currency: str
    guide_id: UUID
    guide_name: str | None
    destination: DestinationRef | None
    is_demo: bool = False


class StayCard(BaseModel):
    id: UUID
    name: str
    category: str
    locality: str
    region: str
    country_code: str
    description: str
    amenities: list[str]
    rating: str | None = None
    image: Image | None = None
    # True only when the property has active inventory that the booking engine can quote.
    bookable: bool = False
    destination: DestinationRef
    is_demo: bool = False


class DestinationDetail(DestinationSummary):
    images: list[Image] = Field(default_factory=list)
    # Destination-wide clips first, then clips of its attractions.
    videos: list[Video] = Field(default_factory=list)
    areas: list[str] = Field(default_factory=list)
    knowledge: list[KnowledgeItem] = Field(default_factory=list)
    attractions: list[AttractionCard] = Field(default_factory=list)
    guides: list[GuideCard] = Field(default_factory=list)
    stays: list[StayCard] = Field(default_factory=list)
    experiences: list[ExperienceCard] = Field(default_factory=list)


class GuideDetail(GuideCard):
    experiences: list[ExperienceCard] = Field(default_factory=list)


class StayDetail(StayCard):
    images: list[Image] = Field(default_factory=list)
    policies: str
    house_rules: str
    cancellation_policy: str
    check_in_from: str
    check_out_until: str
