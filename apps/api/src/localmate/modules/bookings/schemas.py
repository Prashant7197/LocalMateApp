from datetime import datetime
from decimal import Decimal
from typing import Self
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, model_validator

from localmate.modules.bookings.models import BookingKind, BookingStatus


class Participant(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    age: int | None = Field(default=None, ge=0, le=120)
    notes: str | None = Field(default=None, max_length=500)


class QuoteCreate(BaseModel):
    kind: BookingKind
    guide_id: UUID | None = None
    experience_id: UUID | None = None
    starts_at: datetime
    duration_minutes: int | None = Field(default=None, ge=15, le=1440)
    timezone: str
    participants: list[Participant] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def valid_booking(self) -> Self:
        if self.starts_at.tzinfo is None or self.starts_at.utcoffset() is None:
            raise ValueError("starts_at must include a UTC offset")
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone must be a valid IANA identifier") from exc
        if self.kind == BookingKind.EXPERIENCE and not self.experience_id:
            raise ValueError("experience_id is required")
        if self.kind == BookingKind.HOURLY and (not self.guide_id or not self.duration_minutes):
            raise ValueError("guide_id and duration_minutes are required")
        return self


class QuoteResponse(BaseModel):
    id: UUID
    kind: BookingKind
    guide_id: UUID
    experience_id: UUID | None
    starts_at: datetime
    ends_at: datetime
    timezone: str
    amount: Decimal
    currency: str
    participant_count: int
    participants: list[Participant]
    expires_at: datetime


class BookingResponse(BaseModel):
    id: UUID
    quote_id: UUID
    traveller_id: UUID
    guide_id: UUID
    kind: BookingKind
    experience_id: UUID | None
    status: BookingStatus
    starts_at: datetime
    ends_at: datetime
    timezone: str
    amount: Decimal
    currency: str
    participants: list[Participant]
    cancellation_reason: str | None
    created_at: datetime
    updated_at: datetime


class BookingRequest(BaseModel):
    quote_id: UUID


class DecisionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class RescheduleRequest(BaseModel):
    starts_at: datetime
    timezone: str

    @model_validator(mode="after")
    def aware(self) -> Self:
        if self.starts_at.tzinfo is None or self.starts_at.utcoffset() is None:
            raise ValueError("starts_at must include a UTC offset")
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone must be a valid IANA identifier") from exc
        return self


class StatusHistoryResponse(BaseModel):
    from_status: str | None
    to_status: str
    actor_id: UUID | None
    reason: str | None
    occurred_at: datetime
