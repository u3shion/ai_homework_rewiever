"""allow unknown topic mastery

Revision ID: 20261209_0009
Revises: 20261209_0008
Create Date: 2026-12-09 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261209_0009"
down_revision: str | None = "20261209_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "lesson_topic_assessments",
        "mastery_score",
        existing_type=sa.Integer(),
        nullable=True,
    )


def downgrade() -> None:
    op.execute(
        "UPDATE lesson_topic_assessments SET mastery_score = 0 "
        "WHERE mastery_score IS NULL"
    )
    op.alter_column(
        "lesson_topic_assessments",
        "mastery_score",
        existing_type=sa.Integer(),
        nullable=False,
    )
