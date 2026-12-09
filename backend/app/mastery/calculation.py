import math
from dataclasses import dataclass
from datetime import UTC, datetime

from app.mastery.base import MasteryEvidence, MasteryEvidenceSource, MasteryTrend

MASTERY_RECENCY_HALF_LIFE_DAYS = 90
MASTERY_ATTENTION_THRESHOLD = 60
MASTERY_TREND_THRESHOLD = 5

SOURCE_RELIABILITY = {
    MasteryEvidenceSource.LESSON_ANALYSIS: 0.8,
    MasteryEvidenceSource.HOMEWORK_REVIEW: 1.0,
}


@dataclass(frozen=True, slots=True)
class MasteryCalculation:
    score: int
    confidence: float
    trend: MasteryTrend
    needs_attention: bool


def calculate_mastery(
    evidence: list[MasteryEvidence], *, as_of: datetime | None = None
) -> MasteryCalculation | None:
    if not evidence:
        return None
    as_of = _as_utc(as_of or datetime.now(UTC))
    weighted_scores: list[tuple[float, float]] = []
    confidence_gap = 1.0
    for item in evidence:
        confidence = min(max(item.confidence, 0.0), 1.0)
        reliability = SOURCE_RELIABILITY[item.source]
        recency = _recency_factor(item.occurred_at, as_of)
        weight = confidence * reliability * recency
        if weight > 0:
            weighted_scores.append((item.score, weight))
        effective_confidence = min(confidence * reliability * recency, 0.95)
        confidence_gap *= 1 - effective_confidence
    if not weighted_scores:
        return None
    total_weight = sum(weight for _, weight in weighted_scores)
    score = round(sum(value * weight for value, weight in weighted_scores) / total_weight)
    score = min(max(score, 0), 100)
    confidence = round(min(max(1 - confidence_gap, 0.0), 0.99), 2)
    return MasteryCalculation(
        score=score,
        confidence=confidence,
        trend=_calculate_trend(evidence),
        needs_attention=score < MASTERY_ATTENTION_THRESHOLD and confidence >= 0.25,
    )


def _calculate_trend(evidence: list[MasteryEvidence]) -> MasteryTrend:
    if len(evidence) < 2:
        return MasteryTrend.INSUFFICIENT_DATA
    ordered = sorted(evidence, key=lambda item: _as_utc(item.occurred_at))
    midpoint = len(ordered) // 2
    previous = _weighted_average(ordered[:midpoint])
    recent = _weighted_average(ordered[midpoint:])
    if previous is None or recent is None:
        return MasteryTrend.INSUFFICIENT_DATA
    delta = recent - previous
    if delta >= MASTERY_TREND_THRESHOLD:
        return MasteryTrend.IMPROVING
    if delta <= -MASTERY_TREND_THRESHOLD:
        return MasteryTrend.DECLINING
    return MasteryTrend.STABLE


def _weighted_average(evidence: list[MasteryEvidence]) -> float | None:
    values: list[tuple[float, float]] = []
    for item in evidence:
        weight = min(max(item.confidence, 0.0), 1.0) * SOURCE_RELIABILITY[item.source]
        if weight > 0:
            values.append((item.score, weight))
    if not values:
        return None
    total_weight = sum(weight for _, weight in values)
    return sum(score * weight for score, weight in values) / total_weight


def _recency_factor(occurred_at: datetime, as_of: datetime) -> float:
    age_seconds = max((_as_utc(as_of) - _as_utc(occurred_at)).total_seconds(), 0)
    age_days = age_seconds / 86_400
    return math.exp(-math.log(2) * age_days / MASTERY_RECENCY_HALF_LIFE_DAYS)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
