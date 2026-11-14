"""Add transactional stay booking holds, quotes, lifecycle and external references."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from localmate.db.base import Base

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "stay_booking_quotes",
    "stay_inventory_holds",
    "stay_bookings",
    "stay_booking_status_history",
    "stay_booking_commands",
    "stay_booking_refunds",
    "stay_affiliate_clicks",
    "stay_provider_booking_references",
)


def upgrade() -> None:
    op.add_column(
        "properties",
        sa.Column(
            "owner_confirmation_required", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
    op.drop_column("properties", "owner_confirmation_required")
