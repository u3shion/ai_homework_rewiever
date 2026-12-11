import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.models.academic import EnrollmentStatus
from app.models.jobs import BackgroundJob, JobKind, JobStatus
from app.models.learning_plans import LearningPlanItemStatus, LearningPlanStatus
from app.models.user import User, UserRole
from app.practice_assignment.base import PRACTICE_ASSIGNMENT_VERSION
from app.queue.base import JobBroker
from app.repositories.academic import AcademicRepository
from app.repositories.assignments import AssignmentRepository
from app.repositories.jobs import JobRepository
from app.repositories.learning_plans import LearningPlanRepository
from app.services.audit import add_audit_log


class PracticeAssignmentService:
    def __init__(self, db: AsyncSession, broker: JobBroker | None = None) -> None:
        self.db = db
        self.broker = broker
        self.academic_repo = AcademicRepository(db)
        self.assignment_repo = AssignmentRepository(db)
        self.job_repo = JobRepository(db)
        self.plan_repo = LearningPlanRepository(db)

    async def queue_generation(
        self,
        plan_id: uuid.UUID,
        item_id: uuid.UUID,
        actor: User,
    ) -> BackgroundJob:
        if self.broker is None:
            raise RuntimeError("A job broker is required to generate an assignment")
        plan = await self.plan_repo.get(plan_id)
        if not plan:
            raise ResourceNotFoundError("Learning plan not found")
        item = await self.plan_repo.get_item(item_id)
        if not item or item.plan_id != plan.id:
            raise ResourceNotFoundError("Learning plan item not found")
        course = await self.academic_repo.get_course(plan.course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        if actor.role is not UserRole.ADMIN and (
            actor.role is not UserRole.TEACHER or course.teacher_id != actor.id
        ):
            raise PermissionDeniedError(
                "Only the course teacher can generate an assignment"
            )
        enrollment = await self.academic_repo.get_enrollment(course.id, plan.student_id)
        if not enrollment or enrollment.status is not EnrollmentStatus.ACTIVE:
            raise ConflictError("The target student must be actively enrolled")
        if plan.status is not LearningPlanStatus.PUBLISHED:
            raise ConflictError("Assignments can only be generated from a published plan")
        if item.status in {
            LearningPlanItemStatus.COMPLETED,
            LearningPlanItemStatus.SKIPPED,
        }:
            raise ConflictError("This learning plan item is already finished")
        key = (
            f"generate-practice-assignment:{item.id}:"
            f"{PRACTICE_ASSIGNMENT_VERSION}"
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
                kind=JobKind.GENERATE_PRACTICE_ASSIGNMENT,
                payload={"plan_id": str(plan.id), "item_id": str(item.id)},
                deduplication_key=key,
                created_by_id=actor.id,
                available_at=now,
            )
            self.db.add(job)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="learning_plan.practice_assignment_queued",
            target_type="background_job",
            target_id=str(job.id),
            details={"plan_id": str(plan.id), "item_id": str(item.id)},
        )
        await self.db.commit()
        await self.broker.enqueue(job.id)
        return job
