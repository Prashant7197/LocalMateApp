from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from localmate.modules.experiences.models import ExperienceType, PublicationState


class MediaInput(BaseModel):
    url: str = Field(min_length=5, max_length=1000)
    media_type: str = Field(default="image", pattern="^(image|video)$")
    alt_text: str = Field(min_length=1, max_length=240)
    sort_order: int = Field(default=0, ge=0, le=50)


class ExperienceWrite(BaseModel):
    type: ExperienceType
    destination_id: UUID | None = None
    title: str = Field(min_length=5, max_length=160)
    summary: str = Field(min_length=10, max_length=500)
    description: str = Field(min_length=30, max_length=10000)
    duration_minutes: int = Field(ge=15, le=1440)
    capacity: int = Field(ge=1, le=100)
    languages: list[str] = Field(min_length=1, max_length=20)
    specialities: list[str] = Field(default_factory=list, max_length=20)
    inclusions: list[str] = Field(default_factory=list, max_length=50)
    exclusions: list[str] = Field(default_factory=list, max_length=50)
    meeting_point: str | None = Field(default=None, max_length=1000)
    base_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    currency: str = Field(pattern="^[A-Z]{3}$")
    cancellation_policy: str = Field(min_length=20, max_length=5000)
    media: list[MediaInput] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def service_location(self) -> "ExperienceWrite":
        remote = self.type == ExperienceType.REMOTE_CONSULTATION
        if not remote and self.destination_id is None:
            raise ValueError("destination_id is required for in-person services")
        if not remote and not self.meeting_point:
            raise ValueError("meeting_point is required for in-person services")
        if len({item.sort_order for item in self.media}) != len(self.media):
            raise ValueError("media sort_order values must be unique")
        return self


class ExperienceResponse(BaseModel):
    id: UUID
    guide_id: UUID
    destination_id: UUID | None
    type: ExperienceType
    state: PublicationState
    title: str
    summary: str
    description: str
    duration_minutes: int
    capacity: int
    languages: list[str]
    specialities: list[str]
    inclusions: list[str]
    exclusions: list[str]
    meeting_point: str | None
    remote: bool
    base_price: Decimal
    currency: str
    cancellation_policy: str
    rating: Decimal
    rating_count: int
    media: list[MediaInput]
    available_on: date | None = None


class ExperienceSearchResponse(BaseModel):
    results: list[ExperienceResponse]
    total: int


class PublishResponse(BaseModel):
    id: UUID
    state: PublicationState
    published_at: datetime | None
