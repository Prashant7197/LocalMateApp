from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class Coordinates(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class MediaResponse(BaseModel):
    url: str
    attribution: str | None = None
    attribution_url: str | None = None


class PlaceResult(BaseModel):
    id: str
    source: str
    name: str
    coordinates: Coordinates
    category: str | None = None
    address: str | None = None
    description: str | None = None
    distance_meters: float | None = None
    hidden_gem: bool = False
    opening_hours: dict[str, object] = Field(default_factory=dict)
    media: list[MediaResponse] = Field(default_factory=list)
    attribution: str
    source_url: str | None = None
    # True for records created by the development demo seeder.
    is_demo: bool = False


class SearchResponse(BaseModel):
    results: list[PlaceResult]
    provider: str
    attributions: list[str]
    location_used: bool


class DestinationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    slug: str = Field(pattern=r"^[a-z0-9-]+$", max_length=180)
    country_code: str = Field(pattern=r"^[A-Z]{2}$")
    center: Coordinates
    summary: str | None = Field(default=None, max_length=3000)


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    slug: str = Field(pattern=r"^[a-z0-9-]+$", max_length=120)
    icon: str | None = Field(default=None, max_length=80)


class MediaInput(BaseModel):
    url: str = Field(max_length=1000)
    media_type: str = Field(pattern="^(image|video)$")
    attribution_text: str | None = Field(default=None, max_length=500)
    attribution_url: str | None = Field(default=None, max_length=1000)


class PlaceCreate(BaseModel):
    destination_id: UUID
    category_id: UUID
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(pattern=r"^[a-z0-9-]+$", max_length=240)
    coordinates: Coordinates
    address: str | None = Field(default=None, max_length=1000)
    description: str | None = Field(default=None, max_length=5000)
    phone: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=500)
    opening_hours: dict[str, object] = Field(default_factory=dict)
    hidden_gem: bool = False
    hidden_gem_reason: str | None = Field(default=None, max_length=2000)
    media: list[MediaInput] = Field(default_factory=list, max_length=20)
    publish: bool = False

    @model_validator(mode="after")
    def hidden_gem_has_reason(self) -> "PlaceCreate":
        if self.hidden_gem and not self.hidden_gem_reason:
            raise ValueError("Hidden-gem classification requires a reason")
        return self


class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)


class CollectionResponse(CollectionCreate):
    id: UUID
    created_at: datetime


class SavePlaceRequest(BaseModel):
    place_id: UUID | None = None
    provider: str | None = None
    provider_place_id: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def exactly_one_reference(self) -> "SavePlaceRequest":
        local = self.place_id is not None
        external = bool(self.provider and self.provider_place_id)
        if local == external:
            raise ValueError("Provide either a LocalMate place or a provider place reference")
        return self


class SavedPlaceResponse(BaseModel):
    id: UUID
    place_id: UUID | None
    provider: str | None
    provider_place_id: str | None
    saved_at: datetime
