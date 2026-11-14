from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.core.config import Settings, get_settings
from localmate.modules.stay_bookings.models import StayBookingStatus
from localmate.modules.stay_bookings.schemas import (
    AvailabilityRequest,
    AvailabilityResponse,
    BookingCommand,
    BookingResponse,
    ConfirmBooking,
    HistoryResponse,
    ModifyBooking,
    ProviderReferenceCreate,
    QuoteCreate,
    QuoteResponse,
    RedirectCreate,
    RedirectResponse,
    RefundCreate,
    RefundResponse,
)
from localmate.modules.stay_bookings.service import (
    StayBookingConflict,
    StayBookingError,
    StayBookingService,
)

router = APIRouter(prefix="/stay-bookings", tags=["Stay booking"])
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=200)]


def service(session: DbSession, settings: Settings) -> StayBookingService:
    return StayBookingService(session, settings)


def failure(exc: StayBookingError) -> HTTPException:
    return HTTPException(
        status_code=409 if isinstance(exc, StayBookingConflict) else 400,
        detail=str(exc),
    )


@router.post("/availability", response_model=AvailabilityResponse)
async def check_availability(
    body: AvailabilityRequest,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AvailabilityResponse:
    try:
        return await service(session, settings).availability(body)
    except StayBookingError as exc:
        raise failure(exc) from exc


@router.post("/quotes", response_model=QuoteResponse, status_code=201)
async def create_quote(
    body: QuoteCreate,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> QuoteResponse:
    try:
        return await service(session, settings).quote(user.id, body, key)
    except StayBookingError as exc:
        raise failure(exc) from exc


@router.post("/confirm", response_model=BookingResponse, status_code=201)
async def confirm_booking(
    body: ConfirmBooking,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    try:
        return await service(session, settings).confirm(user.id, body, key)
    except StayBookingError as exc:
        raise failure(exc) from exc


@router.put("/{booking_id}", response_model=BookingResponse)
async def modify_booking(
    booking_id: UUID,
    body: ModifyBooking,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    try:
        return await service(session, settings).modify(user.id, booking_id, body, key)
    except StayBookingError as exc:
        raise failure(exc) from exc


async def transition(
    booking_id: UUID,
    target: StayBookingStatus,
    body: BookingCommand,
    key: str,
    user: CurrentUser,
    session: DbSession,
    settings: Settings,
) -> BookingResponse:
    try:
        return await service(session, settings).command(
            user.id, booking_id, target, body.reason, key
        )
    except StayBookingError as exc:
        raise failure(exc) from exc


@router.post("/{booking_id}/cancel", response_model=BookingResponse)
async def cancel(
    booking_id: UUID,
    body: BookingCommand,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    return await transition(
        booking_id, StayBookingStatus.CANCELLED, body, key, user, session, settings
    )


@router.post("/{booking_id}/check-in", response_model=BookingResponse)
async def check_in(
    booking_id: UUID,
    body: BookingCommand,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    return await transition(
        booking_id, StayBookingStatus.CHECKED_IN, body, key, user, session, settings
    )


@router.post("/{booking_id}/check-out", response_model=BookingResponse)
async def check_out(
    booking_id: UUID,
    body: BookingCommand,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    return await transition(
        booking_id, StayBookingStatus.CHECKED_OUT, body, key, user, session, settings
    )


@router.post("/{booking_id}/no-show", response_model=BookingResponse)
async def no_show(
    booking_id: UUID,
    body: BookingCommand,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    return await transition(
        booking_id, StayBookingStatus.NO_SHOW, body, key, user, session, settings
    )


@router.post("/{booking_id}/owner-accept", response_model=BookingResponse)
async def owner_accept(
    booking_id: UUID,
    body: BookingCommand,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    try:
        return await service(session, settings).owner_decision(
            user.id, booking_id, True, body.reason, key
        )
    except StayBookingError as exc:
        raise failure(exc) from exc


@router.post("/{booking_id}/owner-reject", response_model=BookingResponse)
async def owner_reject(
    booking_id: UUID,
    body: BookingCommand,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingResponse:
    try:
        return await service(session, settings).owner_decision(
            user.id, booking_id, False, body.reason, key
        )
    except StayBookingError as exc:
        raise failure(exc) from exc


@router.post("/{booking_id}/refunds", response_model=RefundResponse, status_code=201)
async def refund(
    booking_id: UUID,
    body: RefundCreate,
    key: IdempotencyKey,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> RefundResponse:
    try:
        return await service(session, settings).refund(user.id, booking_id, body, key)
    except StayBookingError as exc:
        raise failure(exc) from exc


@router.get("/{booking_id}/history", response_model=list[HistoryResponse])
async def booking_history(
    booking_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[HistoryResponse]:
    try:
        rows = await service(session, settings).history(user.id, booking_id)
    except StayBookingError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [HistoryResponse.model_validate(row, from_attributes=True) for row in rows]


@router.post("/external/redirect", response_model=RedirectResponse, status_code=201)
async def external_redirect(
    body: RedirectCreate,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> RedirectResponse:
    return await service(session, settings).redirect(None, body)


@router.post("/external/references", status_code=201)
async def external_reference(
    body: ProviderReferenceCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    value = await service(session, settings).provider_reference(user.id, body)
    return {"id": str(value.id)}
