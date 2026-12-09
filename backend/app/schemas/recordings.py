import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.recordings import RecordingStatus


class LessonRecordingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lesson_id: uuid.UUID
    uploaded_by_id: uuid.UUID
    original_filename: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    duration_seconds: int | None
    status: RecordingStatus
    processing_error: str | None
    consent_confirmed_at: datetime
    created_at: datetime
    updated_at: datetime
