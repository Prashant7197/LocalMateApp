import json
from typing import cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.modules.identity.models import Role, UserRole
from localmate.modules.profiles.models import GuideApplicationProfile, TravellerProfile
from localmate.modules.profiles.schemas import GuideApplicationUpsert, TravellerProfileUpsert


class ProfileService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def traveller(self, user_id: UUID) -> TravellerProfile | None:
        return cast(
            TravellerProfile | None,
            await self.session.scalar(
                select(TravellerProfile).where(TravellerProfile.user_id == user_id)
            ),
        )

    async def upsert_traveller(
        self, user_id: UUID, data: TravellerProfileUpsert
    ) -> TravellerProfile:
        profile = await self.traveller(user_id)
        if not profile:
            profile = TravellerProfile(user_id=user_id, display_name=data.display_name)
            self.session.add(profile)
        profile.display_name = data.display_name
        profile.bio = data.bio
        profile.home_city = data.home_city
        profile.languages = json.dumps(data.languages)
        profile.interests = json.dumps(data.interests)
        profile.travel_style = data.travel_style
        profile.accessibility_needs = data.accessibility_needs
        await self.session.flush()
        return profile

    async def guide_application(self, user_id: UUID) -> GuideApplicationProfile | None:
        return cast(
            GuideApplicationProfile | None,
            await self.session.scalar(
                select(GuideApplicationProfile).where(GuideApplicationProfile.user_id == user_id)
            ),
        )

    async def upsert_guide_application(
        self, user_id: UUID, data: GuideApplicationUpsert
    ) -> GuideApplicationProfile:
        profile = await self.guide_application(user_id)
        if not profile:
            profile = GuideApplicationProfile(
                user_id=user_id,
                legal_name=data.legal_name,
                city=data.city,
                biography=data.biography,
            )
            self.session.add(profile)
            self.session.add(UserRole(user_id=user_id, role=Role.GUIDE_APPLICANT))
        profile.legal_name = data.legal_name
        profile.city = data.city
        profile.languages = json.dumps(data.languages)
        profile.expertise = json.dumps(data.expertise)
        profile.biography = data.biography
        await self.session.flush()
        return profile
