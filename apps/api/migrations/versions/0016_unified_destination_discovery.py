"""Add curated stays and stay wishlists for unified destination discovery."""

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stays",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("destination_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("destinations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(240), nullable=False, unique=True),
        sa.Column("accommodation_type", sa.String(32), nullable=False),
        sa.Column("coordinates", Geography("POINT", srid=4326), nullable=False),
        sa.Column("address", sa.Text()),
        sa.Column("description", sa.Text()),
        sa.Column("amenities_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("price_from", sa.Numeric(12, 2)),
        sa.Column("currency", sa.String(3)),
        sa.Column("rating", sa.Numeric(3, 2), nullable=False, server_default="0"),
        sa.Column("published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("rating BETWEEN 0 AND 5", name="ck_stay_rating"),
        sa.CheckConstraint("price_from >= 0", name="ck_stay_price"),
    )
    for column in ("destination_id", "name", "slug", "accommodation_type", "price_from", "rating", "published"):
        op.create_index(f"ix_stays_{column}", "stays", [column], unique=column == "slug")
    op.create_index("ix_stays_coordinates", "stays", ["coordinates"], postgresql_using="gist")
    op.execute("CREATE INDEX ix_stays_text_search ON stays USING gin (to_tsvector('simple', coalesce(name,'') || ' ' || coalesce(description,'') || ' ' || coalesce(address,'')))")
    op.create_table(
        "stay_wishlists",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_stay_wishlists_user_id", "stay_wishlists", ["user_id"])
    op.create_table(
        "wishlisted_stays",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("wishlist_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stay_wishlists.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stay_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stays.id", ondelete="CASCADE")),
        sa.Column("provider", sa.String(40)),
        sa.Column("provider_stay_id", sa.String(500)),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("(stay_id IS NOT NULL AND provider IS NULL AND provider_stay_id IS NULL) OR (stay_id IS NULL AND provider IS NOT NULL AND provider_stay_id IS NOT NULL)", name="ck_wishlisted_stay_reference"),
        sa.UniqueConstraint("wishlist_id", "stay_id", name="uq_wishlisted_local_stay"),
        sa.UniqueConstraint("wishlist_id", "provider", "provider_stay_id", name="uq_wishlisted_provider_stay"),
    )
    op.create_index("ix_wishlisted_stays_wishlist_id", "wishlisted_stays", ["wishlist_id"])
    op.execute("CREATE INDEX IF NOT EXISTS ix_destinations_text_search ON destinations USING gin (to_tsvector('simple', coalesce(name,'') || ' ' || coalesce(summary,'')))")


def downgrade() -> None:
    op.drop_index("ix_destinations_text_search", table_name="destinations")
    op.drop_table("wishlisted_stays")
    op.drop_table("stay_wishlists")
    op.drop_table("stays")
