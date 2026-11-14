from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from localmate.modules.bookings.models import BookingKind, BookingStatus
from localmate.modules.bookings.schemas import Participant, QuoteCreate, RescheduleRequest
from localmate.modules.bookings.service import BookingService
from localmate.modules.bookings.state_machine import (
    TRANSITIONS,
    InvalidBookingTransition,
    ensure_transition,
)


def quote(**changes: object) -> QuoteCreate:
    values: dict[str, object] = {
        "kind": BookingKind.HOURLY,
        "guide_id": uuid4(),
        "starts_at": datetime.now(UTC) + timedelta(days=4),
        "duration_minutes": 120,
        "timezone": "Asia/Kolkata",
        "participants": [Participant(name="Traveller", age=34)],
    }
    values.update(changes)
    return QuoteCreate.model_validate(values)


def test_hourly_and_experience_quote_require_correct_offering_reference() -> None:
    assert quote().kind == BookingKind.HOURLY
    with pytest.raises(ValidationError):
        quote(guide_id=None)
    with pytest.raises(ValidationError):
        quote(kind=BookingKind.EXPERIENCE, guide_id=None, duration_minutes=None)
    value = quote(
        kind=BookingKind.EXPERIENCE,
        guide_id=None,
        duration_minutes=None,
        experience_id=uuid4(),
    )
    assert value.experience_id is not None


def test_scheduling_requires_offset_and_iana_timezone() -> None:
    with pytest.raises(ValidationError):
        quote(starts_at=datetime.now())
    with pytest.raises(ValidationError):
        quote(timezone="IST")
    with pytest.raises(ValidationError):
        RescheduleRequest(starts_at=datetime.now(), timezone="UTC")


def test_participant_validation_and_limits() -> None:
    with pytest.raises(ValidationError):
        Participant(name="", age=10)
    with pytest.raises(ValidationError):
        quote(participants=[])
    with pytest.raises(ValidationError):
        quote(participants=[Participant(name=str(index)) for index in range(101)])


@pytest.mark.parametrize(
    ("current", "target"),
    [(current, target) for current, targets in TRANSITIONS.items() for target in targets],
)
def test_every_declared_state_transition_is_accepted(
    current: BookingStatus, target: BookingStatus
) -> None:
    ensure_transition(current, target)


@pytest.mark.parametrize(
    "terminal",
    [
        BookingStatus.REJECTED,
        BookingStatus.EXPIRED,
        BookingStatus.CANCELLED_BY_TRAVELLER,
        BookingStatus.CANCELLED_BY_GUIDE,
        BookingStatus.COMPLETED,
        BookingStatus.NO_SHOW,
    ],
)
def test_terminal_states_reject_all_transitions(terminal: BookingStatus) -> None:
    for target in BookingStatus:
        with pytest.raises(InvalidBookingTransition):
            ensure_transition(terminal, target)


def test_invalid_transition_has_actionable_message() -> None:
    with pytest.raises(InvalidBookingTransition, match="confirmed.*rejected"):
        ensure_transition(BookingStatus.CONFIRMED, BookingStatus.REJECTED)


def test_idempotency_hash_is_stable_and_payload_sensitive() -> None:
    first = {"quote_id": str(uuid4()), "reason": None}
    same_reordered = {"reason": None, "quote_id": first["quote_id"]}
    assert BookingService._hash(first) == BookingService._hash(same_reordered)
    assert BookingService._hash(first) != BookingService._hash({**first, "reason": "changed"})


def test_releasing_states_are_explicit() -> None:
    assert BookingService._terminal_releasing() == {
        BookingStatus.REJECTED,
        BookingStatus.EXPIRED,
        BookingStatus.CANCELLED_BY_TRAVELLER,
        BookingStatus.CANCELLED_BY_GUIDE,
    }
