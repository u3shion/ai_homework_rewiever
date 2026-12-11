from decimal import ROUND_DOWN, Decimal

from app.practice_assignment.schemas import (
    PracticeAssignmentOutput,
    PracticeCriterionOutput,
    PracticeItemOutput,
)


def normalize_practice_assignment_output(
    output: PracticeAssignmentOutput,
) -> PracticeAssignmentOutput:
    seen_prompts: set[str] = set()
    items: list[PracticeItemOutput] = []
    for item in output.items:
        prompt = item.prompt.strip()
        key = prompt.casefold()
        if key in seen_prompts:
            continue
        seen_prompts.add(key)
        criteria = _normalize_criteria(item.criteria, Decimal(item.max_score))
        options = [option.strip() for option in item.options]
        items.append(
            item.model_copy(
                update={
                    "title": item.title.strip(),
                    "prompt": prompt,
                    "options": options,
                    "reference_answer": item.reference_answer.strip(),
                    "criteria": criteria,
                }
            )
        )
    if not items:
        raise ValueError("Practice assignment has no usable items")
    return output.model_copy(
        update={
            "title": output.title.strip(),
            "description": output.description.strip(),
            "instructions": output.instructions.strip(),
            "items": items[:5],
            "limitations": [item.strip() for item in output.limitations if item.strip()],
        }
    )


def _normalize_criteria(
    criteria: list[PracticeCriterionOutput], item_max_score: Decimal
) -> list[PracticeCriterionOutput]:
    total = sum((Decimal(item.max_score) for item in criteria), Decimal("0"))
    if total <= 0:
        raise ValueError("Practice item criteria must have a positive total")
    remaining = item_max_score
    normalized: list[PracticeCriterionOutput] = []
    for index, criterion in enumerate(criteria):
        if index == len(criteria) - 1:
            score = remaining
        else:
            score = (Decimal(criterion.max_score) * item_max_score / total).quantize(
                Decimal("1"), rounding=ROUND_DOWN
            )
            score = max(score, Decimal("1"))
            remaining -= score
        if score <= 0:
            continue
        normalized.append(
            criterion.model_copy(
                update={
                    "title": criterion.title.strip(),
                    "description": criterion.description.strip(),
                    "guidance": criterion.guidance.strip(),
                    "max_score": int(score),
                }
            )
        )
    if not normalized:
        raise ValueError("Practice item has no usable criteria")
    assigned = sum(item.max_score for item in normalized)
    if assigned != int(item_max_score):
        last = normalized[-1]
        normalized[-1] = last.model_copy(
            update={"max_score": last.max_score + int(item_max_score) - assigned}
        )
    return normalized
