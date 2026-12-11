from app.practice_assignment.normalization import normalize_practice_assignment_output
from app.practice_assignment.schemas import (
    PracticeAssignmentOutput,
    PracticeCriterionOutput,
    PracticeItemOutput,
)


def test_practice_assignment_normalizes_scores_and_duplicate_prompts() -> None:
    item = PracticeItemOutput(
        item_type="text",
        title=" Задача ",
        prompt=" Реши уравнение. ",
        max_score=10,
        reference_answer=" Ответ. ",
        criteria=[
            PracticeCriterionOutput(
                title=" Метод ",
                description=" Ход решения. ",
                guidance=" Проверить формулу. ",
                max_score=2,
            ),
            PracticeCriterionOutput(
                title=" Ответ ",
                description=" Верный результат. ",
                guidance=" Сверить корни. ",
                max_score=1,
            ),
        ],
    )
    output = PracticeAssignmentOutput(
        title=" Практика ",
        description=" Описание. ",
        instructions=" Инструкция. ",
        due_in_days=3,
        items=[item, item.model_copy(update={"title": "Дубликат"})],
    )

    normalized = normalize_practice_assignment_output(output)

    assert normalized.title == "Практика"
    assert len(normalized.items) == 1
    assert normalized.items[0].title == "Задача"
    assert sum(item.max_score for item in normalized.items[0].criteria) == 10
    assert normalized.items[0].criteria[0].title == "Метод"
