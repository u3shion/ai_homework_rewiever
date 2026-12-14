"""add user avatars

Revision ID: 20261215_0021
Revises: 20261214_0020
Create Date: 2026-12-15 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261215_0021"
down_revision: str | None = "20261214_0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("avatar_object_key", sa.String(length=1024), nullable=True))
        batch_op.add_column(sa.Column("avatar_content_type", sa.String(length=100), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("avatar_content_type")
        batch_op.drop_column("avatar_object_key")
