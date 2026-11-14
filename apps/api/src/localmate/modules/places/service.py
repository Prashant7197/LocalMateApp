import json
import math
import re
import unicodedata
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKTElement
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.demo.models import DemoRecord
from localmate.modules.places.cache import ProviderResponseCache
from localmate.modules.places.models import (
    Destination,
    Place,
    PlaceCategory,
    PlaceCollection,
    PlaceMedia,
    SavedPlace,
)
from localmate.modules.places.provider import PlacesProvider, ProviderPlace
from localmate.modules.places.schemas import (
    CategoryCreate,
    CollectionCreate,
    Coordinates,
    DestinationCreate,
    MediaResponse,
    PlaceCreate,
    PlaceResult,
    SavePlaceRequest,
    SearchResponse,
)


class PlacesError(Exception):
    pass


class PlacesService:
    def __init__(self, session: AsyncSession, provider: PlacesProvider, settings: Settings) -> None:
        self.session = session
        self.provider = provider
        self.settings = settings

    async def search(
        self,
        query: str | None,
        category: str | None,
        hidden_gems: bool,
        latitude: float | None,
        longitude: float | None,
        radius_meters: int,
        bbox: tuple[float, float, float, float] | None,
        limit: int,
    ) -> SearchResponse:
        point = (
            func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), 4326)
            if latitude is not None and longitude is not None
            else None
        )
        distance = (
            func.ST_Distance(
                Place.coordinates, point.cast(Geometry).cast(Place.coordinates.type)
            ).label("distance")
            if point is not None
            else None
        )
        columns: list[Any] = [Place]
        if distance is not None:
            columns.append(distance)
        statement = select(*columns).join(PlaceCategory).where(Place.curation_state == "published")
        if query:
            statement = statement.where(
                or_(Place.name.ilike(f"%{query}%"), Place.description.ilike(f"%{query}%"))
            )
        if category:
            statement = statement.where(PlaceCategory.slug == category)
        if hidden_gems:
            statement = statement.where(Place.hidden_gem.is_(True))
        if point is not None:
            statement = statement.where(func.ST_DWithin(Place.coordinates, point, radius_meters))
            statement = statement.order_by(distance)
        if bbox:
            west, south, east, north = bbox
            envelope = func.ST_MakeEnvelope(west, south, east, north, 4326)
            statement = statement.where(
                func.ST_Intersects(Place.coordinates.cast(Geometry), envelope)
            )
        rows = (await self.session.execute(statement.limit(limit))).all()
        local = [
            await self._local_result(row[0], float(row[1]) if len(row) > 1 else None)
            for row in rows
        ]
        external: list[ProviderPlace] = []
        if query:
            try:
                external = await self._provider_search(query, latitude, longitude, limit)
            except Exception:
                # Curated discovery remains available during provider or network outages.
                external = []
            external = self._deduplicate(local, external)
        provider_results = [self._provider_result(item) for item in external]
        attributions = sorted({item.attribution for item in provider_results if item.attribution})
        return SearchResponse(
            results=(local + provider_results)[:limit],
            provider=self.provider.name,
            attributions=attributions,
            location_used=point is not None,
        )

    async def details(self, place_id: UUID) -> PlaceResult:
        place = cast(
            Place | None, await self.session.scalar(select(Place).where(Place.id == place_id))
        )
        if not place or place.curation_state != "published":
            raise PlacesError("Place not found")
        return await self._local_result(place, None)

    async def provider_details(self, provider_place_id: str) -> PlaceResult:
        return self._provider_result(await self.provider.details(provider_place_id))

    async def create_destination(self, data: DestinationCreate) -> Destination:
        destination = Destination(
            name=data.name,
            slug=data.slug,
            country_code=data.country_code,
            center=WKTElement(f"POINT({data.center.longitude} {data.center.latitude})", srid=4326),
            summary=data.summary,
        )
        self.session.add(destination)
        await self.session.flush()
        return destination

    async def create_category(self, data: CategoryCreate) -> PlaceCategory:
        category = PlaceCategory(**data.model_dump())
        self.session.add(category)
        await self.session.flush()
        return category

    async def create_place(self, data: PlaceCreate, actor_id: UUID) -> Place:
        now = datetime.now(UTC)
        place = Place(
            destination_id=data.destination_id,
            category_id=data.category_id,
            name=data.name,
            slug=data.slug,
            coordinates=WKTElement(
                f"POINT({data.coordinates.longitude} {data.coordinates.latitude})", srid=4326
            ),
            address=data.address,
            description=data.description,
            phone=data.phone,
            website=data.website,
            opening_hours_json=json.dumps(data.opening_hours),
            hidden_gem=data.hidden_gem,
            hidden_gem_reason=data.hidden_gem_reason,
            curation_state="published" if data.publish else "draft",
            created_by=actor_id,
            created_at=now,
            updated_at=now,
        )
        self.session.add(place)
        await self.session.flush()
        self.session.add_all(
            [
                PlaceMedia(
                    place_id=place.id,
                    media_type=item.media_type,
                    url=item.url,
                    attribution_text=item.attribution_text,
                    attribution_url=item.attribution_url,
                    sort_order=index,
                )
                for index, item in enumerate(data.media)
            ]
        )
        return place

    async def create_collection(self, user_id: UUID, data: CollectionCreate) -> PlaceCollection:
        value = PlaceCollection(
            user_id=user_id,
            name=data.name,
            description=data.description,
            created_at=datetime.now(UTC),
        )
        self.session.add(value)
        await self.session.flush()
        return value

    async def collections(self, user_id: UUID) -> list[PlaceCollection]:
        return list(
            await self.session.scalars(
                select(PlaceCollection).where(PlaceCollection.user_id == user_id)
            )
        )

    async def save(self, collection_id: UUID, user_id: UUID, data: SavePlaceRequest) -> SavedPlace:
        collection = await self.session.scalar(
            select(PlaceCollection).where(
                PlaceCollection.id == collection_id, PlaceCollection.user_id == user_id
            )
        )
        if not collection:
            raise PlacesError("Collection not found")
        saved = SavedPlace(
            collection_id=collection_id,
            place_id=data.place_id,
            provider=data.provider,
            provider_place_id=data.provider_place_id,
            saved_at=datetime.now(UTC),
        )
        self.session.add(saved)
        await self.session.flush()
        return saved

    async def _local_result(self, place: Place, distance: float | None) -> PlaceResult:
        longitude, latitude = (
            await self.session.execute(
                select(
                    func.ST_X(cast(Any, Place.coordinates).cast(Geometry)),
                    func.ST_Y(cast(Any, Place.coordinates).cast(Geometry)),
                ).where(Place.id == place.id)
            )
        ).one()
        category = await self.session.scalar(
            select(PlaceCategory.slug).where(PlaceCategory.id == place.category_id)
        )
        media = list(
            await self.session.scalars(
                select(PlaceMedia)
                .where(PlaceMedia.place_id == place.id)
                .order_by(PlaceMedia.sort_order)
            )
        )
        return PlaceResult(
            id=str(place.id),
            source="localmate",
            name=place.name,
            coordinates=Coordinates(latitude=latitude, longitude=longitude),
            category=category,
            address=place.address,
            description=place.description,
            distance_meters=distance,
            hidden_gem=place.hidden_gem,
            opening_hours=json.loads(place.opening_hours_json),
            media=[
                MediaResponse(
                    url=item.url,
                    attribution=item.attribution_text,
                    attribution_url=item.attribution_url,
                )
                for item in media
            ],
            attribution="LocalMate curated",
            source_url=place.website,
            is_demo=bool(
                await self.session.scalar(
                    select(DemoRecord.entity_id).where(
                        DemoRecord.entity_type == "places", DemoRecord.entity_id == place.id
                    )
                )
            ),
        )

    async def _provider_search(
        self, query: str, latitude: float | None, longitude: float | None, limit: int
    ) -> list[ProviderPlace]:
        cache = ProviderResponseCache(self.settings.redis_url, self.settings.provider_cache_seconds)
        key = [self.provider.name, query, latitude, longitude, limit]
        try:
            if self.provider.cache_allowed:
                cached = await cache.get(key)
                if cached is not None:
                    return cached
            values = await self.provider.search(query, latitude, longitude, limit)
            if self.provider.cache_allowed:
                await cache.set(key, values)
            return values
        except Exception:
            return await self.provider.search(query, latitude, longitude, limit)
        finally:
            await cache.close()

    @staticmethod
    def _provider_result(item: ProviderPlace) -> PlaceResult:
        return PlaceResult(
            id=item.provider_place_id,
            source=item.provider,
            name=item.name,
            coordinates=Coordinates(latitude=item.latitude, longitude=item.longitude),
            category=item.category,
            address=item.address,
            description=item.description,
            opening_hours=item.opening_hours,
            media=[MediaResponse(**vars(media)) for media in item.media],
            attribution=item.attribution,
            source_url=item.source_url,
        )

    @staticmethod
    def _deduplicate(
        local: list[PlaceResult], external: list[ProviderPlace]
    ) -> list[ProviderPlace]:
        def normalized(value: str) -> str:
            ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
            return re.sub(r"[^a-z0-9]", "", ascii_value.lower())

        def meters(a: Coordinates, b: ProviderPlace) -> float:
            p1, p2 = math.radians(a.latitude), math.radians(b.latitude)
            dp = math.radians(b.latitude - a.latitude)
            dl = math.radians(b.longitude - a.longitude)
            h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
            return 6_371_000 * 2 * math.atan2(math.sqrt(h), math.sqrt(1 - h))

        return [
            candidate
            for candidate in external
            if not any(
                normalized(candidate.name) == normalized(place.name)
                and meters(place.coordinates, candidate) < 75
                for place in local
            )
        ]
