from pydantic import BaseModel, Field


class SpeakerResolutionOutput(BaseModel):
    teacher_speaker_label: str
    student_speaker_label: str
    confidence: float = Field(ge=0, le=1)
    reasoning: str = Field(min_length=1, max_length=1000)
