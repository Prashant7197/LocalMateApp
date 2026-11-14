"""Add concurrency-safe booking engine.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.add_column(
        "guide_profiles",
        sa.Column(
            "hourly_instant_confirmation", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column(
        "experiences",
        sa.Column("instant_confirmation", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "booking_quotes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("traveller_id", sa.Uuid(), nullable=False),
        sa.Column("guide_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("experience_id", sa.Uuid(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("participant_count", sa.Integer(), nullable=False),
        sa.Column("participants_json", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("starts_at < ends_at", name="ck_quote_times"),
        sa.CheckConstraint("participant_count BETWEEN 1 AND 100", name="ck_quote_participants"),
        sa.ForeignKeyConstraint(["traveller_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["guide_id"], ["guide_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["experience_id"], ["experiences.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_booking_quotes"),
    )
    for column in ("traveller_id", "guide_id", "experience_id", "expires_at"):
        op.create_index(f"ix_booking_quotes_{column}", "booking_quotes", [column])
    op.create_table(
        "bookings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("quote_id", sa.Uuid(), nullable=False),
        sa.Column("traveller_id", sa.Uuid(), nullable=False),
        sa.Column("guide_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("experience_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("participant_count", sa.Integer(), nullable=False),
        sa.Column("participants_json", sa.Text(), nullable=False),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("request_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("no_show_reporter_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("starts_at < ends_at", name="ck_booking_times"),
        sa.CheckConstraint("participant_count BETWEEN 1 AND 100", name="ck_booking_participants"),
        sa.ForeignKeyConstraint(["quote_id"], ["booking_quotes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["traveller_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["guide_id"], ["guide_profiles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["experience_id"], ["experiences.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["no_show_reporter_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_bookings"),
        sa.UniqueConstraint("quote_id", name="uq_bookings_quote_id"),
    )
    for column in (
        "traveller_id",
        "guide_id",
        "kind",
        "experience_id",
        "status",
        "starts_at",
        "ends_at",
        "request_expires_at",
    ):
        op.create_index(f"ix_bookings_{column}", "bookings", [column])
    op.create_index("ix_booking_party_status_time", "bookings", ["guide_id", "status", "starts_at"])
    op.create_table(
        "booking_reschedules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("starts_at < ends_at", name="ck_reschedule_times"),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_booking_reschedules"),
    )
    for column in ("booking_id", "expires_at", "active"):
        op.create_index(f"ix_booking_reschedules_{column}", "booking_reschedules", [column])
    op.create_table(
        "booking_schedule_blocks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("guide_id", sa.Uuid(), nullable=False),
        sa.Column("quote_id", sa.Uuid(), nullable=True),
        sa.Column("booking_id", sa.Uuid(), nullable=True),
        sa.Column("reschedule_id", sa.Uuid(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("starts_at < ends_at", name="ck_booking_block_times"),
        sa.CheckConstraint(
            "num_nonnulls(quote_id, booking_id, reschedule_id) = 1",
            name="ck_booking_block_owner",
        ),
        sa.ForeignKeyConstraint(["guide_id"], ["guide_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["quote_id"], ["booking_quotes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reschedule_id"], ["booking_reschedules.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_booking_schedule_blocks"),
        sa.UniqueConstraint("quote_id", name="uq_booking_schedule_blocks_quote_id"),
        sa.UniqueConstraint("booking_id", name="uq_booking_schedule_blocks_booking_id"),
        sa.UniqueConstraint("reschedule_id", name="uq_booking_schedule_blocks_reschedule_id"),
    )
    op.create_index("ix_booking_schedule_blocks_guide_id", "booking_schedule_blocks", ["guide_id"])
    op.create_index("ix_booking_schedule_blocks_active", "booking_schedule_blocks", ["active"])
    op.create_index(
        "ix_booking_schedule_blocks_expires_at", "booking_schedule_blocks", ["expires_at"]
    )
    op.execute(
        "ALTER TABLE booking_schedule_blocks ADD CONSTRAINT excl_active_guide_booking_overlap EXCLUDE USING gist (guide_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) WHERE (active)"
    )
    op.create_table(
        "booking_status_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("from_status", sa.String(40), nullable=True),
        sa.Column("to_status", sa.String(40), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_booking_status_history"),
    )
    op.create_index(
        "ix_booking_status_history_booking_id", "booking_status_history", ["booking_id"]
    )
    op.create_index(
        "ix_booking_status_history_occurred_at", "booking_status_history", ["occurred_at"]
    )
    op.create_table(
        "booking_idempotency_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("operation", sa.String(80), nullable=False),
        sa.Column("idempotency_key", sa.String(200), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("resource_type", sa.String(20), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_booking_idempotency_records"),
        sa.UniqueConstraint(
            "actor_id", "operation", "idempotency_key", name="uq_booking_idempotency_scope"
        ),
    )
    op.create_index(
        "ix_booking_idempotency_records_actor_id", "booking_idempotency_records", ["actor_id"]
    )
    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_notification_outbox"),
    )
    for column in ("user_id", "event_type", "created_at", "processed_at"):
        op.create_index(f"ix_notification_outbox_{column}", "notification_outbox", [column])


def downgrade() -> None:
    for table in (
        "notification_outbox",
        "booking_idempotency_records",
        "booking_status_history",
        "booking_schedule_blocks",
        "booking_reschedules",
        "bookings",
        "booking_quotes",
    ):
        op.drop_table(table)
    op.drop_column("experiences", "instant_confirmation")
    op.drop_column("guide_profiles", "hourly_instant_confirmation")
