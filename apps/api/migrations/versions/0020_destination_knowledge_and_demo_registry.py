"""Destination knowledge, destination media, and the demo-data registry.

* destination_knowledge — structured, sourced travel information per destination
  (overview, culture, transport, tips, …) used by destination pages and the
  AI assistant's retrieval.
* destination_media — cover/gallery images for destinations (URLs + attribution,
  never image bytes).
* demo_records — registry of every row created by the development demo seeder,
  so demo data can be identified and removed without touching real records.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "destination_knowledge",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "destination_id",
            sa.Uuid(),
            sa.ForeignKey("destinations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("topic", sa.String(40), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sources_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("verification_status", sa.String(30), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "verification_status IN ('unverified', 'editorially_reviewed', 'verified')",
            name="ck_destination_knowledge_verification",
        ),
    )
    op.create_index(
        "ix_destination_knowledge_destination_topic",
        "destination_knowledge",
        ["destination_id", "topic"],
    )
    op.create_table(
        "destination_media",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "destination_id",
            sa.Uuid(),
            sa.ForeignKey("destinations.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("url", sa.String(1000), nullable=False),
        sa.Column("alt_text", sa.String(240), nullable=False),
        sa.Column("attribution_text", sa.String(500)),
        sa.Column("attribution_url", sa.String(1000)),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "demo_records",
        sa.Column("entity_type", sa.String(60), primary_key=True),
        sa.Column("entity_id", sa.Uuid(), primary_key=True),
        sa.Column("dataset", sa.String(60), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_demo_records_entity_id", "demo_records", ["entity_id"])


def downgrade() -> None:
    op.drop_index("ix_demo_records_entity_id", table_name="demo_records")
    op.drop_table("demo_records")
    op.drop_table("destination_media")
    op.drop_index("ix_destination_knowledge_destination_topic", table_name="destination_knowledge")
    op.drop_table("destination_knowledge")
