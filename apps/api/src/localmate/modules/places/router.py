from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from localmate.api.dependencies import CurrentUser, DbSession, require_roles
from localmate.core.config import Settings, get_settings
from localmate.modules.identity.models import Role, User
from localmate.modules.places.provider import places_provider
from localmate.modules.places.schemas import (
    CategoryCreate,
    CollectionCreate,
    CollectionResponse,
    DestinationCreate,
    PlaceCreate,
    PlaceResult,
    SavedPlaceResponse,
    SavePlaceRequest,
    SearchResponse,
)
from localmate.modules.places.service import PlacesError, PlacesService

router = APIRouter(tags=["Places discovery"])


def app(session: DbSession, settings: Settings) -> PlacesService:
    return PlacesService(session, places_provider(settings), settings)


@router.get("/places/search", response_model=SearchResponse)
async def search_places(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=200),
    category: str | None = None,
    hidden_gems: bool = False,
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
    radius_meters: int = Query(default=5000, ge=100, le=50000),
    west: float | None = Query(default=None, ge=-180, le=180),
    south: float | None = Query(default=None, ge=-90, le=90),
    east: float | None = Query(default=None, ge=-180, le=180),
    north: float | None = Query(default=None, ge=-90, le=90),
    limit: int = Query(default=30, ge=1, le=100),
) -> SearchResponse:
    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=422, detail="Latitude and longitude must be provided together"
        )
    bbox_values = (west, south, east, north)
    if any(value is not None for value in bbox_values) and not all(
        value is not None for value in bbox_values
    ):
        raise HTTPException(status_code=422, detail="A bounding box requires all four bounds")
    bbox: tuple[float, float, float, float] | None = None
    if west is not None and south is not None and east is not None and north is not None:
        bbox = (west, south, east, north)
    return await app(session, settings).search(
        q,
        category,
        hidden_gems,
        latitude,
        longitude,
        radius_meters,
        bbox,
        limit,
    )


@router.get("/places/{place_id}", response_model=PlaceResult)
async def place_details(
    place_id: UUID,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PlaceResult:
    try:
        return await app(session, settings).details(place_id)
    except PlacesError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/provider-places/{provider_place_id}", response_model=PlaceResult)
async def provider_place_details(
    provider_place_id: str,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PlaceResult:
    try:
        return await app(session, settings).provider_details(provider_place_id)
    except (LookupError, PlacesError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/collections", response_model=CollectionResponse)
async def create_collection(
    body: CollectionCreate,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CollectionResponse:
    value = await app(session, settings).create_collection(user.id, body)
    return CollectionResponse.model_validate(value, from_attributes=True)


@router.get("/collections", response_model=list[CollectionResponse])
async def list_collections(
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[CollectionResponse]:
    values = await app(session, settings).collections(user.id)
    return [CollectionResponse.model_validate(value, from_attributes=True) for value in values]


@router.post("/collections/{collection_id}/places", response_model=SavedPlaceResponse)
async def save_place(
    collection_id: UUID,
    body: SavePlaceRequest,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SavedPlaceResponse:
    try:
        value = await app(session, settings).save(collection_id, user.id, body)
    except PlacesError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return SavedPlaceResponse.model_validate(value, from_attributes=True)


admin_router = APIRouter(prefix="/admin/places", tags=["Administrative place curation"])
Admin = Annotated[User, Depends(require_roles(Role.ADMIN, Role.SUPPORT))]


@admin_router.post("/destinations")
async def create_destination(
    body: DestinationCreate,
    _: Admin,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    value = await app(session, settings).create_destination(body)
    return {"id": str(value.id)}


@admin_router.post("/categories")
async def create_category(
    body: CategoryCreate,
    _: Admin,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    value = await app(session, settings).create_category(body)
    return {"id": str(value.id)}


@admin_router.post("")
async def create_curated_place(
    body: PlaceCreate,
    actor: Admin,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str]:
    value = await app(session, settings).create_place(body, actor.id)
    return {"id": str(value.id), "state": value.curation_state}
