from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from localmate.modules.safety.models import CaseKind, CaseStatus, EscalationLevel


class TrustedContactCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    channel: str = Field(pattern="^(email|sms)$")
    contact_value: str = Field(min_length=5, max_length=320)


class TrustedContactResponse(BaseModel):
    id: UUID
    name: str
    channel: str
    masked_contact: str


class CheckInCreate(BaseModel):
    booking_id: UUID
    due_at: datetime


class CheckInResponse(BaseModel):
    id: UUID
    booking_id: UUID
    due_at: datetime
    status: str


class CaseCreate(BaseModel):
    booking_id: UUID | None = None
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=10_000)
    sensitive: bool = False


class SosCreate(BaseModel):
    booking_id: UUID
    message: str = Field(default="I need urgent help", min_length=3, max_length=2000)
    country_code: str = Field(min_length=2, max_length=2)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class EscalateRequest(BaseModel):
    level: EscalationLevel
    reason: str = Field(min_length=5, max_length=2000)


class NoteCreate(BaseModel):
    body: str = Field(min_length=2, max_length=10_000)


class RefundRecommendationCreate(BaseModel):
    recommendation: str = Field(pattern="^(none|partial|full|manual_review)$")
    amount_minor: int | None = Field(default=None, ge=0)
    reason: str = Field(min_length=5, max_length=3000)


class CaseResponse(BaseModel):
    id: UUID
    kind: CaseKind
    booking_id: UUID | None
    opened_by: UUID
    subject: str
    description: str
    status: CaseStatus
    escalation_level: EscalationLevel
    sensitive: bool
    assigned_to: UUID | None
    refund_recommendation: str | None
    refund_amount_minor: int | None
    refund_reason: str | None
    created_at: datetime
    updated_at: datetime


class DashboardItem(CaseResponse):
    evidence_count: int
    note_count: int


class EvidenceResponse(BaseModel):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int


class SignedUrlResponse(BaseModel):
    url: str
    expires_in: int


class SosResponse(BaseModel):
    case: CaseResponse
    local_emergency_numbers: dict[str, str]
    disclaimer: str


class EmergencyInfoResponse(BaseModel):
    country_code: str
    numbers: dict[str, str]
    disclaimer: str


class MessageResponse(BaseModel):
    message: str
