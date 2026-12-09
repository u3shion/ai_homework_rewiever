import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, PermissionDeniedError, ResourceNotFoundError
from app.models.jobs import BackgroundJob, JobKind, JobStatus
from app.models.recordings import RecordingStatus
from app.models.user import User, UserRole
from app.queue.base import JobBroker
from app.repositories.jobs import JobRepository
from app.repositories.transcripts import TranscriptRepository
from app.services.audit import add_audit_log
from app.services.recordings import RecordingService


class JobService:
    def __init__(self, db: AsyncSession, broker: JobBroker) -> None:
        self.db = db
        self.broker = broker
        self.repo = JobRepository(db)
        self.transcript_repo = TranscriptRepository(db)

    async def queue_recording_processing(
        self,
        lesson_id: uuid.UUID,
        recording_id: uuid.UUID,
        actor: User,
    ) -> BackgroundJob:
        recording = await RecordingService(self.db).get_for_view(lesson_id, recording_id, actor)
        deduplication_key = f"transcribe-recording:{recording.id}"
        job = await self.repo.get_by_deduplication_key(deduplication_key)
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
                kind=JobKind.TRANSCRIBE_RECORDING,
                payload={"recording_id": str(recording.id), "lesson_id": str(lesson_id)},
                deduplication_key=deduplication_key,
                created_by_id=actor.id,
                available_at=now,
            )
            self.db.add(job)
        recording.status = RecordingStatus.QUEUED
        recording.processing_error = None
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="lesson.recording_processing_queued",
            target_type="background_job",
            target_id=str(job.id),
            details={"recording_id": str(recording.id)},
        )
        await self.db.commit()
        await self.broker.enqueue(job.id)
        return job

    async def get_for_view(self, job_id: uuid.UUID, actor: User) -> BackgroundJob:
        job = await self.repo.get(job_id)
        if not job:
            raise ResourceNotFoundError("Background job not found")
        if actor.role is not UserRole.ADMIN and job.created_by_id != actor.id:
            raise PermissionDeniedError("You do not have access to this background job")
        return job

    async def queue_recording_diarization(
        self,
        lesson_id: uuid.UUID,
        recording_id: uuid.UUID,
        actor: User,
    ) -> BackgroundJob:
        recording = await RecordingService(self.db).get_for_manage(
            lesson_id, recording_id, actor
        )
        transcript = await self.transcript_repo.get_for_recording(recording.id)
        if not transcript:
            raise ConflictError("The recording must be transcribed before diarization")
        deduplication_key = f"diarize-recording:{recording.id}:v1"
        job = await self.repo.get_by_deduplication_key(deduplication_key)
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
                kind=JobKind.DIARIZE_RECORDING,
                payload={
                    "recording_id": str(recording.id),
                    "transcript_id": str(transcript.id),
                    "lesson_id": str(lesson_id),
                },
                deduplication_key=deduplication_key,
                created_by_id=actor.id,
                available_at=now,
            )
            self.db.add(job)
        await self.db.flush()
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="lesson.recording_diarization_queued",
            target_type="background_job",
            target_id=str(job.id),
            details={"recording_id": str(recording.id), "transcript_id": str(transcript.id)},
        )
        await self.db.commit()
        await self.broker.enqueue(job.id)
        return job
