"""Add provider-neutral destinations, places, search, and saved collections."""

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "destinations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("slug", sa.String(180), nullable=False, unique=True),
        sa.Column("country_code", sa.String(2), nullable=False),
        sa.Column("center", Geography("POINT", srid=4326), nullable=False),
        sa.Column("bounds", Geography("POLYGON", srid=4326)),
        sa.Column("summary", sa.Text()),
        sa.Column("published", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_destinations_slug", "destinations", ["slug"], unique=True)
    op.create_index("ix_destinations_country_code", "destinations", ["country_code"])
    op.create_index("ix_destinations_published", "destinations", ["published"])
    op.create_index("ix_destinations_center", "destinations", ["center"], postgresql_using="gist")
    op.create_index("ix_destinations_bounds", "destinations", ["bounds"], postgresql_using="gist")
    op.create_table(
        "place_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False, unique=True),
        sa.Column("icon", sa.String(80)),
    )
    op.create_index("ix_place_categories_slug", "place_categories", ["slug"], unique=True)
    op.create_table(
        "places",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "destination_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("destinations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("place_categories.id"),
            nullable=False,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("slug", sa.String(240), nullable=False, unique=True),
        sa.Column("coordinates", Geography("POINT", srid=4326), nullable=False),
        sa.Column("address", sa.Text()),
        sa.Column("description", sa.Text()),
        sa.Column("phone", sa.String(40)),
        sa.Column("website", sa.String(500)),
        sa.Column("opening_hours_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("hidden_gem", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("hidden_gem_reason", sa.Text()),
        sa.Column("curation_state", sa.String(20), nullable=False, server_default="draft"),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "NOT hidden_gem OR hidden_gem_reason IS NOT NULL", name="hidden_gem_reason_required"
        ),
    )
    for column in ["destination_id", "category_id", "name", "slug", "hidden_gem", "curation_state"]:
        op.create_index(f"ix_places_{column}", "places", [column], unique=column == "slug")
    op.create_index("ix_places_coordinates", "places", ["coordinates"], postgresql_using="gist")
    op.execute(
        "CREATE INDEX ix_places_text_search ON places USING gin (to_tsvector('simple', coalesce(name,'') || ' ' || coalesce(description,'')))"
    )
    op.create_table(
        "place_media",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "place_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("places.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("media_type", sa.String(30), nullable=False),
        sa.Column("url", sa.String(1000), nullable=False),
        sa.Column("attribution_text", sa.String(500)),
        sa.Column("attribution_url", sa.String(1000)),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_place_media_place_id", "place_media", ["place_id"])
    op.create_table(
        "provider_place_references",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("provider_place_id", sa.String(500), nullable=False),
        sa.Column(
            "place_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("places.id", ondelete="SET NULL"),
        ),
        sa.Column("refreshed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", "provider_place_id"),
    )
    op.create_table(
        "place_collections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_place_collections_user_id", "place_collections", ["user_id"])
    op.create_table(
        "saved_places",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "collection_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("place_collections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "place_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("places.id", ondelete="CASCADE"),
        ),
        sa.Column("provider", sa.String(30)),
        sa.Column("provider_place_id", sa.String(500)),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(place_id IS NOT NULL AND provider IS NULL AND provider_place_id IS NULL) OR (place_id IS NULL AND provider IS NOT NULL AND provider_place_id IS NOT NULL)",
            name="saved_place_reference",
        ),
        sa.UniqueConstraint("collection_id", "place_id", name="uq_saved_local_place"),
        sa.UniqueConstraint(
            "collection_id", "provider", "provider_place_id", name="uq_saved_provider_place"
        ),
    )
    op.create_index("ix_saved_places_collection_id", "saved_places", ["collection_id"])


def downgrade() -> None:
    for table in [
        "saved_places",
        "place_collections",
        "provider_place_references",
        "place_media",
        "places",
        "place_categories",
        "destinations",
    ]:
        op.drop_table(table)
