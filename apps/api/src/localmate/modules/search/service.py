import json
import math
import re
import unicodedata
from collections import Counter
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import Float, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.modules.experiences.models import Experience
from localmate.modules.guides.models import GuideProfile, VerificationState
from localmate.modules.places.models import Destination, Place, PlaceCategory
from localmate.modules.places.provider import PlacesProvider
from localmate.modules.search.schemas import (
    AutocompleteSuggestion,
    ProviderStatus,
    ResultCategory,
    SearchQuery,
    UnifiedResult,
    UnifiedSearchResponse,
)
from localmate.modules.stays.models import AccommodationType, Stay
from localmate.modules.stays.provider import StaySearchRequest, StaysProvider

STAY_CATEGORY = {AccommodationType(value): ResultCategory(value) for value in AccommodationType}


class DiscoveryService:
    def __init__(
        self, session: AsyncSession, places_provider: PlacesProvider, stays_provider: StaysProvider
    ) -> None:
        self.session = session
        self.places_provider = places_provider
        self.stays_provider = stays_provider

    async def search(self, query: SearchQuery) -> UnifiedSearchResponse:
        results = await self._local_results(query)
        statuses = [ProviderStatus(provider="localmate", available=True)]
        if query.q:
            try:
                external = await self.places_provider.search(
                    query.q, query.latitude, query.longitude, query.page_size
                )
                results.extend(
                    UnifiedResult(
                        id=item.provider_place_id,
                        source=item.provider,
                        kind="place",
                        category=self._place_category(item.category, False),
                        name=item.name,
                        coordinates={"latitude": item.latitude, "longitude": item.longitude},
                        address=item.address,
                        summary=item.description,
                        attribution=item.attribution,
                        source_url=item.source_url,
                    )
                    for item in external
                )
                statuses.append(ProviderStatus(provider=self.places_provider.name, available=True))
            except Exception:
                statuses.append(
                    ProviderStatus(
                        provider=self.places_provider.name,
                        available=False,
                        reason="temporarily_unavailable",
                    )
                )
        try:
            stays = await self.stays_provider.search(
                StaySearchRequest(
                    query=query.q,
                    check_in=query.check_in,
                    check_out=query.check_out,
                    guests=query.guests,
                    rooms=query.rooms,
                    accommodation_types=tuple(query.accommodation_types),
                    min_price=query.min_price,
                    max_price=query.max_price,
                    min_rating=query.min_rating,
                    amenities=tuple(query.amenities),
                    latitude=query.latitude,
                    longitude=query.longitude,
                    radius_meters=query.max_distance_meters,
                    limit=query.page_size,
                )
            )
            results.extend(
                UnifiedResult(
                    id=item.provider_stay_id,
                    source=item.provider,
                    kind="stay",
                    category=STAY_CATEGORY[item.accommodation_type],
                    name=item.name,
                    coordinates={"latitude": item.latitude, "longitude": item.longitude},
                    address=item.address,
                    price=item.price,
                    currency=item.currency,
                    rating=item.rating,
                    amenities=list(item.amenities),
                    attribution=item.attribution,
                    source_url=item.source_url,
                )
                for item in stays
            )
            statuses.append(ProviderStatus(provider=self.stays_provider.name, available=True))
        except Exception:
            statuses.append(
                ProviderStatus(
                    provider=self.stays_provider.name,
                    available=False,
                    reason="temporarily_unavailable",
                )
            )
        results = self._deduplicate(results)
        if query.categories:
            results = [item for item in results if item.category in query.categories]
        results = self._sort(results, query.sort)
        total = len(results)
        start = (query.page - 1) * query.page_size
        page = results[start : start + query.page_size]
        return UnifiedSearchResponse(
            results=page,
            categories=dict(Counter(item.category.value for item in results)),
            page=query.page,
            page_size=query.page_size,
            total=total,
            has_more=start + query.page_size < total,
            sort=query.sort,
            attributions=sorted({item.attribution for item in page if item.attribution}),
            provider_status=self._unique_statuses(statuses),
        )

    async def autocomplete(self, term: str, limit: int) -> list[AutocompleteSuggestion]:
        pattern = f"{term.strip()}%"
        destinations = (
            await self.session.execute(
                select(Destination.id, Destination.name, Destination.country_code)
                .where(Destination.published.is_(True), Destination.name.ilike(pattern))
                .limit(limit)
            )
        ).all()
        remaining = max(0, limit - len(destinations))
        places = (
            (
                await self.session.execute(
                    select(Place.id, Place.name)
                    .where(Place.curation_state == "published", Place.name.ilike(pattern))
                    .limit(remaining)
                )
            ).all()
            if remaining
            else []
        )
        return [
            AutocompleteSuggestion(
                id=str(row.id), label=row.name, kind="destination", country_code=row.country_code
            )
            for row in destinations
        ] + [AutocompleteSuggestion(id=str(row.id), label=row.name, kind="place") for row in places]

    async def _local_results(self, query: SearchQuery) -> list[UnifiedResult]:
        results: list[UnifiedResult] = []
        point = (
            func.ST_SetSRID(func.ST_MakePoint(query.longitude, query.latitude), 4326)
            if query.latitude is not None
            else None
        )
        place_stmt = (
            select(Place, PlaceCategory.slug, self._distance(Place.coordinates, point))
            .join(PlaceCategory)
            .where(Place.curation_state == "published")
        )
        stay_stmt = select(Stay, self._distance(Stay.coordinates, point)).where(
            Stay.published.is_(True)
        )
        if query.q:
            like = f"%{query.q}%"
            place_stmt = place_stmt.where(
                or_(Place.name.ilike(like), Place.description.ilike(like))
            )
            stay_stmt = stay_stmt.where(or_(Stay.name.ilike(like), Stay.description.ilike(like)))
        place_stmt = self._geo_filter(place_stmt, Place.coordinates, point, query)
        stay_stmt = self._geo_filter(stay_stmt, Stay.coordinates, point, query)
        if query.accommodation_types:
            stay_stmt = stay_stmt.where(Stay.accommodation_type.in_(query.accommodation_types))
        if query.min_price is not None:
            stay_stmt = stay_stmt.where(Stay.price_from >= query.min_price)
        if query.max_price is not None:
            stay_stmt = stay_stmt.where(Stay.price_from <= query.max_price)
        if query.min_rating is not None:
            stay_stmt = stay_stmt.where(Stay.rating >= query.min_rating)
        for stay, distance in (await self.session.execute(stay_stmt)).all():
            amenities = json.loads(stay.amenities_json)
            if query.amenities and not set(query.amenities).issubset(amenities):
                continue
            results.append(
                UnifiedResult(
                    id=str(stay.id),
                    source="localmate",
                    kind="stay",
                    category=STAY_CATEGORY[AccommodationType(stay.accommodation_type)],
                    name=stay.name,
                    coordinates=await self._coordinates(Stay, stay.id),
                    address=stay.address,
                    summary=stay.description,
                    price=float(stay.price_from) if stay.price_from is not None else None,
                    currency=stay.currency,
                    rating=float(stay.rating),
                    distance_meters=float(distance) if distance is not None else None,
                    amenities=amenities,
                    attribution="LocalMate curated",
                )
            )
        for place, category, distance in (await self.session.execute(place_stmt)).all():
            results.append(
                UnifiedResult(
                    id=str(place.id),
                    source="localmate",
                    kind="place",
                    category=self._place_category(category, place.hidden_gem),
                    name=place.name,
                    coordinates=await self._coordinates(Place, place.id),
                    address=place.address,
                    summary=place.description,
                    distance_meters=float(distance) if distance is not None else None,
                    attribution="LocalMate curated",
                )
            )
        # Guides and experiences retain their own storage modules and enter through this facade.
        guide_stmt = select(GuideProfile).where(
            GuideProfile.verification_state == VerificationState.APPROVED
        )
        experience_stmt = select(Experience).where(Experience.state == "published")
        if query.q:
            guide_stmt = guide_stmt.where(
                or_(
                    GuideProfile.bio.ilike(f"%{query.q}%"),
                    GuideProfile.specialities.ilike(f"%{query.q}%"),
                )
            )
            experience_stmt = experience_stmt.where(
                or_(
                    Experience.title.ilike(f"%{query.q}%"), Experience.summary.ilike(f"%{query.q}%")
                )
            )
        for guide in await self.session.scalars(guide_stmt):
            results.append(
                UnifiedResult(
                    id=str(guide.id),
                    source="localmate",
                    kind="guide",
                    category=ResultCategory.LOCAL_GUIDE,
                    name=f"Local guide {str(guide.id)[:8]}",
                    summary=guide.bio,
                    price=float(guide.hourly_price) if guide.hourly_price is not None else None,
                    currency=guide.currency,
                    attribution="LocalMate verified",
                )
            )
        for exp in await self.session.scalars(experience_stmt):
            results.append(
                UnifiedResult(
                    id=str(exp.id),
                    source="localmate",
                    kind="experience",
                    category=ResultCategory.TOUR_EXPERIENCE,
                    name=exp.title,
                    summary=exp.summary,
                    price=float(exp.base_price),
                    currency=exp.currency,
                    rating=float(exp.rating),
                    attribution="LocalMate experience",
                )
            )
        return results

    @staticmethod
    def _distance(column: Any, point: Any) -> Any:
        return (
            cast(func.ST_Distance(column, point), Float).label("distance")
            if point is not None
            else cast(None, Float).label("distance")
        )

    @staticmethod
    def _geo_filter(statement: Any, column: Any, point: Any, query: SearchQuery) -> Any:
        if point is not None and query.max_distance_meters:
            statement = statement.where(func.ST_DWithin(column, point, query.max_distance_meters))
        if query.west is not None:
            envelope = func.ST_MakeEnvelope(query.west, query.south, query.east, query.north, 4326)
            statement = statement.where(func.ST_Intersects(column.cast(Geometry), envelope))
        return statement

    async def _coordinates(self, model: Any, identifier: Any) -> dict[str, float]:
        lon, lat = (
            await self.session.execute(
                select(
                    func.ST_X(model.coordinates.cast(Geometry)),
                    func.ST_Y(model.coordinates.cast(Geometry)),
                ).where(model.id == identifier)
            )
        ).one()
        return {"latitude": float(lat), "longitude": float(lon)}

    @staticmethod
    def _place_category(category: str | None, hidden: bool) -> ResultCategory:
        if hidden:
            return ResultCategory.HIDDEN_PLACE
        value = (category or "").lower()
        if "restaurant" in value or "cafe" in value or "café" in value:
            return ResultCategory.RESTAURANT_CAFE
        return ResultCategory.TOURIST_ATTRACTION

    @staticmethod
    def _deduplicate(items: list[UnifiedResult]) -> list[UnifiedResult]:
        seen: list[UnifiedResult] = []

        def norm(value: str) -> str:
            return re.sub(
                r"[^a-z0-9]",
                "",
                unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower(),
            )

        for item in items:
            duplicate = False
            for other in seen:
                if norm(item.name) != norm(other.name):
                    continue
                if item.coordinates and other.coordinates:
                    dy = (item.coordinates.latitude - other.coordinates.latitude) * 111_000
                    dx = (
                        (item.coordinates.longitude - other.coordinates.longitude)
                        * 111_000
                        * math.cos(math.radians(item.coordinates.latitude))
                    )
                    if math.hypot(dx, dy) < 75:
                        duplicate = True
                        break
            if not duplicate:
                seen.append(item)
        return seen

    @staticmethod
    def _sort(items: list[UnifiedResult], sort: str) -> list[UnifiedResult]:
        if sort == "distance":
            return sorted(
                items,
                key=lambda x: x.distance_meters if x.distance_meters is not None else math.inf,
            )
        if sort == "rating":
            return sorted(
                items, key=lambda x: x.rating if x.rating is not None else -1, reverse=True
            )
        if sort == "price_asc":
            return sorted(items, key=lambda x: x.price if x.price is not None else math.inf)
        if sort == "price_desc":
            return sorted(items, key=lambda x: x.price if x.price is not None else -1, reverse=True)
        return items

    @staticmethod
    def _unique_statuses(statuses: list[ProviderStatus]) -> list[ProviderStatus]:
        output: dict[str, ProviderStatus] = {}
        for status in statuses:
            output[status.provider] = status
        return list(output.values())
