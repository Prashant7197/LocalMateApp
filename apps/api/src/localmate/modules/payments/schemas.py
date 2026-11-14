from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from localmate.modules.payments.models import PaymentStatus, PayoutStatus, RefundStatus


class AuthorizeRequest(BaseModel):
    booking_id: UUID


class CaptureRequest(BaseModel):
    amount_minor: int | None = Field(default=None, gt=0)


class RefundRequest(BaseModel):
    amount_minor: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=1000)


class PaymentResponse(BaseModel):
    id: UUID
    booking_id: UUID
    provider: str
    status: PaymentStatus
    currency: str
    authorized_minor: int
    captured_minor: int
    refunded_minor: int
    client_secret: str | None = None


class RefundResponse(BaseModel):
    id: UUID
    payment_id: UUID
    amount_minor: int
    currency: str
    status: RefundStatus


class PayoutAccountCreate(BaseModel):
    provider_account_id: str = Field(min_length=3, max_length=255)
    display_label: str = Field(min_length=2, max_length=120)


class PayoutRequest(BaseModel):
    wallet_id: UUID
    payout_account_id: UUID
    amount_minor: int = Field(gt=0)
    scheduled_for: datetime


class PayoutResponse(BaseModel):
    id: UUID
    amount_minor: int
    currency: str
    status: PayoutStatus
    scheduled_for: datetime
    failure_code: str | None


class FinanceSummary(BaseModel):
    authorized_minor: int
    captured_minor: int
    refunded_minor: int
    scheduled_payout_minor: int
    failed_payments: int
    failed_payouts: int


class WebhookResponse(BaseModel):
    accepted: bool
    duplicate: bool
