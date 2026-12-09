import hashlib
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.learning_plan.base import LEARNING_PLAN_VERSION
from app.models.academic import EnrollmentStatus
from app.models.jobs import BackgroundJob, JobKind, JobStatus
from app.models.learning_plans import (
    LearningPlan,
    LearningPlanItem,
    LearningPlanItemSource,
    LearningPlanItemStatus,
    LearningPlanStatus,
)
from app.models.user import User, UserRole
from app.queue.base import JobBroker
from app.repositories.academic import AcademicRepository
from app.repositories.jobs import JobRepository
from app.repositories.learning_plans import LearningPlanRepository
from app.schemas.learning_plans import (
    LearningPlanItemCreate,
    LearningPlanItemRead,
    LearningPlanItemStatusUpdate,
    LearningPlanItemUpdate,
    LearningPlanRead,
    LearningPlanUpdate,
)
from app.services.audit import add_audit_log
from app.services.mastery import MasteryService

ITEM_TRANSITIONS: dict[LearningPlanItemStatus, set[LearningPlanItemStatus]] = {
    LearningPlanItemStatus.TODO: {
        LearningPlanItemStatus.IN_PROGRESS,
        LearningPlanItemStatus.COMPLETED,
        LearningPlanItemStatus.SKIPPED,
    },
    LearningPlanItemStatus.IN_PROGRESS: {
        LearningPlanItemStatus.TODO,
        LearningPlanItemStatus.COMPLETED,
        LearningPlanItemStatus.SKIPPED,
    },
    LearningPlanItemStatus.COMPLETED: {LearningPlanItemStatus.IN_PROGRESS},
    LearningPlanItemStatus.SKIPPED: {LearningPlanItemStatus.TODO},
}


