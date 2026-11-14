from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from localmate.db.base import Base


class DemoRecord(Base):
    """Registry entry for one row created by the demo seeder.

    The registry is the authority for "is this demo data?": cleanup deletes only
    rows listed here, and APIs use it to label demo records for clients.
    """

    __tablename__ = "demo_records"
    entity_type: Mapped[str] = mapped_column(String(60), primary_key=True)
    entity_id: Mapped[UUID] = mapped_column(primary_key=True)
    dataset: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
