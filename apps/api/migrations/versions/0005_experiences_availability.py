"""Add guide experiences and DST-aware availability.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "experiences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("guide_id", sa.Uuid(), nullable=False),
        sa.Column("destination_id", sa.Uuid(), nullable=True),
        sa.Column("type", sa.String(40), nullable=False),
        sa.Column("state", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("summary", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("languages_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("specialities_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("inclusions_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("exclusions_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("meeting_point", sa.Text(), nullable=True),
        sa.Column("remote", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("base_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("cancellation_policy", sa.Text(), nullable=False),
        sa.Column("rating", sa.Numeric(3, 2), nullable=False, server_default="0"),
        sa.Column("rating_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("duration_minutes BETWEEN 15 AND 1440", name="ck_experience_duration"),
        sa.CheckConstraint("capacity BETWEEN 1 AND 100", name="ck_experience_capacity"),
        sa.CheckConstraint("base_price >= 0", name="ck_experience_price"),
        sa.CheckConstraint("rating >= 0 AND rating <= 5", name="ck_experience_rating"),
        sa.ForeignKeyConstraint(["guide_id"], ["guide_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["destination_id"], ["destinations.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_experiences"),
    )
    for column in ("guide_id", "destination_id", "type", "state", "title"):
        op.create_index(f"ix_experiences_{column}", "experiences", [column])
    op.create_index(
        "ix_experience_search", "experiences", ["state", "destination_id", "base_price", "rating"]
    )
    op.create_index(
        "ix_experience_languages_gin",
        "experiences",
        [sa.text("to_tsvector('simple', languages_json)")],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_experience_specialities_gin",
        "experiences",
        [sa.text("to_tsvector('simple', specialities_json)")],
        postgresql_using="gin",
    )

    op.create_table(
        "experience_media",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("experience_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.String(1000), nullable=False),
        sa.Column("media_type", sa.String(30), nullable=False),
        sa.Column("alt_text", sa.String(240), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["experience_id"], ["experiences.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_experience_media"),
        sa.UniqueConstraint("experience_id", "sort_order", name="uq_experience_media_order"),
    )
    op.create_index("ix_experience_media_experience_id", "experience_media", ["experience_id"])

    op.create_table(
        "availability_settings",
        sa.Column("guide_id", sa.Uuid(), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"),
        sa.Column("buffer_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("minimum_notice_minutes", sa.Integer(), nullable=False, server_default="1440"),
        sa.Column("maximum_advance_days", sa.Integer(), nullable=False, server_default="180"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("buffer_minutes BETWEEN 0 AND 1440", name="ck_availability_buffer"),
        sa.CheckConstraint("minimum_notice_minutes >= 0", name="ck_availability_notice"),
        sa.CheckConstraint(
            "maximum_advance_days BETWEEN 1 AND 730", name="ck_availability_advance"
        ),
        sa.ForeignKeyConstraint(["guide_id"], ["guide_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("guide_id", name="pk_availability_settings"),
    )
    op.create_table(
        "weekly_availability_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("guide_id", sa.Uuid(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_weekly_weekday"),
        sa.CheckConstraint("start_time < end_time", name="ck_weekly_times"),
        sa.ForeignKeyConstraint(["guide_id"], ["guide_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_weekly_availability_rules"),
        sa.UniqueConstraint("guide_id", "weekday", "start_time", "end_time", name="uq_weekly_rule"),
    )
    op.create_index("ix_weekly_guide_weekday", "weekly_availability_rules", ["guide_id", "weekday"])
    op.create_table(
        "availability_exceptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("guide_id", sa.Uuid(), nullable=False),
        sa.Column("exception_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column("note", sa.String(240), nullable=True),
        sa.CheckConstraint(
            "start_time IS NULL OR end_time IS NULL OR start_time < end_time",
            name="ck_exception_times",
        ),
        sa.ForeignKeyConstraint(["guide_id"], ["guide_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_availability_exceptions"),
        sa.UniqueConstraint(
            "guide_id", "exception_date", "start_time", "end_time", name="uq_availability_exception"
        ),
    )
    op.create_index(
        "ix_exception_guide_date", "availability_exceptions", ["guide_id", "exception_date"]
    )
    op.create_table(
        "availability_holds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("guide_id", sa.Uuid(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("source", sa.String(40), nullable=False, server_default="manual"),
        sa.CheckConstraint("starts_at < ends_at", name="ck_hold_times"),
        sa.ForeignKeyConstraint(["guide_id"], ["guide_profiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_availability_holds"),
    )
    op.create_index(
        "ix_hold_conflict", "availability_holds", ["guide_id", "active", "starts_at", "ends_at"]
    )


def downgrade() -> None:
    for table in (
        "availability_holds",
        "availability_exceptions",
        "weekly_availability_rules",
        "availability_settings",
        "experience_media",
        "experiences",
    ):
        op.drop_table(table)
