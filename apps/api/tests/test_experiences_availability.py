from datetime import UTC, date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from localmate.modules.availability.models import ExceptionKind
from localmate.modules.availability.schemas import (
    AvailabilitySettingsWrite,
    ExceptionWrite,
    WeeklyRuleWrite,
)
from localmate.modules.availability.service import (
    AvailabilityError,
    AvailabilityService,
    local_datetime,
)
from localmate.modules.experiences.models import ExperienceType
from localmate.modules.experiences.schemas import ExperienceWrite, MediaInput


def experience(**changes: object) -> ExperienceWrite:
    values: dict[str, object] = {
        "type": ExperienceType.FOOD_TOUR,
        "destination_id": "00000000-0000-0000-0000-000000000001",
        "title": "Old Delhi food walk",
        "summary": "Taste family-run kitchens with a local guide.",
        "description": "A carefully paced walk through historic lanes and trusted food stalls.",
        "duration_minutes": 180,
        "capacity": 8,
        "languages": ["English", "Hindi"],
        "inclusions": ["Six tastings"],
        "exclusions": ["Transport"],
        "meeting_point": "Gate 1, metro station",
        "base_price": Decimal("2400.00"),
        "currency": "INR",
        "cancellation_policy": "Free cancellation until 48 hours before the start.",
        "media": [MediaInput(url="https://example.test/tour.jpg", alt_text="Market lane")],
    }
    values.update(changes)
    return ExperienceWrite.model_validate(values)


def test_all_experience_types_are_supported() -> None:
    assert {item.value for item in ExperienceType} == {
        "private_tour",
        "food_tour",
        "heritage_tour",
        "shopping_assistance",
        "photography_tour",
        "religious_tour",
        "nightlife_tour",
        "remote_consultation",
        "custom_service",
    }


def test_in_person_experience_requires_destination_and_meeting_point() -> None:
    with pytest.raises(ValidationError):
        experience(destination_id=None)
    with pytest.raises(ValidationError):
        experience(meeting_point=None)


def test_remote_consultation_does_not_require_location() -> None:
    value = experience(
        type=ExperienceType.REMOTE_CONSULTATION,
        destination_id=None,
        meeting_point=None,
    )
    assert value.destination_id is None


def test_media_order_is_unique() -> None:
    item = MediaInput(url="https://example.test/a.jpg", alt_text="A", sort_order=1)
    with pytest.raises(ValidationError):
        experience(media=[item, item])


def test_timezone_and_rule_validation() -> None:
    assert AvailabilitySettingsWrite(timezone="Asia/Kolkata").timezone == "Asia/Kolkata"
    with pytest.raises(ValidationError):
        AvailabilitySettingsWrite(timezone="Mars/Olympus")
    with pytest.raises(ValidationError):
        WeeklyRuleWrite(weekday=1, start_time=time(12), end_time=time(10))


def test_exception_validation() -> None:
    with pytest.raises(ValidationError):
        ExceptionWrite(exception_date=date.today(), kind=ExceptionKind.AVAILABLE)
    assert (
        ExceptionWrite(exception_date=date.today(), kind=ExceptionKind.UNAVAILABLE).start_time
        is None
    )


def test_overlapping_weekly_rules_detected() -> None:
    rules = [
        WeeklyRuleWrite(weekday=0, start_time=time(9), end_time=time(12)),
        WeeklyRuleWrite(weekday=0, start_time=time(11), end_time=time(13)),
    ]
    assert AvailabilityService._overlapping_rules(rules)


def test_dst_gap_rejected_and_valid_time_uses_correct_offset() -> None:
    zone = ZoneInfo("America/New_York")
    with pytest.raises(AvailabilityError):
        local_datetime(date(2026, 3, 8), time(2, 30), zone)
    valid = local_datetime(date(2026, 3, 8), time(3, 30), zone)
    assert valid.astimezone(UTC) == datetime(2026, 3, 8, 7, 30, tzinfo=UTC)
