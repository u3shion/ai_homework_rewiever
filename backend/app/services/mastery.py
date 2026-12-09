import uuid
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import PermissionDeniedError, ResourceNotFoundError
from app.mastery.base import MasteryEvidence, MasteryEvidenceSource, MasteryTrend
from app.mastery.calculation import calculate_mastery
from app.models.academic import EnrollmentStatus
from app.models.user import User, UserRole
from app.repositories.academic import AcademicRepository
from app.repositories.mastery import MasteryRepository
from app.schemas.mastery import (
    MasteryEvidenceRead,
    StudentMasteryProfileRead,
    TopicMasteryRead,
)


class MasteryService:
    def __init__(self, db: AsyncSession) -> None:
        self.academic_repo = AcademicRepository(db)
        self.repo = MasteryRepository(db)

    async def get_student_profile(
        self,
        course_id: uuid.UUID,
        student_id: uuid.UUID,
        actor: User,
    ) -> StudentMasteryProfileRead:
        await self._require_access(course_id, student_id, actor)
        topics = await self.repo.list_course_topics(course_id)
        evidence = await self.repo.list_evidence(course_id, student_id)
        by_topic: dict[uuid.UUID, list[MasteryEvidence]] = defaultdict(list)
        for item in evidence:
            by_topic[item.topic_id].append(item)

        topic_results = [
            self._build_topic(topic.id, topic.title, by_topic.get(topic.id, []))
            for topic in topics
        ]
        known_topics = [item for item in topic_results if item.mastery_score is not None]
        overall_score, overall_confidence = self._calculate_overall(known_topics)
        priority_topics = sorted(
            (item for item in known_topics if item.needs_attention),
            key=lambda item: (item.mastery_score or 0, -item.confidence, item.title),
        )
        unknown_topics = [item for item in topic_results if item.mastery_score is None]
        return StudentMasteryProfileRead(
            course_id=course_id,
            student_id=student_id,
            overall_score=overall_score,
            overall_confidence=overall_confidence,
            topics=topic_results,
            priority_topic_ids=[item.topic_id for item in priority_topics],
            recommendations=self._build_recommendations(priority_topics, unknown_topics),
            generated_at=datetime.now(UTC),
        )

    async def _require_access(
        self, course_id: uuid.UUID, student_id: uuid.UUID, actor: User
    ) -> None:
        course = await self.academic_repo.get_course(course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        enrollment = await self.academic_repo.get_enrollment(course_id, student_id)
        if not enrollment or enrollment.status is EnrollmentStatus.REMOVED:
            raise ResourceNotFoundError("Course enrollment not found")
        if actor.role is UserRole.ADMIN:
            return
        if actor.role is UserRole.TEACHER and course.teacher_id == actor.id:
            return
        if actor.role is UserRole.STUDENT and actor.id == student_id:
            return
        raise PermissionDeniedError("You do not have access to this mastery profile")

    @staticmethod
    def _build_topic(
        topic_id: uuid.UUID, title: str, evidence: list[MasteryEvidence]
    ) -> TopicMasteryRead:
        calculation = calculate_mastery(evidence)
        ordered = sorted(evidence, key=lambda item: item.occurred_at, reverse=True)
        return TopicMasteryRead(
            topic_id=topic_id,
            title=title,
            mastery_score=calculation.score if calculation else None,
            confidence=calculation.confidence if calculation else 0,
            trend=calculation.trend if calculation else MasteryTrend.INSUFFICIENT_DATA,
            evidence_count=len(evidence),
            lesson_evidence_count=sum(
                item.source is MasteryEvidenceSource.LESSON_ANALYSIS for item in evidence
            ),
            homework_evidence_count=sum(
                item.source is MasteryEvidenceSource.HOMEWORK_REVIEW for item in evidence
            ),
            needs_attention=calculation.needs_attention if calculation else False,
            last_activity_at=ordered[0].occurred_at if ordered else None,
            evidence=[
                MasteryEvidenceRead(
                    source=item.source,
                    source_id=item.source_id,
                    title=item.title,
                    score=round(item.score),
                    confidence=round(item.confidence, 2),
                    occurred_at=item.occurred_at,
                    details=list(item.details),
                )
                for item in ordered
            ],
        )

    @staticmethod
    def _calculate_overall(topics: list[TopicMasteryRead]) -> tuple[int | None, float]:
        if not topics:
            return None, 0
        total_weight = sum(max(item.confidence, 0.1) for item in topics)
        score = round(
            sum((item.mastery_score or 0) * max(item.confidence, 0.1) for item in topics)
            / total_weight
        )
        confidence = round(sum(item.confidence for item in topics) / len(topics), 2)
        return score, confidence

    @staticmethod
    def _build_recommendations(
        priority_topics: list[TopicMasteryRead], unknown_topics: list[TopicMasteryRead]
    ) -> list[str]:
        recommendations = [
            f"Повторить тему «{item.title}» и выполнить короткое проверочное задание."
            for item in priority_topics[:3]
        ]
        if unknown_topics:
            recommendations.append(
                f"Собрать больше данных по теме «{unknown_topics[0].title}»: "
                "провести разбор на занятии или дать домашнее задание."
            )
        return recommendations
