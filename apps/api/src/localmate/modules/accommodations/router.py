# ruff: noqa: E501
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select

from localmate.api.dependencies import CurrentUser, DbSession, require_roles
from localmate.modules.accommodations.models import (
    InventoryUnit,
    Property,
    PropertyOwnerProfile,
    VerificationState,
)
from localmate.modules.accommodations.schemas import (
    ComparisonResponse,
    DateAvailabilityWrite,
    FeeCreate,
    InventoryCreate,
    ModerationDecision,
    OwnerOnboarding,
    OwnerResponse,
    PricingRuleCreate,
    PropertyCreate,
    PropertySearch,
    ProviderMappingCreate,
    RecurringAvailabilityWrite,
    ReservationCreate,
    ReservationResponse,
    SearchResponse,
)
from localmate.modules.accommodations.service import AccommodationError, AccommodationService
from localmate.modules.identity.models import Role, User

router = APIRouter(tags=["Accommodation marketplace"])
owner_router = APIRouter(prefix="/owner/accommodations", tags=["Property owner dashboard"])
admin_router = APIRouter(prefix="/admin/accommodations", tags=["Accommodation verification"])
Admin = Annotated[User, Depends(require_roles(Role.ADMIN, Role.SUPPORT))]


def service(session: DbSession) -> AccommodationService:
    return AccommodationService(session)


@router.get("/properties/search", response_model=SearchResponse)
async def search_properties(
    session: DbSession, query: Annotated[PropertySearch, Query()]
) -> SearchResponse:
    return await service(session).search(query)


@router.get("/properties/compare", response_model=ComparisonResponse)
async def compare_properties(
    session: DbSession, ids: Annotated[list[UUID], Query(min_length=2, max_length=5)]
) -> ComparisonResponse:
    result = await service(session).search(PropertySearch(page_size=100))
    wanted = set(ids)
    return ComparisonResponse(properties=[item for item in result.results if item.id in wanted])


@router.post("/properties/{property_id}/save", status_code=201)
async def save_property(property_id: UUID, user: CurrentUser, session: DbSession) -> dict[str, str]:
    try:
        value = await service(session).save(user.id, property_id)
    except AccommodationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": str(value.id)}


@router.post("/property-reservations", response_model=ReservationResponse, status_code=201)
async def reserve_property(
    body: ReservationCreate, user: CurrentUser, session: DbSession
) -> ReservationResponse:
    try:
        return await service(session).reserve(user.id, body)
    except AccommodationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@owner_router.put("/profile", response_model=OwnerResponse)
async def onboard_owner(
    body: OwnerOnboarding, user: CurrentUser, session: DbSession
) -> OwnerResponse:
    value = await service(session).onboard(user.id, body)
    return OwnerResponse.model_validate(value, from_attributes=True)


@owner_router.post("/profile/submit", response_model=OwnerResponse)
async def submit_owner(user: CurrentUser, session: DbSession) -> OwnerResponse:
    try:
        value = await service(session).submit_owner(user.id)
    except AccommodationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return OwnerResponse.model_validate(value, from_attributes=True)


@owner_router.post("/properties", status_code=201)
async def create_property(
    body: PropertyCreate, user: CurrentUser, session: DbSession
) -> dict[str, str]:
    try:
        value = await service(session).create_property(user.id, body)
    except AccommodationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"id": str(value.id), "state": value.state}


@owner_router.post("/properties/{property_id}/submit")
async def submit_property(
    property_id: UUID, user: CurrentUser, session: DbSession
) -> dict[str, str]:
    try:
        value = await service(session).submit_property(property_id, user.id)
    except AccommodationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"id": str(value.id), "state": value.state}


@owner_router.post("/properties/{property_id}/inventory", status_code=201)
async def add_inventory(
    property_id: UUID, body: InventoryCreate, user: CurrentUser, session: DbSession
) -> dict[str, str]:
    try:
        value = await service(session).add_inventory(property_id, user.id, body)
    except AccommodationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": str(value.id)}


