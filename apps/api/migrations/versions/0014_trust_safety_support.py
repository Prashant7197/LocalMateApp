"""Add trust, safety and support workflows.

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

from alembic import op

from localmate.db.base import Base

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "safety_trusted_contacts",
    "safety_cases",
    "safety_check_ins",
    "safety_evidence",
    "safety_case_notes",
    "safety_audit_events",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
