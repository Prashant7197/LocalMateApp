from datetime import date, datetime, time
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, model_validator

from localmate.modules.availability.models import ExceptionKind


class AvailabilitySettingsWrite(BaseModel):
    timezone: str
    buffer_minutes: int = Field(default=0, ge=0, le=1440)
    minimum_notice_minutes: int = Field(default=1440, ge=0, le=525600)
    maximum_advance_days: int = Field(default=180, ge=1, le=730)

    @model_validator(mode="after")
    def valid_timezone(self) -> "AvailabilitySettingsWrite":
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone must be a valid IANA time-zone identifier") from exc
        return self


class WeeklyRuleWrite(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def ordered(self) -> "WeeklyRuleWrite":
        if self.start_time >= self.end_time:
            raise ValueError("start_time must precede end_time")
        return self


class ExceptionWrite(BaseModel):
    exception_date: date
    kind: ExceptionKind
    start_time: time | None = None
    end_time: time | None = None
    note: str | None = Field(default=None, max_length=240)

    @model_validator(mode="after")
    def valid_window(self) -> "ExceptionWrite":
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError("start_time and end_time must be provided together")
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValueError("start_time must precede end_time")
        if self.kind == ExceptionKind.AVAILABLE and self.start_time is None:
            raise ValueError("available exceptions require a time window")
        return self


class AvailabilityResponse(BaseModel):
    timezone: str
    buffer_minutes: int
    minimum_notice_minutes: int
    maximum_advance_days: int
    weekly_rules: list[WeeklyRuleWrite]
    exceptions: list[ExceptionWrite]


class AvailabilityWrite(BaseModel):
    settings: AvailabilitySettingsWrite
    weekly_rules: list[WeeklyRuleWrite] = Field(default_factory=list, max_length=50)
    exceptions: list[ExceptionWrite] = Field(default_factory=list, max_length=365)


class AvailabilityCheck(BaseModel):
    guide_id: UUID
    date: date
    duration_minutes: int = Field(ge=15, le=1440)


class SlotResponse(BaseModel):
    starts_at: datetime
    ends_at: datetime
