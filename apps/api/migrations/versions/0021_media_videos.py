"""Video support for place and destination media.

* destination_media gains ``media_type`` (existing rows are images) so a
  destination can carry videos as well as cover/gallery images.
* place_media and destination_media gain the fields a video needs to be shown
  without downloading it first: a poster frame, the duration, and the playable
  sources (``sources_json``: a list of ``{url, type, height}`` transcodes, so each
  client can pick a format it supports). place_media also gains a caption.

Media stays URL-only: no video or image bytes are stored.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _video_columns(table: str) -> None:
    op.add_column(table, sa.Column("poster_url", sa.String(1000), nullable=True))
    op.add_column(table, sa.Column("duration_seconds", sa.Integer(), nullable=True))
    op.add_column(table, sa.Column("sources_json", sa.Text(), nullable=True))


def upgrade() -> None:
    op.add_column(
        "destination_media",
        sa.Column("media_type", sa.String(20), nullable=False, server_default="image"),
    )
    op.create_check_constraint(
        "ck_destination_media_type", "destination_media", "media_type IN ('image', 'video')"
    )
    _video_columns("destination_media")
    _video_columns("place_media")
    op.add_column("place_media", sa.Column("caption", sa.String(300), nullable=True))


def downgrade() -> None:
    op.drop_column("place_media", "caption")
    for table in ("place_media", "destination_media"):
        op.drop_column(table, "sources_json")
        op.drop_column(table, "duration_seconds")
        op.drop_column(table, "poster_url")
    op.drop_constraint("ck_destination_media_type", "destination_media", type_="check")
    op.drop_column("destination_media", "media_type")
