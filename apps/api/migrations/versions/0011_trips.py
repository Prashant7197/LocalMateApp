"""Add collaborative trip planning.

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

from alembic import op

from localmate.db.base import Base

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "trips",
    "trip_participants",
    "trip_days",
    "trip_items",
    "trip_saved_places",
    "trip_versions",
    "trip_share_links",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
