from localmate.modules.stay_bookings.models import StayBookingStatus

TRANSITIONS: dict[StayBookingStatus, frozenset[StayBookingStatus]] = {
    StayBookingStatus.PENDING_OWNER: frozenset(
        {
            StayBookingStatus.CONFIRMED,
            StayBookingStatus.REJECTED,
            StayBookingStatus.CANCELLED,
        }
    ),
    StayBookingStatus.CONFIRMED: frozenset(
        {
            StayBookingStatus.CANCELLED,
            StayBookingStatus.CHECKED_IN,
            StayBookingStatus.NO_SHOW,
        }
    ),
    StayBookingStatus.CHECKED_IN: frozenset({StayBookingStatus.CHECKED_OUT}),
    StayBookingStatus.REJECTED: frozenset(),
    StayBookingStatus.CANCELLED: frozenset(),
    StayBookingStatus.CHECKED_OUT: frozenset(),
    StayBookingStatus.NO_SHOW: frozenset(),
}


class InvalidStayBookingTransition(ValueError):
    pass


def ensure_transition(current: StayBookingStatus, target: StayBookingStatus) -> None:
    if target not in TRANSITIONS[current]:
        raise InvalidStayBookingTransition(
            f"Cannot transition stay booking from {current} to {target}"
        )
