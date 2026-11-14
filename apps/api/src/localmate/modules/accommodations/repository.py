# ruff: noqa: E501
from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.modules.accommodations.models import (
    AccommodationCategory,
    InventoryUnit,
    Property,
    PropertyOwnerProfile,
    PropertyState,
)
from localmate.modules.accommodations.schemas import PropertySearch


class AccommodationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def owner_for_user(
        self, user_id: UUID, lock: bool = False
    ) -> PropertyOwnerProfile | None:
        statement = select(PropertyOwnerProfile).where(PropertyOwnerProfile.user_id == user_id)
        if lock:
            statement = statement.with_for_update()
        return await self.session.scalar(statement)

    async def owned_property(
        self, property_id: UUID, user_id: UUID, lock: bool = False
    ) -> Property | None:
        statement = (
            select(Property)
            .join(PropertyOwnerProfile)
            .where(Property.id == property_id, PropertyOwnerProfile.user_id == user_id)
        )
        if lock:
            statement = statement.with_for_update()
        return await self.session.scalar(statement)

    async def category(self, slug: str) -> AccommodationCategory | None:
        return await self.session.scalar(
            select(AccommodationCategory).where(
                AccommodationCategory.slug == slug, AccommodationCategory.active.is_(True)
            )
        )

    async def inventory(self, inventory_id: UUID, lock: bool = False) -> InventoryUnit | None:
        statement = select(InventoryUnit).where(
            InventoryUnit.id == inventory_id, InventoryUnit.active.is_(True)
        )
        if lock:
            statement = statement.with_for_update()
        return await self.session.scalar(statement)

    def search_statement(self, query: PropertySearch) -> Select[tuple[Property, str]]:
        statement = (
            select(Property, AccommodationCategory.slug)
            .join(AccommodationCategory)
            .where(Property.state == PropertyState.PUBLISHED)
        )
        if query.q:
            like = f"%{query.q}%"
            statement = statement.where(
                or_(
                    Property.name.ilike(like),
                    Property.description.ilike(like),
                    Property.locality.ilike(like),
                )
            )
        if query.categories:
            statement = statement.where(AccommodationCategory.slug.in_(query.categories))
        if query.min_rating is not None:
            statement = statement.where(Property.rating >= query.min_rating)
        if query.latitude is not None and query.radius_meters:
            point = func.ST_SetSRID(func.ST_MakePoint(query.longitude, query.latitude), 4326)
            statement = statement.where(
                func.ST_DWithin(Property.coordinates, point, query.radius_meters)
            )
        return statement