class LearningPlanService:
    def __init__(self, db: AsyncSession, broker: JobBroker | None = None) -> None:
        self.db = db
        self.broker = broker
        self.academic_repo = AcademicRepository(db)
        self.repo = LearningPlanRepository(db)
        self.job_repo = JobRepository(db)

    async def queue_generation(
        self, course_id: uuid.UUID, student_id: uuid.UUID, actor: User
    ) -> BackgroundJob:
        if self.broker is None:
            raise RuntimeError("A job broker is required to generate a learning plan")
        await self._require_manage_access(course_id, student_id, actor)
        profile = await MasteryService(self.db).get_student_profile(
            course_id, student_id, actor
        )
        known_topics = [item for item in profile.topics if item.mastery_score is not None]
        if not known_topics:
            raise ConflictError("Learning plan generation requires mastery evidence")
        completed_items = await self.repo.list_completed_titles(course_id, student_id)
        fingerprint_payload = {
            "topics": [
                {
                    "topic_id": str(item.topic_id),
                    "score": item.mastery_score,
                    "confidence": item.confidence,
                    "trend": item.trend.value,
                    "evidence": [str(source.source_id) for source in item.evidence],
                }
                for item in known_topics
            ],
            "completed_items": completed_items,
        }
        fingerprint = hashlib.sha256(
            json.dumps(fingerprint_payload, sort_keys=True).encode()
        ).hexdigest()[:20]
        key = (
            f"generate-learning-plan:{course_id}:{student_id}:"
            f"{LEARNING_PLAN_VERSION}:{fingerprint}"
        )
        job = await self.job_repo.get_by_deduplication_key(key)
        if job and job.status is not JobStatus.FAILED:
            if job.status is JobStatus.QUEUED:
                await self.broker.enqueue(job.id)
            return job
        now = datetime.now(UTC)
        if job:
            job.status = JobStatus.QUEUED
            job.result = None
            job.attempts = 0
            job.last_error = None
            job.available_at = now
            job.started_at = None
            job.finished_at = None
            job.created_by_id = actor.id
        else:
            job = BackgroundJob(
                kind=JobKind.GENERATE_LEARNING_PLAN,
                payload={
                    "course_id": str(course_id),
                    "student_id": str(student_id),
                },
                deduplication_key=key,
                created_by_id=actor.id,
                available_at=now,
            )
            self.db.add(job)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="learning_plan.generation_queued",
            target_type="background_job",
            target_id=str(job.id),
            details={"course_id": str(course_id), "student_id": str(student_id)},
        )
        await self.db.commit()
        await self.broker.enqueue(job.id)
        return job

    async def get_current(
        self, course_id: uuid.UUID, student_id: uuid.UUID, actor: User
    ) -> LearningPlanRead:
        await self._require_view_access(course_id, student_id, actor)
        if actor.role is UserRole.STUDENT:
            plan = await self.repo.get_latest_published(course_id, student_id)
        else:
            plan = await self.repo.get_latest_draft(course_id, student_id)
            plan = plan or await self.repo.get_latest_published(course_id, student_id)
        if not plan:
            raise ResourceNotFoundError("Learning plan not found")
        return await self._to_read(plan)

    async def get_by_id(self, plan_id: uuid.UUID, actor: User) -> LearningPlanRead:
        plan = await self._get_plan(plan_id)
        await self._require_view_access(plan.course_id, plan.student_id, actor)
        if (
            actor.role is UserRole.STUDENT
            and plan.status is not LearningPlanStatus.PUBLISHED
            and plan.published_at is None
        ):
            raise PermissionDeniedError("The learning plan has not been published")
        return await self._to_read(plan)

    async def update_plan(
        self, plan_id: uuid.UUID, payload: LearningPlanUpdate, actor: User
    ) -> LearningPlanRead:
        plan = await self._get_managed_draft(plan_id, actor)
        updates = payload.model_dump(exclude_unset=True)
        for field, value in updates.items():
            if value is None:
                raise DomainValidationError(f"{field} cannot be null")
            setattr(plan, field, value.strip())
        await self.db.flush()
        await self.db.commit()
        return await self._to_read(plan)

    async def add_item(
        self, plan_id: uuid.UUID, payload: LearningPlanItemCreate, actor: User
    ) -> LearningPlanItem:
        plan = await self._get_managed_draft(plan_id, actor)
        await self._validate_topic(plan, payload.topic_id)
        self._validate_due_at(payload.due_at)
        item = LearningPlanItem(
            plan_id=plan.id,
            topic_id=payload.topic_id,
            kind=payload.kind,
            source=LearningPlanItemSource.TEACHER,
            title=payload.title.strip(),
            description=payload.description.strip(),
            expected_outcome=payload.expected_outcome.strip(),
            priority=payload.priority,
            estimated_minutes=payload.estimated_minutes,
            due_at=payload.due_at,
            position=payload.position,
        )
        self.db.add(item)
        await self.db.flush()
        await self.db.refresh(item)
        await self.db.commit()
        return item

    async def update_item(
        self,
        plan_id: uuid.UUID,
        item_id: uuid.UUID,
        payload: LearningPlanItemUpdate,
        actor: User,
    ) -> LearningPlanItem:
        await self._get_managed_draft(plan_id, actor)
        item = await self._get_plan_item(plan_id, item_id)
        updates = payload.model_dump(exclude_unset=True)
        if "topic_id" in updates:
            plan = await self._get_plan(plan_id)
            await self._validate_topic(plan, updates["topic_id"])
        if "due_at" in updates:
            self._validate_due_at(updates["due_at"])
        required_fields = {
            "kind",
            "title",
            "description",
            "expected_outcome",
            "priority",
            "estimated_minutes",
            "position",
        }
        for field in required_fields & updates.keys():
            if updates[field] is None:
                raise DomainValidationError(f"{field} cannot be null")
        for field in {"title", "description", "expected_outcome"} & updates.keys():
            updates[field] = updates[field].strip()
        for field, value in updates.items():
            setattr(item, field, value)
        item.source = LearningPlanItemSource.TEACHER
        await self.db.flush()
        await self.db.refresh(item)
        await self.db.commit()
        return item

    async def delete_item(
        self, plan_id: uuid.UUID, item_id: uuid.UUID, actor: User
    ) -> None:
        await self._get_managed_draft(plan_id, actor)
        item = await self._get_plan_item(plan_id, item_id)
        await self.db.delete(item)
        await self.db.commit()

    async def publish(self, plan_id: uuid.UUID, actor: User) -> LearningPlanRead:
        plan = await self._get_managed_draft(plan_id, actor)
        if not await self.repo.list_items(plan.id):
            raise ConflictError("A learning plan must contain at least one item")
        await self.repo.archive_published(plan.course_id, plan.student_id)
        now = datetime.now(UTC)
        plan.status = LearningPlanStatus.PUBLISHED
        plan.published_at = now
        plan.published_by_id = actor.id
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="learning_plan.published",
            target_type="learning_plan",
            target_id=str(plan.id),
            details={"course_id": str(plan.course_id), "student_id": str(plan.student_id)},
        )
        await self.db.flush()
        await self.db.commit()
        return await self._to_read(plan)

    async def set_item_status(
        self,
        plan_id: uuid.UUID,
        item_id: uuid.UUID,
        payload: LearningPlanItemStatusUpdate,
        actor: User,
    ) -> LearningPlanItem:
        plan = await self._get_plan(plan_id)
        await self._require_view_access(plan.course_id, plan.student_id, actor)
        if plan.status is not LearningPlanStatus.PUBLISHED:
            raise ConflictError("Only published learning plan items can be updated")
        item = await self._get_plan_item(plan.id, item_id)
        if payload.status == item.status:
            return item
        if payload.status not in ITEM_TRANSITIONS[item.status]:
            raise ConflictError(
                f"Item cannot transition from {item.status.value} to {payload.status.value}"
            )
        item.status = payload.status
        item.completed_at = (
            datetime.now(UTC)
            if payload.status is LearningPlanItemStatus.COMPLETED
            else None
        )
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="learning_plan.item_status_updated",
            target_type="learning_plan_item",
            target_id=str(item.id),
            details={"status": item.status.value},
        )
        await self.db.flush()
        await self.db.refresh(item)
        await self.db.commit()
        return item

    async def _get_managed_draft(
        self, plan_id: uuid.UUID, actor: User
    ) -> LearningPlan:
        plan = await self._get_plan(plan_id)
        await self._require_manage_access(plan.course_id, plan.student_id, actor)
        if plan.status is not LearningPlanStatus.DRAFT:
            raise ConflictError("Only a draft learning plan can be edited")
        return plan

    async def _get_plan(self, plan_id: uuid.UUID) -> LearningPlan:
        plan = await self.repo.get(plan_id)
        if not plan:
            raise ResourceNotFoundError("Learning plan not found")
        return plan

    async def _get_plan_item(
        self, plan_id: uuid.UUID, item_id: uuid.UUID
    ) -> LearningPlanItem:
        item = await self.repo.get_item(item_id)
        if not item or item.plan_id != plan_id:
            raise ResourceNotFoundError("Learning plan item not found")
        return item

    async def _require_view_access(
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
        raise PermissionDeniedError("You do not have access to this learning plan")

    async def _require_manage_access(
        self, course_id: uuid.UUID, student_id: uuid.UUID, actor: User
    ) -> None:
        if actor.role not in {UserRole.TEACHER, UserRole.ADMIN}:
            raise PermissionDeniedError("Only a teacher can manage a learning plan")
        await self._require_view_access(course_id, student_id, actor)

    async def _validate_topic(
        self, plan: LearningPlan, topic_id: uuid.UUID | None
    ) -> None:
        if topic_id is None:
            return
        course = await self.academic_repo.get_course(plan.course_id)
        topic = await self.academic_repo.get_topic(topic_id)
        if not course or not topic or topic.subject_id != course.subject_id or topic.is_archived:
            raise DomainValidationError("The topic must belong to the course subject")

    @staticmethod
    def _validate_due_at(value: datetime | None) -> None:
        if value is not None and value.tzinfo is None:
            raise DomainValidationError("due_at must include a timezone")

    async def _to_read(self, plan: LearningPlan) -> LearningPlanRead:
        await self.db.refresh(plan)
        items = await self.repo.list_items(plan.id)
        return LearningPlanRead(
            id=plan.id,
            course_id=plan.course_id,
            student_id=plan.student_id,
            version=plan.version,
            status=plan.status,
            title=plan.title,
            summary=plan.summary,
            objective=plan.objective,
            provider=plan.provider,
            model_name=plan.model_name,
            prompt_version=plan.prompt_version,
            limitations=plan.limitations,
            published_at=plan.published_at,
            published_by_id=plan.published_by_id,
            items=[LearningPlanItemRead.model_validate(item) for item in items],
            created_at=plan.created_at,
            updated_at=plan.updated_at,
        )
