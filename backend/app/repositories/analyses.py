import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analyses import LessonAnalysis, LessonTopicAssessment


class AnalysisRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, analysis_id: uuid.UUID) -> LessonAnalysis | None:
        return await self.db.get(LessonAnalysis, analysis_id)

    async def get_for_lesson_student(
        self, lesson_id: uuid.UUID, student_id: uuid.UUID
    ) -> LessonAnalysis | None:
        return await self.db.scalar(
            select(LessonAnalysis).where(
                LessonAnalysis.lesson_id == lesson_id,
                LessonAnalysis.student_id == student_id,
            )
        )

    async def list_topic_assessments(
        self, analysis_id: uuid.UUID
    ) -> list[LessonTopicAssessment]:
        result = await self.db.scalars(
            select(LessonTopicAssessment)
            .where(LessonTopicAssessment.analysis_id == analysis_id)
            .order_by(LessonTopicAssessment.topic_title)
        )
        return list(result)

    async def replace_topic_assessments(
        self,
        analysis_id: uuid.UUID,
        assessments: list[LessonTopicAssessment],
    ) -> None:
        await self.db.execute(
            delete(LessonTopicAssessment).where(
                LessonTopicAssessment.analysis_id == analysis_id
            )
        )
        self.db.add_all(assessments)
