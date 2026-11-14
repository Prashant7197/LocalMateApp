from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from localmate.modules.administration.models import AdminScope


class StepUpRequest(BaseModel):
    password: str = Field(min_length=8, max_length=200)


class StepUpResponse(BaseModel):
    token: str
    expires_at: datetime


class MutationReason(BaseModel):
    reason: str = Field(min_length=10, max_length=1000)


class UserStatusMutation(MutationReason):
    status: Literal["active", "suspended"]


class FeatureFlagMutation(MutationReason):
    enabled: bool
    description: str = Field(default="", max_length=300)
    rollout_percent: int = Field(ge=0, le=100)


class DestinationMutation(MutationReason):
    bookings_enabled: bool
    consultations_enabled: bool


class GrantMutation(MutationReason):
    scope: AdminScope


class AnalyticsEventCreate(BaseModel):
    event_id: str = Field(min_length=8, max_length=100)
    event_name: Literal[
        "search",
        "booking_started",
        "booking_completed",
        "guide_accepted",
        "booking_cancelled",
        "consultation_completed",
        "consultation_failed",
        "retention_active",
        "revenue_captured",
    ]
    session_id: str | None = Field(default=None, max_length=100)
    destination_id: UUID | None = None
    properties: dict[str, str | int | bool] = Field(default_factory=dict)


class DashboardResponse(BaseModel):
    generated_at: datetime
    metrics: dict[str, int]
    rates: dict[str, float]
    revenue_minor_by_currency: dict[str, int]
    commission_minor_by_currency: dict[str, int]


class PageResponse(BaseModel):
    items: list[dict[str, Any]]
    page: int
    page_size: int
    total: int


class AuditResponse(BaseModel):
    id: UUID
    actor_id: UUID
    action: str
    resource_type: str
    resource_id: str
    reason: str
    occurred_at: datetime


class MessageResponse(BaseModel):
    message: str
