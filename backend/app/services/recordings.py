import uuid
from datetime import UTC, datetime
from typing import BinaryIO

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.models.academic import Course, Lesson, LessonStatus
from app.models.jobs import BackgroundJob, JobKind
from app.models.recordings import LessonRecording, RecordingStatus
from app.models.user import User, UserRole
from app.queue.base import JobBroker
from app.repositories.academic import AcademicRepository
from app.repositories.jobs import JobRepository
from app.repositories.recordings import RecordingRepository
from app.services.audit import add_audit_log
from app.services.uploads import prepare_upload
from app.storage.base import ObjectStorage


class RecordingService:
    def __init__(self, db: AsyncSession, storage: ObjectStorage | None = None) -> None:
        self.db = db
        self.storage = storage
        self.academic_repo = AcademicRepository(db)
        self.repo = RecordingRepository(db)

    async def register_automatic_recording(
        self,
        lesson_id: uuid.UUID,
        *,
        object_key: str,
        size_bytes: int,
        duration_seconds: int | None,
        actor: User,
        broker: JobBroker,
    ) -> tuple[LessonRecording, BackgroundJob]:
        lesson, _ = await self._require_manage_lesson(lesson_id, actor)
        existing = await self.repo.get_for_lesson(lesson.id)
        if existing:
            job = await JobRepository(self.db).get_by_deduplication_key(
                f"process-lesson-recording:{existing.id}:v1"
            )
            if not job:
                raise ConflictError("This lesson already has a recording")
            return existing, job
        recording = LessonRecording(
            lesson_id=lesson.id,
            uploaded_by_id=actor.id,
            object_key=object_key,
            original_filename=f"lesson-{lesson.id}.mp4",
            content_type="video/mp4",
            size_bytes=max(1, size_bytes),
            checksum_sha256="pending",
            duration_seconds=duration_seconds,
            status=RecordingStatus.QUEUED,
            consent_confirmed_at=lesson.actual_started_at or datetime.now(UTC),
        )
        self.db.add(recording)
        await self.db.flush()
        job = BackgroundJob(
            kind=JobKind.PROCESS_LESSON_RECORDING,
            payload={
                "recording_id": str(recording.id),
                "lesson_id": str(lesson.id),
            },
            deduplication_key=f"process-lesson-recording:{recording.id}:v1",
            created_by_id=actor.id,
            available_at=datetime.now(UTC),
        )
        self.db.add(job)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="lesson.automatic_recording_queued",
            target_type="lesson_recording",
            target_id=str(recording.id),
            details={"lesson_id": str(lesson.id), "object_key": object_key},
        )
        await self.db.commit()
        await broker.enqueue(job.id)
        return recording, job

    async def upload(
        self,
        lesson_id: uuid.UUID,
        *,
        original_filename: str,
        content_type: str,
        file: BinaryIO,
        duration_seconds: int | None,
        consent_confirmed: bool,
        actor: User,
    ) -> LessonRecording:
        if self.storage is None:
            raise RuntimeError("Object storage is required for recording uploads")
        lesson, _ = await self._require_manage_lesson(lesson_id, actor)
        if lesson.status is LessonStatus.CANCELLED:
            raise ConflictError("A recording cannot be attached to a cancelled lesson")
        if not consent_confirmed:
            raise DomainValidationError("Recording consent must be confirmed")
        if await self.repo.get_for_lesson(lesson.id):
            raise ConflictError("This lesson already has a recording")
        upload = await prepare_upload(
            file,
            original_filename=original_filename,
            content_type=content_type,
            allowed_content_types=["audio/"],
        )
        object_key = f"lessons/{lesson.id}/recordings/{uuid.uuid4()}-{upload.safe_filename}"
        await self.storage.put_file(
            object_key,
            file,
            content_type=upload.content_type,
            checksum_sha256=upload.checksum_sha256,
        )
        recording = LessonRecording(
            lesson_id=lesson.id,
            uploaded_by_id=actor.id,
            object_key=object_key,
            original_filename=upload.original_filename,
            content_type=upload.content_type,
            size_bytes=upload.size_bytes,
            checksum_sha256=upload.checksum_sha256,
            duration_seconds=duration_seconds,
            consent_confirmed_at=datetime.now(UTC),
        )
        try:
            self.db.add(recording)
            await self.db.flush()
            add_audit_log(
                self.db,
                actor_user_id=actor.id,
                action="lesson.recording_uploaded",
                target_type="lesson_recording",
                target_id=str(recording.id),
                details={"lesson_id": str(lesson.id), "size_bytes": upload.size_bytes},
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            await self.storage.delete_object(object_key)
            raise
        return recording

    async def list_for_lesson(self, lesson_id: uuid.UUID, actor: User) -> list[LessonRecording]:
        await self._require_view_lesson(lesson_id, actor)
        return await self.repo.list_for_lesson(lesson_id)

    async def get_for_view(
        self, lesson_id: uuid.UUID, recording_id: uuid.UUID, actor: User
    ) -> LessonRecording:
        await self._require_view_lesson(lesson_id, actor)
        recording = await self.repo.get(recording_id)
        if not recording or recording.lesson_id != lesson_id:
            raise ResourceNotFoundError("Lesson recording not found")
        return recording

    async def get_for_manage(
        self, lesson_id: uuid.UUID, recording_id: uuid.UUID, actor: User
    ) -> LessonRecording:
        await self._require_manage_lesson(lesson_id, actor)
        recording = await self.repo.get(recording_id)
        if not recording or recording.lesson_id != lesson_id:
            raise ResourceNotFoundError("Lesson recording not found")
        return recording

    async def delete(self, lesson_id: uuid.UUID, recording_id: uuid.UUID, actor: User) -> None:
        if self.storage is None:
            raise RuntimeError("Object storage is required for recording deletion")
        await self._require_manage_lesson(lesson_id, actor)
        recording = await self.repo.get(recording_id)
        if not recording or recording.lesson_id != lesson_id:
            raise ResourceNotFoundError("Lesson recording not found")
        await self.storage.delete_object(recording.object_key)
        await self.db.delete(recording)
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="lesson.recording_deleted",
            target_type="lesson_recording",
            target_id=str(recording.id),
            details={"lesson_id": str(lesson_id)},
        )
        await self.db.commit()

    async def _require_view_lesson(self, lesson_id: uuid.UUID, actor: User) -> Lesson:
        lesson = await self.academic_repo.get_lesson(lesson_id)
        if not lesson:
            raise ResourceNotFoundError("Lesson not found")
        if actor.role is UserRole.ADMIN or await self.academic_repo.is_lesson_participant(
            lesson.id, actor.id
        ):
            return lesson
        raise PermissionDeniedError("You do not have access to this lesson")

    async def _require_manage_lesson(
        self, lesson_id: uuid.UUID, actor: User
    ) -> tuple[Lesson, Course]:
        lesson = await self.academic_repo.get_lesson(lesson_id)
        if not lesson:
            raise ResourceNotFoundError("Lesson not found")
        course = await self.academic_repo.get_course(lesson.course_id)
        if not course:
            raise ResourceNotFoundError("Course not found")
        if actor.role is not UserRole.ADMIN and course.teacher_id != actor.id:
            raise PermissionDeniedError("Only the course teacher can manage lesson recordings")
        return lesson, course
