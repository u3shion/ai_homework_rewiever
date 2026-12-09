import enum
import uuid
from dataclasses import dataclass
from datetime import datetime


class MasteryEvidenceSource(enum.StrEnum):
    LESSON_ANALYSIS = "lesson_analysis"
    HOMEWORK_REVIEW = "homework_review"


class MasteryTrend(enum.StrEnum):
    IMPROVING = "improving"
    STABLE = "stable"
    DECLINING = "declining"
    INSUFFICIENT_DATA = "insufficient_data"


@dataclass(frozen=True, slots=True)
class MasteryEvidence:
    topic_id: uuid.UUID
    source: MasteryEvidenceSource
    source_id: uuid.UUID
    title: str
    score: float
    confidence: float
    occurred_at: datetime
    details: tuple[str, ...] = ()
