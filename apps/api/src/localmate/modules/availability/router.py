from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.modules.availability.schemas import (
    AvailabilityResponse,
    AvailabilityWrite,
    SlotResponse,
)
from localmate.modules.availability.service import AvailabilityError, AvailabilityService
from localmate.modules.experiences.service import ExperienceError, ExperienceService

router = APIRouter(tags=["Availability"])


@router.get("/guide/availability", response_model=AvailabilityResponse)
async def get_availability(user: CurrentUser, session: DbSession) -> AvailabilityResponse:
    try:
        guide = await ExperienceService(session).guide_for_user(user.id)
    except ExperienceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return await AvailabilityService(session).get(guide.id)


@router.put("/guide/availability", response_model=AvailabilityResponse)
async def replace_availability(
    body: AvailabilityWrite, user: CurrentUser, session: DbSession
) -> AvailabilityResponse:
    try:
        guide = await ExperienceService(session).guide_for_user(user.id)
        return await AvailabilityService(session).replace(
            guide.id, body.settings, body.weekly_rules, body.exceptions
        )
    except (ExperienceError, AvailabilityError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/guides/{guide_id}/availability", response_model=list[SlotResponse])
async def public_slots(
    guide_id: UUID,
    session: DbSession,
    date_: Annotated[date, Query(alias="date")],
    duration_minutes: Annotated[int, Query(ge=15, le=1440)],
) -> list[SlotResponse]:
    try:
        return await AvailabilityService(session).slots(guide_id, date_, duration_minutes)
    except AvailabilityError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
