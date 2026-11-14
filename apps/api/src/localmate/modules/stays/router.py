from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.modules.stays.models import StayWishlist, WishlistedStay
from localmate.modules.stays.schemas import (
    SavedStayResponse,
    SaveStayRequest,
    WishlistCreate,
    WishlistResponse,
)

router = APIRouter(prefix="/stay-wishlists", tags=["Stay wishlists"])


@router.post("", response_model=WishlistResponse)
async def create_wishlist(
    body: WishlistCreate, user: CurrentUser, session: DbSession
) -> WishlistResponse:
    value = StayWishlist(user_id=user.id, name=body.name, created_at=datetime.now(UTC))
    session.add(value)
    await session.flush()
    return WishlistResponse.model_validate(value, from_attributes=True)


@router.get("", response_model=list[WishlistResponse])
async def list_wishlists(user: CurrentUser, session: DbSession) -> list[WishlistResponse]:
    values = await session.scalars(select(StayWishlist).where(StayWishlist.user_id == user.id))
    return [WishlistResponse.model_validate(value, from_attributes=True) for value in values]


@router.post("/{wishlist_id}/stays", response_model=SavedStayResponse)
async def save_stay(
    wishlist_id: UUID, body: SaveStayRequest, user: CurrentUser, session: DbSession
) -> SavedStayResponse:
    owned = await session.scalar(
        select(StayWishlist.id).where(
            StayWishlist.id == wishlist_id, StayWishlist.user_id == user.id
        )
    )
    if not owned:
        raise HTTPException(status_code=404, detail="Wishlist not found")
    value = WishlistedStay(
        wishlist_id=wishlist_id,
        stay_id=body.stay_id,
        provider=body.provider,
        provider_stay_id=body.provider_stay_id,
        saved_at=datetime.now(UTC),
    )
    session.add(value)
    await session.flush()
    return SavedStayResponse.model_validate(value, from_attributes=True)
