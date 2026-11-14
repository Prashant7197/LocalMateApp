from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.modules.availability.models import (
    AvailabilityException,
    AvailabilityHold,
    AvailabilitySettings,
    ExceptionKind,
    WeeklyAvailabilityRule,
)
from localmate.modules.availability.schemas import (
    AvailabilityResponse,
    AvailabilitySettingsWrite,
    ExceptionWrite,
    SlotResponse,
    WeeklyRuleWrite,
)


class AvailabilityError(ValueError):
    pass


def local_datetime(day: date, value: object, zone: ZoneInfo) -> datetime:
    candidate = datetime.combine(day, value, tzinfo=zone)  # type: ignore[arg-type]
    # A wall time in a DST gap does not survive a UTC round trip.
    if candidate.astimezone(UTC).astimezone(zone).replace(fold=candidate.fold) != candidate:
        raise AvailabilityError("Time falls in a daylight-saving transition gap")
    return candidate


class AvailabilityService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def replace(
        self,
        guide_id: UUID,
        settings: AvailabilitySettingsWrite,
        rules: list[WeeklyRuleWrite],
        exceptions: list[ExceptionWrite],
    ) -> AvailabilityResponse:
        if self._overlapping_rules(rules):
            raise AvailabilityError("Weekly availability rules overlap")
        row = await self.session.get(AvailabilitySettings, guide_id)
        now = datetime.now(UTC)
        if row is None:
            row = AvailabilitySettings(guide_id=guide_id, updated_at=now)
            self.session.add(row)
        row.timezone = settings.timezone
        row.buffer_minutes = settings.buffer_minutes
        row.minimum_notice_minutes = settings.minimum_notice_minutes
        row.maximum_advance_days = settings.maximum_advance_days
        row.updated_at = now
        await self.session.execute(
            delete(WeeklyAvailabilityRule).where(WeeklyAvailabilityRule.guide_id == guide_id)
        )
        await self.session.execute(
            delete(AvailabilityException).where(AvailabilityException.guide_id == guide_id)
        )
        self.session.add_all(
            [WeeklyAvailabilityRule(guide_id=guide_id, **item.model_dump()) for item in rules]
        )
        self.session.add_all(
            [AvailabilityException(guide_id=guide_id, **item.model_dump()) for item in exceptions]
        )
        await self.session.flush()
        return AvailabilityResponse(
            **settings.model_dump(), weekly_rules=rules, exceptions=exceptions
        )

    async def get(self, guide_id: UUID) -> AvailabilityResponse:
        settings = await self.session.get(AvailabilitySettings, guide_id)
        if settings is None:
            return AvailabilityResponse(
                timezone="UTC",
                buffer_minutes=0,
                minimum_notice_minutes=1440,
                maximum_advance_days=180,
                weekly_rules=[],
                exceptions=[],
            )
        rules = list(
            await self.session.scalars(
                select(WeeklyAvailabilityRule)
                .where(WeeklyAvailabilityRule.guide_id == guide_id)
                .order_by(WeeklyAvailabilityRule.weekday, WeeklyAvailabilityRule.start_time)
            )
        )
        exceptions = list(
            await self.session.scalars(
                select(AvailabilityException)
                .where(AvailabilityException.guide_id == guide_id)
                .order_by(AvailabilityException.exception_date)
            )
        )
        return AvailabilityResponse(
            timezone=settings.timezone,
            buffer_minutes=settings.buffer_minutes,
            minimum_notice_minutes=settings.minimum_notice_minutes,
            maximum_advance_days=settings.maximum_advance_days,
            weekly_rules=[WeeklyRuleWrite.model_validate(x, from_attributes=True) for x in rules],
            exceptions=[ExceptionWrite.model_validate(x, from_attributes=True) for x in exceptions],
        )

    async def slots(
        self, guide_id: UUID, day: date, duration_minutes: int, now: datetime | None = None
    ) -> list[SlotResponse]:
        config = await self.get(guide_id)
        current = now or datetime.now(UTC)
        if day > current.date() + timedelta(days=config.maximum_advance_days):
            return []
        zone = ZoneInfo(config.timezone)
        windows = [
            (x.start_time, x.end_time) for x in config.weekly_rules if x.weekday == day.weekday()
        ]
        day_exceptions = [x for x in config.exceptions if x.exception_date == day]
        if any(
            x.kind == ExceptionKind.UNAVAILABLE and x.start_time is None for x in day_exceptions
        ):
            windows = []
        windows.extend(
            (x.start_time, x.end_time)
            for x in day_exceptions
            if x.kind == ExceptionKind.AVAILABLE and x.start_time and x.end_time
        )
        blocked = [
            (x.start_time, x.end_time)
            for x in day_exceptions
            if x.kind == ExceptionKind.UNAVAILABLE and x.start_time and x.end_time
        ]
        result: list[SlotResponse] = []
        duration = timedelta(minutes=duration_minutes)
        buffer = timedelta(minutes=config.buffer_minutes)
        notice = current + timedelta(minutes=config.minimum_notice_minutes)
        for start_time, end_time in windows:
            start = local_datetime(day, start_time, zone)
            end = local_datetime(day, end_time, zone)
            cursor = start
            while cursor + duration <= end:
                slot_end = cursor + duration
                if (
                    cursor.astimezone(UTC) >= notice
                    and not self._local_blocked(cursor, slot_end, blocked, day, zone)
                    and not await self._held(guide_id, cursor, slot_end, buffer)
                ):
                    result.append(SlotResponse(starts_at=cursor, ends_at=slot_end))
                cursor += duration
        return result

    async def _held(
        self, guide_id: UUID, start: datetime, end: datetime, buffer: timedelta
    ) -> bool:
        return bool(
            await self.session.scalar(
                select(AvailabilityHold.id)
                .where(
                    AvailabilityHold.guide_id == guide_id,
                    AvailabilityHold.active.is_(True),
                    AvailabilityHold.starts_at < end.astimezone(UTC) + buffer,
                    AvailabilityHold.ends_at > start.astimezone(UTC) - buffer,
                )
                .limit(1)
            )
        )

    @staticmethod
    def _local_blocked(
        start: datetime,
        end: datetime,
        blocked: Sequence[tuple[time, time]],
        day: date,
        zone: ZoneInfo,
    ) -> bool:
        return any(
            local_datetime(day, left, zone) < end and local_datetime(day, right, zone) > start
            for left, right in blocked
        )

    @staticmethod
    def _overlapping_rules(rules: list[WeeklyRuleWrite]) -> bool:
        ordered = sorted(rules, key=lambda x: (x.weekday, x.start_time))
        return any(
            left.weekday == right.weekday and left.end_time > right.start_time
            for left, right in zip(ordered, ordered[1:], strict=False)
        )
