"""add practice assignment generation

Revision ID: 20261209_0013
Revises: 20261209_0012
Create Date: 2026-12-09 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261209_0013"
down_revision: str | None = "20261209_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING', 'TRANSCRIBE_RECORDING', "
        "'DIARIZE_RECORDING', 'ANALYZE_LESSON', 'ANALYZE_SUBMISSION', "
        "'GENERATE_LEARNING_PLAN', 'GENERATE_PRACTICE_ASSIGNMENT')",
    )
    op.add_column(
        "assignments", sa.Column("target_student_id", sa.Uuid(), nullable=True)
    )
    op.add_column(
        "assignments",
        sa.Column("source_learning_plan_item_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_assignments_target_student_id_users"),
        "assignments",
        "users",
        ["target_student_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        op.f("fk_assignments_source_learning_plan_item_id_learning_plan_items"),
        "assignments",
        "learning_plan_items",
        ["source_learning_plan_item_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_assignments_target_student_id"),
        "assignments",
        ["target_student_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_assignments_source_learning_plan_item_id"),
        "assignments",
        ["source_learning_plan_item_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_assignments_source_learning_plan_item_id"),
        table_name="assignments",
    )
    op.drop_index(op.f("ix_assignments_target_student_id"), table_name="assignments")
    op.drop_constraint(
        op.f("fk_assignments_source_learning_plan_item_id_learning_plan_items"),
        "assignments",
        type_="foreignkey",
    )
    op.drop_constraint(
        op.f("fk_assignments_target_student_id_users"),
        "assignments",
        type_="foreignkey",
    )
    op.drop_column("assignments", "source_learning_plan_item_id")
    op.drop_column("assignments", "target_student_id")
    op.execute("DELETE FROM background_jobs WHERE kind = 'GENERATE_PRACTICE_ASSIGNMENT'")
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING', 'TRANSCRIBE_RECORDING', "
        "'DIARIZE_RECORDING', 'ANALYZE_LESSON', 'ANALYZE_SUBMISSION', "
        "'GENERATE_LEARNING_PLAN')",
    )
