"""add course criterion library

Revision ID: 20261213_0017
Revises: 20261213_0016
Create Date: 2026-12-13 18:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261213_0017"
down_revision: str | None = "20261213_0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "course_criteria",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("guidance", sa.Text(), nullable=True),
        sa.Column(
            "max_score",
            sa.Numeric(precision=8, scale=2),
            server_default="0",
            nullable=False,
        ),
        sa.Column("usage_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "max_score >= 0",
            name=op.f("ck_course_criteria_non_negative_max_score"),
        ),
        sa.CheckConstraint(
            "usage_count >= 0",
            name=op.f("ck_course_criteria_non_negative_usage_count"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_course_criteria_course_id_courses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_course_criteria_created_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_criteria")),
    )
    op.create_index(op.f("ix_course_criteria_course_id"), "course_criteria", ["course_id"])
    op.create_index(op.f("ix_course_criteria_title"), "course_criteria", ["title"])
    op.add_column(
        "rubric_criteria",
        sa.Column("library_criterion_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_rubric_criteria_library_criterion_id_course_criteria"),
        "rubric_criteria",
        "course_criteria",
        ["library_criterion_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_rubric_criteria_library_criterion_id"),
        "rubric_criteria",
        ["library_criterion_id"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_rubric_criteria_library_criterion_id"),
        table_name="rubric_criteria",
    )
    op.drop_constraint(
        op.f("fk_rubric_criteria_library_criterion_id_course_criteria"),
        "rubric_criteria",
        type_="foreignkey",
    )
    op.drop_column("rubric_criteria", "library_criterion_id")
    op.drop_index(op.f("ix_course_criteria_title"), table_name="course_criteria")
    op.drop_index(op.f("ix_course_criteria_course_id"), table_name="course_criteria")
    op.drop_table("course_criteria")
