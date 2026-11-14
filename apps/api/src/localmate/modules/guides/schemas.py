from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

SUPPORTED_CURRENCIES = {"USD", "EUR", "GBP", "INR", "AUD", "CAD", "JPY"}


class ServiceAreaInput(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    coordinates: list[list[list[float]]]

    @field_validator("coordinates")
    @classmethod
    def validate_polygon(cls, value: list[list[list[float]]]) -> list[list[list[float]]]:
        if not value or len(value[0]) < 4 or value[0][0] != value[0][-1]:
            raise ValueError(
                "Polygon exterior ring must be closed and contain at least four points"
            )
        for ring in value:
            for point in ring:
                if len(point) != 2 or not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90):
                    raise ValueError("Invalid longitude or latitude")
        return value


class GuideProfileUpdate(BaseModel):
    bio: str = Field(min_length=80, max_length=5000)
    languages: list[str] = Field(min_length=1, max_length=20)
    specialities: list[str] = Field(min_length=1, max_length=30)
    experience_years: int = Field(ge=0, le=80)
    city_ids: list[UUID] = Field(min_length=1, max_length=20)
    service_areas: list[ServiceAreaInput] = Field(min_length=1, max_length=20)
    hourly_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)

    @field_validator("currency")
    @classmethod
    def currency_supported(cls, value: str) -> str:
        normalized = value.upper()
        if normalized not in SUPPORTED_CURRENCIES:
            raise ValueError("Unsupported currency")
        return normalized


class GuideProfileResponse(BaseModel):
    id: UUID
    user_id: UUID
    bio: str
    profile_photo_url: str | None
    languages: list[str]
    specialities: list[str]
    experience_years: int
    city_ids: list[UUID]
    hourly_price: Decimal | None
    currency: str | None
    verification_state: str


class CityCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    country_code: str = Field(pattern=r"^[A-Z]{2}$")
    slug: str = Field(pattern=r"^[a-z0-9-]+$", max_length=180)
    longitude: float = Field(ge=-180, le=180)
    latitude: float = Field(ge=-90, le=90)


class CityResponse(CityCreate):
    id: UUID


class DocumentResponse(BaseModel):
    id: UUID
    document_type: str
    original_filename: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime


class SignedUrlResponse(BaseModel):
    url: str
    expires_in: int


class ReviewDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected|suspended)$")
    comments: str | None = Field(default=None, max_length=4000)
    rejection_reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def rejection_requires_reason(self) -> "ReviewDecision":
        if self.decision == "rejected" and not self.rejection_reason:
            raise ValueError("Rejection reason is required")
        return self


class QueueItem(BaseModel):
    guide_id: UUID
    user_id: UUID
    state: str
    submitted_at: datetime | None
    bio: str
    document_count: int


class WorkflowResponse(BaseModel):
    state: str
    message: str
