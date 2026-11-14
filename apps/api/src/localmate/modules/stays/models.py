from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from geoalchemy2 import Geography
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class AccommodationType(StrEnum):
    HOTEL = "hotel"
    HOSTEL = "hostel"
    HOMESTAY = "homestay"
    GUEST_HOUSE = "guest_house"
    RESORT = "resort"
    APARTMENT = "apartment"
    CAMPSITE_GLAMPING = "campsite_glamping"


class Stay(Base):
    __tablename__ = "stays"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 0 AND 5", name="ck_stay_rating"),
        CheckConstraint("price_from >= 0", name="ck_stay_price"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    destination_id: Mapped[UUID] = mapped_column(
        ForeignKey("destinations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200), index=True)
    slug: Mapped[str] = mapped_column(String(240), unique=True, index=True)
    accommodation_type: Mapped[AccommodationType] = mapped_column(String(32), index=True)
    coordinates: Mapped[object] = mapped_column(Geography("POINT", srid=4326))
    address: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    amenities_json: Mapped[str] = mapped_column(Text, default="[]")
    price_from: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), index=True)
    currency: Mapped[str | None] = mapped_column(String(3))
    rating: Mapped[Decimal] = mapped_column(Numeric(3, 2), default=0, index=True)
    published: Mapped[bool] = mapped_column(default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StayWishlist(Base):
    __tablename__ = "stay_wishlists"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class WishlistedStay(Base):
    __tablename__ = "wishlisted_stays"
    __table_args__ = (
        CheckConstraint(
            "(stay_id IS NOT NULL AND provider IS NULL AND provider_stay_id IS NULL) OR "
            "(stay_id IS NULL AND provider IS NOT NULL AND provider_stay_id IS NOT NULL)",
            name="ck_wishlisted_stay_reference",
        ),
        UniqueConstraint("wishlist_id", "stay_id", name="uq_wishlisted_local_stay"),
        UniqueConstraint(
            "wishlist_id", "provider", "provider_stay_id", name="uq_wishlisted_provider_stay"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    wishlist_id: Mapped[UUID] = mapped_column(
        ForeignKey("stay_wishlists.id", ondelete="CASCADE"), index=True
    )
    stay_id: Mapped[UUID | None] = mapped_column(ForeignKey("stays.id", ondelete="CASCADE"))
    provider: Mapped[str | None] = mapped_column(String(40))
    provider_stay_id: Mapped[str | None] = mapped_column(String(500))
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
