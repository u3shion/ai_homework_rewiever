import asyncio
import hashlib
import os
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_review.base import (
    AIReviewAttachmentContext,
    AIReviewCriterionContext,
    AIReviewItemContext,
    SubmissionAIReviewAnalyzer,
    SubmissionAIReviewContext,
)
from app.ai_review.normalization import normalize_ai_review_output
from app.analysis.base import AnalysisTopic, LessonAnalysisContext, LessonAnalyzer
from app.analysis.normalization import normalize_analysis_output
from app.analysis.schemas import LessonAnalysisOutput
from app.diarization.base import SpeakerDiarizer, SpeakerTurn
from app.learning_plan.base import (
    LearningPlanContext,
    LearningPlanGenerator,
    LearningPlanTopicContext,
)
from app.learning_plan.normalization import normalize_learning_plan_output
from app.models.academic import ParticipantRole
from app.models.ai_reviews import (
    AIReviewCriterionAssessment,
    AIReviewDraft,
    AIReviewFinding,
    AIReviewStatus,
)
from app.models.analyses import LessonAnalysis, LessonTopicAssessment
from app.models.assignments import (
    Assignment,
    AssignmentItem,
    AssignmentItemType,
    AssignmentTopic,
    RubricCriterion,
    SubmissionStatus,
)
from app.models.jobs import BackgroundJob, JobKind, JobStatus
from app.models.learning_plans import (
    LearningPlan,
    LearningPlanItem,
    LearningPlanItemKind,
    LearningPlanItemSource,
    LearningPlanPriority,
)
from app.models.recordings import LessonTranscript, RecordingStatus, TranscriptSpeaker
from app.models.user import User, UserRole
from app.practice_assignment.base import (
    PracticeAssignmentContext,
    PracticeAssignmentGenerator,
)
from app.practice_assignment.normalization import normalize_practice_assignment_output
from app.queue.base import JobBroker
from app.repositories.academic import AcademicRepository
from app.repositories.ai_reviews import AIReviewRepository
from app.repositories.analyses import AnalysisRepository
from app.repositories.assignments import AssignmentRepository
from app.repositories.jobs import JobRepository
from app.repositories.learning_plans import LearningPlanRepository
from app.repositories.recordings import RecordingRepository
from app.repositories.transcripts import TranscriptRepository
from app.services.audit import add_audit_log
from app.services.mastery import MasteryService
from app.speaker_resolution.base import SpeakerResolutionContext, SpeakerRoleResolver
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
        ai_reviewer: SubmissionAIReviewAnalyzer | None = None,
        learning_plan_generator: LearningPlanGenerator | None = None,
        practice_assignment_generator: PracticeAssignmentGenerator | None = None,
        speaker_role_resolver: SpeakerRoleResolver | None = None,
    ) -> None:
        self.db = db
        self.storage = storage
        self.broker = broker
        self.transcriber = transcriber
        self.analyzer = analyzer
        self.analysis_max_transcript_chars = analysis_max_transcript_chars
        self.diarizer = diarizer
        self.ai_reviewer = ai_reviewer
        self.learning_plan_generator = learning_plan_generator
        self.practice_assignment_generator = practice_assignment_generator
        self.speaker_role_resolver = speaker_role_resolver
        self.repo = JobRepository(db)
        self.academic_repo = AcademicRepository(db)
        self.analysis_repo = AnalysisRepository(db)
        self.ai_review_repo = AIReviewRepository(db)
        self.assignment_repo = AssignmentRepository(db)
        self.learning_plan_repo = LearningPlanRepository(db)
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
        if job.kind is JobKind.ANALYZE_SUBMISSION:
            return await self._analyze_submission(job)
        if job.kind is JobKind.GENERATE_LEARNING_PLAN:
            return await self._generate_learning_plan(job)
        if job.kind is JobKind.GENERATE_PRACTICE_ASSIGNMENT:
            return await self._generate_practice_assignment(job)
        if job.kind is JobKind.PROCESS_LESSON_RECORDING:
            return await self._process_lesson_recording(job)
        raise RuntimeError(f"Unsupported background job kind: {job.kind.value}")

    async def _process_lesson_recording(
        self, job: BackgroundJob
    ) -> dict[str, object]:
        recording_id = uuid.UUID(str(job.payload["recording_id"]))
        lesson_id = uuid.UUID(str(job.payload["lesson_id"]))
        recording = await self.recording_repo.get(recording_id)
        if not recording or recording.lesson_id != lesson_id:
            raise RuntimeError("Automatic lesson recording no longer exists")
        recording.status = RecordingStatus.PROCESSING
        recording.processing_error = None
        await self.db.commit()
        size_bytes, checksum_sha256 = await asyncio.to_thread(
            self._inspect_object, recording.object_key
        )
        if size_bytes <= 0:
            raise RuntimeError("LiveKit produced an empty lesson recording")
        recording.size_bytes = size_bytes
        recording.checksum_sha256 = checksum_sha256
        await self.db.commit()

        transcription = await self._transcribe_recording(job)
        transcript_id = uuid.UUID(str(transcription["transcript_id"]))
        job.payload = {**job.payload, "transcript_id": str(transcript_id)}
        recording.status = RecordingStatus.PROCESSING
        await self.db.commit()
        diarization = await self._diarize_recording(job)
        speaker_resolution = await self._resolve_one_on_one_speakers(
            lesson_id=lesson_id,
            transcript_id=transcript_id,
            actor_id=job.created_by_id,
        )

        participant_rows = await self.academic_repo.list_lesson_participants(lesson_id)
        analysis_ids: list[str] = []
        for participant, user in participant_rows:
            if participant.role is not ParticipantRole.STUDENT:
                continue
            job.payload = {
                **job.payload,
                "student_id": str(user.id),
                "transcript_id": str(transcript_id),
            }
            result = await self._analyze_lesson(job)
            analysis_ids.append(str(result["analysis_id"]))
        recording.status = RecordingStatus.READY
        recording.processing_error = None
        await self.db.flush()
        return {
            "recording_id": str(recording.id),
            "transcript_id": str(transcript_id),
            "speaker_count": diarization["speaker_count"],
            "speakers_resolved": speaker_resolution,
            "analysis_ids": analysis_ids,
        }

    async def _resolve_one_on_one_speakers(
        self,
        *,
        lesson_id: uuid.UUID,
        transcript_id: uuid.UUID,
        actor_id: uuid.UUID | None,
    ) -> bool:
        if self.speaker_role_resolver is None:
            return False
        transcript = await self.transcript_repo.get(transcript_id)
        if not transcript:
            return False
        participant_rows = await self.academic_repo.list_lesson_participants(lesson_id)
        teachers = [
            user
            for participant, user in participant_rows
            if participant.role is ParticipantRole.TEACHER
        ]
        students = [
            user
            for participant, user in participant_rows
            if participant.role is ParticipantRole.STUDENT
        ]
        labels = sorted(
            {
                str(segment.get("speaker_label"))
                for segment in transcript.segments
                if segment.get("speaker_label")
            }
        )
        if len(teachers) != 1 or len(students) != 1 or len(labels) != 2:
            return False
        resolution = await self.speaker_role_resolver.resolve(
            SpeakerResolutionContext(
                transcript=self._format_transcript(transcript, {}),
                speaker_labels=labels,
                teacher_name=teachers[0].full_name,
                student_name=students[0].full_name,
            )
        )
        resolved_labels = {
            resolution.teacher_speaker_label,
            resolution.student_speaker_label,
        }
        if resolved_labels != set(labels) or resolution.confidence < 0.45:
            return False
        assigned_by_id = actor_id or teachers[0].id
        self.db.add_all(
            [
                TranscriptSpeaker(
                    transcript_id=transcript.id,
                    speaker_label=resolution.teacher_speaker_label,
                    user_id=teachers[0].id,
                    assigned_by_id=assigned_by_id,
                ),
                TranscriptSpeaker(
                    transcript_id=transcript.id,
                    speaker_label=resolution.student_speaker_label,
                    user_id=students[0].id,
                    assigned_by_id=assigned_by_id,
                ),
            ]
        )
        transcript.speaker_revision += 1
        await self.db.flush()
        return True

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

    async def _analyze_submission(self, job: BackgroundJob) -> dict[str, object]:
        if self.ai_reviewer is None:
            raise RuntimeError("An AI submission reviewer is required for this job")
        submission_id = uuid.UUID(str(job.payload["submission_id"]))
        submission = await self.assignment_repo.get_submission(submission_id)
        if not submission or submission.status is not SubmissionStatus.SUBMITTED:
            raise RuntimeError("The submitted attempt no longer exists")
        assignment = await self.assignment_repo.get_assignment(submission.assignment_id)
        student = await self.db.get(User, submission.student_id)
        if not assignment or not student or student.role is not UserRole.STUDENT:
            raise RuntimeError("The assignment or student no longer exists")
        items = await self.assignment_repo.list_items(assignment.id)
        criteria = await self.assignment_repo.list_criteria(assignment.id)
        answers = await self.assignment_repo.list_answers(submission.id)
        attachments = await self.assignment_repo.list_attachments(submission.id)
        answers_by_item = {answer.item_id: answer for answer in answers}
        attachments_by_answer: dict[uuid.UUID, list[AIReviewAttachmentContext]] = {}
        unsupported_attachments: list[str] = []
        for attachment in attachments:
            text = self._read_text_attachment(attachment.object_key, attachment.content_type)
            if text is None:
                unsupported_attachments.append(attachment.original_filename)
            if attachment.answer_id is not None:
                attachments_by_answer.setdefault(attachment.answer_id, []).append(
                    AIReviewAttachmentContext(
                        filename=attachment.original_filename,
                        content_type=attachment.content_type,
                        text=text,
                    )
                )
        item_contexts: list[AIReviewItemContext] = []
        for item in items:
            answer = answers_by_item.get(item.id)
            if answer is None:
                raise RuntimeError("The submitted attempt has a missing answer")
            item_contexts.append(
                AIReviewItemContext(
                    id=item.id,
                    answer_id=answer.id,
                    item_type=item.item_type.value,
                    title=item.title,
                    prompt=item.prompt,
                    max_score=item.max_score,
                    reference_answer=item.reference_answer,
                    answer=answer.content,
                    attachments=attachments_by_answer.get(answer.id, []),
                )
            )
        context = SubmissionAIReviewContext(
            assignment_title=assignment.title,
            assignment_description=assignment.description,
            assignment_instructions=assignment.instructions,
            assignment_max_score=assignment.max_score,
            student_name=student.full_name,
            attempt_number=submission.attempt_number,
            items=item_contexts,
            criteria=[
                AIReviewCriterionContext(
                    id=criterion.id,
                    item_id=criterion.item_id,
                    title=criterion.title,
                    description=criterion.description,
                    guidance=criterion.guidance,
                    max_score=criterion.max_score,
                )
                for criterion in criteria
            ],
            unsupported_attachments=unsupported_attachments,
        )
        output = await self.ai_reviewer.analyze(context)
        output = normalize_ai_review_output(output, context)
        draft = await self.ai_review_repo.get_by_submission(submission.id)
        if draft is None:
            draft = AIReviewDraft(
                submission_id=submission.id,
                provider=self.ai_reviewer.provider,
                model_name=self.ai_reviewer.model_name,
                prompt_version=self.ai_reviewer.prompt_version,
                summary=output.summary,
            )
            self.db.add(draft)
        draft.provider = self.ai_reviewer.provider
        draft.model_name = self.ai_reviewer.model_name
        draft.prompt_version = self.ai_reviewer.prompt_version
        draft.status = AIReviewStatus.DRAFT
        draft.summary = output.summary
        draft.strengths = output.strengths
        draft.recommendations = output.recommendations
        draft.limitations = output.limitations
        draft.applied_at = None
        draft.applied_by_id = None
        draft.applied_review_id = None
        scored = [
            Decimal(str(item.suggested_score)).quantize(Decimal("0.01"))
            for item in output.criterion_assessments
            if item.suggested_score is not None
        ]
        draft.suggested_total_score = (
            sum(scored, Decimal("0"))
            if len(scored) == len(output.criterion_assessments)
            else None
        )
        await self.db.flush()
        assessments = [
            AIReviewCriterionAssessment(
                ai_review_id=draft.id,
                criterion_id=item.criterion_id,
                suggested_score=(
                    Decimal(str(item.suggested_score)).quantize(Decimal("0.01"))
                    if item.suggested_score is not None
                    else None
                ),
                confidence=item.confidence,
                rationale=item.rationale,
                evidence=item.evidence,
                needs_review=item.needs_review,
            )
            for item in output.criterion_assessments
        ]
        findings = [
            AIReviewFinding(
                ai_review_id=draft.id,
                item_id=item.item_id,
                answer_id=item.answer_id,
                kind=item.kind,
                body=item.body,
                evidence=item.evidence,
                confidence=item.confidence,
            )
            for item in output.findings
        ]
        await self.ai_review_repo.replace_children(draft.id, assessments, findings)
        await self.db.flush()
        return {
            "ai_review_id": str(draft.id),
            "submission_id": str(submission.id),
            "criterion_assessments_count": len(assessments),
            "findings_count": len(findings),
            "model": self.ai_reviewer.model_name,
        }

    async def _generate_learning_plan(self, job: BackgroundJob) -> dict[str, object]:
        if self.learning_plan_generator is None:
            raise RuntimeError("A learning plan generator is required for this job")
        course_id = uuid.UUID(str(job.payload["course_id"]))
        student_id = uuid.UUID(str(job.payload["student_id"]))
        course = await self.academic_repo.get_course(course_id)
        student = await self.db.get(User, student_id)
        actor = await self.db.get(User, job.created_by_id) if job.created_by_id else None
        if not course or not student or student.role is not UserRole.STUDENT:
            raise RuntimeError("The course or student no longer exists")
        if actor is None:
            raise RuntimeError("The learning plan job has no active author")
        profile = await MasteryService(self.db).get_student_profile(
            course.id, student.id, actor
        )
        known_topics = [item for item in profile.topics if item.mastery_score is not None]
        if not known_topics:
            raise RuntimeError("Learning plan generation requires mastery evidence")
        completed_items = await self.learning_plan_repo.list_completed_titles(
            course.id, student.id
        )
        context = LearningPlanContext(
            course_title=course.title,
            student_name=student.full_name,
            topics=[
                LearningPlanTopicContext(
                    id=item.topic_id,
                    title=item.title,
                    mastery_score=item.mastery_score,
                    confidence=item.confidence,
                    trend=item.trend.value,
                    needs_attention=item.needs_attention,
                    evidence_count=item.evidence_count,
                )
                for item in known_topics
                if item.mastery_score is not None
            ],
            recommendations=profile.recommendations,
            completed_items=completed_items,
        )
        output = await self.learning_plan_generator.generate(context)
        output = normalize_learning_plan_output(output, context)
        await self.learning_plan_repo.archive_drafts(course.id, student.id)
        plan = LearningPlan(
            course_id=course.id,
            student_id=student.id,
            version=await self.learning_plan_repo.next_version(course.id, student.id),
            title=output.title,
            summary=output.summary,
            objective=output.objective,
            provider=self.learning_plan_generator.provider,
            model_name=self.learning_plan_generator.model_name,
            prompt_version=self.learning_plan_generator.prompt_version,
            source_snapshot=profile.model_dump(mode="json"),
            limitations=output.limitations,
        )
        self.db.add(plan)
        await self.db.flush()
        now = datetime.now(UTC)
        items = [
            LearningPlanItem(
                plan_id=plan.id,
                topic_id=item.topic_id,
                kind=LearningPlanItemKind(item.kind),
                source=LearningPlanItemSource.AI,
                title=item.title,
                description=item.description,
                expected_outcome=item.expected_outcome,
                priority=LearningPlanPriority(item.priority),
                estimated_minutes=item.estimated_minutes,
                due_at=now + timedelta(days=item.target_days),
                position=position,
            )
            for position, item in enumerate(output.items)
        ]
        self.db.add_all(items)
        await self.db.flush()
        return {
            "learning_plan_id": str(plan.id),
            "course_id": str(course.id),
            "student_id": str(student.id),
            "version": plan.version,
            "items_count": len(items),
            "model": self.learning_plan_generator.model_name,
        }

    async def _generate_practice_assignment(
        self, job: BackgroundJob
    ) -> dict[str, object]:
        if self.practice_assignment_generator is None:
            raise RuntimeError("A practice assignment generator is required for this job")
        plan_id = uuid.UUID(str(job.payload["plan_id"]))
        item_id = uuid.UUID(str(job.payload["item_id"]))
        plan = await self.learning_plan_repo.get(plan_id)
        plan_item = await self.learning_plan_repo.get_item(item_id)
        actor = await self.db.get(User, job.created_by_id) if job.created_by_id else None
        if not plan or not plan_item or plan_item.plan_id != plan.id:
            raise RuntimeError("The learning plan item no longer exists")
        course = await self.academic_repo.get_course(plan.course_id)
        student = await self.db.get(User, plan.student_id)
        if not course or not student or student.role is not UserRole.STUDENT:
            raise RuntimeError("The course or student no longer exists")
        if actor is None:
            raise RuntimeError("The assignment generation job has no active author")
        existing = await self.assignment_repo.get_by_source_learning_plan_item(plan_item.id)
        if existing:
            return {
                "assignment_id": str(existing.id),
                "plan_id": str(plan.id),
                "plan_item_id": str(plan_item.id),
                "items_count": len(await self.assignment_repo.list_items(existing.id)),
                "model": self.practice_assignment_generator.model_name,
            }
        profile = await MasteryService(self.db).get_student_profile(
            course.id, student.id, actor
        )
        topic_profile = next(
            (item for item in profile.topics if item.topic_id == plan_item.topic_id),
            None,
        )
        topic = (
            await self.academic_repo.get_topic(plan_item.topic_id)
            if plan_item.topic_id
            else None
        )
        recent_evidence: list[str] = []
        if topic_profile:
            for evidence in topic_profile.evidence[:3]:
                recent_evidence.append(
                    f"{evidence.title}: {evidence.score}/100"
                )
                recent_evidence.extend(evidence.details[:2])
        context = PracticeAssignmentContext(
            course_title=course.title,
            student_name=student.full_name,
            plan_item_title=plan_item.title,
            plan_item_description=plan_item.description,
            expected_outcome=plan_item.expected_outcome,
            estimated_minutes=plan_item.estimated_minutes,
            topic_id=plan_item.topic_id,
            topic_title=topic.title if topic else None,
            mastery_score=topic_profile.mastery_score if topic_profile else None,
            mastery_confidence=topic_profile.confidence if topic_profile else None,
            recent_evidence=recent_evidence,
        )
        output = await self.practice_assignment_generator.generate(context)
        output = normalize_practice_assignment_output(output)
        now = datetime.now(UTC)
        assignment = Assignment(
            course_id=course.id,
            created_by_id=actor.id,
            target_student_id=student.id,
            source_learning_plan_item_id=plan_item.id,
            title=output.title,
            description=output.description,
            instructions=output.instructions,
            due_at=now + timedelta(days=output.due_in_days),
            max_score=sum(
                (Decimal(item.max_score) for item in output.items), Decimal("0")
            ),
            max_attempts=output.max_attempts,
        )
        self.db.add(assignment)
        await self.db.flush()
        if topic:
            self.db.add(
                AssignmentTopic(assignment_id=assignment.id, topic_id=topic.id)
            )
        criteria_count = 0
        for position, item_output in enumerate(output.items):
            config: dict[str, object] = {}
            reference_answer: dict[str, object] = {"text": item_output.reference_answer}
            if item_output.item_type == "test":
                config = {"options": item_output.options}
                reference_answer["correct_option_index"] = item_output.correct_option_index
            assignment_item = AssignmentItem(
                assignment_id=assignment.id,
                item_type=AssignmentItemType(item_output.item_type),
                title=item_output.title,
                prompt=item_output.prompt,
                position=position,
                max_score=Decimal(item_output.max_score),
                config=config,
                reference_answer=reference_answer,
            )
            self.db.add(assignment_item)
            await self.db.flush()
            for criterion_position, criterion in enumerate(item_output.criteria):
                self.db.add(
                    RubricCriterion(
                        assignment_id=assignment.id,
                        item_id=assignment_item.id,
                        title=criterion.title,
                        description=criterion.description,
                        guidance=criterion.guidance,
                        position=criterion_position,
                        max_score=Decimal(criterion.max_score),
                    )
                )
                criteria_count += 1
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="assignment.ai_draft_generated",
            target_type="assignment",
            target_id=str(assignment.id),
            details={
                "plan_id": str(plan.id),
                "plan_item_id": str(plan_item.id),
                "student_id": str(student.id),
            },
        )
        await self.db.flush()
        return {
            "assignment_id": str(assignment.id),
            "plan_id": str(plan.id),
            "plan_item_id": str(plan_item.id),
            "items_count": len(output.items),
            "criteria_count": criteria_count,
            "model": self.practice_assignment_generator.model_name,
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
        if job.kind in {
            JobKind.PREPARE_RECORDING,
            JobKind.TRANSCRIBE_RECORDING,
            JobKind.PROCESS_LESSON_RECORDING,
        }:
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

    def _read_text_attachment(
        self,
        object_key: str,
        content_type: str,
        *,
        max_bytes: int = 50_000,
    ) -> str | None:
        normalized_type = content_type.partition(";")[0].strip().lower()
        if not (
            normalized_type.startswith("text/")
            or normalized_type in {"application/json", "application/xml"}
        ):
            return None
        data = bytearray()
        for chunk in self.storage.iter_object(object_key):
            remaining = max_bytes - len(data)
            if remaining <= 0:
                break
            data.extend(chunk[:remaining])
        return bytes(data).decode("utf-8", errors="replace")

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
