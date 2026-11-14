"""Add verified reviews, reputation, and moderation.

Revision ID: 0013
Revises: 0012
"""

from collections.abc import Sequence

from alembic import op

from localmate.db.base import Base

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "reviews",
    "guide_review_responses",
    "review_reports",
    "review_moderation_cases",
    "review_appeals",
    "review_fraud_signals",
    "review_moderation_audits",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
