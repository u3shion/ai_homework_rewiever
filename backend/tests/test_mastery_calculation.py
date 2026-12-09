import uuid
from datetime import UTC, datetime, timedelta

from app.mastery.base import MasteryEvidence, MasteryEvidenceSource, MasteryTrend
from app.mastery.calculation import calculate_mastery


def evidence(
    score: float,
    *,
    source: MasteryEvidenceSource,
    confidence: float,
    occurred_at: datetime,
) -> MasteryEvidence:
    return MasteryEvidence(
        topic_id=uuid.uuid4(),
        source=source,
        source_id=uuid.uuid4(),
        title="Evidence",
        score=score,
        confidence=confidence,
        occurred_at=occurred_at,
    )


def test_mastery_combines_sources_and_detects_improvement() -> None:
    now = datetime(2026, 12, 9, tzinfo=UTC)
    result = calculate_mastery(
        [
            evidence(
                45,
                source=MasteryEvidenceSource.LESSON_ANALYSIS,
                confidence=0.7,
                occurred_at=now - timedelta(days=14),
            ),
            evidence(
                85,
                source=MasteryEvidenceSource.HOMEWORK_REVIEW,
                confidence=1,
                occurred_at=now,
            ),
        ],
        as_of=now,
    )

    assert result is not None
    assert 68 <= result.score <= 72
    assert result.confidence >= 0.9
    assert result.trend is MasteryTrend.IMPROVING
    assert result.needs_attention is False


def test_mastery_marks_reliable_low_score_for_attention() -> None:
    now = datetime(2026, 12, 9, tzinfo=UTC)
    result = calculate_mastery(
        [
            evidence(
                40,
                source=MasteryEvidenceSource.HOMEWORK_REVIEW,
                confidence=1,
                occurred_at=now,
            )
        ],
        as_of=now,
    )

    assert result is not None
    assert result.score == 40
    assert result.trend is MasteryTrend.INSUFFICIENT_DATA
    assert result.needs_attention is True


def test_mastery_has_no_result_without_evidence() -> None:
    assert calculate_mastery([]) is None
