import uuid

import pytest

from app.analysis.base import AnalysisTopic, LessonAnalysisContext
from app.analysis.normalization import normalize_analysis_output
from app.analysis.schemas import (
    LearningPlanItem,
    LessonAnalysisOutput,
    TimeAllocation,
    TopicAssessmentOutput,
)


def test_normalization_rejects_unmentioned_catalog_topic_and_scales_time() -> None:
    topic_id = uuid.uuid4()
    context = LessonAnalysisContext(
        lesson_title="Теория вероятностей",
        student_name="Михаил Иванов",
        transcript="Обсуждаем пространство исходов и вероятность события.",
        topics=[AnalysisTopic(id=topic_id, title="Квадратные уравнения", goal="primary")],
        transcript_duration_seconds=600,
        student_speech_segment_count=10,
        student_speech_seconds=300,
        transcript_has_speaker_labels=True,
    )
    output = LessonAnalysisOutput(
        summary="Обсуждалась теория вероятностей.",
        key_points=["Пространство исходов"],
        time_allocation=[
            TimeAllocation(activity="Теория", minutes=15, evidence="00:00–05:00"),
            TimeAllocation(activity="Примеры", minutes=15, evidence="05:00–10:00"),
        ],
        topic_assessments=[
            TopicAssessmentOutput(
                topic_id=topic_id,
                topic_title="Квадратные уравнения",
                mastery_score=80,
                confidence=0.9,
                evidence=["Ученик задавал вопросы о вероятности."],
                needs_review=False,
            )
        ],
        recommendations=["Решить задачи"],
        learning_plan=[
            LearningPlanItem(
                title="Задачи по вероятности",
                description="Решить пять задач на события.",
                priority="high",
                estimated_minutes=30,
                topic_id=topic_id,
            )
        ],
    )

    normalized = normalize_analysis_output(output, context)

    assert sum(item.minutes for item in normalized.time_allocation) == pytest.approx(10)
    assessment = normalized.topic_assessments[0]
    assert assessment.mastery_score is None
    assert assessment.confidence == 0.1
    assert assessment.evidence == []
    assert assessment.needs_review is True
    assert normalized.learning_plan[0].topic_id is None
    assert len(normalized.limitations) == 2


def test_normalization_keeps_supported_assessment() -> None:
    topic_id = uuid.uuid4()
    context = LessonAnalysisContext(
        lesson_title="Алгебра",
        student_name="Михаил Иванов",
        transcript="Ученик верно решил квадратное уравнение через дискриминант.",
        topics=[AnalysisTopic(id=topic_id, title="Квадратные уравнения", goal="primary")],
        transcript_duration_seconds=600,
        student_speech_segment_count=10,
        student_speech_seconds=300,
        transcript_has_speaker_labels=True,
    )
    assessment = TopicAssessmentOutput(
        topic_id=topic_id,
        topic_title="Квадратные уравнения",
        mastery_score=80,
        confidence=0.8,
        evidence=["Верно вычислил дискриминант."],
        needs_review=False,
    )
    output = LessonAnalysisOutput(
        summary="Решали уравнения.",
        key_points=["Дискриминант"],
        time_allocation=[TimeAllocation(activity="Решение", minutes=8, evidence="00:00–08:00")],
        topic_assessments=[assessment],
        recommendations=["Продолжить практику"],
        learning_plan=[
            LearningPlanItem(
                title="Квадратные уравнения",
                description="Решить ещё пять примеров.",
                priority="medium",
                estimated_minutes=20,
                topic_id=topic_id,
            )
        ],
    )

    normalized = normalize_analysis_output(output, context)

    assert normalized.topic_assessments[0] == assessment
    assert normalized.learning_plan[0].topic_id == topic_id
    assert normalized.limitations == []


def test_normalization_removes_score_when_student_speech_is_insufficient() -> None:
    context = LessonAnalysisContext(
        lesson_title="Теория вероятностей",
        student_name="Михаил Иванов",
        transcript="Михаил Иванов: А что означает элементарный исход?",
        topics=[],
        transcript_duration_seconds=1000,
        student_speech_segment_count=3,
        student_speech_seconds=45,
        transcript_has_speaker_labels=True,
    )
    output = LessonAnalysisOutput(
        summary="Обсуждалась теория вероятностей.",
        key_points=["Элементарные исходы"],
        time_allocation=[
            TimeAllocation(activity="Объяснение", minutes=15, evidence="00:00–15:00")
        ],
        topic_assessments=[
            TopicAssessmentOutput(
                topic_title="Элементарная теория вероятности",
                mastery_score=85,
                confidence=0.8,
                evidence=["Ученик задавал вопросы."],
                needs_review=False,
            )
        ],
        recommendations=["Решить проверочные задачи"],
        learning_plan=[
            LearningPlanItem(
                title="Проверочная практика",
                description="Решить задачи на вероятность.",
                priority="high",
                estimated_minutes=20,
            )
        ],
    )

    normalized = normalize_analysis_output(output, context)

    assessment = normalized.topic_assessments[0]
    assert assessment.mastery_score is None
    assert assessment.confidence == 0.25
    assert assessment.needs_review is True
    assert any("недостаточно реплик" in item for item in normalized.limitations)