@owner_router.put("/inventory/{inventory_id}/availability", status_code=204)
async def set_availability(
    inventory_id: UUID,
    recurring: list[RecurringAvailabilityWrite],
    dates: list[DateAvailabilityWrite],
    user: CurrentUser,
    session: DbSession,
) -> None:
    try:
        await service(session).replace_availability(inventory_id, user.id, recurring, dates)
    except AccommodationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@owner_router.post("/inventory/{inventory_id}/pricing", status_code=201)
async def add_pricing(
    inventory_id: UUID, body: PricingRuleCreate, user: CurrentUser, session: DbSession
) -> dict[str, str]:
    try:
        value = await service(session).add_pricing(inventory_id, user.id, body)
    except AccommodationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": str(value.id)}


@owner_router.post("/properties/{property_id}/fees", status_code=201)
async def add_fee(
    property_id: UUID, body: FeeCreate, user: CurrentUser, session: DbSession
) -> dict[str, str]:
    try:
        value = await service(session).add_fee(property_id, user.id, body)
    except AccommodationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": str(value.id)}


@owner_router.post("/properties/{property_id}/provider-mappings", status_code=201)
async def add_provider_mapping(
    property_id: UUID, body: ProviderMappingCreate, user: CurrentUser, session: DbSession
) -> dict[str, str]:
    try:
        value = await service(session).map_provider(property_id, user.id, body)
    except AccommodationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": str(value.id)}


@owner_router.get("/dashboard")
async def owner_dashboard(user: CurrentUser, session: DbSession) -> dict[str, object]:
    owner = await session.scalar(
        select(PropertyOwnerProfile).where(PropertyOwnerProfile.user_id == user.id)
    )
    if not owner:
        return {"onboarding_required": True, "properties": [], "inventory_units": 0}
    properties = list(
        await session.scalars(
            select(Property)
            .where(Property.owner_id == owner.id)
            .order_by(Property.updated_at.desc())
        )
    )
    inventory_count = await session.scalar(
        select(func.count(InventoryUnit.id)).join(Property).where(Property.owner_id == owner.id)
    )
    return {
        "onboarding_required": False,
        "verification_state": owner.verification_state,
        "properties": [
            {"id": str(item.id), "name": item.name, "state": item.state} for item in properties
        ],
        "inventory_units": inventory_count or 0,
    }


@admin_router.get("/verification-queue")
async def verification_queue(_: Admin, session: DbSession) -> dict[str, object]:
    owners = list(
        await session.scalars(
            select(PropertyOwnerProfile).where(
                PropertyOwnerProfile.verification_state == VerificationState.SUBMITTED
            )
        )
    )
    properties = list(
        await session.scalars(select(Property).where(Property.state == "pending_verification"))
    )
    return {
        "owners": [{"id": str(item.id), "legal_name": item.legal_name} for item in owners],
        "properties": [{"id": str(item.id), "name": item.name} for item in properties],
    }


@admin_router.post("/owners/{owner_id}/verify")
async def verify_owner(
    owner_id: UUID, body: ModerationDecision, admin: Admin, session: DbSession
) -> dict[str, str]:
    owner = await session.get(PropertyOwnerProfile, owner_id, with_for_update=True)
    if not owner:
        raise HTTPException(status_code=404, detail="Owner not found")
    owner.verification_state = {
        "approved": VerificationState.APPROVED,
        "rejected": VerificationState.REJECTED,
        "suspended": VerificationState.SUSPENDED,
    }[body.decision]
    owner.reviewed_at = datetime.now(UTC)
    return {"id": str(owner.id), "state": owner.verification_state}


@admin_router.post("/properties/{property_id}/moderate")
async def moderate_property(
    property_id: UUID, body: ModerationDecision, admin: Admin, session: DbSession
) -> dict[str, str]:
    try:
        value = await service(session).moderate(property_id, admin.id, body)
    except AccommodationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": str(value.id), "state": value.state}
