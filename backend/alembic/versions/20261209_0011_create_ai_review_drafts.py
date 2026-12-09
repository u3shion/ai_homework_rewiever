"""create AI review drafts

Revision ID: 20261209_0011
Revises: 20261209_0010
Create Date: 2026-12-09 19:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261209_0011"
down_revision: str | None = "20261209_0010"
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
        "'DIARIZE_RECORDING', 'ANALYZE_LESSON', 'ANALYZE_SUBMISSION')",
    )
    op.create_table(
        "ai_review_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("model_name", sa.String(length=200), nullable=False),
        sa.Column("prompt_version", sa.String(length=100), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT",
                "APPLIED",
                name="ai_review_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="DRAFT",
            nullable=False,
        ),
        sa.Column("suggested_total_score", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("strengths", sa.JSON(), nullable=False),
        sa.Column("recommendations", sa.JSON(), nullable=False),
        sa.Column("limitations", sa.JSON(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("applied_by_id", sa.Uuid(), nullable=True),
        sa.Column("applied_review_id", sa.Uuid(), nullable=True),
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
            "suggested_total_score IS NULL OR suggested_total_score >= 0",
            name=op.f("ck_ai_review_drafts_non_negative_suggested_total_score"),
        ),
        sa.ForeignKeyConstraint(
            ["applied_by_id"],
            ["users.id"],
            name=op.f("fk_ai_review_drafts_applied_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["applied_review_id"],
            ["reviews.id"],
            name=op.f("fk_ai_review_drafts_applied_review_id_reviews"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["submissions.id"],
            name=op.f("fk_ai_review_drafts_submission_id_submissions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_review_drafts")),
    )
    op.create_index(
        op.f("ix_ai_review_drafts_applied_by_id"),
        "ai_review_drafts",
        ["applied_by_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_review_drafts_applied_review_id"),
        "ai_review_drafts",
        ["applied_review_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_review_drafts_status"),
        "ai_review_drafts",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_review_drafts_submission_id"),
        "ai_review_drafts",
        ["submission_id"],
        unique=True,
    )
    op.create_table(
        "ai_review_criterion_assessments",
        sa.Column("ai_review_id", sa.Uuid(), nullable=False),
        sa.Column("criterion_id", sa.Uuid(), nullable=False),
        sa.Column("suggested_score", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("needs_review", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name=op.f("ck_ai_review_criterion_assessments_valid_confidence"),
        ),
        sa.CheckConstraint(
            "suggested_score IS NULL OR suggested_score >= 0",
            name=op.f("ck_ai_review_criterion_assessments_non_negative_suggested_score"),
        ),
        sa.ForeignKeyConstraint(
            ["ai_review_id"],
            ["ai_review_drafts.id"],
            name=op.f(
                "fk_ai_review_criterion_assessments_ai_review_id_ai_review_drafts"
            ),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["criterion_id"],
            ["rubric_criteria.id"],
            name=op.f(
                "fk_ai_review_criterion_assessments_criterion_id_rubric_criteria"
            ),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "ai_review_id",
            "criterion_id",
            name=op.f("pk_ai_review_criterion_assessments"),
        ),
    )
    op.create_table(
        "ai_review_findings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ai_review_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=True),
        sa.Column("answer_id", sa.Uuid(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(
                "ERROR",
                "INACCURACY",
                "STRENGTH",
                "SUGGESTION",
                name="ai_review_finding_kind",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name=op.f("ck_ai_review_findings_valid_confidence"),
        ),
        sa.ForeignKeyConstraint(
            ["ai_review_id"],
            ["ai_review_drafts.id"],
            name=op.f("fk_ai_review_findings_ai_review_id_ai_review_drafts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["answer_id"],
            ["submission_answers.id"],
            name=op.f("fk_ai_review_findings_answer_id_submission_answers"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["assignment_items.id"],
            name=op.f("fk_ai_review_findings_item_id_assignment_items"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_review_findings")),
    )
    op.create_index(
        op.f("ix_ai_review_findings_ai_review_id"),
        "ai_review_findings",
        ["ai_review_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_review_findings_answer_id"),
        "ai_review_findings",
        ["answer_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ai_review_findings_item_id"),
        "ai_review_findings",
        ["item_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_ai_review_findings_item_id"), table_name="ai_review_findings")
    op.drop_index(op.f("ix_ai_review_findings_answer_id"), table_name="ai_review_findings")
    op.drop_index(op.f("ix_ai_review_findings_ai_review_id"), table_name="ai_review_findings")
    op.drop_table("ai_review_findings")
    op.drop_table("ai_review_criterion_assessments")
    op.drop_index(
        op.f("ix_ai_review_drafts_submission_id"), table_name="ai_review_drafts"
    )
    op.drop_index(op.f("ix_ai_review_drafts_status"), table_name="ai_review_drafts")
    op.drop_index(
        op.f("ix_ai_review_drafts_applied_review_id"), table_name="ai_review_drafts"
    )
    op.drop_index(
        op.f("ix_ai_review_drafts_applied_by_id"), table_name="ai_review_drafts"
    )
    op.drop_table("ai_review_drafts")
    op.execute("DELETE FROM background_jobs WHERE kind = 'ANALYZE_SUBMISSION'")
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING', 'TRANSCRIBE_RECORDING', "
        "'DIARIZE_RECORDING', 'ANALYZE_LESSON')",
    )
