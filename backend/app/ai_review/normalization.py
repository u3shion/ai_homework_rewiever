from app.ai_review.base import SubmissionAIReviewContext
from app.ai_review.schemas import (
    AICriterionAssessmentOutput,
    AIReviewFindingOutput,
    SubmissionAIReviewOutput,
)

_MISSING_CRITERION_LIMITATION = (
    "Модель не вернула оценку для одного или нескольких критериев; их должен "
    "проверить преподаватель."
)
_INVALID_REFERENCE_LIMITATION = (
    "Часть ссылок модели на задания или ответы была отброшена как недостоверная."
)
_CODE_LIMITATION = (
    "Программный код оценён только статически: в MVP он не запускался и автоматические "
    "тесты не выполнялись."
)


def normalize_ai_review_output(
    output: SubmissionAIReviewOutput,
    context: SubmissionAIReviewContext,
) -> SubmissionAIReviewOutput:
    limitations = list(output.limitations)
    assessments_by_id = {
        item.criterion_id: item for item in output.criterion_assessments
    }
    assessments: list[AICriterionAssessmentOutput] = []
    missing_criterion = False
    for criterion in context.criteria:
        item = assessments_by_id.get(criterion.id)
        if item is None:
            missing_criterion = True
            assessments.append(
                AICriterionAssessmentOutput(
                    criterion_id=criterion.id,
                    suggested_score=None,
                    confidence=0,
                    rationale="Недостаточно данных для автоматической оценки критерия.",
                    evidence=[],
                    needs_review=True,
                )
            )
            continue
        score = item.suggested_score
        if score is not None:
            score = min(score, float(criterion.max_score))
        confidence = min(item.confidence, 0.25) if score is None else item.confidence
        assessments.append(
            item.model_copy(
                update={
                    "suggested_score": score,
                    "confidence": confidence,
                    "needs_review": item.needs_review or score is None,
                }
            )
        )
    if missing_criterion:
        _append_once(limitations, _MISSING_CRITERION_LIMITATION)

    valid_item_ids = {item.id for item in context.items}
    valid_answer_ids = {item.answer_id for item in context.items}
    invalid_reference = False
    findings: list[AIReviewFindingOutput] = []
    for item in output.findings:
        item_id = item.item_id if item.item_id in valid_item_ids else None
        answer_id = item.answer_id if item.answer_id in valid_answer_ids else None
        if item_id != item.item_id or answer_id != item.answer_id:
            invalid_reference = True
        findings.append(item.model_copy(update={"item_id": item_id, "answer_id": answer_id}))
    if invalid_reference:
        _append_once(limitations, _INVALID_REFERENCE_LIMITATION)
    if any(item.item_type == "code" for item in context.items):
        _append_once(limitations, _CODE_LIMITATION)
    for filename in context.unsupported_attachments:
        _append_once(
            limitations,
            f"Содержимое файла «{filename}» не анализировалось: формат не является текстовым.",
        )
    return output.model_copy(
        update={
            "criterion_assessments": assessments,
            "findings": findings,
            "limitations": limitations[:12],
        }
    )


def _append_once(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)
