"""create lesson analyses

Revision ID: 20261209_0008
Revises: 20261208_0007
Create Date: 2026-12-09 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261209_0008"
down_revision: str | None = "20261208_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING', 'TRANSCRIBE_RECORDING', 'ANALYZE_LESSON')",
    )
    op.create_table(
        "lesson_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("lesson_id", sa.Uuid(), nullable=False),
        sa.Column("transcript_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("model_name", sa.String(length=200), nullable=False),
        sa.Column("prompt_version", sa.String(length=40), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("key_points", sa.JSON(), nullable=False),
        sa.Column("strengths", sa.JSON(), nullable=False),
        sa.Column("difficulties", sa.JSON(), nullable=False),
        sa.Column("time_allocation", sa.JSON(), nullable=False),
        sa.Column("recommendations", sa.JSON(), nullable=False),
        sa.Column("learning_plan", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["lesson_id"],
            ["lessons.id"],
            name=op.f("fk_lesson_analyses_lesson_id_lessons"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["users.id"],
            name=op.f("fk_lesson_analyses_student_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["transcript_id"],
            ["lesson_transcripts.id"],
            name=op.f("fk_lesson_analyses_transcript_id_lesson_transcripts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lesson_analyses")),
        sa.UniqueConstraint(
            "lesson_id", "student_id", name="uq_lesson_analyses_lesson_student"
        ),
    )
    op.create_index(
        op.f("ix_lesson_analyses_lesson_id"), "lesson_analyses", ["lesson_id"], unique=False
    )
    op.create_index(
        op.f("ix_lesson_analyses_student_id"), "lesson_analyses", ["student_id"], unique=False
    )
    op.create_index(
        op.f("ix_lesson_analyses_transcript_id"),
        "lesson_analyses",
        ["transcript_id"],
        unique=False,
    )
    op.create_table(
        "lesson_topic_assessments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("analysis_id", sa.Uuid(), nullable=False),
        sa.Column("topic_id", sa.Uuid(), nullable=True),
        sa.Column("topic_title", sa.String(length=200), nullable=False),
        sa.Column("mastery_score", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("needs_review", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name=op.f("ck_lesson_topic_assessments_valid_confidence"),
        ),
        sa.CheckConstraint(
            "mastery_score >= 0 AND mastery_score <= 100",
            name=op.f("ck_lesson_topic_assessments_valid_mastery_score"),
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["lesson_analyses.id"],
            name=op.f("fk_lesson_topic_assessments_analysis_id_lesson_analyses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            name=op.f("fk_lesson_topic_assessments_topic_id_topics"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lesson_topic_assessments")),
        sa.UniqueConstraint(
            "analysis_id",
            "topic_title",
            name="uq_lesson_topic_assessments_analysis_title",
        ),
    )
    op.create_index(
        op.f("ix_lesson_topic_assessments_analysis_id"),
        "lesson_topic_assessments",
        ["analysis_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_lesson_topic_assessments_topic_id"),
        "lesson_topic_assessments",
        ["topic_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_lesson_topic_assessments_topic_id"),
        table_name="lesson_topic_assessments",
    )
    op.drop_index(
        op.f("ix_lesson_topic_assessments_analysis_id"),
        table_name="lesson_topic_assessments",
    )
    op.drop_table("lesson_topic_assessments")
    op.drop_index(op.f("ix_lesson_analyses_transcript_id"), table_name="lesson_analyses")
    op.drop_index(op.f("ix_lesson_analyses_student_id"), table_name="lesson_analyses")
    op.drop_index(op.f("ix_lesson_analyses_lesson_id"), table_name="lesson_analyses")
    op.drop_table("lesson_analyses")
    op.execute("DELETE FROM background_jobs WHERE kind = 'ANALYZE_LESSON'")
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING', 'TRANSCRIBE_RECORDING')",
    )
