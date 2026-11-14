"""Add guide onboarding, geography, private documents, reviews, and immutable audit logs."""

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    state = postgresql.ENUM(
        "DRAFT",
        "SUBMITTED",
        "UNDER_REVIEW",
        "APPROVED",
        "REJECTED",
        "SUSPENDED",
        name="verificationstate",
        create_type=False,
    )
    state.create(op.get_bind())
    op.create_table(
        "guide_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("bio", sa.Text(), nullable=False, server_default=""),
        sa.Column("profile_photo_key", sa.String(500)),
        sa.Column("languages", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("specialities", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("experience_years", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("hourly_price", sa.Numeric(12, 2)),
        sa.Column("currency", sa.String(3)),
        sa.Column("verification_state", state, nullable=False, server_default="DRAFT"),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_guide_profiles_user_id", "guide_profiles", ["user_id"], unique=True)
    op.create_index(
        "ix_guide_profiles_verification_state", "guide_profiles", ["verification_state"]
    )
    op.create_table(
        "cities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("country_code", sa.String(2), nullable=False),
        sa.Column("slug", sa.String(180), nullable=False, unique=True),
        sa.Column("location", Geography("POINT", srid=4326), nullable=False),
    )
    op.create_index("ix_cities_slug", "cities", ["slug"], unique=True)
    op.create_index("ix_cities_location", "cities", ["location"], postgresql_using="gist")
    op.create_table(
        "guide_cities",
        sa.Column(
            "guide_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("guide_profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "city_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cities.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_table(
        "guide_service_areas",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "guide_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("guide_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("boundary", Geography("POLYGON", srid=4326), nullable=False),
    )
    op.create_index("ix_guide_service_areas_guide_id", "guide_service_areas", ["guide_id"])
    op.create_index(
        "ix_guide_service_areas_boundary",
        "guide_service_areas",
        ["boundary"],
        postgresql_using="gist",
    )
    op.create_table(
        "verification_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "guide_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("guide_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_type", sa.String(80), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False, unique=True),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_verification_documents_guide_id", "verification_documents", ["guide_id"])
    op.create_table(
        "verification_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "guide_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("guide_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "reviewer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("decision", state, nullable=False),
        sa.Column("comments", sa.Text()),
        sa.Column("rejection_reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_verification_reviews_guide_id", "verification_reviews", ["guide_id"])
    op.create_table(
        "verification_audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "guide_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("guide_profiles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column("from_state", state),
        sa.Column("to_state", state, nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("metadata_json", sa.Text()),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_verification_audit_logs_guide_id", "verification_audit_logs", ["guide_id"])
    op.create_index("ix_verification_audit_logs_actor_id", "verification_audit_logs", ["actor_id"])
    op.create_index(
        "ix_verification_audit_logs_occurred_at", "verification_audit_logs", ["occurred_at"]
    )
    op.create_table(
        "admin_audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("target_type", sa.String(80), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("details_json", sa.Text()),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("id", "occurred_at"),
    )
    op.create_index("ix_admin_audit_logs_actor_id", "admin_audit_logs", ["actor_id"])
    op.create_index("ix_admin_audit_logs_action", "admin_audit_logs", ["action"])
    op.create_index("ix_admin_audit_logs_occurred_at", "admin_audit_logs", ["occurred_at"])
    op.execute("""
      CREATE FUNCTION reject_audit_mutation() RETURNS trigger AS $$
      BEGIN RAISE EXCEPTION 'audit logs are immutable'; END; $$ LANGUAGE plpgsql
    """)
    op.execute("""
      CREATE TRIGGER verification_audit_immutable BEFORE UPDATE OR DELETE
      ON verification_audit_logs FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()
    """)
    op.execute("""
      CREATE TRIGGER admin_audit_immutable BEFORE UPDATE OR DELETE
      ON admin_audit_logs FOR EACH ROW EXECUTE FUNCTION reject_audit_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS admin_audit_immutable ON admin_audit_logs")
    op.execute("DROP TRIGGER IF EXISTS verification_audit_immutable ON verification_audit_logs")
    op.execute("DROP FUNCTION IF EXISTS reject_audit_mutation")
    for table in [
        "admin_audit_logs",
        "verification_audit_logs",
        "verification_reviews",
        "verification_documents",
        "guide_service_areas",
        "guide_cities",
        "cities",
        "guide_profiles",
    ]:
        op.drop_table(table)
    sa.Enum(name="verificationstate").drop(op.get_bind())
