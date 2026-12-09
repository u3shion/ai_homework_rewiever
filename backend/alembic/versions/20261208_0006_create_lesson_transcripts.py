"""create lesson transcripts

Revision ID: 20261208_0006
Revises: 20261208_0005
Create Date: 2026-12-08 21:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261208_0006"
down_revision: str | None = "20261208_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_lesson_recordings_recording_status"),
        "lesson_recordings",
        type_="check",
    )
    op.alter_column(
        "lesson_recordings",
        "status",
        existing_type=sa.String(length=10),
        type_=sa.String(length=12),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "recording_status",
        "lesson_recordings",
        "status IN ('UPLOADED', 'QUEUED', 'PROCESSING', 'TRANSCRIBING', 'READY', 'FAILED')",
    )
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.alter_column(
        "background_jobs",
        "kind",
        existing_type=sa.String(length=17),
        type_=sa.String(length=20),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING', 'TRANSCRIBE_RECORDING')",
    )
    op.create_table(
        "lesson_transcripts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("recording_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("model_name", sa.String(length=200), nullable=False),
        sa.Column("language", sa.String(length=20), nullable=True),
        sa.Column("language_probability", sa.Float(), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("segments", sa.JSON(), nullable=False),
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
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name=op.f("ck_lesson_transcripts_non_negative_duration"),
        ),
        sa.CheckConstraint(
            "language_probability IS NULL OR "
            "(language_probability >= 0 AND language_probability <= 1)",
            name=op.f("ck_lesson_transcripts_valid_language_probability"),
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["lesson_recordings.id"],
            name=op.f("fk_lesson_transcripts_recording_id_lesson_recordings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lesson_transcripts")),
    )
    op.create_index(
        op.f("ix_lesson_transcripts_recording_id"),
        "lesson_transcripts",
        ["recording_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_lesson_transcripts_recording_id"), table_name="lesson_transcripts")
    op.drop_table("lesson_transcripts")
    op.execute(
        "UPDATE background_jobs SET kind = 'PREPARE_RECORDING' "
        "WHERE kind = 'TRANSCRIBE_RECORDING'"
    )
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.alter_column(
        "background_jobs",
        "kind",
        existing_type=sa.String(length=20),
        type_=sa.String(length=17),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING')",
    )
    op.execute(
        "UPDATE lesson_recordings SET status = 'PROCESSING' WHERE status = 'TRANSCRIBING'"
    )
    op.drop_constraint(
        op.f("ck_lesson_recordings_recording_status"),
        "lesson_recordings",
        type_="check",
    )
    op.alter_column(
        "lesson_recordings",
        "status",
        existing_type=sa.String(length=12),
        type_=sa.String(length=10),
        existing_nullable=False,
    )
    op.create_check_constraint(
        "recording_status",
        "lesson_recordings",
        "status IN ('UPLOADED', 'QUEUED', 'PROCESSING', 'READY', 'FAILED')",
    )
