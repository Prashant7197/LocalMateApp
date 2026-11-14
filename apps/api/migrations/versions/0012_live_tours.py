"""Add private live tour execution.

Revision ID: 0012
Revises: 0011
"""

from collections.abc import Sequence

from alembic import op

from localmate.db.base import Base

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "location_sessions",
    "location_updates",
    "trusted_contact_shares",
    "location_access_audits",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
