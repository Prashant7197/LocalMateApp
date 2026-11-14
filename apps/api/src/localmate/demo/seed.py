"""Idempotent demo seeder.

Every row gets a deterministic UUID (uuid5 of a stable key), so re-running the
seeder updates demo rows in place instead of duplicating them. Every row created
is registered in ``demo_records``. A row whose deterministic id already exists
but is *not* registered as demo is never touched — seeding stops instead.

Guides are inserted as approved profiles directly, without the verification
workflow, so no immutable audit-log rows are written that would make the demo
records impossible to delete later.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, time
from decimal import Decimal
from functools import cache
from importlib import resources
from typing import Any, cast
from uuid import UUID, uuid5

from geoalchemy2.elements import WKTElement
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.demo import dataset as data
from localmate.demo.models import DemoRecord
from localmate.modules.accommodations.models import (
    AccommodationCategory,
    Property,
    PropertyMedia,
    PropertyOwnerProfile,
    PropertyState,
)
from localmate.modules.accommodations.models import (
    VerificationState as OwnerVerificationState,
)
from localmate.modules.experiences.models import Experience, PublicationState
from localmate.modules.guides.models import City, GuideCity, GuideProfile, VerificationState
from localmate.modules.identity.models import AccountStatus, Role, User, UserRole
from localmate.modules.places.models import (
    Destination,
    DestinationKnowledge,
    DestinationMedia,
    Place,
    PlaceCategory,
    PlaceMedia,
)
from localmate.modules.profiles.models import TravellerProfile

DATASET = "travel-demo-v1"
NAMESPACE = UUID("6f1c4c8e-5d1a-4a7e-9a55-2f0c7d6b1e01")
EMAIL_DOMAIN = "demo.localmate.invalid"


class DemoSeedError(RuntimeError):
    pass


def demo_id(kind: str, key: str) -> UUID:
    return uuid5(NAMESPACE, f"{DATASET}:{kind}:{key}")


@cache
def wikimedia() -> dict[str, dict[str, Any]]:
    raw = resources.files("localmate.demo").joinpath("data/wikimedia.json").read_text("utf-8")
    return cast(dict[str, dict[str, Any]], json.loads(raw))


def point(lat: float, lon: float) -> WKTElement:
    return WKTElement(f"POINT({lon} {lat})", srid=4326)


def box(west: float, south: float, east: float, north: float) -> WKTElement:
    ring = f"{west} {south}, {east} {south}, {east} {north}, {west} {north}, {west} {south}"
    return WKTElement(f"POLYGON(({ring}))", srid=4326)


def image_attribution(image: dict[str, Any]) -> str:
    parts = [image.get("artist") or "Unknown author", image.get("license") or "see file page"]
    return f"{' · '.join(parts)} · via Wikimedia Commons"[:500]


def video_values(video: dict[str, Any]) -> dict[str, Any]:
    """Columns shared by place and destination video rows (URLs only, never bytes)."""
    return {
        "media_type": "video",
        "url": video["sources"][0]["url"],
        "attribution_text": image_attribution(video),
        "attribution_url": video["file_page"],
        "poster_url": video.get("poster_url"),
        "duration_seconds": video.get("duration_seconds"),
        "sources_json": json.dumps(video["sources"]),
    }


@dataclass
class SeedReport:
    created: dict[str, int] = field(default_factory=dict)
    updated: dict[str, int] = field(default_factory=dict)

    def count(self, table: str, created: bool) -> None:
        bucket = self.created if created else self.updated
        bucket[table] = bucket.get(table, 0) + 1


class DemoSeeder:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.now = datetime.now(UTC)
        self.report = SeedReport()
        self._registered: set[tuple[str, UUID]] = set()

    def guard(self, allow_staging: bool = False) -> None:
        if self.settings.environment == "production":
            raise DemoSeedError("Demo data is never seeded in production.")
        if self.settings.environment == "staging" and not allow_staging:
            raise DemoSeedError("Seeding staging requires an explicit --allow-staging flag.")

    async def run(self, allow_staging: bool = False) -> SeedReport:
        self.guard(allow_staging)
        rows = await self.session.execute(select(DemoRecord.entity_type, DemoRecord.entity_id))
        self._registered = {(table, entity) for table, entity in rows.all()}
        curator = await self._user("curator", "LocalMate demo curator", Role.TRAVELLER)
        categories = await self._categories()
        cities = await self._cities()
        destinations = await self._destinations()
        places = await self._attractions(destinations, categories, curator)
        guides = await self._guides(cities)
        await self._stays(destinations, cities)
        await self._experiences(guides, destinations, places)
        await self.session.flush()
        return self.report

    # ------------------------------------------------------------- helpers

    async def _upsert(self, model: type, entity_id: UUID, values: dict[str, Any]) -> Any:
        table: str = cast(Any, model).__tablename__
        row: Any = await self.session.get(cast(Any, model), entity_id)
        if row is not None and (table, entity_id) not in self._registered:
            raise DemoSeedError(
                f"{table} {entity_id} exists but is not registered as demo data; "
                "refusing to modify it."
            )
        created = row is None
        if created:
            row = model(id=entity_id, **values)
            self.session.add(row)
        else:
            for key, value in values.items():
                setattr(row, key, value)
        await self._register(table, entity_id)
        self.report.count(table, created)
        return row

    async def _prune(self, model: type, parent: Any, parent_id: UUID, keep: set[UUID]) -> None:
        """Remove demo media of a parent that the current dataset no longer has.

        Only rows registered in ``demo_records`` are ever deleted, so media a real
        user added to a demo place is left alone.
        """
        table: str = cast(Any, model).__tablename__
        column: Any = cast(Any, model).id
        ids: set[UUID] = set(await self.session.scalars(select(column).where(parent == parent_id)))
        for stale in ids - keep:
            if (table, stale) not in self._registered:
                continue
            await self.session.execute(delete(cast(Any, model)).where(column == stale))
            await self.session.execute(
                delete(DemoRecord).where(
                    DemoRecord.entity_type == table, DemoRecord.entity_id == stale
                )
            )
            self._registered.discard((table, stale))

    async def _register(self, table: str, entity_id: UUID) -> None:
        if (table, entity_id) in self._registered:
            return
        self.session.add(
            DemoRecord(entity_type=table, entity_id=entity_id, dataset=DATASET, created_at=self.now)
        )
        self._registered.add((table, entity_id))

    async def _user(self, key: str, display_name: str, role: Role) -> User:
        user_id = demo_id("user", key)
        user: User = await self._upsert(
            User,
            user_id,
            {
                "email": f"demo.{key}@{EMAIL_DOMAIN}",
                # No password: demo accounts can never be used to sign in.
                "password_hash": None,
                "email_verified": True,
                "status": AccountStatus.ACTIVE,
                "created_at": self.now,
                "updated_at": self.now,
            },
        )
        await self.session.flush()
        existing = set(
            await self.session.scalars(select(UserRole.role).where(UserRole.user_id == user_id))
        )
        if role not in existing:
            self.session.add(UserRole(user_id=user_id, role=role))
        profile = await self.session.scalar(
            select(TravellerProfile).where(TravellerProfile.user_id == user_id)
        )
        if profile is None:
            self.session.add(TravellerProfile(user_id=user_id, display_name=display_name))
        else:
            profile.display_name = display_name
        return user

    # --------------------------------------------------------------- seeds

    async def _categories(self) -> dict[str, UUID]:
        result: dict[str, UUID] = {}
        for item in data.CATEGORIES:
            existing = await self.session.scalar(
                select(PlaceCategory).where(PlaceCategory.slug == item.slug)
            )
            entity_id = demo_id("place_category", item.slug)
            if existing is not None and existing.id != entity_id:
                # A real category with this slug already exists: reuse it, never modify it.
                result[item.slug] = existing.id
                continue
            await self._upsert(
                PlaceCategory, entity_id, {"name": item.name, "slug": item.slug, "icon": item.icon}
            )
            result[item.slug] = entity_id
        await self.session.flush()
        return result

    async def _cities(self) -> dict[str, UUID]:
        media = wikimedia()
        result: dict[str, UUID] = {}
        for item in data.CITIES:
            source = media[item.wikipedia_title]
            slug = f"demo-{item.key}"
            entity_id = demo_id("city", item.key)
            await self._upsert(
                City,
                entity_id,
                {
                    "name": item.name,
                    "country_code": item.country_code,
                    "slug": slug,
                    "location": point(source["latitude"], source["longitude"]),
                },
            )
            result[item.key] = entity_id
        await self.session.flush()
        return result

    async def _destinations(self) -> dict[str, UUID]:
        media = wikimedia()
        cities = {item.key: item for item in data.CITIES}
        attractions = {item.key: item for item in data.ATTRACTIONS}
        result: dict[str, UUID] = {}
        for item in data.DESTINATIONS:
            center = media[cities[item.center_city].wikipedia_title]
            entity_id = demo_id("destination", item.key)
            await self._upsert(
                Destination,
                entity_id,
                {
                    "name": item.name,
                    "slug": f"demo-{item.key}",
                    "country_code": item.country_code,
                    "center": point(center["latitude"], center["longitude"]),
                    "bounds": box(*item.bounds),
                    "summary": item.summary,
                    "published": True,
                },
            )
            await self.session.flush()
            for order, knowledge in enumerate(item.knowledge):
                await self._upsert(
                    DestinationKnowledge,
                    demo_id("knowledge", f"{item.key}:{knowledge.topic}"),
                    {
                        "destination_id": entity_id,
                        "topic": knowledge.topic,
                        "title": knowledge.title,
                        "content": knowledge.content,
                        "sources_json": json.dumps(
                            [{"title": s.title, "url": s.url} for s in knowledge.sources]
                        ),
                        "verification_status": data.VERIFICATION_UNVERIFIED,
                        "sort_order": order,
                        "updated_at": self.now,
                    },
                )
            keep: set[UUID] = set()
            order = 0
            for key in item.cover_attractions:
                attraction = attractions[key]
                image = media[attraction.wikipedia_title]["image"]
                media_id = demo_id("destination_media", f"{item.key}:{key}")
                await self._upsert(
                    DestinationMedia,
                    media_id,
                    {
                        "destination_id": entity_id,
                        "media_type": "image",
                        "url": image["image_url"],
                        "alt_text": f"{attraction.name}, {attraction.town}"[:240],
                        "attribution_text": image_attribution(image),
                        "attribution_url": image["file_page"],
                        "sort_order": order,
                    },
                )
                keep.add(media_id)
                order += 1
            # The centre city's own article photos and clips (e.g. London timelapses).
            city = cities[item.center_city]
            city_media = media[city.wikipedia_title]
            for index, photo in enumerate(city_media.get("gallery", [])[:3]):
                media_id = demo_id("destination_media", f"{item.key}:city-photo:{index}")
                await self._upsert(
                    DestinationMedia,
                    media_id,
                    {
                        "destination_id": entity_id,
                        "media_type": "image",
                        "url": photo["image_url"],
                        "alt_text": (photo.get("caption") or city.name)[:240],
                        "attribution_text": image_attribution(photo),
                        "attribution_url": photo["file_page"],
                        "sort_order": order,
                    },
                )
                keep.add(media_id)
                order += 1
            for index, video in enumerate(city_media.get("videos", [])):
                media_id = demo_id("destination_media", f"{item.key}:city-video:{index}")
                await self._upsert(
                    DestinationMedia,
                    media_id,
                    {
                        "destination_id": entity_id,
                        **video_values(video),
                        "alt_text": (video.get("title") or city.name)[:240],
                        "sort_order": order,
                    },
                )
                keep.add(media_id)
                order += 1
            await self.session.flush()
            await self._prune(DestinationMedia, DestinationMedia.destination_id, entity_id, keep)
            result[item.key] = entity_id
        await self.session.flush()
        return result

    async def _attractions(
        self, destinations: dict[str, UUID], categories: dict[str, UUID], curator: User
    ) -> dict[str, UUID]:
        media = wikimedia()
        countries = {item.key: item.country for item in data.DESTINATIONS}
        regions = {item.key: item.name for item in data.DESTINATIONS}
        result: dict[str, UUID] = {}
        for item in data.ATTRACTIONS:
            source = media[item.wikipedia_title]
            entity_id = demo_id("place", item.key)
            region = regions[item.destination]
            locality = item.town if item.town == region else f"{item.town}, {region}"
            await self._upsert(
                Place,
                entity_id,
                {
                    "destination_id": destinations[item.destination],
                    "category_id": categories[item.category],
                    "name": item.name,
                    "slug": f"demo-{item.key}",
                    "coordinates": point(source["latitude"], source["longitude"]),
                    # Town-level address only; no street address is invented.
                    "address": f"{locality}, {countries[item.destination]}",
                    "description": item.description,
                    "website": source["page_url"],
                    "opening_hours_json": "{}",
                    "hidden_gem": item.hidden_gem_reason is not None,
                    "hidden_gem_reason": item.hidden_gem_reason,
                    "curation_state": "published",
                    "created_by": curator.id,
                    "created_at": self.now,
                    "updated_at": self.now,
                },
            )
            image = source.get("image")
            if image:
                await self._upsert(
                    PlaceMedia,
                    demo_id("place_media", item.key),
                    {
                        "place_id": entity_id,
                        "media_type": "image",
                        "url": image["image_url"],
                        "attribution_text": image_attribution(image),
                        "attribution_url": image["file_page"],
                        "sort_order": 0,
                    },
                )
            keep = {demo_id("place_media", item.key)} if image else set()
            # Further article photos, then short clips, after the lead image.
            for index, photo in enumerate(source.get("gallery", []), start=1):
                media_id = demo_id("place_media", f"{item.key}:photo:{index}")
                await self._upsert(
                    PlaceMedia,
                    media_id,
                    {
                        "place_id": entity_id,
                        "media_type": "image",
                        "url": photo["image_url"],
                        "caption": photo.get("caption"),
                        "attribution_text": image_attribution(photo),
                        "attribution_url": photo["file_page"],
                        "sort_order": index,
                    },
                )
                keep.add(media_id)
            for index, video in enumerate(source.get("videos", [])):
                media_id = demo_id("place_media", f"{item.key}:video:{index}")
                await self._upsert(
                    PlaceMedia,
                    media_id,
                    {
                        "place_id": entity_id,
                        **video_values(video),
                        "caption": video["title"][:300] if video.get("title") else None,
                        "sort_order": 100 + index,
                    },
                )
                keep.add(media_id)
            await self.session.flush()
            await self._prune(PlaceMedia, PlaceMedia.place_id, entity_id, keep)
            result[item.key] = entity_id
        await self.session.flush()
        return result

    async def _guides(self, cities: dict[str, UUID]) -> dict[str, UUID]:
        result: dict[str, UUID] = {}
        for item in data.GUIDES:
            user = await self._user(f"guide.{item.key}", item.name, Role.GUIDE)
            entity_id = demo_id("guide", item.key)
            await self._upsert(
                GuideProfile,
                entity_id,
                {
                    "user_id": user.id,
                    "bio": item.bio,
                    "profile_photo_key": None,
                    "languages": json.dumps(list(item.languages)),
                    "specialities": json.dumps(list(item.specialities)),
                    "experience_years": item.experience_years,
                    "hourly_price": Decimal(item.hourly_price),
                    "currency": item.currency,
                    "hourly_instant_confirmation": False,
                    "verification_state": VerificationState.APPROVED,
                    "submitted_at": None,
                    "approved_at": self.now,
                    "created_at": self.now,
                    "updated_at": self.now,
                },
            )
            await self.session.flush()
            link = await self.session.get(GuideCity, (entity_id, cities[item.city]))
            if link is None:
                self.session.add(GuideCity(guide_id=entity_id, city_id=cities[item.city]))
            result[item.key] = entity_id
        await self.session.flush()
        return result

    async def _stays(self, destinations: dict[str, UUID], cities: dict[str, UUID]) -> None:
        media = wikimedia()
        city_seeds = {item.key: item for item in data.CITIES}
        attractions = {item.key: item for item in data.ATTRACTIONS}
        countries = {item.key: item.country_code for item in data.DESTINATIONS}
        categories = {
            row.slug: row.id for row in await self.session.scalars(select(AccommodationCategory))
        }
        for item in data.STAYS:
            owner_user = await self._user(f"owner.{item.key}", f"{item.name} host", Role.TRAVELLER)
            owner_id = demo_id("owner", item.key)
            await self._upsert(
                PropertyOwnerProfile,
                owner_id,
                {
                    "user_id": owner_user.id,
                    "legal_name": "Demo owner (fictional)",
                    "business_name": item.name,
                    "phone": "not-provided",
                    "tax_identifier": None,
                    "verification_state": OwnerVerificationState.APPROVED,
                    "submitted_at": None,
                    "reviewed_at": self.now,
                    "created_at": self.now,
                    "updated_at": self.now,
                },
            )
            await self.session.flush()
            city = media[city_seeds[item.city].wikipedia_title]
            if item.category not in categories:
                raise DemoSeedError(f"Unknown accommodation category {item.category}")
            entity_id = demo_id("property", item.key)
            await self._upsert(
                Property,
                entity_id,
                {
                    "owner_id": owner_id,
                    "destination_id": destinations[item.destination],
                    "category_id": categories[item.category],
                    "name": item.name,
                    "slug": f"demo-{item.key}",
                    "description": item.description,
                    "address_line1": "Fictional demo property — no real address",
                    "address_line2": None,
                    "locality": city_seeds[item.city].name,
                    "region": item.region,
                    "postal_code": "N/A",
                    "country_code": countries[item.destination],
                    # Town-centre point: the property is fictional, so it has no exact location.
                    "coordinates": point(city["latitude"], city["longitude"]),
                    "timezone": item.timezone,
                    "state": PropertyState.PUBLISHED,
                    "amenities_json": json.dumps(list(item.amenities)),
                    "policies": "Demo listing. Not bookable.",
                    "house_rules": "",
                    "cancellation_policy": "Not applicable — demo listing.",
                    "owner_confirmation_required": True,
                    "minimum_stay": 1,
                    "maximum_stay": 30,
                    "check_in_from": time(14, 0),
                    "check_in_until": time(22, 0),
                    "check_out_until": time(11, 0),
                    # No reviews exist, so no rating is claimed.
                    "rating": Decimal("0"),
                    "created_at": self.now,
                    "updated_at": self.now,
                },
            )
            await self.session.flush()
            attraction = attractions[item.illustrative_image_from]
            image = media[attraction.wikipedia_title]["image"]
            await self._upsert(
                PropertyMedia,
                demo_id("property_media", item.key),
                {
                    "property_id": entity_id,
                    "media_type": "image",
                    "url": image["image_url"],
                    "alt_text": (
                        f"Illustrative photo of {attraction.name}, {attraction.town} — "
                        "not this property"
                    )[:240],
                    "attribution": image_attribution(image),
                    "sort_order": 0,
                },
            )
        # Intentionally no inventory units or pricing: demo stays cannot be booked.
        await self.session.flush()

    async def _experiences(
        self, guides: dict[str, UUID], destinations: dict[str, UUID], places: dict[str, UUID]
    ) -> None:
        guide_seeds = {item.key: item for item in data.GUIDES}
        for item in data.EXPERIENCES:
            guide = guide_seeds[item.guide]
            entity_id = demo_id("experience", item.key)
            await self._upsert(
                Experience,
                entity_id,
                {
                    "guide_id": guides[item.guide],
                    "destination_id": destinations[item.destination],
                    "type": item.type,
                    "state": PublicationState.PUBLISHED,
                    "title": item.title,
                    "summary": item.summary,
                    "description": item.description,
                    "duration_minutes": item.duration_minutes,
                    "capacity": 6,
                    "languages_json": json.dumps(list(guide.languages)),
                    "specialities_json": json.dumps(list(item.specialities)),
                    "inclusions_json": json.dumps([]),
                    "exclusions_json": json.dumps([]),
                    "meeting_point": f"{item.meeting_area} (demo — no meeting point arranged)",
                    "remote": False,
                    "instant_confirmation": False,
                    "base_price": Decimal(item.base_price),
                    "currency": item.currency,
                    "cancellation_policy": "Not applicable — demo listing.",
                    "rating": Decimal("0"),
                    "rating_count": 0,
                    "published_at": self.now,
                    "created_at": self.now,
                    "updated_at": self.now,
                },
            )
        # experience_media has no attribution column, so licensed Commons images are not
        # attached to experiences (clients show the related place's attributed image).
        # No availability rules are created, so demo experiences have no bookable slots.
        await self.session.flush()
