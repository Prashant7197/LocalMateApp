from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.modules.trips.schemas import (
    DayUpdate,
    ItemMove,
    ItemWrite,
    MessageResponse,
    ParticipantInvite,
    ParticipantResponse,
    ShareCreate,
    ShareResponse,
    TripCreate,
    TripResponse,
    TripUpdate,
    VersionResponse,
)
from localmate.modules.trips.service import TripError, TripService

router = APIRouter(prefix="/trips", tags=["Trips"])
public_router = APIRouter(prefix="/shared/trips", tags=["Shared trips"])


def problem(exc: TripError, status: int = 409) -> HTTPException:
    return HTTPException(status_code=status, detail=str(exc))


@router.post("", response_model=TripResponse, status_code=201)
async def create(body: TripCreate, user: CurrentUser, session: DbSession) -> TripResponse:
    try:
        return await TripService(session).create(user, body)
    except TripError as exc:
        raise problem(exc) from exc


@router.get("", response_model=list[TripResponse])
async def list_trips(user: CurrentUser, session: DbSession) -> list[TripResponse]:
    return await TripService(session).list_for(user)


@router.get("/{trip_id}", response_model=TripResponse)
async def get_trip(trip_id: UUID, user: CurrentUser, session: DbSession) -> TripResponse:
    service = TripService(session)
    try:
        return await service.response(await service.require(trip_id, user))
    except TripError as exc:
        raise problem(exc, 404) from exc


@router.patch("/{trip_id}", response_model=TripResponse)
async def update_trip(
    trip_id: UUID, body: TripUpdate, user: CurrentUser, session: DbSession
) -> TripResponse:
    try:
        return await TripService(session).update(trip_id, user, body)
    except TripError as exc:
        raise problem(exc) from exc


@router.patch("/{trip_id}/days/{day_id}", response_model=TripResponse)
async def update_day(
    trip_id: UUID, day_id: UUID, body: DayUpdate, user: CurrentUser, session: DbSession
) -> TripResponse:
    try:
        return await TripService(session).update_day(trip_id, day_id, user, body)
    except TripError as exc:
        raise problem(exc) from exc


@router.post("/{trip_id}/items", response_model=TripResponse, status_code=201)
async def add_item(
    trip_id: UUID, body: ItemWrite, user: CurrentUser, session: DbSession
) -> TripResponse:
    try:
        return await TripService(session).add_item(trip_id, user, body)
    except TripError as exc:
        raise problem(exc) from exc


@router.patch("/{trip_id}/items/{item_id}/schedule", response_model=TripResponse)
async def move_item(
    trip_id: UUID,
    item_id: UUID,
    body: ItemMove,
    user: CurrentUser,
    session: DbSession,
) -> TripResponse:
    try:
        return await TripService(session).move_item(trip_id, item_id, user, body)
    except TripError as exc:
        raise problem(exc) from exc


@router.delete("/{trip_id}/items/{item_id}", response_model=TripResponse)
async def delete_item(
    trip_id: UUID,
    item_id: UUID,
    user: CurrentUser,
    session: DbSession,
    expected_version: Annotated[int, Query(ge=1)],
) -> TripResponse:
    try:
        return await TripService(session).delete_item(trip_id, item_id, user, expected_version)
    except TripError as exc:
        raise problem(exc) from exc


@router.post("/{trip_id}/saved-places/{place_id}", response_model=TripResponse)
async def save_place(
    trip_id: UUID, place_id: UUID, user: CurrentUser, session: DbSession
) -> TripResponse:
    try:
        return await TripService(session).save_place(trip_id, place_id, user)
    except TripError as exc:
        raise problem(exc) from exc


@router.post("/{trip_id}/participants", response_model=ParticipantResponse, status_code=201)
async def invite(
    trip_id: UUID,
    body: ParticipantInvite,
    user: CurrentUser,
    session: DbSession,
) -> ParticipantResponse:
    try:
        return await TripService(session).invite(trip_id, user, body)
    except TripError as exc:
        raise problem(exc) from exc


@router.post("/invitations/{token}/accept", response_model=TripResponse)
async def accept_invitation(token: str, user: CurrentUser, session: DbSession) -> TripResponse:
    try:
        return await TripService(session).accept_invitation(token, user)
    except TripError as exc:
        raise problem(exc, 404) from exc


@router.post("/{trip_id}/share-links", response_model=ShareResponse, status_code=201)
async def create_share(
    trip_id: UUID, body: ShareCreate, user: CurrentUser, session: DbSession
) -> ShareResponse:
    try:
        return await TripService(session).create_share(trip_id, user, body.expires_in_days)
    except TripError as exc:
        raise problem(exc) from exc


@router.delete("/{trip_id}/share-links/{link_id}", response_model=MessageResponse)
async def revoke_share(
    trip_id: UUID, link_id: UUID, user: CurrentUser, session: DbSession
) -> MessageResponse:
    try:
        await TripService(session).revoke_share(trip_id, link_id, user)
    except TripError as exc:
        raise problem(exc, 404) from exc
    return MessageResponse(message="Share link revoked")


@router.get("/{trip_id}/versions", response_model=list[VersionResponse])
async def versions(trip_id: UUID, user: CurrentUser, session: DbSession) -> list[VersionResponse]:
    try:
        return await TripService(session).versions(trip_id, user)
    except TripError as exc:
        raise problem(exc, 404) from exc


@router.get("/{trip_id}/calendar.ics")
async def calendar(trip_id: UUID, user: CurrentUser, session: DbSession) -> Response:
    try:
        content = await TripService(session).calendar(trip_id, user)
    except TripError as exc:
        raise problem(exc, 404) from exc
    return Response(
        content,
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="trip-{trip_id}.ics"'},
    )


@router.get("/{trip_id}/itinerary.pdf")
async def pdf(trip_id: UUID, user: CurrentUser, session: DbSession) -> Response:
    try:
        content = await TripService(session).pdf(trip_id, user)
    except TripError as exc:
        raise problem(exc, 404) from exc
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="trip-{trip_id}.pdf"'},
    )


@public_router.get("/{token}", response_model=TripResponse)
async def shared(token: str, session: DbSession) -> TripResponse:
    try:
        return await TripService(session).shared(token)
    except TripError as exc:
        raise problem(exc, 404) from exc


@public_router.get("/{token}/calendar.ics")
async def shared_calendar(token: str, session: DbSession) -> Response:
    try:
        content = await TripService(session).shared_calendar(token)
    except TripError as exc:
        raise problem(exc, 404) from exc
    return Response(content, media_type="text/calendar")


@public_router.get("/{token}/itinerary.pdf")
async def shared_pdf(token: str, session: DbSession) -> Response:
    try:
        content = await TripService(session).shared_pdf(token)
    except TripError as exc:
        raise problem(exc, 404) from exc
    return Response(content, media_type="application/pdf")
