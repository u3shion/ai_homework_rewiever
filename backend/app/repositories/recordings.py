import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.recordings import LessonRecording


class RecordingRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, recording_id: uuid.UUID) -> LessonRecording | None:
        return await self.db.get(LessonRecording, recording_id)

    async def get_for_lesson(self, lesson_id: uuid.UUID) -> LessonRecording | None:
        return await self.db.scalar(
            select(LessonRecording).where(LessonRecording.lesson_id == lesson_id)
        )

    async def list_for_lesson(self, lesson_id: uuid.UUID) -> list[LessonRecording]:
        result = await self.db.scalars(
            select(LessonRecording)
            .where(LessonRecording.lesson_id == lesson_id)
            .order_by(LessonRecording.created_at)
        )
        return list(result)
