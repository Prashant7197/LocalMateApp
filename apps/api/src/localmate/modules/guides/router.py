import json
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select

from localmate.api.dependencies import CurrentUser, DbSession, require_roles
from localmate.core.config import Settings, get_settings
from localmate.modules.guides.models import City, VerificationState
from localmate.modules.guides.provider import verification_provider
from localmate.modules.guides.schemas import (
    CityCreate,
    CityResponse,
    DocumentResponse,
    GuideProfileResponse,
    GuideProfileUpdate,
    QueueItem,
    ReviewDecision,
    SignedUrlResponse,
    WorkflowResponse,
)
from localmate.modules.guides.service import GuideService, GuideWorkflowError
from localmate.modules.guides.storage import object_store
from localmate.modules.identity.models import Role, User

router = APIRouter(tags=["Guide onboarding"])


def service(session: DbSession, settings: Settings) -> GuideService:
    return GuideService(session, object_store(settings), verification_provider(settings))


async def response_for(
    profile: object, app: GuideService, settings: Settings
) -> GuideProfileResponse:
    guide = profile
    photo_key = guide.profile_photo_key  # type: ignore[attr-defined]
    photo_url = (
        await app.store.signed_get_url(photo_key, settings.signed_url_seconds)
        if photo_key
        else None
    )
    return GuideProfileResponse(
        id=guide.id,  # type: ignore[attr-defined]
        user_id=guide.user_id,  # type: ignore[attr-defined]
        bio=guide.bio,  # type: ignore[attr-defined]
        profile_photo_url=photo_url,
        languages=json.loads(guide.languages),  # type: ignore[attr-defined]
        specialities=json.loads(guide.specialities),  # type: ignore[attr-defined]
        experience_years=guide.experience_years,  # type: ignore[attr-defined]
        city_ids=await app.city_ids(guide.id),  # type: ignore[attr-defined]
        hourly_price=guide.hourly_price,  # type: ignore[attr-defined]
        currency=guide.currency,  # type: ignore[attr-defined]
        verification_state=guide.verification_state.value,  # type: ignore[attr-defined]
    )


@router.get("/guides/onboarding/me", response_model=GuideProfileResponse)
async def get_onboarding(
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> GuideProfileResponse:
    app = service(session, settings)
    profile = await app.profile_for_user(user.id, create=True)
    return await response_for(profile, app, settings)


@router.put("/guides/onboarding/me", response_model=GuideProfileResponse)
async def update_onboarding(
    body: GuideProfileUpdate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> GuideProfileResponse:
    app = service(session, settings)
    try:
        profile = await app.update_profile(user.id, body)
    except GuideWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return await response_for(profile, app, settings)


@router.post("/guides/onboarding/photo", response_model=GuideProfileResponse)
async def upload_photo(
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    photo: Annotated[UploadFile, File()],
) -> GuideProfileResponse:
    content = await photo.read(settings.max_verification_document_bytes + 1)
    if len(content) > settings.max_verification_document_bytes:
        raise HTTPException(status_code=413, detail="Photo is too large")
    app = service(session, settings)
    try:
        profile = await app.upload_profile_photo(
            user.id,
            content,
            photo.content_type or "application/octet-stream",
            Path(photo.filename or "photo.jpg").suffix,
        )
    except GuideWorkflowError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await response_for(profile, app, settings)


@router.post("/guides/onboarding/documents", response_model=DocumentResponse)
async def upload_document(
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    document_type: Annotated[str, Form()],
    document: Annotated[UploadFile, File()],
) -> DocumentResponse:
    content = await document.read(settings.max_verification_document_bytes + 1)
    if len(content) > settings.max_verification_document_bytes:
        raise HTTPException(status_code=413, detail="Document is too large")
    app = service(session, settings)
    try:
        value = await app.upload_document(
            user.id,
            document_type,
            document.filename or "document",
            document.content_type or "application/octet-stream",
            content,
        )
    except GuideWorkflowError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return DocumentResponse.model_validate(value, from_attributes=True)


@router.post("/guides/onboarding/submit", response_model=WorkflowResponse)
async def submit_application(
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> WorkflowResponse:
    try:
        profile = await service(session, settings).submit(user.id)
    except GuideWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return WorkflowResponse(state=profile.verification_state.value, message="Application submitted")


@router.get("/guides/{guide_id}", response_model=GuideProfileResponse, tags=["Public guides"])
async def public_guide(
    guide_id: UUID,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> GuideProfileResponse:
    app = service(session, settings)
    try:
        profile = await app.public_profile(guide_id)
    except GuideWorkflowError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return await response_for(profile, app, settings)


@router.get("/cities", response_model=list[CityResponse], tags=["Places"])
async def list_cities(session: DbSession) -> list[CityResponse]:
    cities = list(await session.scalars(select(City).order_by(City.name)))
    result = []
    for city in cities:
        result.append(
            CityResponse(
                id=city.id,
                name=city.name,
                country_code=city.country_code,
                slug=city.slug,
                longitude=0,
                latitude=0,
            )
        )
    return result


admin_router = APIRouter(prefix="/admin/guide-verifications", tags=["Admin verification"])
AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN, Role.SUPPORT))]


@admin_router.get("", response_model=list[QueueItem])
async def verification_queue(
    _: AdminUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[QueueItem]:
    return await service(session, settings).queue()


@admin_router.post("/{guide_id}/begin", response_model=WorkflowResponse)
async def begin_review(
    guide_id: UUID,
    reviewer: AdminUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> WorkflowResponse:
    try:
        profile = await service(session, settings).begin_review(guide_id, reviewer)
    except GuideWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return WorkflowResponse(state=profile.verification_state.value, message="Review started")


@admin_router.post("/{guide_id}/decision", response_model=WorkflowResponse)
async def review_decision(
    guide_id: UUID,
    body: ReviewDecision,
    reviewer: AdminUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> WorkflowResponse:
    try:
        profile = await service(session, settings).decide(
            guide_id,
            reviewer,
            VerificationState(body.decision),
            body.comments,
            body.rejection_reason,
        )
    except GuideWorkflowError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return WorkflowResponse(state=profile.verification_state.value, message="Decision recorded")


@admin_router.get("/{guide_id}/documents", response_model=list[DocumentResponse])
async def review_documents(
    guide_id: UUID,
    _: AdminUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[DocumentResponse]:
    documents = await service(session, settings).documents(guide_id)
    return [DocumentResponse.model_validate(item, from_attributes=True) for item in documents]


@admin_router.get("/{guide_id}/documents/{document_id}/url", response_model=SignedUrlResponse)
async def document_url(
    guide_id: UUID,
    document_id: UUID,
    _: AdminUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SignedUrlResponse:
    app = service(session, settings)
    documents = await app.documents(guide_id)
    document = next((item for item in documents if item.id == document_id), None)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return SignedUrlResponse(
        url=await app.store.signed_get_url(document.object_key, settings.signed_url_seconds),
        expires_in=settings.signed_url_seconds,
    )


@admin_router.post("/cities", response_model=CityResponse, tags=["Administration"])
async def create_city(
    body: CityCreate,
    _: AdminUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CityResponse:
    city = await service(session, settings).create_city(body)
    return CityResponse(id=city.id, **body.model_dump())
