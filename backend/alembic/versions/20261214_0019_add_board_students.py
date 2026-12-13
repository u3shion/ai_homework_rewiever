"""add shared board students

Revision ID: 20261214_0019
Revises: 20261213_0018
Create Date: 2026-12-14 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261214_0019"
down_revision: str | None = "20261213_0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "board_students",
        sa.Column("board_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["board_id"],
            ["boards.id"],
            name=op.f("fk_board_students_board_id_boards"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["users.id"],
            name=op.f("fk_board_students_student_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "board_id", "student_id", name=op.f("pk_board_students")
        ),
    )
    op.create_index(
        op.f("ix_board_students_student_id"),
        "board_students",
        ["student_id"],
        unique=False,
    )
    op.execute(
        "INSERT INTO board_students (board_id, student_id) "
        "SELECT id, student_id FROM boards"
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_board_students_student_id"), table_name="board_students"
    )
    op.drop_table("board_students")
