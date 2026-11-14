"""Read-only, provider-neutral tools exposed to the travel assistant."""

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.modules.accommodations.models import InventoryUnit, PricingRule
from localmate.modules.destinations.repository import DestinationRepository, Resolution
from localmate.modules.destinations.schemas import DestinationSummary, Image, KnowledgeItem
from localmate.modules.places.models import Destination


@dataclass(frozen=True)
class ToolRecord:
    kind: str
    id: UUID
    title: str
    description: str
    price_minor: int | None = None
    currency: str | None = None
    rating: str | None = None
    availability: str = "not_checked"
    category: str | None = None
    amenities: tuple[str, ...] = ()
    provider: str = "LocalMate"
    # Presentation details for client cards (all taken from retrieved records).
    subtitle: str | None = None
    image: Image | None = None
    languages: tuple[str, ...] = ()
    specialities: tuple[str, ...] = ()
    destination_slug: str | None = None
    area: str | None = None
    is_demo: bool = False
    extra: dict[str, str] = field(default_factory=dict)


class TravelAssistantTools:
    """Allow-listed query facade. No method in this class writes marketplace records."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = DestinationRepository(session)

    async def resolve(self, text: str) -> Resolution | None:
        return await self.repo.resolve(text)

    async def destination_summary(self, destination_id: UUID) -> DestinationSummary | None:
        row = await self.repo.by_id(destination_id)
        if row is None:
            return None
        return next((d for d in await self.repo.destinations() if d.id == row.id), None)

    async def knowledge(self, destination_id: UUID, topics: Iterable[str]) -> list[KnowledgeItem]:
        wanted = list(topics)
        items = await self.repo.knowledge(destination_id, wanted)
        return sorted(items, key=lambda item: wanted.index(item.topic))

    async def destinations(self, query: str | None, limit: int = 8) -> list[ToolRecord]:
        summaries = await self.repo.destinations()
        if query:
            summaries = [s for s in summaries if query.casefold() in s.name.casefold()]
        return [
            ToolRecord(
                "destination",
                item.id,
                item.name,
                item.summary or "",
                subtitle=item.country,
                image=item.cover,
                destination_slug=item.slug,
                is_demo=item.is_demo,
            )
            for item in summaries[:limit]
        ]

    async def places(
        self, destination_id: UUID, query: str | None, limit: int = 12, area: str | None = None
    ) -> list[ToolRecord]:
        cards = await self.repo.attractions(destination_id, area=area)
        if query:
            needle = query.casefold()
            cards = [
                c
                for c in cards
                if needle in c.name.casefold() or needle in (c.description or "").casefold()
            ]
        return [
            ToolRecord(
                "place",
                c.id,
                c.name,
                c.description or "",
                category=c.category,
                subtitle=c.address,
                image=c.image,
                destination_slug=c.destination.slug,
                area=c.area,
                is_demo=c.is_demo,
            )
            for c in cards[:limit]
        ]

    async def stays(
        self, destination_id: UUID, limit: int = 10, area: str | None = None
    ) -> list[ToolRecord]:
        cards = await self.repo.stays(destination_id, area=area, limit=limit)
        result: list[ToolRecord] = []
        for card in cards:
            price = await self.session.scalar(
                select(PricingRule)
                .join(InventoryUnit, InventoryUnit.id == PricingRule.inventory_unit_id)
                .where(InventoryUnit.property_id == card.id)
                .where(PricingRule.active.is_(True))
                .order_by(PricingRule.amount, PricingRule.priority.desc())
                .limit(1)
            )
            result.append(
                ToolRecord(
                    "stay",
                    card.id,
                    card.name,
                    card.description,
                    self._minor(price.amount) if price else None,
                    price.currency if price else None,
                    card.rating,
                    "not_checked",
                    card.category,
                    tuple(card.amenities),
                    subtitle=f"{card.category} · {card.locality}",
                    image=card.image,
                    destination_slug=card.destination.slug,
                    area=card.locality,
                    is_demo=card.is_demo,
                    extra={"bookable": "true" if card.bookable else "false"},
                )
            )
        return result

    async def experiences(
        self, destination_id: UUID, limit: int = 10, area: str | None = None
    ) -> list[ToolRecord]:
        cards = await self.repo.experiences(destination_id, limit=50)
        records = [
            ToolRecord(
                "experience",
                c.id,
                c.title,
                c.summary,
                self._minor(Decimal(c.base_price)),
                c.currency,
                None,
                subtitle=f"{c.duration_minutes // 60}h{c.duration_minutes % 60:02d} · with "
                f"{c.guide_name or 'a local guide'}",
                languages=tuple(c.languages),
                category=c.type.replace("_", " "),
                destination_slug=c.destination.slug if c.destination else None,
                is_demo=c.is_demo,
                extra={"guide_id": str(c.guide_id)},
            )
            for c in cards
        ]
        if area:
            local = [r for r in records if area.casefold() in r.title.casefold()]
            records = local or records
        return records[:limit]

    async def guides(
        self,
        limit: int = 10,
        destination_id: UUID | None = None,
        languages: Iterable[str] = (),
    ) -> list[ToolRecord]:
        cards = await self.repo.guides(destination_id=destination_id, languages=languages)
        return [
            ToolRecord(
                "guide",
                c.id,
                c.name,
                c.bio,
                self._minor(Decimal(c.hourly_price)) if c.hourly_price is not None else None,
                c.currency,
                c.rating,
                subtitle=", ".join(c.cities) or None,
                languages=tuple(c.languages),
                specialities=tuple(c.specialities),
                destination_slug=c.destinations[0].slug if c.destinations else None,
                is_demo=c.is_demo,
                extra={"experience_years": str(c.experience_years)},
            )
            for c in cards[:limit]
        ]

    async def destination_names(self, limit: int = 3) -> list[str]:
        rows = await self.session.scalars(
            select(Destination.name)
            .where(Destination.published.is_(True))
            .order_by(Destination.name)
            .limit(limit)
        )
        return list(rows)

    @staticmethod
    def source(record: ToolRecord) -> dict[str, object]:
        return {
            "source_type": record.kind,
            "source_id": str(record.id),
            "title": record.title,
            "provider": "LocalMate demo data" if record.is_demo else record.provider,
            "retrieved_at": datetime.now(UTC).isoformat(),
            "real_time": False,
        }

    @staticmethod
    def _minor(value: Decimal) -> int:
        return int(value * 100)


def knowledge_sources(item: KnowledgeItem) -> list[dict[str, str]]:
    return [json.loads(source.model_dump_json()) for source in item.sources]
