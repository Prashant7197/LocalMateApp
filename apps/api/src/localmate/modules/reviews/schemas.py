from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from localmate.modules.reviews.models import ReviewState


class ReviewCreate(BaseModel):
    booking_id: UUID | None = None
    consultation_id: UUID | None = None
    knowledge: int = Field(ge=1, le=5)
    communication: int = Field(ge=1, le=5)
    punctuality: int = Field(ge=1, le=5)
    safety: int = Field(ge=1, le=5)
    title: str = Field(min_length=3, max_length=160)
    body: str = Field(min_length=10, max_length=5000)

    @model_validator(mode="after")
    def one_source(self) -> "ReviewCreate":
        if (self.booking_id is None) == (self.consultation_id is None):
            raise ValueError("Provide exactly one completed booking or consultation")
        return self


class ReviewEdit(BaseModel):
    knowledge: int = Field(ge=1, le=5)
    communication: int = Field(ge=1, le=5)
    punctuality: int = Field(ge=1, le=5)
    safety: int = Field(ge=1, le=5)
    title: str = Field(min_length=3, max_length=160)
    body: str = Field(min_length=10, max_length=5000)


class TextBody(BaseModel):
    body: str = Field(min_length=2, max_length=5000)


class ReportCreate(BaseModel):
    category: str = Field(min_length=2, max_length=60)
    details: str = Field(min_length=5, max_length=2000)


class ModerationDecision(BaseModel):
    action: str = Field(pattern="^(publish|reject|dismiss)$")
    reason: str = Field(min_length=5, max_length=2000)


class AppealDecision(BaseModel):
    uphold: bool
    reason: str = Field(min_length=5, max_length=2000)


class ReviewResponse(BaseModel):
    id: UUID
    reviewer_id: UUID
    guide_id: UUID
    booking_id: UUID | None
    consultation_id: UUID | None
    knowledge: int
    communication: int
    punctuality: int
    safety: int
    overall: float
    title: str
    body: str
    state: ReviewState
    verification_label: str
    edit_deadline: datetime
    guide_response: str | None
    created_at: datetime
    updated_at: datetime


class ReputationResponse(BaseModel):
    guide_id: UUID
    score: float
    review_count: int
    knowledge: float
    communication: float
    punctuality: float
    safety: float
    cancellation_rate: float
    response_rate: float
    formula: str


class ModerationCaseResponse(BaseModel):
    id: UUID
    review_id: UUID
    reason: str
    state: str
    priority: int
    created_at: datetime


class MessageResponse(BaseModel):
    message: str
