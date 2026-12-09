import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.user import UserRole


class TranscriptSegmentRead(BaseModel):
    start: float
    end: float
    text: str
    avg_logprob: float | None = None
    no_speech_probability: float | None = None
    speaker_label: str | None = None


class TranscriptSpeakerRead(BaseModel):
    speaker_label: str
    user_id: uuid.UUID | None = None
    display_name: str | None = None
    role: UserRole | None = None


class TranscriptSpeakerAssignment(BaseModel):
    user_id: uuid.UUID


class LessonTranscriptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recording_id: uuid.UUID
    provider: str
    model_name: str
    language: str | None
    language_probability: float | None
    duration_seconds: float | None
    text: str
    segments: list[TranscriptSegmentRead]
    diarization_provider: str | None
    diarization_model_name: str | None
    diarized_at: datetime | None
    speaker_revision: int
    speakers: list[TranscriptSpeakerRead]
    created_at: datetime
    updated_at: datetime
