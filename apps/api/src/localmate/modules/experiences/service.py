import json
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from localmate.modules.availability.models import AvailabilityException, WeeklyAvailabilityRule
from localmate.modules.availability.service import AvailabilityService
from localmate.modules.experiences.models import Experience, ExperienceMedia, PublicationState
from localmate.modules.experiences.schemas import (
    ExperienceResponse,
    ExperienceSearchResponse,
    ExperienceWrite,
    MediaInput,
)
from localmate.modules.guides.models import GuideProfile, VerificationState


class ExperienceError(ValueError):
    pass


class ExperienceService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def guide_for_user(self, user_id: UUID) -> GuideProfile:
        guide = await self.session.scalar(
            select(GuideProfile).where(GuideProfile.user_id == user_id)
        )
        if guide is None:
            raise ExperienceError("Guide profile required")
        return guide

    async def create(self, user_id: UUID, body: ExperienceWrite) -> ExperienceResponse:
        guide = await self.guide_for_user(user_id)
        now = datetime.now(UTC)
        item = Experience(
            guide_id=guide.id,
            state=PublicationState.DRAFT,
            remote=body.type.value == "remote_consultation",
            created_at=now,
            updated_at=now,
            **self._values(body),
        )
        self.session.add(item)
        await self.session.flush()
        await self._replace_media(item.id, body.media)
        return await self.response(item)

    async def update(
        self, user_id: UUID, experience_id: UUID, body: ExperienceWrite
    ) -> ExperienceResponse:
        guide = await self.guide_for_user(user_id)
        item = await self._owned(experience_id, guide.id)
        for key, value in self._values(body).items():
            setattr(item, key, value)
        item.remote = body.type.value == "remote_consultation"
        item.state = PublicationState.DRAFT
        item.published_at = None
        item.updated_at = datetime.now(UTC)
        await self._replace_media(item.id, body.media)
        return await self.response(item)

    async def publish(self, user_id: UUID, experience_id: UUID) -> Experience:
        guide = await self.guide_for_user(user_id)
        if guide.verification_state != VerificationState.APPROVED:
            raise ExperienceError("Only approved guides may publish experiences")
        item = await self._owned(experience_id, guide.id)
        availability = await AvailabilityService(self.session).get(guide.id)
        if not availability.weekly_rules and not any(
            x.kind.value == "available" for x in availability.exceptions
        ):
            raise ExperienceError("Configure availability before publishing")
        item.state = PublicationState.PUBLISHED
        item.published_at = datetime.now(UTC)
        item.updated_at = item.published_at
        await self.session.flush()
        return item

    async def list_mine(self, user_id: UUID) -> list[ExperienceResponse]:
        guide = await self.guide_for_user(user_id)
        items = list(
            await self.session.scalars(
                select(Experience)
                .where(Experience.guide_id == guide.id)
                .order_by(Experience.updated_at.desc())
            )
        )
        return [await self.response(item) for item in items]

    async def public(self, experience_id: UUID) -> ExperienceResponse:
        item = await self.session.scalar(
            select(Experience).where(
                Experience.id == experience_id, Experience.state == PublicationState.PUBLISHED
            )
        )
        if item is None:
            raise ExperienceError("Experience not found")
        return await self.response(item)

    async def search(
        self,
        *,
        destination_id: UUID | None = None,
        day: date | None = None,
        language: str | None = None,
        speciality: str | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        min_rating: Decimal | None = None,
        available: bool | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> ExperienceSearchResponse:
        statement = select(Experience).where(Experience.state == PublicationState.PUBLISHED)
        filters = []
        if destination_id:
            filters.append(Experience.destination_id == destination_id)
        if language:
            filters.append(Experience.languages_json.ilike(f'%"{language.lower()}"%'))
        if speciality:
            filters.append(Experience.specialities_json.ilike(f'%"{speciality.lower()}"%'))
        if min_price is not None:
            filters.append(Experience.base_price >= min_price)
        if max_price is not None:
            filters.append(Experience.base_price <= max_price)
        if min_rating is not None:
            filters.append(Experience.rating >= min_rating)
        statement = statement.where(*filters)
        if day and available is not False:
            weekly = aliased(WeeklyAvailabilityRule)
            exception = aliased(AvailabilityException)
            statement = statement.where(
                or_(
                    select(weekly.id)
                    .where(weekly.guide_id == Experience.guide_id, weekly.weekday == day.weekday())
                    .exists(),
                    select(exception.id)
                    .where(
                        exception.guide_id == Experience.guide_id,
                        exception.exception_date == day,
                        exception.kind == "available",
                    )
                    .exists(),
                ),
                ~select(exception.id)
                .where(
                    exception.guide_id == Experience.guide_id,
                    exception.exception_date == day,
                    exception.kind == "unavailable",
                    exception.start_time.is_(None),
                )
                .exists(),
            )
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        items = list(
            await self.session.scalars(
                statement.order_by(Experience.rating.desc(), Experience.published_at.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        if day and available is not False:
            calendar = AvailabilityService(self.session)
            items = [
                item
                for item in items
                if await calendar.slots(item.guide_id, day, item.duration_minutes)
            ]
            total = len(items)
        responses = [await self.response(item) for item in items]
        if day:
            for response in responses:
                response.available_on = day
        return ExperienceSearchResponse(results=responses, total=total)

    async def response(self, item: Experience) -> ExperienceResponse:
        media = list(
            await self.session.scalars(
                select(ExperienceMedia)
                .where(ExperienceMedia.experience_id == item.id)
                .order_by(ExperienceMedia.sort_order)
            )
        )
        return ExperienceResponse(
            id=item.id,
            guide_id=item.guide_id,
            destination_id=item.destination_id,
            type=item.type,
            state=item.state,
            title=item.title,
            summary=item.summary,
            description=item.description,
            duration_minutes=item.duration_minutes,
            capacity=item.capacity,
            languages=json.loads(item.languages_json),
            specialities=json.loads(item.specialities_json),
            inclusions=json.loads(item.inclusions_json),
            exclusions=json.loads(item.exclusions_json),
            meeting_point=item.meeting_point,
            remote=item.remote,
            base_price=item.base_price,
            currency=item.currency,
            cancellation_policy=item.cancellation_policy,
            rating=item.rating,
            rating_count=item.rating_count,
            media=[MediaInput.model_validate(x, from_attributes=True) for x in media],
        )

    async def _owned(self, experience_id: UUID, guide_id: UUID) -> Experience:
        item = await self.session.scalar(
            select(Experience).where(
                Experience.id == experience_id, Experience.guide_id == guide_id
            )
        )
        if item is None:
            raise ExperienceError("Experience not found or not owned by this guide")
        return item

    async def _replace_media(self, experience_id: UUID, media: list[MediaInput]) -> None:
        from sqlalchemy import delete

        await self.session.execute(
            delete(ExperienceMedia).where(ExperienceMedia.experience_id == experience_id)
        )
        self.session.add_all(
            [ExperienceMedia(experience_id=experience_id, **x.model_dump()) for x in media]
        )
        await self.session.flush()

    @staticmethod
    def _values(body: ExperienceWrite) -> dict[str, object]:
        values = body.model_dump(
            exclude={"media", "languages", "specialities", "inclusions", "exclusions"}
        )
        values.update(
            languages_json=json.dumps([x.lower() for x in body.languages]),
            specialities_json=json.dumps([x.lower() for x in body.specialities]),
            inclusions_json=json.dumps(body.inclusions),
            exclusions_json=json.dumps(body.exclusions),
        )
        return values
