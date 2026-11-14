"""Allow progressive context collection for the unified AI travel assistant."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("ai_conversations", "destination_id", existing_type=sa.Uuid(), nullable=True)
    op.alter_column("ai_conversations", "start_date", existing_type=sa.Date(), nullable=True)
    op.alter_column("ai_conversations", "end_date", existing_type=sa.Date(), nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM ai_conversations WHERE destination_id IS NULL OR start_date IS NULL OR end_date IS NULL")
    op.alter_column("ai_conversations", "end_date", existing_type=sa.Date(), nullable=False)
    op.alter_column("ai_conversations", "start_date", existing_type=sa.Date(), nullable=False)
    op.alter_column("ai_conversations", "destination_id", existing_type=sa.Uuid(), nullable=False)
