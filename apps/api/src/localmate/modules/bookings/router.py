from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException

from localmate.api.dependencies import CurrentUser, DbSession, require_roles
from localmate.core.config import Settings, get_settings
from localmate.modules.bookings.models import BookingStatus
from localmate.modules.bookings.schemas import (
    BookingRequest,
    BookingResponse,
    DecisionRequest,
    QuoteCreate,
    QuoteResponse,
    RescheduleRequest,
    StatusHistoryResponse,
)
from localmate.modules.bookings.service import BookingConflict, BookingError, BookingService
from localmate.modules.bookings.state_machine import InvalidBookingTransition
from localmate.modules.identity.models import Role, User

router = APIRouter(prefix="/bookings", tags=["Bookings"])
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=200)]
Traveller = Annotated[User, Depends(require_roles(Role.TRAVELLER))]


def service(session: DbSession, settings: Settings) -> BookingService:
    return BookingService(session, settings)


def error(exc: Exception) -> HTTPException:
    status = 409 if isinstance(exc, (BookingConflict, InvalidBookingTransition)) else 400
    return HTTPException(status_code=status, detail=str(exc))


@router.post("/quotes", response_model=QuoteResponse, status_code=201)
async def create_quote(
    body: QuoteCreate,
    key: IdempotencyKey,
    user: Traveller,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> QuoteResponse:
    try:
        return await service(session, settings).create_quote(user.id, body, key)
    except (BookingError, InvalidBookingTransition) as exc:
        raise error(exc) from exc


@router.post("/requests", response_model=BookingResponse, status_code=201)
async def request_booking(
    body: BookingRequest,
    key: IdempotencyKey,
    user: Traveller,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    try:
        return await service(session, settings).request(user.id, body.quote_id, key)
    except (BookingError, InvalidBookingTransition) as exc:
        raise error(exc) from exc


async def change(
    booking_id: UUID,
    target: BookingStatus,
    operation: str,
    body: DecisionRequest,
    key: str,
    user: User,
    session: DbSession,
    settings: Settings,
) -> BookingResponse:
    try:
        return await service(session, settings).transition(
            user.id, booking_id, target, operation, key, body.reason
        )
    except (BookingError, InvalidBookingTransition) as exc:
        raise error(exc) from exc


@router.post("/{booking_id}/accept", response_model=BookingResponse)
async def accept(
    booking_id: UUID,
    body: DecisionRequest,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    return await change(
        booking_id, BookingStatus.CONFIRMED, "accept", body, key, user, session, settings
    )


@router.post("/{booking_id}/reject", response_model=BookingResponse)
async def reject(
    booking_id: UUID,
    body: DecisionRequest,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    return await change(
        booking_id, BookingStatus.REJECTED, "reject", body, key, user, session, settings
    )


@router.post("/{booking_id}/cancel", response_model=BookingResponse)
async def cancel(
    booking_id: UUID,
    body: DecisionRequest,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    target = (
        BookingStatus.CANCELLED_BY_GUIDE
        if Role.GUIDE in {x.role for x in user.roles}
        else BookingStatus.CANCELLED_BY_TRAVELLER
    )
    return await change(booking_id, target, "cancel", body, key, user, session, settings)


@router.post("/{booking_id}/reschedule", response_model=BookingResponse)
async def reschedule(
    booking_id: UUID,
    body: RescheduleRequest,
    key: IdempotencyKey,
    user: Traveller,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    try:
        return await service(session, settings).reschedule(
            user.id, booking_id, body.starts_at, body.timezone, key
        )
    except (BookingError, InvalidBookingTransition) as exc:
        raise error(exc) from exc


@router.post("/{booking_id}/complete", response_model=BookingResponse)
async def complete(
    booking_id: UUID,
    body: DecisionRequest,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    return await change(
        booking_id, BookingStatus.COMPLETED, "complete", body, key, user, session, settings
    )


@router.post("/{booking_id}/no-show", response_model=BookingResponse)
async def no_show(
    booking_id: UUID,
    body: DecisionRequest,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    return await change(
        booking_id, BookingStatus.NO_SHOW, "no_show", body, key, user, session, settings
    )


@router.get("/{booking_id}/history", response_model=list[StatusHistoryResponse])
async def history(
    booking_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[StatusHistoryResponse]:
    try:
        rows = await service(session, settings).history(user.id, booking_id)
    except BookingError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [StatusHistoryResponse.model_validate(row, from_attributes=True) for row in rows]
