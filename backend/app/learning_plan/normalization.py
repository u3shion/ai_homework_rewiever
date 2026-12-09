from app.learning_plan.base import LearningPlanContext
from app.learning_plan.schemas import LearningPlanOutput


def normalize_learning_plan_output(
    output: LearningPlanOutput,
    context: LearningPlanContext,
) -> LearningPlanOutput:
    valid_topic_ids = {topic.id for topic in context.topics}
    seen_titles: set[str] = set()
    items = []
    for item in output.items:
        normalized = item.model_copy(
            update={
                "topic_id": item.topic_id if item.topic_id in valid_topic_ids else None,
                "title": item.title.strip(),
                "description": item.description.strip(),
                "expected_outcome": item.expected_outcome.strip(),
            }
        )
        key = normalized.title.casefold()
        if not key or key in seen_titles:
            continue
        seen_titles.add(key)
        items.append(normalized)
    if not items:
        raise ValueError("Learning plan has no usable items")
    return output.model_copy(
        update={
            "title": output.title.strip(),
            "summary": output.summary.strip(),
            "objective": output.objective.strip(),
            "items": items[:10],
            "limitations": [item.strip() for item in output.limitations if item.strip()],
        }
    )
