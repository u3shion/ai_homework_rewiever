import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.recordings import LessonTranscript, TranscriptSpeaker
from app.models.user import User


class TranscriptRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, transcript_id: uuid.UUID) -> LessonTranscript | None:
        return await self.db.get(LessonTranscript, transcript_id)

    async def get_for_recording(self, recording_id: uuid.UUID) -> LessonTranscript | None:
        return await self.db.scalar(
            select(LessonTranscript).where(LessonTranscript.recording_id == recording_id)
        )

    async def list_speaker_assignments(
        self, transcript_id: uuid.UUID
    ) -> list[tuple[TranscriptSpeaker, User]]:
        result = await self.db.execute(
            select(TranscriptSpeaker, User)
            .join(User, User.id == TranscriptSpeaker.user_id)
            .where(TranscriptSpeaker.transcript_id == transcript_id)
            .order_by(TranscriptSpeaker.speaker_label)
        )
        return [(row[0], row[1]) for row in result.all()]

    async def get_speaker_assignment(
        self, transcript_id: uuid.UUID, speaker_label: str
    ) -> TranscriptSpeaker | None:
        return await self.db.scalar(
            select(TranscriptSpeaker).where(
                TranscriptSpeaker.transcript_id == transcript_id,
                TranscriptSpeaker.speaker_label == speaker_label,
            )
        )

    async def get_assignment_for_user(
        self, transcript_id: uuid.UUID, user_id: uuid.UUID
    ) -> TranscriptSpeaker | None:
        return await self.db.scalar(
            select(TranscriptSpeaker).where(
                TranscriptSpeaker.transcript_id == transcript_id,
                TranscriptSpeaker.user_id == user_id,
            )
        )

    async def clear_speaker_assignments(self, transcript_id: uuid.UUID) -> None:
        await self.db.execute(
            delete(TranscriptSpeaker).where(TranscriptSpeaker.transcript_id == transcript_id)
        )
