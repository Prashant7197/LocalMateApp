import json

from fastapi import APIRouter, HTTPException

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.modules.profiles.schemas import (
    GuideApplicationResponse,
    GuideApplicationUpsert,
    TravellerProfileResponse,
    TravellerProfileUpsert,
)
from localmate.modules.profiles.service import ProfileService

router = APIRouter(prefix="/profiles", tags=["Profiles"])


@router.get("/me", response_model=TravellerProfileResponse)
async def get_profile(user: CurrentUser, session: DbSession) -> TravellerProfileResponse:
    profile = await ProfileService(session).traveller(user.id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return TravellerProfileResponse(
        display_name=profile.display_name,
        bio=profile.bio,
        home_city=profile.home_city,
        languages=json.loads(profile.languages),
        interests=json.loads(profile.interests),
        travel_style=profile.travel_style,
        accessibility_needs=profile.accessibility_needs,
    )


@router.put("/me", response_model=TravellerProfileResponse)
async def put_profile(
    body: TravellerProfileUpsert, user: CurrentUser, session: DbSession
) -> TravellerProfileResponse:
    await ProfileService(session).upsert_traveller(user.id, body)
    return TravellerProfileResponse(**body.model_dump())


@router.get("/guide-application", response_model=GuideApplicationResponse)
async def get_guide_application(user: CurrentUser, session: DbSession) -> GuideApplicationResponse:
    profile = await ProfileService(session).guide_application(user.id)
    if not profile:
        raise HTTPException(status_code=404, detail="Guide application not found")
    return GuideApplicationResponse(
        legal_name=profile.legal_name,
        city=profile.city,
        languages=json.loads(profile.languages),
        expertise=json.loads(profile.expertise),
        biography=profile.biography,
        status=profile.status,
    )


@router.put("/guide-application", response_model=GuideApplicationResponse)
async def put_guide_application(
    body: GuideApplicationUpsert, user: CurrentUser, session: DbSession
) -> GuideApplicationResponse:
    profile = await ProfileService(session).upsert_guide_application(user.id, body)
    return GuideApplicationResponse(**body.model_dump(), status=profile.status)
