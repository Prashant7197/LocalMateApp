from typing import Annotated

from fastapi import APIRouter, Depends, Query

from localmate.api.dependencies import DbSession
from localmate.core.config import Settings, get_settings
from localmate.modules.places.provider import places_provider
from localmate.modules.search.schemas import (
    AutocompleteSuggestion,
    SearchQuery,
    UnifiedSearchResponse,
)
from localmate.modules.search.service import DiscoveryService
from localmate.modules.stays.provider import LocalOnlyStaysProvider

router = APIRouter(prefix="/search", tags=["Unified destination discovery"])


def service(session: DbSession, settings: Settings) -> DiscoveryService:
    return DiscoveryService(session, places_provider(settings), LocalOnlyStaysProvider())


@router.get("", response_model=UnifiedSearchResponse)
async def unified_search(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    query: Annotated[SearchQuery, Query()],
) -> UnifiedSearchResponse:
    return await service(session, settings).search(query)


@router.get("/autocomplete", response_model=list[AutocompleteSuggestion])
async def autocomplete(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(default=10, ge=1, le=20),
) -> list[AutocompleteSuggestion]:
    return await service(session, settings).autocomplete(q, limit)
