from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class TravellerProfile(Base):
    __tablename__ = "traveller_profiles"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    bio: Mapped[str | None] = mapped_column(Text)
    home_city: Mapped[str | None] = mapped_column(String(120))
    languages: Mapped[str] = mapped_column(Text, default="[]")
    interests: Mapped[str] = mapped_column(Text, default="[]")
    travel_style: Mapped[str | None] = mapped_column(String(80))
    accessibility_needs: Mapped[str | None] = mapped_column(Text)


class GuideApplicationProfile(Base):
    __tablename__ = "guide_application_profiles"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    legal_name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(120))
    languages: Mapped[str] = mapped_column(Text, default="[]")
    expertise: Mapped[str] = mapped_column(Text, default="[]")
    biography: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), default="draft")
