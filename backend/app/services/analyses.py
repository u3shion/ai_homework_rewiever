import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.base import LESSON_ANALYSIS_VERSION
from app.core.exceptions import (
    ConflictError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.models.academic import Course, Lesson, LessonParticipant, ParticipantRole
from app.models.jobs import BackgroundJob, JobKind, JobStatus
from app.models.user import User, UserRole
from app.queue.base import JobBroker
from app.repositories.academic import AcademicRepository
from app.repositories.analyses import AnalysisRepository
from app.repositories.jobs import JobRepository
from app.repositories.recordings import RecordingRepository
from app.repositories.transcripts import TranscriptRepository
from app.schemas.analyses import LessonAnalysisRead, LessonTopicAssessmentRead
from app.services.audit import add_audit_log


class LessonAnalysisService:
    def __init__(self, db: AsyncSession, broker: JobBroker | None = None) -> None:
        self.db = db
        self.broker = broker
        self.academic_repo = AcademicRepository(db)
        self.analysis_repo = AnalysisRepository(db)
        self.job_repo = JobRepository(db)
        self.recording_repo = RecordingRepository(db)
        self.transcript_repo = TranscriptRepository(db)

    async def queue(
        self,
        lesson_id: uuid.UUID,
        student_id: uuid.UUID,
        actor: User,
    ) -> BackgroundJob:
        if self.broker is None:
            raise RuntimeError("A job broker is required to queue lesson analysis")
        lesson, course = await self._require_managed_lesson(lesson_id, actor)
        participant = await self.db.get(LessonParticipant, (lesson.id, student_id))
        if not participant or participant.role is not ParticipantRole.STUDENT:
            raise ResourceNotFoundError("Student is not a participant of this lesson")
        recording = await self.recording_repo.get_for_lesson(lesson.id)
        if not recording:
            raise ConflictError("The lesson has no recording")
        transcript = await self.transcript_repo.get_for_recording(recording.id)
        if not transcript:
            raise ConflictError("The recording must be transcribed before analysis")

        key = (
            f"analyze-lesson:{lesson.id}:{student_id}:{LESSON_ANALYSIS_VERSION}:"
            f"speakers-{transcript.speaker_revision}"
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
                kind=JobKind.ANALYZE_LESSON,
                payload={
                    "lesson_id": str(lesson.id),
                    "student_id": str(student_id),
                    "transcript_id": str(transcript.id),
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
            action="lesson.analysis_queued",
            target_type="background_job",
            target_id=str(job.id),
            details={
                "lesson_id": str(lesson.id),
                "student_id": str(student_id),
                "course_id": str(course.id),
            },
        )
        await self.db.commit()
        await self.broker.enqueue(job.id)
        return job

    async def get_for_view(
        self,
        lesson_id: uuid.UUID,
        student_id: uuid.UUID,
        actor: User,
    ) -> LessonAnalysisRead:
        await self._require_analysis_access(lesson_id, student_id, actor)
        analysis = await self.analysis_repo.get_for_lesson_student(lesson_id, student_id)
        if not analysis:
            raise ResourceNotFoundError("Lesson analysis not found")
        assessments = await self.analysis_repo.list_topic_assessments(analysis.id)
        return LessonAnalysisRead(
            id=analysis.id,
            lesson_id=analysis.lesson_id,
            transcript_id=analysis.transcript_id,
            student_id=analysis.student_id,
            provider=analysis.provider,
            model_name=analysis.model_name,
            prompt_version=analysis.prompt_version,
            transcript_speaker_revision=analysis.transcript_speaker_revision,
            summary=analysis.summary,
            key_points=analysis.key_points,
            strengths=analysis.strengths,
            difficulties=analysis.difficulties,
            time_allocation=analysis.time_allocation,
            topic_assessments=[
                LessonTopicAssessmentRead.model_validate(item) for item in assessments
            ],
            recommendations=analysis.recommendations,
            learning_plan=analysis.learning_plan,
            limitations=analysis.limitations,
            created_at=analysis.created_at,
            updated_at=analysis.updated_at,
        )

    async def _require_managed_lesson(
        self, lesson_id: uuid.UUID, actor: User
    ) -> tuple[Lesson, Course]:
        lesson = await self.academic_repo.get_lesson(lesson_id)
        if not lesson:
            raise ResourceNotFoundError("Lesson not found")
        course = await self.academic_repo.get_course(lesson.course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        if actor.role is not UserRole.ADMIN and course.teacher_id != actor.id:
            raise PermissionDeniedError("Only the course teacher can request lesson analysis")
        return lesson, course

    async def _require_analysis_access(
        self, lesson_id: uuid.UUID, student_id: uuid.UUID, actor: User
    ) -> None:
        lesson = await self.academic_repo.get_lesson(lesson_id)
        if not lesson:
            raise ResourceNotFoundError("Lesson not found")
        if actor.role is UserRole.STUDENT:
            if actor.id != student_id or not await self.academic_repo.is_lesson_participant(
                lesson.id, actor.id
            ):
                raise PermissionDeniedError("You do not have access to this lesson analysis")
            return
        course = await self.academic_repo.get_course(lesson.course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        if actor.role is not UserRole.ADMIN and course.teacher_id != actor.id:
            raise PermissionDeniedError("You do not have access to this lesson analysis")
