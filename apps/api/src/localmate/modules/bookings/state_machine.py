from localmate.modules.bookings.models import BookingStatus

TRANSITIONS: dict[BookingStatus, frozenset[BookingStatus]] = {
    BookingStatus.REQUESTED: frozenset(
        {
            BookingStatus.CONFIRMED,
            BookingStatus.REJECTED,
            BookingStatus.EXPIRED,
            BookingStatus.CANCELLED_BY_TRAVELLER,
        }
    ),
    BookingStatus.CONFIRMED: frozenset(
        {
            BookingStatus.RESCHEDULE_PENDING,
            BookingStatus.CANCELLED_BY_TRAVELLER,
            BookingStatus.CANCELLED_BY_GUIDE,
            BookingStatus.COMPLETED,
            BookingStatus.NO_SHOW,
        }
    ),
    BookingStatus.RESCHEDULE_PENDING: frozenset(
        {
            BookingStatus.CONFIRMED,
            BookingStatus.REJECTED,
            BookingStatus.EXPIRED,
            BookingStatus.CANCELLED_BY_TRAVELLER,
            BookingStatus.CANCELLED_BY_GUIDE,
        }
    ),
    BookingStatus.REJECTED: frozenset(),
    BookingStatus.EXPIRED: frozenset(),
    BookingStatus.CANCELLED_BY_TRAVELLER: frozenset(),
    BookingStatus.CANCELLED_BY_GUIDE: frozenset(),
    BookingStatus.COMPLETED: frozenset(),
    BookingStatus.NO_SHOW: frozenset(),
}


class InvalidBookingTransition(ValueError):
    pass


def ensure_transition(current: BookingStatus, target: BookingStatus) -> None:
    if target not in TRANSITIONS[current]:
        raise InvalidBookingTransition(f"Cannot transition booking from {current} to {target}")
