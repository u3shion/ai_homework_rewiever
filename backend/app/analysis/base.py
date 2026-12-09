import uuid
from dataclasses import dataclass
from typing import Protocol

from app.analysis.schemas import LessonAnalysisOutput

LESSON_ANALYSIS_VERSION = "v7"


@dataclass(frozen=True, slots=True)
class AnalysisTopic:
    id: uuid.UUID
    title: str
    goal: str


@dataclass(frozen=True, slots=True)
class LessonAnalysisContext:
    lesson_title: str
    student_name: str
    transcript: str
    topics: list[AnalysisTopic]
    transcript_duration_seconds: float | None = None
    student_speech_segment_count: int = 0
    student_speech_seconds: float = 0
    transcript_has_speaker_labels: bool = False


class LessonAnalyzer(Protocol):
    provider: str
    model_name: str
    prompt_version: str

    async def analyze(self, context: LessonAnalysisContext) -> LessonAnalysisOutput: ...
