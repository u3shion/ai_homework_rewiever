"""create learning plans

Revision ID: 20261209_0012
Revises: 20261209_0011
Create Date: 2026-12-09 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261209_0012"
down_revision: str | None = "20261209_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.alter_column(
        "background_jobs",
        "kind",
        existing_type=sa.String(length=20),
        type_=sa.String(length=30),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING', 'TRANSCRIBE_RECORDING', "
        "'DIARIZE_RECORDING', 'ANALYZE_LESSON', 'ANALYZE_SUBMISSION', "
        "'GENERATE_LEARNING_PLAN')",
    )
    op.create_table(
        "learning_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "PUBLISHED",
                "ARCHIVED",
                name="learning_plan_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="DRAFT",
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("model_name", sa.String(length=200), nullable=False),
        sa.Column("prompt_version", sa.String(length=100), nullable=False),
        sa.Column("source_snapshot", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_learning_plans_positive_version")),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_learning_plans_course_id_courses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["published_by_id"],
            ["users.id"],
            name=op.f("fk_learning_plans_published_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["users.id"],
            name=op.f("fk_learning_plans_student_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_learning_plans")),
        sa.UniqueConstraint(
            "course_id",
            "student_id",
            "version",
            name="course_student_version",
        ),
    )
    op.create_index(op.f("ix_learning_plans_course_id"), "learning_plans", ["course_id"])
    op.create_index(
        op.f("ix_learning_plans_published_by_id"),
        "learning_plans",
        ["published_by_id"],
    )
    op.create_index(op.f("ix_learning_plans_status"), "learning_plans", ["status"])
    op.create_index(
        op.f("ix_learning_plans_student_id"), "learning_plans", ["student_id"]
    )
    op.create_table(
        "learning_plan_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("topic_id", sa.Uuid(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(
                "REVIEW",
                "PRACTICE",
                "ASSESSMENT",
                name="learning_plan_item_kind",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "source",
            sa.Enum(
                "AI",
                "TEACHER",
                name="learning_plan_item_source",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("expected_outcome", sa.Text(), nullable=False),
        sa.Column(
            "priority",
            sa.Enum(
                "LOW",
                "MEDIUM",
                "HIGH",
                name="learning_plan_priority",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("estimated_minutes", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "TODO",
                "IN_PROGRESS",
                "COMPLETED",
                "SKIPPED",
                name="learning_plan_item_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="TODO",
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "estimated_minutes >= 5",
            name=op.f("ck_learning_plan_items_minimum_estimated_minutes"),
        ),
        sa.CheckConstraint(
            "position >= 0",
            name=op.f("ck_learning_plan_items_non_negative_position"),
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["learning_plans.id"],
            name=op.f("fk_learning_plan_items_plan_id_learning_plans"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            name=op.f("fk_learning_plan_items_topic_id_topics"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_learning_plan_items")),
    )
    op.create_index(
        op.f("ix_learning_plan_items_plan_id"), "learning_plan_items", ["plan_id"]
    )
    op.create_index(
        op.f("ix_learning_plan_items_status"), "learning_plan_items", ["status"]
    )
    op.create_index(
        op.f("ix_learning_plan_items_topic_id"), "learning_plan_items", ["topic_id"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_learning_plan_items_topic_id"), table_name="learning_plan_items")
    op.drop_index(op.f("ix_learning_plan_items_status"), table_name="learning_plan_items")
    op.drop_index(op.f("ix_learning_plan_items_plan_id"), table_name="learning_plan_items")
    op.drop_table("learning_plan_items")
    op.drop_index(op.f("ix_learning_plans_student_id"), table_name="learning_plans")
    op.drop_index(op.f("ix_learning_plans_status"), table_name="learning_plans")
    op.drop_index(op.f("ix_learning_plans_published_by_id"), table_name="learning_plans")
    op.drop_index(op.f("ix_learning_plans_course_id"), table_name="learning_plans")
    op.drop_table("learning_plans")
    op.execute("DELETE FROM background_jobs WHERE kind = 'GENERATE_LEARNING_PLAN'")
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.alter_column(
        "background_jobs",
        "kind",
        existing_type=sa.String(length=30),
        type_=sa.String(length=20),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING', 'TRANSCRIBE_RECORDING', "
        "'DIARIZE_RECORDING', 'ANALYZE_LESSON', 'ANALYZE_SUBMISSION')",
    )
