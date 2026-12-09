import uuid

from app.learning_plan.base import LearningPlanContext, LearningPlanTopicContext
from app.learning_plan.normalization import normalize_learning_plan_output
from app.learning_plan.schemas import LearningPlanItemOutput, LearningPlanOutput


def test_learning_plan_normalization_removes_duplicates_and_unknown_topics() -> None:
    topic_id = uuid.uuid4()
    context = LearningPlanContext(
        course_title="Алгебра",
        student_name="Ученик",
        topics=[
            LearningPlanTopicContext(
                id=topic_id,
                title="Квадратные уравнения",
                mastery_score=45,
                confidence=0.8,
                trend="stable",
                needs_attention=True,
                evidence_count=2,
            )
        ],
        recommendations=[],
        completed_items=[],
    )
    output = LearningPlanOutput(
        title=" План ",
        summary=" Краткое описание ",
        objective=" Закрепить тему ",
        items=[
            LearningPlanItemOutput(
                topic_id=uuid.uuid4(),
                kind="practice",
                title=" Практика ",
                description=" Решить пять задач. ",
                expected_outcome=" Четыре верных ответа. ",
                priority="high",
                estimated_minutes=30,
                target_days=3,
            ),
            LearningPlanItemOutput(
                topic_id=topic_id,
                kind="review",
                title="практика",
                description="Повторить правило.",
                expected_outcome="Правило сформулировано.",
                priority="medium",
                estimated_minutes=10,
                target_days=2,
            ),
        ],
        limitations=[" Только данные курса. "],
    )

    normalized = normalize_learning_plan_output(output, context)

    assert normalized.title == "План"
    assert len(normalized.items) == 1
    assert normalized.items[0].topic_id is None
    assert normalized.items[0].title == "Практика"
    assert normalized.limitations == ["Только данные курса."]
