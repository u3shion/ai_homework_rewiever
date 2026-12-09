import uuid

from sqlalchemy import select, union
from sqlalchemy.ext.asyncio import AsyncSession

from app.mastery.base import MasteryEvidence, MasteryEvidenceSource
from app.models.academic import Lesson, LessonTopic, Topic
from app.models.analyses import LessonAnalysis, LessonTopicAssessment
from app.models.assignments import (
    Assignment,
    AssignmentTopic,
    Review,
    ReviewStatus,
    Submission,
)


class MasteryRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_course_topics(self, course_id: uuid.UUID) -> list[Topic]:
        topic_ids = union(
            select(LessonTopic.topic_id.label("topic_id"))
            .join(Lesson, Lesson.id == LessonTopic.lesson_id)
            .where(Lesson.course_id == course_id),
            select(AssignmentTopic.topic_id.label("topic_id"))
            .join(Assignment, Assignment.id == AssignmentTopic.assignment_id)
            .where(Assignment.course_id == course_id),
            select(LessonTopicAssessment.topic_id.label("topic_id"))
            .join(LessonAnalysis, LessonAnalysis.id == LessonTopicAssessment.analysis_id)
            .join(Lesson, Lesson.id == LessonAnalysis.lesson_id)
            .where(
                Lesson.course_id == course_id,
                LessonTopicAssessment.topic_id.is_not(None),
            ),
        ).subquery()
        result = await self.db.scalars(
            select(Topic)
            .join(topic_ids, topic_ids.c.topic_id == Topic.id)
            .order_by(Topic.position, Topic.title)
        )
        return list(result.unique())

    async def list_evidence(
        self, course_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[MasteryEvidence]:
        lesson_evidence = await self._list_lesson_evidence(course_id, student_id)
        homework_evidence = await self._list_homework_evidence(course_id, student_id)
        return sorted(
            [*lesson_evidence, *homework_evidence],
            key=lambda item: item.occurred_at,
        )

    async def _list_lesson_evidence(
        self, course_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[MasteryEvidence]:
        rows = (
            await self.db.execute(
                select(LessonTopicAssessment, LessonAnalysis, Lesson)
                .join(
                    LessonAnalysis,
                    LessonAnalysis.id == LessonTopicAssessment.analysis_id,
                )
                .join(Lesson, Lesson.id == LessonAnalysis.lesson_id)
                .where(
                    Lesson.course_id == course_id,
                    LessonAnalysis.student_id == student_id,
                    LessonTopicAssessment.topic_id.is_not(None),
                    LessonTopicAssessment.mastery_score.is_not(None),
                )
                .order_by(Lesson.scheduled_start_at)
            )
        ).all()
        evidence: list[MasteryEvidence] = []
        for assessment, analysis, lesson in rows:
            evidence.append(
                MasteryEvidence(
                    topic_id=assessment.topic_id,
                    source=MasteryEvidenceSource.LESSON_ANALYSIS,
                    source_id=analysis.id,
                    title=lesson.title,
                    score=float(assessment.mastery_score),
                    confidence=assessment.confidence,
                    occurred_at=(
                        lesson.actual_ended_at
                        or lesson.scheduled_end_at
                        or analysis.updated_at
                    ),
                    details=tuple(str(item) for item in assessment.evidence),
                )
            )
        return evidence

    async def _list_homework_evidence(
        self, course_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[MasteryEvidence]:
        rows = (
            await self.db.execute(
                select(Review, Assignment, AssignmentTopic)
                .join(Submission, Submission.id == Review.submission_id)
                .join(Assignment, Assignment.id == Submission.assignment_id)
                .join(
                    AssignmentTopic,
                    AssignmentTopic.assignment_id == Assignment.id,
                )
                .where(
                    Assignment.course_id == course_id,
                    Submission.student_id == student_id,
                    Review.status == ReviewStatus.PUBLISHED,
                    Assignment.max_score > 0,
                )
                .order_by(Review.published_at, Review.created_at)
            )
        ).all()
        evidence: list[MasteryEvidence] = []
        for review, assignment, assignment_topic in rows:
            score = float(review.total_score / assignment.max_score * 100)
            details = (review.summary,) if review.summary else ()
            evidence.append(
                MasteryEvidence(
                    topic_id=assignment_topic.topic_id,
                    source=MasteryEvidenceSource.HOMEWORK_REVIEW,
                    source_id=review.id,
                    title=assignment.title,
                    score=min(max(score, 0.0), 100.0),
                    confidence=1.0,
                    occurred_at=review.published_at or review.updated_at,
                    details=details,
                )
            )
        return evidence
