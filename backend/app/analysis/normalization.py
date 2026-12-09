import re
import uuid

from app.analysis.base import AnalysisTopic, LessonAnalysisContext
from app.analysis.schemas import (
    Difficulty,
    LearningPlanItem,
    LessonAnalysisOutput,
    TimeAllocation,
    TopicAssessmentOutput,
)

_WORD_PATTERN = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)
_GENERIC_TOPIC_WORDS = {
    "анализ",
    "введение",
    "задача",
    "задачи",
    "занятие",
    "метод",
    "основа",
    "основы",
    "практика",
    "решение",
    "тема",
    "теория",
}
_TIME_LIMITATION = (
    "Распределение времени было автоматически приведено к длительности записи, "
    "поскольку исходная оценка модели её превышала."
)
_UNMENTIONED_TOPIC_LIMITATION = (
    "Одна или несколько тем из учебного каталога не были явно обнаружены в "
    "транскрипте; оценка усвоения по ним не выставлена."
)
_INSUFFICIENT_STUDENT_SPEECH_LIMITATION = (
    "В записи недостаточно реплик ученика для надёжной числовой оценки усвоения; "
    "оценка не выставлена и требует дополнительной проверки преподавателем."
)


def normalize_analysis_output(
    output: LessonAnalysisOutput,
    context: LessonAnalysisContext,
) -> LessonAnalysisOutput:
    """Apply deterministic safeguards to an untrusted LLM response."""

    limitations = list(output.limitations)
    time_allocation, time_was_scaled = _normalize_time_allocation(
        output.time_allocation,
        context.transcript_duration_seconds,
    )
    if time_was_scaled:
        _append_once(limitations, _TIME_LIMITATION)

    valid_topics = {topic.id: topic for topic in context.topics}
    insufficient_student_speech = _has_insufficient_student_speech(context)
    topic_assessments: list[TopicAssessmentOutput] = []
    found_unmentioned_topic = False
    for item in output.topic_assessments:
        topic = valid_topics.get(item.topic_id)
        topic_is_mentioned = topic is None or _text_mentions_topic(
            context.transcript,
            topic.title,
        )
        mastery_score = item.mastery_score
        confidence = item.confidence
        evidence = item.evidence
        needs_review = item.needs_review
        if insufficient_student_speech:
            mastery_score = None
            confidence = min(confidence, 0.25)
            needs_review = True
        if not topic_is_mentioned:
            mastery_score = None
            confidence = min(confidence, 0.1)
            evidence = []
            needs_review = True
            found_unmentioned_topic = True
        elif mastery_score is None:
            confidence = min(confidence, 0.25)
            evidence = []
            needs_review = True
        topic_assessments.append(
            item.model_copy(
                update={
                    "mastery_score": mastery_score,
                    "confidence": confidence,
                    "evidence": evidence,
                    "needs_review": needs_review,
                }
            )
        )
    if found_unmentioned_topic:
        _append_once(limitations, _UNMENTIONED_TOPIC_LIMITATION)
    if insufficient_student_speech:
        _append_once(limitations, _INSUFFICIENT_STUDENT_SPEECH_LIMITATION)

    learning_plan = [
        _normalize_learning_plan_item(item, valid_topics, context.transcript)
        for item in output.learning_plan
    ]
    difficulties = [
        _normalize_difficulty(item, context.transcript_duration_seconds)
        for item in output.difficulties
    ]
    return output.model_copy(
        update={
            "difficulties": difficulties,
            "time_allocation": time_allocation,
            "topic_assessments": topic_assessments,
            "learning_plan": learning_plan,
            "limitations": limitations,
        }
    )


def _normalize_time_allocation(
    items: list[TimeAllocation],
    duration_seconds: float | None,
) -> tuple[list[TimeAllocation], bool]:
    if duration_seconds is None or duration_seconds <= 0:
        return items, False
    duration_minutes = duration_seconds / 60
    total_minutes = sum(item.minutes for item in items)
    if total_minutes <= duration_minutes or total_minutes <= 0:
        return items, False
    scale = duration_minutes / total_minutes
    return (
        [
            item.model_copy(update={"minutes": round(item.minutes * scale, 2)})
            for item in items
        ],
        True,
    )


def _has_insufficient_student_speech(context: LessonAnalysisContext) -> bool:
    duration = context.transcript_duration_seconds
    return bool(
        context.transcript_has_speaker_labels
        and duration is not None
        and duration >= 300
        and (
            context.student_speech_segment_count < 4
            or context.student_speech_seconds < 60
        )
    )


def _normalize_learning_plan_item(
    item: LearningPlanItem,
    valid_topics: dict[uuid.UUID, AnalysisTopic],
    transcript: str,
) -> LearningPlanItem:
    topic = valid_topics.get(item.topic_id)
    if topic is None:
        return item.model_copy(update={"topic_id": None}) if item.topic_id else item
    plan_text = f"{item.title} {item.description} {transcript}"
    if _text_mentions_topic(plan_text, topic.title):
        return item
    return item.model_copy(update={"topic_id": None})


def _normalize_difficulty(
    item: Difficulty,
    duration_seconds: float | None,
) -> Difficulty:
    if duration_seconds is None or duration_seconds <= 0:
        return item
    start = item.start_seconds
    end = item.end_seconds
    if start is not None and start > duration_seconds:
        start = None
        end = None
    elif end is not None:
        end = min(end, duration_seconds)
    return item.model_copy(update={"start_seconds": start, "end_seconds": end})


def _text_mentions_topic(text: str, topic_title: str) -> bool:
    text_tokens = {_stem(word) for word in _words(text)}
    topic_tokens = {
        _stem(word)
        for word in _words(topic_title)
        if word not in _GENERIC_TOPIC_WORDS and len(word) >= 4
    }
    return not topic_tokens or bool(text_tokens & topic_tokens)


def _words(text: str) -> list[str]:
    return [word.casefold() for word in _WORD_PATTERN.findall(text)]


def _stem(word: str) -> str:
    return word[:5] if len(word) > 5 else word


def _append_once(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)
