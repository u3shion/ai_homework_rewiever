"""expand processing enum columns

Revision ID: 20261208_0007
Revises: 20261208_0006
Create Date: 2026-12-08 22:05:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261208_0007"
down_revision: str | None = "20261208_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Compatibility for databases that applied the first version of revision 0006.
    op.alter_column(
        "lesson_recordings",
        "status",
        existing_type=sa.String(length=10),
        type_=sa.String(length=12),
        existing_nullable=False,
    )
    op.alter_column(
        "background_jobs",
        "kind",
        existing_type=sa.String(length=17),
        type_=sa.String(length=20),
        existing_nullable=False,
    )


def downgrade() -> None:
    # Revision 0006 also requires these widths for its new enum values.
    pass
