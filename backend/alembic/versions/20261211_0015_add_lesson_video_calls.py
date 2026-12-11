"""add lesson video calls

Revision ID: 20261211_0015
Revises: 20261209_0014
Create Date: 2026-12-11 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261211_0015"
down_revision: str | None = "20261209_0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("lessons", sa.Column("video_call_provider", sa.String(32), nullable=True))
    op.add_column("lessons", sa.Column("video_call_external_id", sa.String(128), nullable=True))
    op.add_column("lessons", sa.Column("video_call_join_url", sa.String(2048), nullable=True))
    op.add_column(
        "lessons",
        sa.Column("video_call_created_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("lessons", "video_call_created_at")
    op.drop_column("lessons", "video_call_join_url")
    op.drop_column("lessons", "video_call_external_id")
    op.drop_column("lessons", "video_call_provider")
