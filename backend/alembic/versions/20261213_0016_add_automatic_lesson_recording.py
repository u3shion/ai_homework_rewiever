"""add automatic lesson recording

Revision ID: 20261213_0016
Revises: 20261211_0015
Create Date: 2026-12-13 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261213_0016"
down_revision: str | None = "20261211_0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "lessons", sa.Column("video_call_egress_id", sa.String(128), nullable=True)
    )
    op.add_column(
        "lessons",
        sa.Column("video_call_recording_object_key", sa.String(500), nullable=True),
    )
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING', 'TRANSCRIBE_RECORDING', "
        "'DIARIZE_RECORDING', 'ANALYZE_LESSON', 'ANALYZE_SUBMISSION', "
        "'GENERATE_LEARNING_PLAN', 'GENERATE_PRACTICE_ASSIGNMENT', "
        "'PROCESS_LESSON_RECORDING')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM background_jobs WHERE kind = 'PROCESS_LESSON_RECORDING'")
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
    op.drop_column("lessons", "video_call_recording_object_key")
    op.drop_column("lessons", "video_call_egress_id")
