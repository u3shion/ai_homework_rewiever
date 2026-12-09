import asyncio
import hashlib
import os
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.base import AnalysisTopic, LessonAnalysisContext, LessonAnalyzer
from app.analysis.normalization import normalize_analysis_output
from app.analysis.schemas import LessonAnalysisOutput
from app.diarization.base import SpeakerDiarizer, SpeakerTurn
from app.models.analyses import LessonAnalysis, LessonTopicAssessment
from app.models.jobs import BackgroundJob, JobKind, JobStatus
from app.models.recordings import LessonTranscript, RecordingStatus
from app.models.user import User, UserRole
from app.queue.base import JobBroker
from app.repositories.academic import AcademicRepository
from app.repositories.analyses import AnalysisRepository
from app.repositories.jobs import JobRepository
from app.repositories.recordings import RecordingRepository
from app.repositories.transcripts import TranscriptRepository
from app.storage.base import ObjectStorage
from app.transcription.base import Transcriber, TranscriptionResult


class JobRunner:
    def __init__(
        self,
        db: AsyncSession,
        storage: ObjectStorage,
        broker: JobBroker | None = None,
        transcriber: Transcriber | None = None,
        analyzer: LessonAnalyzer | None = None,
        analysis_max_transcript_chars: int = 60_000,
        diarizer: SpeakerDiarizer | None = None,
    ) -> None:
        self.db = db
        self.storage = storage
        self.broker = broker
        self.transcriber = transcriber
        self.analyzer = analyzer
        self.analysis_max_transcript_chars = analysis_max_transcript_chars
        self.diarizer = diarizer
        self.repo = JobRepository(db)
        self.academic_repo = AcademicRepository(db)
        self.analysis_repo = AnalysisRepository(db)
        self.recording_repo = RecordingRepository(db)
        self.transcript_repo = TranscriptRepository(db)

    async def run(self, job_id: uuid.UUID) -> BackgroundJob | None:
        job = await self.repo.get(job_id, for_update=True)
        if not job or job.status is not JobStatus.QUEUED:
            await self.db.rollback()
            return job
        available_at = job.available_at
        if available_at.tzinfo is None:
            available_at = available_at.replace(tzinfo=UTC)
        if available_at > datetime.now(UTC):
            await self.db.rollback()
            if self.broker:
                await self.broker.enqueue(job.id)
            return job
        job.status = JobStatus.RUNNING
        job.attempts += 1
        job.started_at = datetime.now(UTC)
        job.finished_at = None
        await self.db.commit()
        try:
            result = await self._dispatch(job)
        except Exception as error:
            return await self._handle_failure(job.id, error)
        job = await self.repo.get(job.id, for_update=True)
        if job is None:
            return None
        job.status = JobStatus.SUCCEEDED
        job.result = result
        job.last_error = None
        job.finished_at = datetime.now(UTC)
        await self.db.commit()
        return job

    async def _dispatch(self, job: BackgroundJob) -> dict[str, object]:
        if job.kind is JobKind.PREPARE_RECORDING:
            return await self._prepare_recording(job)
        if job.kind is JobKind.TRANSCRIBE_RECORDING:
            return await self._transcribe_recording(job)
        if job.kind is JobKind.DIARIZE_RECORDING:
            return await self._diarize_recording(job)
        if job.kind is JobKind.ANALYZE_LESSON:
            return await self._analyze_lesson(job)
        raise RuntimeError(f"Unsupported background job kind: {job.kind.value}")

    async def _prepare_recording(self, job: BackgroundJob) -> dict[str, object]:
        recording_id = uuid.UUID(str(job.payload["recording_id"]))
        recording = await self.recording_repo.get(recording_id)
        if not recording:
            raise RuntimeError("Lesson recording no longer exists")
        recording.status = RecordingStatus.PROCESSING
        recording.processing_error = None
        await self.db.commit()
        size_bytes, checksum_sha256 = await asyncio.to_thread(
            self._inspect_object,
            recording.object_key,
        )
        if size_bytes != recording.size_bytes or checksum_sha256 != recording.checksum_sha256:
            raise RuntimeError("Stored recording integrity check failed")
        recording.status = RecordingStatus.READY
        recording.processing_error = None
        return {
            "recording_id": str(recording.id),
            "size_bytes": size_bytes,
            "checksum_sha256": checksum_sha256,
            "ready_for_transcription": True,
        }

    async def _transcribe_recording(self, job: BackgroundJob) -> dict[str, object]:
        if self.transcriber is None:
            raise RuntimeError("A transcription engine is required for this job")
        recording_id = uuid.UUID(str(job.payload["recording_id"]))
        recording = await self.recording_repo.get(recording_id)
        if not recording:
            raise RuntimeError("Lesson recording no longer exists")
        recording.status = RecordingStatus.PROCESSING
        recording.processing_error = None
        await self.db.commit()

        temp_path: Path | None = None
        try:
            temp_path, size_bytes, checksum_sha256 = await asyncio.to_thread(
                self._download_to_temporary_file,
                recording.object_key,
                Path(recording.original_filename).suffix,
            )
            if size_bytes != recording.size_bytes or checksum_sha256 != recording.checksum_sha256:
                raise RuntimeError("Stored recording integrity check failed")
            recording.status = RecordingStatus.TRANSCRIBING
            await self.db.commit()
            result = await asyncio.to_thread(self.transcriber.transcribe, temp_path)
        finally:
            if temp_path is not None:
                await asyncio.to_thread(temp_path.unlink, missing_ok=True)

        transcript = await self.transcript_repo.get_for_recording(recording.id)
        if transcript is None:
            transcript = LessonTranscript(recording_id=recording.id)
            self.db.add(transcript)
        self._apply_transcription_result(transcript, result)
        recording.status = RecordingStatus.READY
        recording.processing_error = None
        await self.db.flush()
        return {
            "recording_id": str(recording.id),
            "transcript_id": str(transcript.id),
            "language": result.language,
            "duration_seconds": result.duration_seconds,
            "segments_count": len(result.segments),
            "characters_count": len(result.text),
        }

    async def _diarize_recording(self, job: BackgroundJob) -> dict[str, object]:
        if self.diarizer is None:
            raise RuntimeError("A speaker diarization engine is required for this job")
        recording_id = uuid.UUID(str(job.payload["recording_id"]))
        transcript_id = uuid.UUID(str(job.payload["transcript_id"]))
        recording = await self.recording_repo.get(recording_id)
        transcript = await self.transcript_repo.get(transcript_id)
        if not recording or not transcript or transcript.recording_id != recording.id:
            raise RuntimeError("Recording or transcript no longer exists")
        temp_path: Path | None = None
        try:
            temp_path, size_bytes, checksum_sha256 = await asyncio.to_thread(
                self._download_to_temporary_file,
                recording.object_key,
                Path(recording.original_filename).suffix,
            )
            if size_bytes != recording.size_bytes or checksum_sha256 != recording.checksum_sha256:
                raise RuntimeError("Stored recording integrity check failed")
            result = await asyncio.to_thread(self.diarizer.diarize, temp_path)
        finally:
            if temp_path is not None:
                await asyncio.to_thread(temp_path.unlink, missing_ok=True)
        transcript.segments = self._assign_speakers(transcript.segments, result.turns)
        transcript.diarization_provider = result.provider
        transcript.diarization_model_name = result.model_name
        transcript.diarized_at = datetime.now(UTC)
        transcript.speaker_revision += 1
        await self.transcript_repo.clear_speaker_assignments(transcript.id)
        await self.db.flush()
        labels = sorted(
            {
                str(segment["speaker_label"])
                for segment in transcript.segments
                if segment.get("speaker_label")
            }
        )
        return {
            "recording_id": str(recording.id),
            "transcript_id": str(transcript.id),
            "speaker_labels": labels,
            "speaker_count": len(labels),
            "speaker_revision": transcript.speaker_revision,
            "provider": result.provider,
            "model": result.model_name,
        }

    async def _analyze_lesson(self, job: BackgroundJob) -> dict[str, object]:
        if self.analyzer is None:
            raise RuntimeError("A lesson analysis engine is required for this job")
        lesson_id = uuid.UUID(str(job.payload["lesson_id"]))
        student_id = uuid.UUID(str(job.payload["student_id"]))
        transcript_id = uuid.UUID(str(job.payload["transcript_id"]))
        lesson = await self.academic_repo.get_lesson(lesson_id)
        student = await self.db.get(User, student_id)
        transcript = await self.transcript_repo.get(transcript_id)
        recording = await self.recording_repo.get_for_lesson(lesson_id)
        if not lesson or not student or student.role is not UserRole.STUDENT:
            raise RuntimeError("Lesson or student no longer exists")
        if not transcript or not recording or transcript.recording_id != recording.id:
            raise RuntimeError("The lesson transcript no longer exists")
        topic_rows = await self.academic_repo.list_lesson_topics(lesson.id)
        speaker_assignments = await self.transcript_repo.list_speaker_assignments(transcript.id)
        speaker_users = {assignment.speaker_label: user for assignment, user in speaker_assignments}
        segment_labels = {
            str(segment.get("speaker_label"))
            for segment in transcript.segments
            if segment.get("speaker_label")
        }
        assigned_labels = set(speaker_users)
        has_student_speech = any(
            user.id == student.id and label in segment_labels
            for label, user in speaker_users.items()
        )
        student_labels = {
            label for label, user in speaker_users.items() if user.id == student.id
        }
        student_segments = [
            segment
            for segment in transcript.segments
            if segment.get("speaker_label") in student_labels
        ]
        student_speech_seconds = sum(
            max(
                0.0,
                float(segment.get("end", 0)) - float(segment.get("start", 0)),
            )
            for segment in student_segments
        )
        has_speaker_labels = bool(segment_labels) and segment_labels <= assigned_labels
        has_speaker_labels = has_speaker_labels and has_student_speech
        context = LessonAnalysisContext(
            lesson_title=lesson.title,
            student_name=student.full_name,
            transcript=self._format_transcript(transcript, speaker_users),
            topics=[
                AnalysisTopic(id=topic.id, title=topic.title, goal=link.goal.value)
                for link, topic in topic_rows
            ],
            transcript_duration_seconds=transcript.duration_seconds,
            student_speech_segment_count=len(student_segments),
            student_speech_seconds=student_speech_seconds,
            transcript_has_speaker_labels=has_speaker_labels,
        )
        output = await self.analyzer.analyze(context)
        output = normalize_analysis_output(output, context)
        speaker_limitation = "В транскрипте нет меток говорящих."
        if (
            not context.transcript_has_speaker_labels
            and speaker_limitation not in output.limitations
        ):
            output.limitations.append(speaker_limitation)
        analysis = await self.analysis_repo.get_for_lesson_student(lesson.id, student.id)
        if analysis is None:
            analysis = LessonAnalysis(
                lesson_id=lesson.id,
                transcript_id=transcript.id,
                student_id=student.id,
            )
            self.db.add(analysis)
        self._apply_analysis_output(analysis, output)
        if not context.transcript_has_speaker_labels:
            analysis.strengths = []
            analysis.difficulties = []
        analysis.provider = self.analyzer.provider
        analysis.model_name = self.analyzer.model_name
        analysis.prompt_version = self.analyzer.prompt_version
        analysis.transcript_speaker_revision = transcript.speaker_revision
        analysis.transcript_id = transcript.id
        await self.db.flush()
        valid_topics = {topic.id: topic for _, topic in topic_rows}
        assessments_by_title: dict[str, LessonTopicAssessment] = {}
        for item in output.topic_assessments:
            topic_id = (
                item.topic_id
                if item.topic_id is not None and item.topic_id in valid_topics
                else None
            )
            topic_title = (
                valid_topics[item.topic_id].title
                if item.topic_id is not None and item.topic_id in valid_topics
                else item.topic_title
            )
            confidence = item.confidence
            mastery_score = item.mastery_score
            if not context.transcript_has_speaker_labels:
                mastery_score = None
                confidence = min(confidence, 0.25)
            if mastery_score is None:
                confidence = min(confidence, 0.25)
            assessment = LessonTopicAssessment(
                analysis_id=analysis.id,
                topic_id=topic_id,
                topic_title=topic_title,
                mastery_score=mastery_score,
                confidence=confidence,
                evidence=item.evidence,
                needs_review=item.needs_review or mastery_score is None,
            )
            assessments_by_title.setdefault(topic_title.casefold(), assessment)
        assessments = list(assessments_by_title.values())
        await self.analysis_repo.replace_topic_assessments(analysis.id, assessments)
        await self.db.flush()
        return {
            "analysis_id": str(analysis.id),
            "lesson_id": str(lesson.id),
            "student_id": str(student.id),
            "topic_assessments_count": len(assessments),
            "model": self.analyzer.model_name,
        }

    async def _handle_failure(self, job_id: uuid.UUID, error: Exception) -> BackgroundJob | None:
        await self.db.rollback()
        job = await self.repo.get(job_id, for_update=True)
        if not job:
            return None
        message = str(error)[:5000] or error.__class__.__name__
        retry = job.attempts < job.max_attempts
        job.status = JobStatus.QUEUED if retry else JobStatus.FAILED
        job.last_error = message
        job.finished_at = None if retry else datetime.now(UTC)
        if job.kind in {JobKind.PREPARE_RECORDING, JobKind.TRANSCRIBE_RECORDING}:
            recording_id = uuid.UUID(str(job.payload["recording_id"]))
            recording = await self.recording_repo.get(recording_id)
            if recording:
                recording.status = RecordingStatus.QUEUED if retry else RecordingStatus.FAILED
                recording.processing_error = message
        await self.db.commit()
        if retry and self.broker:
            await self.broker.enqueue(job.id)
        return job

    def _inspect_object(self, object_key: str) -> tuple[int, str]:
        digest = hashlib.sha256()
        size = 0
        for chunk in self.storage.iter_object(object_key):
            size += len(chunk)
            digest.update(chunk)
        return size, digest.hexdigest()

    def _download_to_temporary_file(
        self,
        object_key: str,
        suffix: str,
    ) -> tuple[Path, int, str]:
        digest = hashlib.sha256()
        size = 0
        descriptor, raw_path = tempfile.mkstemp(suffix=suffix[:20])
        path = Path(raw_path)
        try:
            with os.fdopen(descriptor, "wb") as target:
                for chunk in self.storage.iter_object(object_key):
                    target.write(chunk)
                    size += len(chunk)
                    digest.update(chunk)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return path, size, digest.hexdigest()

    def _format_transcript(
        self, transcript: LessonTranscript, speaker_users: dict[str, User]
    ) -> str:
        lines = []
        for segment in transcript.segments:
            start = float(segment.get("start", 0))
            end = float(segment.get("end", start))
            text = str(segment.get("text", "")).strip()
            if text:
                speaker_label = str(segment.get("speaker_label") or "")
                user = speaker_users.get(speaker_label)
                speaker = user.full_name if user else speaker_label
                prefix = f" {speaker}:" if speaker else ""
                lines.append(f"[{_timestamp(start)}–{_timestamp(end)}]{prefix} {text}")
        formatted = "\n".join(lines) if lines else transcript.text
        return formatted[: self.analysis_max_transcript_chars]

    @staticmethod
    def _assign_speakers(
        segments: list[dict[str, object]], turns: list[SpeakerTurn]
    ) -> list[dict[str, object]]:
        assigned: list[dict[str, object]] = []
        for segment in segments:
            start = float(segment.get("start", 0))
            end = float(segment.get("end", start))
            overlap_by_speaker: dict[str, float] = {}
            for turn in turns:
                overlap = max(0.0, min(end, turn.end) - max(start, turn.start))
                if overlap > 0:
                    overlap_by_speaker[turn.speaker_label] = (
                        overlap_by_speaker.get(turn.speaker_label, 0.0) + overlap
                    )
            speaker_label = (
                max(overlap_by_speaker, key=overlap_by_speaker.get)
                if overlap_by_speaker
                else None
            )
            assigned.append({**segment, "speaker_label": speaker_label})
        return assigned

    @staticmethod
    def _apply_transcription_result(
        transcript: LessonTranscript,
        result: TranscriptionResult,
    ) -> None:
        transcript.provider = result.provider
        transcript.model_name = result.model_name
        transcript.language = result.language
        transcript.language_probability = result.language_probability
        transcript.duration_seconds = result.duration_seconds
        transcript.text = result.text
        transcript.segments = [
            {
                "start": segment.start,
                "end": segment.end,
                "text": segment.text,
                "avg_logprob": segment.avg_logprob,
                "no_speech_probability": segment.no_speech_probability,
            }
            for segment in result.segments
        ]

    @staticmethod
    def _apply_analysis_output(
        analysis: LessonAnalysis,
        output: LessonAnalysisOutput,
    ) -> None:
        analysis.summary = output.summary
        analysis.key_points = output.key_points
        analysis.strengths = output.strengths
        analysis.difficulties = [item.model_dump(mode="json") for item in output.difficulties]
        analysis.time_allocation = [
            item.model_dump(mode="json") for item in output.time_allocation
        ]
        analysis.recommendations = output.recommendations
        analysis.learning_plan = [
            item.model_dump(mode="json") for item in output.learning_plan
        ]
        analysis.limitations = output.limitations


def _timestamp(seconds: float) -> str:
    whole_seconds = max(0, int(seconds))
    minutes, remainder = divmod(whole_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return (
        f"{hours:02d}:{minutes:02d}:{remainder:02d}"
        if hours
        else f"{minutes:02d}:{remainder:02d}"
    )
