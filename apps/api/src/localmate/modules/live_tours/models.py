from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class LiveTourStatus(StrEnum):
    CONSENT_PENDING = "consent_pending"
    READY = "ready"
    ACTIVE = "active"
    COMPLETED = "completed"
    EXPIRED = "expired"


class ArrivalStatus(StrEnum):
    EN_ROUTE = "en_route"
    ARRIVED = "arrived"
    DELAYED = "delayed"


class LocationSession(Base):
    __tablename__ = "location_sessions"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    booking_id: Mapped[UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[LiveTourStatus] = mapped_column(String(30), index=True)
    meeting_label: Mapped[str] = mapped_column(String(240))
    meeting_latitude: Mapped[float] = mapped_column(Numeric(9, 6))
    meeting_longitude: Mapped[float] = mapped_column(Numeric(9, 6))
    traveller_consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    guide_consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    traveller_arrival: Mapped[ArrivalStatus] = mapped_column(
        String(20), default=ArrivalStatus.EN_ROUTE
    )
    guide_arrival: Mapped[ArrivalStatus] = mapped_column(String(20), default=ArrivalStatus.EN_ROUTE)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LocationUpdate(Base):
    __tablename__ = "location_updates"
    __table_args__ = (
        Index("ix_location_updates_session_actor_time", "session_id", "actor_id", "recorded_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("location_sessions.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    latitude: Mapped[float] = mapped_column(Numeric(9, 6))
    longitude: Mapped[float] = mapped_column(Numeric(9, 6))
    accuracy_metres: Mapped[float | None] = mapped_column(Numeric(8, 2))
    client_recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    background: Mapped[bool] = mapped_column(Boolean, default=False)
    spoofing_indicators: Mapped[str] = mapped_column(Text, default="[]")


class TrustedContactShare(Base):
    __tablename__ = "trusted_contact_shares"
    __table_args__ = (UniqueConstraint("token_hash"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("location_sessions.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    contact_name: Mapped[str] = mapped_column(String(120))
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LocationAccessAudit(Base):
    __tablename__ = "location_access_audits"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("location_sessions.id", ondelete="RESTRICT"), index=True
    )
    actor_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    share_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("trusted_contact_shares.id", ondelete="SET NULL")
    )
    action: Mapped[str] = mapped_column(String(80), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    details: Mapped[str] = mapped_column(Text, default="{}")
