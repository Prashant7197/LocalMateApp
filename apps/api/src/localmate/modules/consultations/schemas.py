from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from localmate.modules.consultations.models import BillingKind, ConsultationStatus, RequestKind


class PresenceRequest(BaseModel):
    online: bool
    destination_id: UUID | None = None
    specialities: list[str] = Field(default_factory=list, max_length=20)
    available_minutes: int = Field(default=60, ge=5, le=480)


class ConsultationRequestCreate(BaseModel):
    kind: RequestKind
    destination_id: UUID | None = None
    speciality: str = Field(min_length=2, max_length=120)
    requested_guide_id: UUID | None = None
    scheduled_start: datetime | None = None
    billing_kind: BillingKind = BillingKind.PER_MINUTE
    fixed_minutes: int = Field(default=30, ge=5, le=180)

    @model_validator(mode="after")
    def validate_schedule(self) -> "ConsultationRequestCreate":
        if self.kind == RequestKind.SCHEDULED and self.scheduled_start is None:
            raise ValueError("scheduled_start is required")
        if self.kind == RequestKind.INSTANT and self.scheduled_start is not None:
            raise ValueError("scheduled_start is only valid for scheduled consultations")
        return self


class RequestResponse(BaseModel):
    id: UUID
    kind: RequestKind
    status: str
    expires_at: datetime
    matched_guide_ids: list[UUID] = Field(default_factory=list)


class ConsultationResponse(BaseModel):
    id: UUID
    request_id: UUID
    status: ConsultationStatus
    traveller_id: UUID
    guide_id: UUID
    scheduled_start: datetime | None
    terminate_at: datetime
    billing_kind: BillingKind
    currency: str
    rate_minor: int
    fixed_minutes: int
    billed_minor: int
    refund_minor: int
    seconds_remaining: int
    recording_enabled: Literal[False] = False


class JoinResponse(BaseModel):
    room_url: str
    room_token: str
    expires_at: datetime
    seconds_remaining: int


class ProviderWebhook(BaseModel):
    event_id: str = Field(min_length=1, max_length=255)
    room_id: str = Field(min_length=1, max_length=255)
    participant_id: UUID
    event_type: Literal["joined", "left"]
    occurred_at: datetime


class FailureRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=160)


class RatingRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class AbuseReportRequest(BaseModel):
    category: str = Field(min_length=2, max_length=80)
    details: str = Field(min_length=5, max_length=5000)


class MessageResponse(BaseModel):
    message: str
