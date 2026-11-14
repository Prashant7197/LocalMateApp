"""Add instant and scheduled consultations.

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

from alembic import op

from localmate.db.base import Base

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "guide_consultation_presence",
    "consultation_requests",
    "consultations",
    "consultation_participant_events",
    "consultation_ratings",
    "consultation_abuse_reports",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
