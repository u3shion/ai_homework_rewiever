"""create student boards

Revision ID: 20261209_0014
Revises: 20261209_0013
Create Date: 2026-12-09 23:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261209_0014"
down_revision: str | None = "20261209_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "boards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("updated_by_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "ACTIVE",
                "ARCHIVED",
                name="board_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="ACTIVE",
            nullable=False,
        ),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("state_version", sa.Integer(), server_default="1", nullable=False),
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
            "state_version >= 1",
            name=op.f("ck_boards_positive_state_version"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id", "student_id"],
            ["course_enrollments.course_id", "course_enrollments.student_id"],
            name="fk_boards_enrollment",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_boards_created_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["users.id"],
            name=op.f("fk_boards_updated_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_boards")),
    )
    for column in (
        "course_id",
        "student_id",
        "created_by_id",
        "updated_by_id",
        "title",
        "status",
    ):
        op.create_index(op.f(f"ix_boards_{column}"), "boards", [column], unique=False)

    op.create_table(
        "board_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("board_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("saved_by_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_board_revisions_positive_version"),
        ),
        sa.ForeignKeyConstraint(
            ["board_id"],
            ["boards.id"],
            name=op.f("fk_board_revisions_board_id_boards"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["saved_by_id"],
            ["users.id"],
            name=op.f("fk_board_revisions_saved_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_board_revisions")),
        sa.UniqueConstraint("board_id", "version", name="board_version"),
    )
    op.create_index(
        op.f("ix_board_revisions_board_id"),
        "board_revisions",
        ["board_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_board_revisions_saved_by_id"),
        "board_revisions",
        ["saved_by_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_board_revisions_saved_by_id"), table_name="board_revisions"
    )
    op.drop_index(
        op.f("ix_board_revisions_board_id"), table_name="board_revisions"
    )
    op.drop_table("board_revisions")
    for column in (
        "status",
        "title",
        "updated_by_id",
        "created_by_id",
        "student_id",
        "course_id",
    ):
        op.drop_index(op.f(f"ix_boards_{column}"), table_name="boards")
    op.drop_table("boards")
