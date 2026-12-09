import uuid
from decimal import Decimal

from app.ai_review.base import (
    AIReviewCriterionContext,
    AIReviewItemContext,
    SubmissionAIReviewContext,
)
from app.ai_review.normalization import normalize_ai_review_output
from app.ai_review.schemas import (
    AICriterionAssessmentOutput,
    AIReviewFindingOutput,
    SubmissionAIReviewOutput,
)
from app.models.assignments import ReviewCommentKind


def _context() -> SubmissionAIReviewContext:
    item_id = uuid.uuid4()
    return SubmissionAIReviewContext(
        assignment_title="Квадратные уравнения",
        assignment_description=None,
        assignment_instructions=None,
        assignment_max_score=Decimal("10"),
        student_name="Михаил Иванов",
        attempt_number=1,
        items=[
            AIReviewItemContext(
                id=item_id,
                answer_id=uuid.uuid4(),
                item_type="text",
                title="Решение",
                prompt="Решить уравнение",
                max_score=Decimal("10"),
                reference_answer={"text": "x = 2 или x = 3"},
                answer={"text": "x = 2 и x = 3"},
                attachments=[],
            )
        ],
        criteria=[
            AIReviewCriterionContext(
                id=uuid.uuid4(),
                item_id=item_id,
                title="Правильность",
                description=None,
                guidance=None,
                max_score=Decimal("10"),
            )
        ],
        unsupported_attachments=[],
    )


def test_normalization_caps_score_and_drops_invented_references() -> None:
    context = _context()
    output = SubmissionAIReviewOutput(
        summary="Проверка выполнена.",
        criterion_assessments=[
            AICriterionAssessmentOutput(
                criterion_id=context.criteria[0].id,
                suggested_score=99,
                confidence=0.8,
                rationale="Ответ совпадает с эталоном.",
                evidence=["x = 2 и x = 3"],
                needs_review=False,
            )
        ],
        findings=[
            AIReviewFindingOutput(
                item_id=uuid.uuid4(),
                answer_id=uuid.uuid4(),
                kind=ReviewCommentKind.SUGGESTION,
                body="Добавить проверку.",
                confidence=0.7,
            )
        ],
    )

    normalized = normalize_ai_review_output(output, context)

    assert normalized.criterion_assessments[0].suggested_score == 10
    assert normalized.findings[0].item_id is None
    assert normalized.findings[0].answer_id is None
    assert any("ссылок модели" in item for item in normalized.limitations)


def test_normalization_adds_missing_criterion_as_unscored() -> None:
    context = _context()
    output = SubmissionAIReviewOutput(
        summary="Данных недостаточно.",
        criterion_assessments=[],
    )

    normalized = normalize_ai_review_output(output, context)

    assessment = normalized.criterion_assessments[0]
    assert assessment.criterion_id == context.criteria[0].id
    assert assessment.suggested_score is None
    assert assessment.confidence == 0
    assert assessment.needs_review is True
