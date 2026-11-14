"""Add provider-neutral AI travel assistant.

Revision ID: 0010
Revises: 0009
"""

from collections.abc import Sequence

from alembic import op

from localmate.db.base import Base

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "ai_conversations",
    "ai_messages",
    "ai_itineraries",
    "ai_feedback",
    "ai_actions",
    "ai_usage_events",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
