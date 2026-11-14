import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.modules.availability.service import AvailabilityService
from localmate.modules.experiences.models import Experience, PublicationState
from localmate.modules.guides.models import GuideProfile, VerificationState
from localmate.modules.places.models import Place


@dataclass(frozen=True)
class RetrievedSource:
    source_type: str
    source_id: UUID
    title: str
    description: str
    opening_hours: str
    duration_minutes: int
    estimated_cost_minor: int
    currency: str
    available: bool
    guide_id: UUID | None = None


class AIRetrieval:
    """Read-only access to explicitly allow-listed, verified marketplace records."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def sources(
        self,
        destination_id: UUID,
        day: date,
        interests: list[str],
        currency: str,
        limit: int = 24,
    ) -> list[RetrievedSource]:
        places = list(
            await self.session.scalars(
                select(Place)
                .where(
                    Place.destination_id == destination_id,
                    Place.curation_state == "published",
                )
                .order_by(Place.hidden_gem.desc(), Place.name)
                .limit(limit)
            )
        )
        experiences = list(
            await self.session.scalars(
                select(Experience)
                .join(GuideProfile, GuideProfile.id == Experience.guide_id)
                .where(
                    Experience.destination_id == destination_id,
                    Experience.state == PublicationState.PUBLISHED,
                    Experience.currency == currency,
                    GuideProfile.verification_state == VerificationState.APPROVED,
                )
                .order_by(Experience.rating.desc())
                .limit(limit)
            )
        )
        needles = {value.casefold() for value in interests}
        result: list[RetrievedSource] = []
        for place in places:
            text = f"{place.name} {place.description or ''}".casefold()
            if (
                needles
                and not any(value in text for value in needles)
                and len(result) >= limit // 2
            ):
                continue
            result.append(
                RetrievedSource(
                    source_type="place",
                    source_id=place.id,
                    title=place.name,
                    description=place.description or "Curated LocalMate place",
                    opening_hours=place.opening_hours_json,
                    duration_minutes=90,
                    estimated_cost_minor=0,
                    currency="XXX",
                    available=True,
                )
            )
        availability = AvailabilityService(self.session)
        for experience in experiences:
            slots = await availability.slots(experience.guide_id, day, experience.duration_minutes)
            if not slots:
                continue
            result.append(
                RetrievedSource(
                    source_type="experience",
                    source_id=experience.id,
                    title=experience.title,
                    description=experience.summary,
                    opening_hours=json.dumps(
                        {
                            "available_start_times": [
                                slot.starts_at.isoformat() for slot in slots[:5]
                            ]
                        }
                    ),
                    duration_minutes=experience.duration_minutes,
                    estimated_cost_minor=self._minor(experience.base_price),
                    currency=experience.currency,
                    available=True,
                    guide_id=experience.guide_id,
                )
            )
        guide_ids = {item.guide_id for item in result if item.guide_id}
        if guide_ids:
            guides = list(
                await self.session.scalars(
                    select(GuideProfile).where(
                        GuideProfile.id.in_(guide_ids),
                        GuideProfile.verification_state == VerificationState.APPROVED,
                    )
                )
            )
            result.extend(
                RetrievedSource(
                    source_type="guide",
                    source_id=guide.id,
                    title=f"Verified local guide {guide.id}",
                    description=guide.bio,
                    opening_hours="Available through cited experience slots",
                    duration_minutes=60,
                    estimated_cost_minor=0,
                    currency=guide.currency or "XXX",
                    available=True,
                    guide_id=guide.id,
                )
                for guide in guides
            )
        return result[:limit]

    @staticmethod
    def _minor(value: Decimal) -> int:
        return int(value * 100)
