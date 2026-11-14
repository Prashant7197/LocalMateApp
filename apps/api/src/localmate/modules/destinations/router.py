from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from localmate.api.dependencies import DbSession, require_roles
from localmate.core.config import Settings, get_settings
from localmate.demo import service as demo_service
from localmate.demo.seed import DemoSeedError
from localmate.modules.accommodations.models import Property, PropertyState
from localmate.modules.destinations.repository import DestinationRepository
from localmate.modules.destinations.schemas import (
    DestinationDetail,
    DestinationSummary,
    GuideCard,
    GuideDetail,
    StayDetail,
)
from localmate.modules.identity.models import Role, User

router = APIRouter(tags=["Destination guides"])
admin_router = APIRouter(prefix="/admin/demo-data", tags=["Demo data (development)"])
Admin = Annotated[User, Depends(require_roles(Role.ADMIN))]
AppSettings = Annotated[Settings, Depends(get_settings)]


@router.get("/destinations", response_model=list[DestinationSummary])
async def list_destinations(session: DbSession, settings: AppSettings) -> list[DestinationSummary]:
    return await DestinationRepository(session, settings).destinations()


@router.get("/destinations/{slug}", response_model=DestinationDetail)
async def destination_detail(
    slug: str, session: DbSession, settings: AppSettings
) -> DestinationDetail:
    repo = DestinationRepository(session, settings)
    destination = await repo.by_slug(slug)
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return await repo.detail(destination)


@router.get("/local-guides", response_model=list[GuideCard])
async def list_local_guides(
    session: DbSession,
    settings: AppSettings,
    destination: Annotated[str | None, Query(max_length=180)] = None,
    language: Annotated[list[str] | None, Query(max_length=5)] = None,
) -> list[GuideCard]:
    repo = DestinationRepository(session, settings)
    destination_id = None
    if destination:
        row = await repo.by_slug(destination)
        if row is None:
            raise HTTPException(status_code=404, detail="Destination not found")
        destination_id = row.id
    return await repo.guides(destination_id=destination_id, languages=language or [])


@router.get("/local-guides/{guide_id}", response_model=GuideDetail)
async def local_guide_detail(
    guide_id: UUID, session: DbSession, settings: AppSettings
) -> GuideDetail:
    repo = DestinationRepository(session, settings)
    cards = await repo.guides(guide_ids=[guide_id], limit=1)
    if not cards:
        raise HTTPException(status_code=404, detail="Guide not found")
    return GuideDetail(
        **cards[0].model_dump(), experiences=await repo.experiences(guide_id=guide_id)
    )


@router.get("/properties/{property_id}", response_model=StayDetail)
async def stay_detail(property_id: UUID, session: DbSession, settings: AppSettings) -> StayDetail:
    repo = DestinationRepository(session, settings)
    cards = await repo.stays(property_ids=[property_id], limit=1)
    prop = await session.get(Property, property_id)
    if not cards or prop is None or prop.state != PropertyState.PUBLISHED:
        raise HTTPException(status_code=404, detail="Stay not found")
    return StayDetail(
        **cards[0].model_dump(),
        images=await repo.stay_images(property_id),
        policies=prop.policies,
        house_rules=prop.house_rules,
        cancellation_policy=prop.cancellation_policy,
        check_in_from=prop.check_in_from.strftime("%H:%M"),
        check_out_until=prop.check_out_until.strftime("%H:%M"),
    )


# ---------------------------------------------------------- admin: demo data


@admin_router.get("")
async def demo_status(_: Admin, session: DbSession, settings: AppSettings) -> dict[str, object]:
    return await demo_service.status(session, settings)


@admin_router.post("/seed")
async def demo_seed(_: Admin, session: DbSession, settings: AppSettings) -> dict[str, object]:
    try:
        return await demo_service.seed(session, settings)
    except DemoSeedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@admin_router.post("/cleanup")
async def demo_cleanup(
    _: Admin,
    session: DbSession,
    execute: Annotated[bool, Query(description="False returns the plan only")] = False,
    detach_conversations: Annotated[
        bool, Query(description="Unlink users' AI conversations from demo destinations")
    ] = False,
) -> dict[str, object]:
    result = await demo_service.cleanup(
        session, execute=execute, detach_conversations=detach_conversations
    )
    if not execute:
        # A plan must never change data, including the optional conversation detach.
        await session.rollback()
    return result
