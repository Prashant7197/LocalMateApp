"""Add platform administration and analytics. Revision ID: 0015. Revises: 0014."""

from collections.abc import Sequence

from alembic import op

from localmate.db.base import Base

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
TABLES = (
    "admin_grants",
    "admin_step_up_sessions",
    "feature_flags",
    "destination_availability",
    "admin_audit_events",
    "analytics_events",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
