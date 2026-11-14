from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.core.config import Settings, get_settings
from localmate.modules.live_tours.models import ArrivalStatus
from localmate.modules.live_tours.schemas import (
    ArrivalWrite,
    LiveTourResponse,
    LocationWrite,
    MessageResponse,
    SessionCreate,
    TrustedContactCreate,
    TrustedContactResponse,
)
from localmate.modules.live_tours.service import LiveTourError, LiveTourService

router = APIRouter(prefix="/live-tours", tags=["Live tours"])


def service(session: DbSession, settings: Settings) -> LiveTourService:
    return LiveTourService(session, settings)


def problem(exc: LiveTourError) -> HTTPException:
    return HTTPException(status_code=404 if "not found" in str(exc) else 409, detail=str(exc))


@router.post("/bookings/{booking_id}", response_model=LiveTourResponse, status_code=201)
async def create(
    booking_id: UUID,
    body: SessionCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LiveTourResponse:
    try:
        return await service(session, settings).create(booking_id, user, body)
    except LiveTourError as exc:
        raise problem(exc) from exc


@router.post("/{session_id}/consent", response_model=LiveTourResponse)
async def consent(
    session_id: UUID,
    granted: bool,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LiveTourResponse:
    try:
        return await service(session, settings).consent(session_id, user, granted)
    except LiveTourError as exc:
        raise problem(exc) from exc


@router.post("/{session_id}/start", response_model=LiveTourResponse)
async def start(
    session_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LiveTourResponse:
    try:
        return await service(session, settings).start(session_id, user)
    except LiveTourError as exc:
        raise problem(exc) from exc


@router.post("/{session_id}/complete", response_model=LiveTourResponse)
async def complete(
    session_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LiveTourResponse:
    try:
        return await service(session, settings).complete(session_id, user)
    except LiveTourError as exc:
        raise problem(exc) from exc


@router.put("/{session_id}/arrival", response_model=LiveTourResponse)
async def arrival(
    session_id: UUID,
    body: ArrivalWrite,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LiveTourResponse:
    try:
        return await service(session, settings).arrival(
            session_id, user, ArrivalStatus(body.status)
        )
    except LiveTourError as exc:
        raise problem(exc) from exc


@router.post("/{session_id}/locations", response_model=LiveTourResponse)
async def location(
    session_id: UUID,
    body: LocationWrite,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LiveTourResponse:
    try:
        return await service(session, settings).update_location(session_id, user, body)
    except LiveTourError as exc:
        raise problem(exc) from exc


@router.get("/{session_id}", response_model=LiveTourResponse)
async def get_session(
    session_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LiveTourResponse:
    try:
        item, _, _ = await service(session, settings)._authorized(session_id, user.id)
        return await service(session, settings).response(item, user.id)
    except LiveTourError as exc:
        raise problem(exc) from exc


@router.post(
    "/{session_id}/trusted-contacts", response_model=TrustedContactResponse, status_code=201
)
async def trusted_contact(
    session_id: UUID,
    body: TrustedContactCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TrustedContactResponse:
    try:
        return await service(session, settings).trusted_share(session_id, user, body.contact_name)
    except LiveTourError as exc:
        raise problem(exc) from exc


@router.delete("/{session_id}/trusted-contacts/{share_id}", response_model=MessageResponse)
async def revoke(
    session_id: UUID,
    share_id: UUID,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MessageResponse:
    try:
        await service(session, settings).revoke_share(session_id, share_id, user)
    except LiveTourError as exc:
        raise problem(exc) from exc
    return MessageResponse(message="Trusted-contact access revoked")


@router.get("/trusted/{token}", response_model=LiveTourResponse)
async def trusted_view(
    token: str, session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> LiveTourResponse:
    try:
        return await service(session, settings).trusted_view(token)
    except LiveTourError as exc:
        raise problem(exc) from exc
