from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import select

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.core.config import Settings, get_settings
from localmate.modules.consultations.models import ConsultationRequest, RequestStatus
from localmate.modules.consultations.provider import (
    ConsultationProvider,
    consultation_provider,
)
from localmate.modules.consultations.schemas import (
    AbuseReportRequest,
    ConsultationRequestCreate,
    ConsultationResponse,
    FailureRequest,
    JoinResponse,
    MessageResponse,
    PresenceRequest,
    ProviderWebhook,
    RatingRequest,
    RequestResponse,
)
from localmate.modules.consultations.service import ConsultationError, ConsultationService

router = APIRouter(prefix="/consultations", tags=["Consultations"])


def provider(settings: Annotated[Settings, Depends(get_settings)]) -> ConsultationProvider:
    return consultation_provider(settings)


def service(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    call_provider: Annotated[ConsultationProvider, Depends(provider)],
) -> ConsultationService:
    return ConsultationService(session, settings, call_provider)


def bad_request(exc: ConsultationError) -> HTTPException:
    return HTTPException(status_code=409, detail=str(exc))


@router.put("/guide/presence", response_model=MessageResponse)
async def set_presence(
    body: PresenceRequest,
    user: CurrentUser,
    consultation_service: Annotated[ConsultationService, Depends(service)],
) -> MessageResponse:
    try:
        await consultation_service.set_presence(user, body)
    except ConsultationError as exc:
        raise bad_request(exc) from exc
    return MessageResponse(message="Availability updated")


@router.post("/requests", response_model=RequestResponse, status_code=202)
async def request_consultation(
    body: ConsultationRequestCreate,
    user: CurrentUser,
    consultation_service: Annotated[ConsultationService, Depends(service)],
) -> RequestResponse:
    try:
        item, matches = await consultation_service.create_request(user, body)
    except ConsultationError as exc:
        raise bad_request(exc) from exc
    return RequestResponse(
        id=item.id,
        kind=item.kind,
        status=item.status,
        expires_at=item.expires_at,
        matched_guide_ids=matches,
    )


@router.get("/guide/requests", response_model=list[RequestResponse])
async def guide_requests(
    user: CurrentUser,
    session: DbSession,
    consultation_service: Annotated[ConsultationService, Depends(service)],
) -> list[RequestResponse]:
    try:
        guide = await consultation_service.guide_for(user.id)
    except ConsultationError as exc:
        raise bad_request(exc) from exc
    items = list(
        await session.scalars(
            select(ConsultationRequest).where(
                ConsultationRequest.status == RequestStatus.PENDING,
                (ConsultationRequest.requested_guide_id.is_(None))
                | (ConsultationRequest.requested_guide_id == guide.id),
            )
        )
    )
    result: list[RequestResponse] = []
    for item in items:
        matches = await consultation_service.matching_guides(
            item.destination_id, item.speciality, item.requested_guide_id
        )
        if guide.id in matches:
            result.append(
                RequestResponse(
                    id=item.id,
                    kind=item.kind,
                    status=item.status,
                    expires_at=item.expires_at,
                    matched_guide_ids=matches,
                )
            )
    return result


@router.post("/requests/{request_id}/accept", response_model=ConsultationResponse)
async def accept_request(
    request_id: UUID,
    user: CurrentUser,
    consultation_service: Annotated[ConsultationService, Depends(service)],
) -> ConsultationResponse:
    try:
        item = await consultation_service.accept(request_id, user)
    except ConsultationError as exc:
        raise bad_request(exc) from exc
    return consultation_service.response(item)


@router.get("/history", response_model=list[ConsultationResponse])
async def history(
    user: CurrentUser,
    consultation_service: Annotated[ConsultationService, Depends(service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[ConsultationResponse]:
    return [
        consultation_service.response(item)
        for item in await consultation_service.history(user, limit)
    ]


@router.get("/{consultation_id}", response_model=ConsultationResponse)
async def details(
    consultation_id: UUID,
    user: CurrentUser,
    consultation_service: Annotated[ConsultationService, Depends(service)],
) -> ConsultationResponse:
    try:
        item = await consultation_service.require_participant(consultation_id, user)
    except ConsultationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return consultation_service.response(item)


@router.post("/{consultation_id}/join", response_model=JoinResponse)
async def join(
    consultation_id: UUID,
    user: CurrentUser,
    consultation_service: Annotated[ConsultationService, Depends(service)],
) -> JoinResponse:
    try:
        item = await consultation_service.require_participant(consultation_id, user)
        token = await consultation_service.join(consultation_id, user)
    except ConsultationError as exc:
        raise bad_request(exc) from exc
    return JoinResponse(
        room_url=token.room_url,
        room_token=token.token,
        expires_at=token.expires_at,
        seconds_remaining=consultation_service.response(item).seconds_remaining,
    )


@router.post("/{consultation_id}/connection-failure", response_model=ConsultationResponse)
async def connection_failure(
    consultation_id: UUID,
    body: FailureRequest,
    user: CurrentUser,
    consultation_service: Annotated[ConsultationService, Depends(service)],
) -> ConsultationResponse:
    try:
        return consultation_service.response(
            await consultation_service.fail(consultation_id, user, body.reason)
        )
    except ConsultationError as exc:
        raise bad_request(exc) from exc


@router.post("/{consultation_id}/ratings", response_model=MessageResponse, status_code=201)
async def rate(
    consultation_id: UUID,
    body: RatingRequest,
    user: CurrentUser,
    consultation_service: Annotated[ConsultationService, Depends(service)],
) -> MessageResponse:
    try:
        await consultation_service.rate(consultation_id, user, body.rating, body.comment)
    except ConsultationError as exc:
        raise bad_request(exc) from exc
    return MessageResponse(message="Rating submitted")


@router.post("/{consultation_id}/reports", response_model=MessageResponse, status_code=201)
async def report(
    consultation_id: UUID,
    body: AbuseReportRequest,
    user: CurrentUser,
    consultation_service: Annotated[ConsultationService, Depends(service)],
) -> MessageResponse:
    try:
        await consultation_service.report(consultation_id, user, body.category, body.details)
    except ConsultationError as exc:
        raise bad_request(exc) from exc
    return MessageResponse(message="Report submitted")


@router.post("/webhooks/{provider_name}", response_model=MessageResponse)
async def provider_webhook(
    provider_name: str,
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    x_consultation_signature: Annotated[str | None, Header()] = None,
) -> MessageResponse:
    call_provider = consultation_provider(settings)
    if provider_name != call_provider.name:
        raise HTTPException(status_code=404, detail="Provider not configured")
    raw = await request.body()
    if not call_provider.verify_webhook(raw, x_consultation_signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    event = ProviderWebhook.model_validate_json(raw)
    try:
        await ConsultationService(session, settings, call_provider).webhook(event)
    except ConsultationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return MessageResponse(message="Webhook accepted")
