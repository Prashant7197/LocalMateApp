from datetime import date, datetime, time
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, model_validator

from localmate.modules.trips.models import ItemKind, TripRole


class TripCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    destination_id: UUID | None = None
    start_date: date
    end_date: date
    timezone: str = Field(min_length=1, max_length=64)
    budget_minor: int = Field(default=0, ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    traveller_notes: str = Field(default="", max_length=10_000)

    @model_validator(mode="after")
    def dates(self) -> "TripCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date must not precede start_date")
        if (self.end_date - self.start_date).days > 90:
            raise ValueError("Trips are limited to 91 days")
        return self


class TripUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=180)
    budget_minor: int | None = Field(default=None, ge=0)
    traveller_notes: str | None = Field(default=None, max_length=10_000)


class ItemWrite(BaseModel):
    expected_version: int = Field(ge=1)
    day_id: UUID
    kind: ItemKind
    title: str = Field(min_length=1, max_length=200)
    notes: str = Field(default="", max_length=5000)
    starts_at: time | None = None
    ends_at: time | None = None
    sort_order: int = Field(ge=0)
    travel_minutes_from_previous: int = Field(default=0, ge=0, le=600)
    estimated_cost_minor: int = Field(default=0, ge=0)
    place_id: UUID | None = None
    experience_id: UUID | None = None
    guide_id: UUID | None = None
    booking_id: UUID | None = None


class ItemMove(BaseModel):
    expected_version: int = Field(ge=1)
    day_id: UUID
    starts_at: time | None = None
    ends_at: time | None = None
    sort_order: int = Field(ge=0)
    travel_minutes_from_previous: int = Field(default=0, ge=0, le=600)


class DayUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    title: str | None = Field(default=None, max_length=160)
    notes: str = Field(default="", max_length=10_000)


class ParticipantInvite(BaseModel):
    email: EmailStr
    role: TripRole = TripRole.EDITOR


class ParticipantResponse(BaseModel):
    id: UUID
    email: str
    role: TripRole
    status: str
    invitation_token: str | None = None


class DayResponse(BaseModel):
    id: UUID
    day_date: date
    title: str | None
    notes: str
    sort_order: int


class ItemResponse(BaseModel):
    id: UUID
    day_id: UUID
    kind: ItemKind
    title: str
    notes: str
    starts_at: time | None
    ends_at: time | None
    sort_order: int
    travel_minutes_from_previous: int
    estimated_cost_minor: int
    place_id: UUID | None
    experience_id: UUID | None
    guide_id: UUID | None
    booking_id: UUID | None
    booking_schedule_mismatch: bool


class TripResponse(BaseModel):
    id: UUID
    owner_id: UUID
    title: str
    destination_id: UUID | None
    start_date: date
    end_date: date
    timezone: str
    budget_minor: int
    spent_minor: int
    remaining_minor: int
    currency: str
    traveller_notes: str
    private: bool
    current_version: int
    days: list[DayResponse]
    items: list[ItemResponse]
    saved_place_ids: list[UUID]
    offline_snapshot: dict[str, object]


class ShareCreate(BaseModel):
    expires_in_days: int = Field(default=7, ge=1, le=90)


class ShareResponse(BaseModel):
    id: UUID
    url: str
    expires_at: datetime


class VersionResponse(BaseModel):
    version: int
    actor_id: UUID
    change_type: str
    created_at: datetime
    snapshot: dict[str, object]


class MessageResponse(BaseModel):
    message: str
