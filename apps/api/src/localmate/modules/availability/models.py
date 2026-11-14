from datetime import date, datetime, time
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class ExceptionKind(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class AvailabilitySettings(Base):
    __tablename__ = "availability_settings"
    __table_args__ = (
        CheckConstraint("buffer_minutes BETWEEN 0 AND 1440", name="ck_availability_buffer"),
        CheckConstraint("minimum_notice_minutes >= 0", name="ck_availability_notice"),
        CheckConstraint("maximum_advance_days BETWEEN 1 AND 730", name="ck_availability_advance"),
    )
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), primary_key=True
    )
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    buffer_minutes: Mapped[int] = mapped_column(default=0)
    minimum_notice_minutes: Mapped[int] = mapped_column(default=1440)
    maximum_advance_days: Mapped[int] = mapped_column(default=180)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class WeeklyAvailabilityRule(Base):
    __tablename__ = "weekly_availability_rules"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_weekly_weekday"),
        CheckConstraint("start_time < end_time", name="ck_weekly_times"),
        UniqueConstraint("guide_id", "weekday", "start_time", "end_time", name="uq_weekly_rule"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), index=True
    )
    weekday: Mapped[int] = mapped_column(index=True)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)


class AvailabilityException(Base):
    __tablename__ = "availability_exceptions"
    __table_args__ = (
        CheckConstraint(
            "start_time IS NULL OR end_time IS NULL OR start_time < end_time",
            name="ck_exception_times",
        ),
        UniqueConstraint(
            "guide_id", "exception_date", "start_time", "end_time", name="uq_availability_exception"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), index=True
    )
    exception_date: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[ExceptionKind] = mapped_column(String(20))
    start_time: Mapped[time | None] = mapped_column(Time)
    end_time: Mapped[time | None] = mapped_column(Time)
    note: Mapped[str | None] = mapped_column(String(240))


class AvailabilityHold(Base):
    __tablename__ = "availability_holds"
    __table_args__ = (CheckConstraint("starts_at < ends_at", name="ck_hold_times"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    guide_id: Mapped[UUID] = mapped_column(
        ForeignKey("guide_profiles.id", ondelete="CASCADE"), index=True
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    source: Mapped[str] = mapped_column(String(40), default="manual")
