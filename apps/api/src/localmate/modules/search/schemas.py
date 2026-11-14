from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from localmate.modules.places.schemas import Coordinates
from localmate.modules.stays.models import AccommodationType


class ResultCategory(StrEnum):
    TOURIST_ATTRACTION = "tourist_attraction"
    HIDDEN_PLACE = "hidden_place"
    HOTEL = "hotel"
    HOSTEL = "hostel"
    HOMESTAY = "homestay"
    GUEST_HOUSE = "guest_house"
    RESORT = "resort"
    APARTMENT = "apartment"
    CAMPSITE_GLAMPING = "campsite_glamping"
    RESTAURANT_CAFE = "restaurant_cafe"
    LOCAL_GUIDE = "local_guide"
    TOUR_EXPERIENCE = "tour_experience"


class SearchQuery(BaseModel):
    q: str | None = Field(default=None, max_length=200)
    categories: list[ResultCategory] = Field(default_factory=list)
    accommodation_types: list[AccommodationType] = Field(default_factory=list)
    min_price: float | None = Field(default=None, ge=0)
    max_price: float | None = Field(default=None, ge=0)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_distance_meters: int | None = Field(default=None, ge=100, le=100_000)
    amenities: list[str] = Field(default_factory=list, max_length=20)
    check_in: date | None = None
    check_out: date | None = None
    guests: int = Field(default=1, ge=1, le=50)
    rooms: int = Field(default=1, ge=1, le=20)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    west: float | None = Field(default=None, ge=-180, le=180)
    south: float | None = Field(default=None, ge=-90, le=90)
    east: float | None = Field(default=None, ge=-180, le=180)
    north: float | None = Field(default=None, ge=-90, le=90)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    sort: str = Field(
        default="relevance", pattern="^(relevance|distance|rating|price_asc|price_desc)$"
    )

    @model_validator(mode="after")
    def validate_combinations(self) -> "SearchQuery":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be provided together")
        bounds = (self.west, self.south, self.east, self.north)
        if any(value is not None for value in bounds) and not all(
            value is not None for value in bounds
        ):
            raise ValueError("A bounding box requires all four bounds")
        if self.west is not None and self.east is not None and self.west >= self.east:
            raise ValueError("west must be less than east")
        if self.south is not None and self.north is not None and self.south >= self.north:
            raise ValueError("south must be less than north")
        if (self.check_in is None) != (self.check_out is None):
            raise ValueError("check-in and check-out must be provided together")
        if self.check_in and self.check_out and self.check_in >= self.check_out:
            raise ValueError("check-out must be after check-in")
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price must not exceed max_price")
        return self


class UnifiedResult(BaseModel):
    id: str
    source: str
    kind: str
    category: ResultCategory
    name: str
    coordinates: Coordinates | None = None
    address: str | None = None
    summary: str | None = None
    price: float | None = None
    currency: str | None = None
    rating: float | None = None
    distance_meters: float | None = None
    amenities: list[str] = Field(default_factory=list)
    attribution: str
    source_url: str | None = None


class ProviderStatus(BaseModel):
    provider: str
    available: bool
    reason: str | None = None


class UnifiedSearchResponse(BaseModel):
    results: list[UnifiedResult]
    categories: dict[str, int]
    page: int
    page_size: int
    total: int
    has_more: bool
    sort: str
    attributions: list[str]
    provider_status: list[ProviderStatus]


class AutocompleteSuggestion(BaseModel):
    id: str
    label: str
    kind: str
    country_code: str | None = None
