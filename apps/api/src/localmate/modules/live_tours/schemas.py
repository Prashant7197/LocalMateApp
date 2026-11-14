from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from localmate.modules.live_tours.models import ArrivalStatus, LiveTourStatus


class SessionCreate(BaseModel):
    meeting_label: str = Field(min_length=1, max_length=240)
    meeting_latitude: float = Field(ge=-90, le=90)
    meeting_longitude: float = Field(ge=-180, le=180)


class LocationWrite(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_metres: float | None = Field(default=None, ge=0, le=10_000)
    client_recorded_at: datetime
    background: bool = False


class ArrivalWrite(BaseModel):
    status: ArrivalStatus


class TrustedContactCreate(BaseModel):
    contact_name: str = Field(min_length=1, max_length=120)


class ParticipantLocation(BaseModel):
    actor_id: UUID
    latitude: float
    longitude: float
    accuracy_metres: float | None
    recorded_at: datetime
    background: bool
    spoofing_indicators: list[str]


class LiveTourResponse(BaseModel):
    id: UUID
    booking_id: UUID
    status: LiveTourStatus
    meeting_label: str
    meeting_latitude: float
    meeting_longitude: float
    traveller_consented: bool
    guide_consented: bool
    traveller_arrival: ArrivalStatus
    guide_arrival: ArrivalStatus
    expires_at: datetime
    locations: list[ParticipantLocation]


class TrustedContactResponse(BaseModel):
    id: UUID
    url: str
    expires_at: datetime


class MessageResponse(BaseModel):
    message: str
