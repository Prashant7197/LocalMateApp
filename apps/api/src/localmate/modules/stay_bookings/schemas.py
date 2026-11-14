from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl, model_validator

from localmate.modules.stay_bookings.models import StayBookingStatus


class AvailabilityRequest(BaseModel):
    inventory_unit_id: UUID
    check_in: date
    check_out: date
    quantity: int = Field(default=1, ge=1, le=100)
    adults: int = Field(ge=1, le=100)
    children: int = Field(default=0, ge=0, le=100)

    @model_validator(mode="after")
    def ordered_dates(self) -> "AvailabilityRequest":
        if self.check_in >= self.check_out:
            raise ValueError("check-out must follow check-in")
        return self


class AvailabilityResponse(BaseModel):
    available: bool
    unavailable_dates: list[date]


class QuoteCreate(AvailabilityRequest):
    pass


class QuoteResponse(BaseModel):
    id: UUID
    check_in: date
    check_out: date
    currency: str
    subtotal_minor: int
    tax_minor: int
    fee_minor: int
    total_minor: int
    nightly_prices: list[dict[str, object]]
    expires_at: datetime


class GuestDetail(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=320)
    phone: str | None = Field(default=None, max_length=40)
    age_group: str = Field(pattern="^(adult|child)$")


class ConfirmBooking(BaseModel):
    quote_id: UUID
    guests: list[GuestDetail] = Field(min_length=1, max_length=200)
    special_requests: str | None = Field(default=None, max_length=5000)


class BookingResponse(BaseModel):
    id: UUID
    property_id: UUID
    inventory_unit_id: UUID
    check_in: date
    check_out: date
    adults: int
    children: int
    status: StayBookingStatus
    currency: str
    subtotal_minor: int
    tax_minor: int
    fee_minor: int
    total_minor: int
    refunded_minor: int


class ModifyBooking(AvailabilityRequest):
    reason: str | None = Field(default=None, max_length=1000)


class BookingCommand(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


class RefundCreate(BaseModel):
    amount_minor: int | None = Field(default=None, ge=1)
    reason: str = Field(min_length=1, max_length=2000)


class RefundResponse(BaseModel):
    id: UUID
    amount_minor: int
    currency: str
    status: str


class HistoryResponse(BaseModel):
    from_status: str | None
    to_status: str
    reason: str | None
    occurred_at: datetime


class RedirectCreate(BaseModel):
    property_id: UUID | None = None
    provider: str = Field(min_length=1, max_length=40)
    provider_property_id: str = Field(min_length=1, max_length=500)
    redirect_url: HttpUrl
    campaign: str | None = Field(default=None, max_length=120)


class RedirectResponse(BaseModel):
    click_id: UUID
    redirect_url: str


class ProviderReferenceCreate(BaseModel):
    click_id: UUID | None = None
    provider: str = Field(min_length=1, max_length=40)
    provider_booking_reference: str = Field(min_length=1, max_length=500)
    status: str | None = Field(default=None, max_length=50)
    booked_at: datetime | None = None
