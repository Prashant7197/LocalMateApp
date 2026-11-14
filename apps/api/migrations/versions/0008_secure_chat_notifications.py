"""Add secure chat, moderation and notification delivery.

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

from alembic import op

from localmate.db.base import Base

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
TABLES = (
    "conversations",
    "conversation_members",
    "messages",
    "message_attachments",
    "message_receipts",
    "user_blocks",
    "message_reports",
    "notification_preferences",
    "push_devices",
    "notification_deliveries",
    "notification_dead_letters",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
