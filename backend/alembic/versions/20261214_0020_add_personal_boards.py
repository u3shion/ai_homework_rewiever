"""add personal boards

Revision ID: 20261214_0020
Revises: 20261214_0019
Create Date: 2026-12-14 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261214_0020"
down_revision: str | None = "20261214_0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("boards") as batch_op:
        batch_op.add_column(
            sa.Column(
                "scope",
                sa.Enum(
                    "SHARED",
                    "PERSONAL",
                    name="board_scope",
                    native_enum=False,
                    create_constraint=True,
                ),
                server_default="SHARED",
                nullable=False,
            )
        )
        batch_op.drop_constraint("fk_boards_enrollment", type_="foreignkey")
        batch_op.alter_column("course_id", existing_type=sa.Uuid(), nullable=True)
        batch_op.create_foreign_key(
            batch_op.f("fk_boards_course_id_courses"),
            "courses",
            ["course_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_foreign_key(
            batch_op.f("fk_boards_student_id_users"),
            "users",
            ["student_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_check_constraint(
            "scope_course_consistency",
            "(scope = 'SHARED' AND course_id IS NOT NULL) OR "
            "(scope = 'PERSONAL' AND course_id IS NULL)",
        )
        batch_op.create_index(batch_op.f("ix_boards_scope"), ["scope"], unique=False)


def downgrade() -> None:
    op.execute("DELETE FROM boards WHERE scope = 'PERSONAL'")
    with op.batch_alter_table("boards") as batch_op:
        batch_op.drop_index(batch_op.f("ix_boards_scope"))
        batch_op.drop_constraint(
            batch_op.f("ck_boards_scope_course_consistency"),
            type_="check",
        )
        batch_op.drop_constraint(
            batch_op.f("fk_boards_student_id_users"), type_="foreignkey"
        )
        batch_op.drop_constraint(
            batch_op.f("fk_boards_course_id_courses"), type_="foreignkey"
        )
        batch_op.alter_column("course_id", existing_type=sa.Uuid(), nullable=False)
        batch_op.create_foreign_key(
            "fk_boards_enrollment",
            "course_enrollments",
            ["course_id", "student_id"],
            ["course_id", "student_id"],
            ondelete="CASCADE",
        )
        batch_op.drop_column("scope")
