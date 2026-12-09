import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ResourceNotFoundError
from app.models.academic import LessonParticipant
from app.models.recordings import LessonTranscript, TranscriptSpeaker
from app.models.user import User
from app.repositories.transcripts import TranscriptRepository
from app.schemas.transcripts import (
    LessonTranscriptRead,
    TranscriptSpeakerAssignment,
    TranscriptSpeakerRead,
)
from app.services.audit import add_audit_log
from app.services.recordings import RecordingService


class TranscriptService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = TranscriptRepository(db)

    async def get_for_view(
        self,
        lesson_id: uuid.UUID,
        recording_id: uuid.UUID,
        actor: User,
    ) -> LessonTranscriptRead:
        recording = await RecordingService(self.db).get_for_view(lesson_id, recording_id, actor)
        transcript = await self.repo.get_for_recording(recording.id)
        if not transcript:
            raise ResourceNotFoundError("Lesson transcript not found")
        return await self._to_read(transcript)

    async def assign_speaker(
        self,
        lesson_id: uuid.UUID,
        recording_id: uuid.UUID,
        speaker_label: str,
        payload: TranscriptSpeakerAssignment,
        actor: User,
    ) -> LessonTranscriptRead:
        recording = await RecordingService(self.db).get_for_manage(
            lesson_id, recording_id, actor
        )
        transcript = await self.repo.get_for_recording(recording.id)
        if not transcript:
            raise ResourceNotFoundError("Lesson transcript not found")
        labels = {
            str(segment.get("speaker_label"))
            for segment in transcript.segments
            if segment.get("speaker_label")
        }
        if speaker_label not in labels:
            raise ResourceNotFoundError("Speaker label not found in transcript")
        participant = await self.db.get(LessonParticipant, (lesson_id, payload.user_id))
        if not participant:
            raise ConflictError("The selected user is not a lesson participant")
        other_assignment = await self.repo.get_assignment_for_user(transcript.id, payload.user_id)
        if other_assignment and other_assignment.speaker_label != speaker_label:
            raise ConflictError("This participant is already assigned to another speaker")
        assignment = await self.repo.get_speaker_assignment(transcript.id, speaker_label)
        if assignment is None:
            assignment = TranscriptSpeaker(
                transcript_id=transcript.id,
                speaker_label=speaker_label,
                user_id=payload.user_id,
                assigned_by_id=actor.id,
            )
            self.db.add(assignment)
        else:
            assignment.user_id = payload.user_id
            assignment.assigned_by_id = actor.id
        transcript.speaker_revision += 1
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="lesson.transcript_speaker_assigned",
            target_type="lesson_transcript",
            target_id=str(transcript.id),
            details={
                "speaker_label": speaker_label,
                "user_id": str(payload.user_id),
                "speaker_revision": transcript.speaker_revision,
            },
        )
        await self.db.commit()
        await self.db.refresh(transcript)
        return await self._to_read(transcript)

    async def unassign_speaker(
        self,
        lesson_id: uuid.UUID,
        recording_id: uuid.UUID,
        speaker_label: str,
        actor: User,
    ) -> LessonTranscriptRead:
        recording = await RecordingService(self.db).get_for_manage(
            lesson_id, recording_id, actor
        )
        transcript = await self.repo.get_for_recording(recording.id)
        if not transcript:
            raise ResourceNotFoundError("Lesson transcript not found")
        assignment = await self.repo.get_speaker_assignment(transcript.id, speaker_label)
        if assignment is None:
            raise ResourceNotFoundError("Speaker assignment not found")
        await self.db.delete(assignment)
        transcript.speaker_revision += 1
        add_audit_log(
            self.db,
            actor_user_id=actor.id,
            action="lesson.transcript_speaker_unassigned",
            target_type="lesson_transcript",
            target_id=str(transcript.id),
            details={
                "speaker_label": speaker_label,
                "speaker_revision": transcript.speaker_revision,
            },
        )
        await self.db.commit()
        await self.db.refresh(transcript)
        return await self._to_read(transcript)

    async def _to_read(self, transcript: LessonTranscript) -> LessonTranscriptRead:
        assignments = await self.repo.list_speaker_assignments(transcript.id)
        assignment_by_label = {item.speaker_label: user for item, user in assignments}
        labels = sorted(
            {
                str(segment.get("speaker_label"))
                for segment in transcript.segments
                if segment.get("speaker_label")
            }
        )
        return LessonTranscriptRead(
            id=transcript.id,
            recording_id=transcript.recording_id,
            provider=transcript.provider,
            model_name=transcript.model_name,
            language=transcript.language,
            language_probability=transcript.language_probability,
            duration_seconds=transcript.duration_seconds,
            text=transcript.text,
            segments=transcript.segments,
            diarization_provider=transcript.diarization_provider,
            diarization_model_name=transcript.diarization_model_name,
            diarized_at=transcript.diarized_at,
            speaker_revision=transcript.speaker_revision,
            speakers=[
                TranscriptSpeakerRead(
                    speaker_label=label,
                    user_id=(user.id if (user := assignment_by_label.get(label)) else None),
                    display_name=user.full_name if user else None,
                    role=user.role if user else None,
                )
                for label in labels
            ],
            created_at=transcript.created_at,
            updated_at=transcript.updated_at,
        )
