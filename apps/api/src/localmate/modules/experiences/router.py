from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.modules.experiences.schemas import (
    ExperienceResponse,
    ExperienceSearchResponse,
    ExperienceWrite,
    PublishResponse,
)
from localmate.modules.experiences.service import ExperienceError, ExperienceService

router = APIRouter(tags=["Experiences"])


def failure(exc: ExperienceError, status_code: int = 409) -> HTTPException:
    return HTTPException(status_code=status_code, detail=str(exc))


@router.post("/guide/experiences", response_model=ExperienceResponse, status_code=201)
async def create_experience(
    body: ExperienceWrite, user: CurrentUser, session: DbSession
) -> ExperienceResponse:
    try:
        return await ExperienceService(session).create(user.id, body)
    except ExperienceError as exc:
        raise failure(exc) from exc


@router.put("/guide/experiences/{experience_id}", response_model=ExperienceResponse)
async def update_experience(
    experience_id: UUID, body: ExperienceWrite, user: CurrentUser, session: DbSession
) -> ExperienceResponse:
    try:
        return await ExperienceService(session).update(user.id, experience_id, body)
    except ExperienceError as exc:
        raise failure(exc, 404) from exc


@router.get("/guide/experiences", response_model=list[ExperienceResponse])
async def my_experiences(user: CurrentUser, session: DbSession) -> list[ExperienceResponse]:
    try:
        return await ExperienceService(session).list_mine(user.id)
    except ExperienceError as exc:
        raise failure(exc) from exc


@router.post("/guide/experiences/{experience_id}/publish", response_model=PublishResponse)
async def publish_experience(
    experience_id: UUID, user: CurrentUser, session: DbSession
) -> PublishResponse:
    try:
        item = await ExperienceService(session).publish(user.id, experience_id)
    except ExperienceError as exc:
        raise failure(exc) from exc
    return PublishResponse(id=item.id, state=item.state, published_at=item.published_at)


@router.get("/experiences", response_model=ExperienceSearchResponse)
async def search_experiences(
    session: DbSession,
    destination_id: UUID | None = None,
    date_: Annotated[date | None, Query(alias="date")] = None,
    language: Annotated[str | None, Query(min_length=2, max_length=40)] = None,
    speciality: Annotated[str | None, Query(min_length=2, max_length=80)] = None,
    min_price: Annotated[Decimal | None, Query(ge=0)] = None,
    max_price: Annotated[Decimal | None, Query(ge=0)] = None,
    min_rating: Annotated[Decimal | None, Query(ge=0, le=5)] = None,
    available: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ExperienceSearchResponse:
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=422, detail="min_price must not exceed max_price")
    return await ExperienceService(session).search(
        destination_id=destination_id,
        day=date_,
        language=language,
        speciality=speciality,
        min_price=min_price,
        max_price=max_price,
        min_rating=min_rating,
        available=available,
        limit=limit,
        offset=offset,
    )


@router.get("/experiences/{experience_id}", response_model=ExperienceResponse)
async def experience_details(experience_id: UUID, session: DbSession) -> ExperienceResponse:
    try:
        return await ExperienceService(session).public(experience_id)
    except ExperienceError as exc:
        raise failure(exc, 404) from exc
