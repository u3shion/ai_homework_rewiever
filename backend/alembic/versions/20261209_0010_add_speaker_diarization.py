"""add speaker diarization

Revision ID: 20261209_0010
Revises: 20261209_0009
Create Date: 2026-12-09 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261209_0010"
down_revision: str | None = "20261209_0009"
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
        "'DIARIZE_RECORDING', 'ANALYZE_LESSON')",
    )
    op.add_column(
        "lesson_transcripts",
        sa.Column("diarization_provider", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "lesson_transcripts",
        sa.Column("diarization_model_name", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "lesson_transcripts",
        sa.Column("diarized_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "lesson_transcripts",
        sa.Column("speaker_revision", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_check_constraint(
        "non_negative_speaker_revision",
        "lesson_transcripts",
        "speaker_revision >= 0",
    )
    op.add_column(
        "lesson_analyses",
        sa.Column(
            "transcript_speaker_revision",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.create_table(
        "transcript_speakers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transcript_id", sa.Uuid(), nullable=False),
        sa.Column("speaker_label", sa.String(length=80), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_by_id", sa.Uuid(), nullable=False),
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
            ["assigned_by_id"],
            ["users.id"],
            name=op.f("fk_transcript_speakers_assigned_by_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["transcript_id"],
            ["lesson_transcripts.id"],
            name=op.f("fk_transcript_speakers_transcript_id_lesson_transcripts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_transcript_speakers_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transcript_speakers")),
        sa.UniqueConstraint(
            "transcript_id", "speaker_label", name="uq_transcript_speaker_label"
        ),
        sa.UniqueConstraint("transcript_id", "user_id", name="uq_transcript_speaker_user"),
    )
    op.create_index(
        op.f("ix_transcript_speakers_transcript_id"),
        "transcript_speakers",
        ["transcript_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_transcript_speakers_user_id"),
        "transcript_speakers",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_transcript_speakers_user_id"), table_name="transcript_speakers")
    op.drop_index(
        op.f("ix_transcript_speakers_transcript_id"), table_name="transcript_speakers"
    )
    op.drop_table("transcript_speakers")
    op.drop_column("lesson_analyses", "transcript_speaker_revision")
    op.drop_constraint(
        op.f("ck_lesson_transcripts_non_negative_speaker_revision"),
        "lesson_transcripts",
        type_="check",
    )
    op.drop_column("lesson_transcripts", "speaker_revision")
    op.drop_column("lesson_transcripts", "diarized_at")
    op.drop_column("lesson_transcripts", "diarization_model_name")
    op.drop_column("lesson_transcripts", "diarization_provider")
    op.execute("DELETE FROM background_jobs WHERE kind = 'DIARIZE_RECORDING'")
    op.drop_constraint(
        op.f("ck_background_jobs_job_kind"), "background_jobs", type_="check"
    )
    op.create_check_constraint(
        "job_kind",
        "background_jobs",
        "kind IN ('PREPARE_RECORDING', 'TRANSCRIBE_RECORDING', 'ANALYZE_LESSON')",
    )
