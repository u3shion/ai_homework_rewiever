import asyncio
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.practice_assignment.base import (
    PRACTICE_ASSIGNMENT_VERSION,
    PracticeAssignmentContext,
)
from app.practice_assignment.schemas import PracticeAssignmentOutput


class OllamaPracticeAssignmentGenerator:
    provider = "ollama"
    prompt_version = f"practice-assignment-{PRACTICE_ASSIGNMENT_VERSION}"

    def __init__(
        self,
        *,
        base_url: str,
        model_name: str,
        timeout_seconds: int,
        keep_alive: str,
        context_length: int,
        max_output_tokens: int,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self.keep_alive = keep_alive
        self.context_length = context_length
        self.max_output_tokens = max_output_tokens

    async def generate(
        self, context: PracticeAssignmentContext
    ) -> PracticeAssignmentOutput:
        return await asyncio.to_thread(self._generate_sync, context)

    def _generate_sync(
        self, context: PracticeAssignmentContext
    ) -> PracticeAssignmentOutput:
        schema = PracticeAssignmentOutput.model_json_schema()
        payload = {
            "model": self.model_name,
            "stream": False,
            "think": False,
            "keep_alive": self.keep_alive,
            "format": schema,
            "options": {
                "temperature": 0,
                "num_ctx": self.context_length,
                "num_predict": self.max_output_tokens,
            },
            "messages": [
                {"role": "system", "content": _system_prompt()},
                {"role": "user", "content": _user_prompt(context, schema)},
            ],
        }
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload, ensure_ascii=False).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                raw_response = json.loads(response.read().decode())
        except HTTPError as error:
            body = error.read().decode(errors="replace")[:2000]
            raise RuntimeError(f"Ollama returned HTTP {error.code}: {body}") from error
        except URLError as error:
            raise RuntimeError(
                f"Ollama is unavailable at {self.base_url}; start Ollama and pull "
                f"model {self.model_name}"
            ) from error
        content = raw_response.get("message", {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Ollama returned an empty practice assignment")
        try:
            return PracticeAssignmentOutput.model_validate_json(content)
        except ValueError as error:
            raise RuntimeError(
                f"Ollama returned an invalid structured practice assignment: {error}"
            ) from error


def _system_prompt() -> str:
    return (
        "Ты — методический ассистент преподавателя. Создай небольшое персональное задание "
        "для школьника строго по цели учебного плана. Не выдумывай знания ученика. Не "
        "создавай программные задания и не требуй запуска кода. Все человекочитаемые поля "
        "пиши по-русски. Ответ должен строго соответствовать JSON Schema."
    )


def _user_prompt(
    context: PracticeAssignmentContext, schema: dict[str, object]
) -> str:
    mastery_score = (
        context.mastery_score if context.mastery_score is not None else "нет данных"
    )
    mastery_confidence = (
        context.mastery_confidence
        if context.mastery_confidence is not None
        else "нет данных"
    )
    return (
        f"Курс: {context.course_title}\n"
        f"Ученик: {context.student_name}\n"
        f"Пункт плана: {context.plan_item_title}\n"
        f"Описание: {context.plan_item_description}\n"
        f"Ожидаемый результат: {context.expected_outcome}\n"
        f"Ориентировочное время: {context.estimated_minutes} минут\n"
        f"Тема: {context.topic_title or 'общая'}\n"
        f"Уровень темы: {mastery_score}\n"
        f"Уверенность: {mastery_confidence}\n"
        f"Недавние свидетельства: {json.dumps(context.recent_evidence, ensure_ascii=False)}\n\n"
        "Создай от 2 до 4 коротких вопросов типов text или test. Суммарное время должно "
        "примерно соответствовать плану. Каждый вопрос должен иметь эталонный ответ и от "
        "одного до трёх понятных критериев. Сумма max_score критериев вопроса должна "
        "равняться max_score вопроса. Для test передай варианты и индекс правильного "
        "варианта; для text оставь options пустым и correct_option_index=null. Не включай "
        "подсказки или эталон в формулировку для ученика.\n\n"
        f"JSON Schema: {json.dumps(schema, ensure_ascii=False)}"
    )
