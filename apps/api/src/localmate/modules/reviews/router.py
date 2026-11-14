import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from redis.asyncio import Redis

from localmate.api.dependencies import CurrentUser, DbSession, require_roles
from localmate.core.config import Settings, get_settings
from localmate.modules.identity.models import Role, User
from localmate.modules.reviews.schemas import (
    AppealDecision,
    MessageResponse,
    ModerationCaseResponse,
    ModerationDecision,
    ReportCreate,
    ReputationResponse,
    ReviewCreate,
    ReviewEdit,
    ReviewResponse,
    TextBody,
)
from localmate.modules.reviews.service import ReviewError, ReviewService

router = APIRouter(prefix="/reviews", tags=["Reviews and reputation"])
admin_router = APIRouter(prefix="/admin/reviews", tags=["Review moderation"])
Moderator = Annotated[User, Depends(require_roles(Role.ADMIN, Role.SUPPORT))]
logger = logging.getLogger(__name__)


async def review_rate_limit(
    request: Request, user: CurrentUser, settings: Annotated[Settings, Depends(get_settings)]
) -> None:
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        key = f"rate:reviews:{user.id}:{request.url.path}"
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, settings.review_rate_window_seconds)
        if count > settings.review_rate_limit:
            raise HTTPException(status_code=429, detail="Review action rate limit exceeded")
    except HTTPException:
        raise
    except Exception:
        logger.warning("review rate limiter unavailable; request allowed")
    finally:
        await redis.aclose()


RateLimited = Annotated[None, Depends(review_rate_limit)]


def app(session: DbSession, settings: Settings) -> ReviewService:
    return ReviewService(session, settings)


def problem(exc: ReviewError) -> HTTPException:
    return HTTPException(status_code=404 if "not found" in str(exc) else 409, detail=str(exc))


@router.post("", response_model=ReviewResponse, status_code=201)
async def create(
    body: ReviewCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: RateLimited,
) -> ReviewResponse:
    try:
        return await app(session, settings).create(user, body)
    except ReviewError as exc:
        raise problem(exc) from exc


@router.patch("/{review_id}", response_model=ReviewResponse)
async def edit(
    review_id: UUID,
    body: ReviewEdit,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: RateLimited,
) -> ReviewResponse:
    try:
        return await app(session, settings).edit(review_id, user, body)
    except ReviewError as exc:
        raise problem(exc) from exc


@router.put("/{review_id}/response", response_model=ReviewResponse)
async def respond(
    review_id: UUID,
    body: TextBody,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: RateLimited,
) -> ReviewResponse:
    try:
        return await app(session, settings).respond(review_id, user, body.body)
    except ReviewError as exc:
        raise problem(exc) from exc


@router.post("/{review_id}/reports", response_model=MessageResponse, status_code=201)
async def report(
    review_id: UUID,
    body: ReportCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: RateLimited,
) -> MessageResponse:
    try:
        await app(session, settings).report(review_id, user, body.category, body.details)
    except ReviewError as exc:
        raise problem(exc) from exc
    return MessageResponse(
        message="Report submitted for manual review; the review was not automatically hidden"
    )


@router.post("/{review_id}/appeals", response_model=MessageResponse, status_code=201)
async def appeal(
    review_id: UUID,
    body: TextBody,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    _: RateLimited,
) -> MessageResponse:
    try:
        await app(session, settings).appeal(review_id, user, body.body)
    except ReviewError as exc:
        raise problem(exc) from exc
    return MessageResponse(message="Appeal submitted")


@router.get("/guides/{guide_id}", response_model=list[ReviewResponse])
async def published(
    guide_id: UUID, session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> list[ReviewResponse]:
    return await app(session, settings).published(guide_id)


@router.get("/guides/{guide_id}/reputation", response_model=ReputationResponse)
async def reputation(
    guide_id: UUID, session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> ReputationResponse:
    return await app(session, settings).reputation(guide_id)


@admin_router.get("/queue", response_model=list[ModerationCaseResponse])
async def queue(
    _: Moderator, session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> list[ModerationCaseResponse]:
    return await app(session, settings).queue()


@admin_router.post("/cases/{case_id}/decision", response_model=ReviewResponse)
async def decide(
    case_id: UUID,
    body: ModerationDecision,
    moderator: Moderator,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReviewResponse:
    try:
        return await app(session, settings).decide(case_id, moderator, body.action, body.reason)
    except ReviewError as exc:
        raise problem(exc) from exc


@admin_router.post("/appeals/{appeal_id}/decision", response_model=ReviewResponse)
async def decide_appeal(
    appeal_id: UUID,
    body: AppealDecision,
    moderator: Moderator,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReviewResponse:
    try:
        return await app(session, settings).resolve_appeal(
            appeal_id, moderator, body.uphold, body.reason
        )
    except ReviewError as exc:
        raise problem(exc) from exc
