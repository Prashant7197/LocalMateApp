"""Read-only queries for destination guides, shared by the public API and the AI tools.

Guides relate to destinations through their cities: a guide belongs to every
published destination whose bounds cover one of the guide's cities (or, for a
destination without bounds, lies within 50 km of its centre).
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, cast
from uuid import UUID

from geoalchemy2 import Geometry
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.demo.models import DemoRecord
from localmate.modules.accommodations.models import (
    AccommodationCategory,
    InventoryUnit,
    Property,
    PropertyMedia,
    PropertyState,
)
from localmate.modules.destinations.schemas import (
    AttractionCard,
    DestinationDetail,
    DestinationRef,
    DestinationSummary,
    ExperienceCard,
    GuideCard,
    Image,
    KnowledgeItem,
    SourceReference,
    StayCard,
    Video,
    VideoSource,
)
from localmate.modules.experiences.models import Experience, PublicationState
from localmate.modules.guides.models import City, GuideCity, GuideProfile, VerificationState
from localmate.modules.guides.storage import object_store
from localmate.modules.places.models import (
    Destination,
    DestinationKnowledge,
    DestinationMedia,
    Place,
    PlaceCategory,
    PlaceMedia,
)
from localmate.modules.profiles.models import TravellerProfile
from localmate.modules.reviews.models import Review, ReviewState

COUNTRY_NAMES = {"IN": "India", "GB": "United Kingdom", "TH": "Thailand"}
GUIDE_RADIUS_METERS = 50_000


@dataclass
class PlaceMediaSet:
    image: Image | None = None
    gallery: list[Image] = field(default_factory=list)
    videos: list[Video] = field(default_factory=list)


def to_video(
    url: str,
    title: str,
    sources_json: str | None,
    poster_url: str | None,
    duration_seconds: int | None,
    attribution: str | None,
    attribution_url: str | None,
    place_name: str | None = None,
) -> Video | None:
    """A playable video from a media row; ``url`` alone is the fallback source."""
    try:
        raw = json.loads(sources_json) if sources_json else []
        sources = [VideoSource(**item) for item in raw if isinstance(item, dict)]
    except (ValueError, TypeError):
        sources = []
    if not sources and url:
        sources = [VideoSource(url=url, type="video/mp4")]
    if not sources:
        return None
    return Video(
        title=title,
        sources=sources,
        poster_url=poster_url,
        duration_seconds=duration_seconds,
        attribution=attribution,
        attribution_url=attribution_url,
        place_name=place_name,
    )


# Languages recognised in free-text questions ("guides who speak English").
KNOWN_LANGUAGES = (
    "English", "Hindi", "Thai", "French", "Spanish", "German", "Mandarin", "Japanese",
    "Gujarati", "Garhwali", "Kumaoni", "Bengali", "Tamil", "Arabic", "Italian",
)  # fmt: skip


def country_name(code: str) -> str:
    return COUNTRY_NAMES.get(code, code)


def area_of(address: str | None) -> str | None:
    """Town from a 'Town, Region, Country' address."""
    if not address:
        return None
    return address.split(",")[0].strip() or None


@dataclass(frozen=True)
class Resolution:
    destination: Destination
    area: str | None = None


class DestinationRepository:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings

    # ---------------------------------------------------------------- demo

    async def demo_ids(self, table: str, ids: Iterable[UUID]) -> set[UUID]:
        values = list(ids)
        if not values:
            return set()
        rows = await self.session.scalars(
            select(DemoRecord.entity_id).where(
                DemoRecord.entity_type == table, DemoRecord.entity_id.in_(values)
            )
        )
        return set(rows)

    # -------------------------------------------------------- destinations

    async def destinations(self) -> list[DestinationSummary]:
        rows = list(
            await self.session.scalars(
                select(Destination)
                .where(Destination.published.is_(True))
                .order_by(Destination.name)
            )
        )
        return [await self._summary(row) for row in rows]

    async def by_slug(self, slug: str) -> Destination | None:
        return await self.session.scalar(
            select(Destination).where(Destination.slug == slug, Destination.published.is_(True))
        )

    async def by_id(self, destination_id: UUID) -> Destination | None:
        return await self.session.scalar(
            select(Destination).where(
                Destination.id == destination_id, Destination.published.is_(True)
            )
        )

    async def detail(self, destination: Destination) -> DestinationDetail:
        summary = await self._summary(destination)
        attractions = await self.attractions(destination.id)
        return DestinationDetail(
            **summary.model_dump(),
            images=await self.images(destination.id),
            videos=await self.videos(destination.id, attractions),
            areas=sorted({item.area for item in attractions if item.area}),
            knowledge=await self.knowledge(destination.id),
            attractions=attractions,
            guides=await self.guides(destination_id=destination.id),
            stays=await self.stays(destination.id),
            experiences=await self.experiences(destination.id),
        )

    async def videos(
        self, destination_id: UUID, attractions: Iterable[AttractionCard] = (), limit: int = 8
    ) -> list[Video]:
        """Destination-wide clips first, then each attraction's, without repeats."""
        rows = await self.session.scalars(
            select(DestinationMedia)
            .where(
                DestinationMedia.destination_id == destination_id,
                DestinationMedia.media_type == "video",
            )
            .order_by(DestinationMedia.sort_order)
        )
        own = [
            to_video(
                row.url,
                row.alt_text,
                row.sources_json,
                row.poster_url,
                row.duration_seconds,
                row.attribution_text,
                row.attribution_url,
            )
            for row in rows
        ]
        # Attractions are interleaved (first clip of each, then second, …) so one
        # place with several clips does not crowd out the others.
        per_place = [item.videos for item in attractions]
        interleaved = [
            clips[index]
            for index in range(max((len(c) for c in per_place), default=0))
            for clips in per_place
            if index < len(clips)
        ]
        result: list[Video] = []
        seen: set[str] = set()
        for video in [*own, *interleaved]:
            if video is None or video.sources[0].url in seen:
                continue
            seen.add(video.sources[0].url)
            result.append(video)
            if len(result) == limit:
                break
        return result

    async def images(self, destination_id: UUID) -> list[Image]:
        rows = await self.session.scalars(
            select(DestinationMedia)
            .where(
                DestinationMedia.destination_id == destination_id,
                DestinationMedia.media_type == "image",
            )
            .order_by(DestinationMedia.sort_order)
        )
        return [
            Image(
                url=row.url,
                alt=row.alt_text,
                attribution=row.attribution_text,
                attribution_url=row.attribution_url,
            )
            for row in rows
        ]

    async def knowledge(
        self, destination_id: UUID, topics: Iterable[str] | None = None
    ) -> list[KnowledgeItem]:
        statement = select(DestinationKnowledge).where(
            DestinationKnowledge.destination_id == destination_id
        )
        if topics:
            statement = statement.where(DestinationKnowledge.topic.in_(list(topics)))
        rows = list(await self.session.scalars(statement.order_by(DestinationKnowledge.sort_order)))
        demo = await self.demo_ids("destination_knowledge", (row.id for row in rows))
        return [
            KnowledgeItem(
                topic=row.topic,
                title=row.title,
                content=row.content,
                sources=[SourceReference(**item) for item in json.loads(row.sources_json)],
                verification_status=row.verification_status,
                updated_at=row.updated_at,
                is_demo=row.id in demo,
            )
            for row in rows
        ]

    async def _summary(self, row: Destination) -> DestinationSummary:
        images = await self.images(row.id)
        attraction_count = await self.session.scalar(
            select(func.count(Place.id)).where(
                Place.destination_id == row.id, Place.curation_state == "published"
            )
        )
        stay_count = await self.session.scalar(
            select(func.count(Property.id)).where(
                Property.destination_id == row.id, Property.state == PropertyState.PUBLISHED
            )
        )
        guide_ids = await self._guide_ids_for(row.id)
        return DestinationSummary(
            id=row.id,
            slug=row.slug,
            name=row.name,
            country_code=row.country_code,
            country=country_name(row.country_code),
            summary=row.summary,
            cover=images[0] if images else None,
            attraction_count=attraction_count or 0,
            guide_count=len(guide_ids),
            stay_count=stay_count or 0,
            is_demo=bool(await self.demo_ids("destinations", [row.id])),
        )

    # ------------------------------------------------------------ resolve

    async def resolve(self, text: str) -> Resolution | None:
        """Find a published destination (and optional town) named in free text."""
        folded = text.casefold()
        destinations = list(
            await self.session.scalars(select(Destination).where(Destination.published.is_(True)))
        )
        # Longest names first so "New London" would win over "London".
        for row in sorted(destinations, key=lambda item: len(item.name), reverse=True):
            if _mentions(folded, row.name):
                area = await self._area_in(row.id, folded)
                return Resolution(row, area)
        # A town that appears in attraction addresses (e.g. "Mussoorie" → Uttarakhand),
        # then an attraction's own name (e.g. "Kempty Falls" → Mussoorie, Uttarakhand).
        rows = (
            await self.session.execute(
                select(Place.name, Place.address, Place.destination_id).where(
                    Place.curation_state == "published"
                )
            )
        ).all()
        by_id = {d.id: d for d in destinations}
        towns: dict[str, UUID] = {}
        for _, address, destination_id in rows:
            town = area_of(address)
            if town:
                towns.setdefault(town, destination_id)
        for town in sorted(towns, key=len, reverse=True):
            if _mentions(folded, town) and towns[town] in by_id:
                return Resolution(by_id[towns[town]], town)
        for name, address, destination_id in sorted(rows, key=lambda r: len(r[0]), reverse=True):
            if _mentions(folded, name) and destination_id in by_id:
                return Resolution(by_id[destination_id], area_of(address))
        return None

    async def _area_in(self, destination_id: UUID, folded: str) -> str | None:
        addresses = await self.session.scalars(
            select(Place.address).where(
                Place.destination_id == destination_id, Place.curation_state == "published"
            )
        )
        towns = {town for town in (area_of(a) for a in addresses) if town}
        return next((t for t in sorted(towns, key=len, reverse=True) if _mentions(folded, t)), None)

    # --------------------------------------------------------- attractions

    async def attractions(
        self, destination_id: UUID, area: str | None = None, limit: int = 40
    ) -> list[AttractionCard]:
        statement = (
            select(
                Place,
                PlaceCategory,
                Destination,
                func.ST_Y(cast(Any, Place.coordinates).cast(Geometry)),
                func.ST_X(cast(Any, Place.coordinates).cast(Geometry)),
            )
            .join(PlaceCategory, PlaceCategory.id == Place.category_id)
            .join(Destination, Destination.id == Place.destination_id)
            .where(Place.destination_id == destination_id, Place.curation_state == "published")
        )
        if area:
            statement = statement.where(Place.address.ilike(f"{area},%"))
        rows = (
            await self.session.execute(
                statement.order_by(Place.hidden_gem.desc(), Place.name).limit(limit)
            )
        ).all()
        typed = [
            (
                cast(Place, p),
                cast(PlaceCategory, c),
                cast(Destination, d),
                float(cast(float, y)),
                float(cast(float, x)),
            )
            for p, c, d, y, x in rows
        ]
        ids = [place.id for place, *_ in typed]
        media = await self._place_media({place.id: place.name for place, *_ in typed})
        demo = await self.demo_ids("places", ids)
        empty = PlaceMediaSet()
        return [
            AttractionCard(
                id=place.id,
                name=place.name,
                category=category.name,
                category_slug=category.slug,
                area=area_of(place.address),
                address=place.address,
                description=place.description,
                latitude=lat,
                longitude=lon,
                image=media.get(place.id, empty).image,
                gallery=media.get(place.id, empty).gallery,
                videos=media.get(place.id, empty).videos,
                hidden_gem=place.hidden_gem,
                hidden_gem_reason=place.hidden_gem_reason,
                source_url=place.website,
                destination=DestinationRef(id=dest.id, slug=dest.slug, name=dest.name),
                is_demo=place.id in demo,
            )
            for place, category, dest, lat, lon in typed
        ]

    async def _place_media(self, names: dict[UUID, str]) -> dict[UUID, PlaceMediaSet]:
        """Lead image, further photos and videos per place, in sort order."""
        if not names:
            return {}
        rows = await self.session.scalars(
            select(PlaceMedia)
            .where(
                PlaceMedia.place_id.in_(list(names)),
                PlaceMedia.media_type.in_(["image", "video"]),
            )
            .order_by(PlaceMedia.place_id, PlaceMedia.sort_order)
        )
        result: dict[UUID, PlaceMediaSet] = defaultdict(PlaceMediaSet)
        for row in rows:
            entry = result[row.place_id]
            name = names[row.place_id]
            if row.media_type == "video":
                video = to_video(
                    row.url,
                    row.caption or name,
                    row.sources_json,
                    row.poster_url,
                    row.duration_seconds,
                    row.attribution_text,
                    row.attribution_url,
                    place_name=name,
                )
                if video:
                    entry.videos.append(video)
                continue
            image = Image(
                url=row.url,
                alt=row.caption or name,
                attribution=row.attribution_text,
                attribution_url=row.attribution_url,
            )
            if entry.image is None:
                entry.image = image
            else:
                entry.gallery.append(image)
        return dict(result)

    # -------------------------------------------------------------- guides

    def _destination_covers_city(self) -> object:
        return or_(
            and_(
                Destination.bounds.is_not(None), func.ST_Covers(Destination.bounds, City.location)
            ),
            and_(
                Destination.bounds.is_(None),
                func.ST_DWithin(Destination.center, City.location, GUIDE_RADIUS_METERS),
            ),
        )

    async def _guide_ids_for(self, destination_id: UUID) -> set[UUID]:
        rows = await self.session.scalars(
            select(GuideCity.guide_id)
            .join(GuideProfile, GuideProfile.id == GuideCity.guide_id)
            .join(City, City.id == GuideCity.city_id)
            .join(Destination, self._destination_covers_city())  # type: ignore[arg-type]
            .where(
                Destination.id == destination_id,
                GuideProfile.verification_state == VerificationState.APPROVED,
            )
        )
        return set(rows)

    async def guides(
        self,
        destination_id: UUID | None = None,
        languages: Iterable[str] = (),
        guide_ids: Iterable[UUID] | None = None,
        limit: int = 30,
    ) -> list[GuideCard]:
        statement = select(GuideProfile).where(
            GuideProfile.verification_state == VerificationState.APPROVED
        )
        if destination_id is not None:
            statement = statement.where(
                GuideProfile.id.in_(await self._guide_ids_for(destination_id))
            )
        if guide_ids is not None:
            statement = statement.where(GuideProfile.id.in_(list(guide_ids)))
        profiles = list(await self.session.scalars(statement.order_by(GuideProfile.created_at)))
        wanted = {language.casefold() for language in languages}
        if wanted:
            profiles = [
                p
                for p in profiles
                if wanted <= {item.casefold() for item in json.loads(p.languages)}
            ]
        profiles = profiles[:limit]
        if not profiles:
            return []
        ids = [p.id for p in profiles]
        names = dict(
            (
                await self.session.execute(
                    select(TravellerProfile.user_id, TravellerProfile.display_name).where(
                        TravellerProfile.user_id.in_([p.user_id for p in profiles])
                    )
                )
            ).all()
        )
        cities: dict[UUID, list[str]] = defaultdict(list)
        places: dict[UUID, dict[UUID, DestinationRef]] = defaultdict(dict)
        rows = await self.session.execute(
            select(GuideCity.guide_id, City.name, Destination)
            .join(City, City.id == GuideCity.city_id)
            .outerjoin(
                Destination,
                and_(Destination.published.is_(True), self._destination_covers_city()),  # type: ignore[arg-type]
            )
            .where(GuideCity.guide_id.in_(ids))
        )
        for guide_id, city_name, destination in rows.all():
            if city_name not in cities[guide_id]:
                cities[guide_id].append(city_name)
            if destination is not None:
                places[guide_id][destination.id] = DestinationRef(
                    id=destination.id, slug=destination.slug, name=destination.name
                )
        ratings = await self._guide_ratings(ids)
        demo = await self.demo_ids("guide_profiles", ids)
        store = object_store(self.settings) if self.settings else None
        result = []
        for p in profiles:
            photo = None
            if p.profile_photo_key and store and self.settings:
                photo = await store.signed_get_url(
                    p.profile_photo_key, self.settings.signed_url_seconds
                )
            rating, count = ratings.get(p.id, (None, 0))
            result.append(
                GuideCard(
                    id=p.id,
                    name=names.get(p.user_id) or "LocalMate guide",
                    bio=p.bio,
                    languages=json.loads(p.languages),
                    specialities=json.loads(p.specialities),
                    experience_years=p.experience_years,
                    hourly_price=str(p.hourly_price) if p.hourly_price is not None else None,
                    currency=p.currency,
                    cities=cities.get(p.id, []),
                    destinations=list(places.get(p.id, {}).values()),
                    profile_photo_url=photo,
                    rating=rating,
                    review_count=count,
                    verification_state=p.verification_state.value
                    if hasattr(p.verification_state, "value")
                    else str(p.verification_state),
                    is_demo=p.id in demo,
                )
            )
        return result

    async def _guide_ratings(self, ids: list[UUID]) -> dict[UUID, tuple[str | None, int]]:
        score = (Review.knowledge + Review.communication + Review.punctuality + Review.safety) / 4.0
        rows = await self.session.execute(
            select(Review.guide_id, func.avg(score), func.count(Review.id))
            .where(Review.guide_id.in_(ids), Review.state == ReviewState.PUBLISHED)
            .group_by(Review.guide_id)
        )
        result: dict[UUID, tuple[str | None, int]] = {}
        for guide_id, avg, count in rows.all():
            average = f"{Decimal(str(avg)):.1f}" if avg is not None else None
            result[cast(UUID, guide_id)] = (average, int(cast(int, count)))
        return result

    # ---------------------------------------------------------------- stays

    async def stays(
        self,
        destination_id: UUID | None = None,
        property_ids: Iterable[UUID] | None = None,
        area: str | None = None,
        limit: int = 30,
    ) -> list[StayCard]:
        statement = (
            select(Property, AccommodationCategory, Destination)
            .join(AccommodationCategory, AccommodationCategory.id == Property.category_id)
            .join(Destination, Destination.id == Property.destination_id)
            .where(Property.state == PropertyState.PUBLISHED)
        )
        if destination_id is not None:
            statement = statement.where(Property.destination_id == destination_id)
        if property_ids is not None:
            statement = statement.where(Property.id.in_(list(property_ids)))
        if area:
            statement = statement.where(Property.locality.ilike(area))
        rows = (await self.session.execute(statement.order_by(Property.name).limit(limit))).all()
        ids = [prop.id for prop, *_ in rows]
        if not ids:
            return []
        media: dict[UUID, Image] = {}
        for row in await self.session.scalars(
            select(PropertyMedia)
            .where(PropertyMedia.property_id.in_(ids), PropertyMedia.media_type == "image")
            .order_by(PropertyMedia.sort_order)
        ):
            media.setdefault(
                row.property_id, Image(url=row.url, alt=row.alt_text, attribution=row.attribution)
            )
        bookable = set(
            await self.session.scalars(
                select(InventoryUnit.property_id).where(
                    InventoryUnit.property_id.in_(ids), InventoryUnit.active.is_(True)
                )
            )
        )
        demo = await self.demo_ids("properties", ids)
        return [
            StayCard(
                id=prop.id,
                name=prop.name,
                category=category.name,
                locality=prop.locality,
                region=prop.region,
                country_code=prop.country_code,
                description=prop.description,
                amenities=json.loads(prop.amenities_json),
                rating=str(prop.rating) if prop.rating and prop.rating > 0 else None,
                image=media.get(prop.id),
                bookable=prop.id in bookable and prop.id not in demo,
                destination=DestinationRef(id=dest.id, slug=dest.slug, name=dest.name),
                is_demo=prop.id in demo,
            )
            for prop, category, dest in rows
        ]

    async def stay_images(self, property_id: UUID) -> list[Image]:
        rows = await self.session.scalars(
            select(PropertyMedia)
            .where(PropertyMedia.property_id == property_id, PropertyMedia.media_type == "image")
            .order_by(PropertyMedia.sort_order)
        )
        return [Image(url=row.url, alt=row.alt_text, attribution=row.attribution) for row in rows]

    # ----------------------------------------------------------- experiences

    async def experiences(
        self,
        destination_id: UUID | None = None,
        guide_id: UUID | None = None,
        limit: int = 30,
    ) -> list[ExperienceCard]:
        statement = (
            select(Experience, Destination)
            .outerjoin(Destination, Destination.id == Experience.destination_id)
            .where(Experience.state == PublicationState.PUBLISHED)
        )
        if destination_id is not None:
            statement = statement.where(Experience.destination_id == destination_id)
        if guide_id is not None:
            statement = statement.where(Experience.guide_id == guide_id)
        rows = (await self.session.execute(statement.order_by(Experience.title).limit(limit))).all()
        if not rows:
            return []
        guide_names = {
            card.id: card.name
            for card in await self.guides(guide_ids={exp.guide_id for exp, _ in rows}, limit=100)
        }
        demo = await self.demo_ids("experiences", [exp.id for exp, _ in rows])
        return [
            ExperienceCard(
                id=exp.id,
                title=exp.title,
                summary=exp.summary,
                type=str(exp.type),
                duration_minutes=exp.duration_minutes,
                languages=json.loads(exp.languages_json),
                base_price=str(exp.base_price),
                currency=exp.currency,
                guide_id=exp.guide_id,
                guide_name=guide_names.get(exp.guide_id),
                destination=DestinationRef(id=dest.id, slug=dest.slug, name=dest.name)
                if dest
                else None,
                is_demo=exp.id in demo,
            )
            for exp, dest in rows
        ]


def _mentions(folded_text: str, name: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(name.casefold())}(?!\w)", folded_text) is not None


def languages_in(text: str) -> list[str]:
    folded = text.casefold()
    return [language for language in KNOWN_LANGUAGES if _mentions(folded, language)]
