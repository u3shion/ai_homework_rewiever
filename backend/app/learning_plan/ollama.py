import asyncio
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.learning_plan.base import LEARNING_PLAN_VERSION, LearningPlanContext
from app.learning_plan.schemas import LearningPlanOutput


class OllamaLearningPlanGenerator:
    provider = "ollama"
    prompt_version = f"learning-plan-{LEARNING_PLAN_VERSION}"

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

    async def generate(self, context: LearningPlanContext) -> LearningPlanOutput:
        return await asyncio.to_thread(self._generate_sync, context)

    def _generate_sync(self, context: LearningPlanContext) -> LearningPlanOutput:
        schema = LearningPlanOutput.model_json_schema()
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
            raise RuntimeError("Ollama returned an empty learning plan")
        try:
            return LearningPlanOutput.model_validate_json(content)
        except ValueError as error:
            raise RuntimeError(
                f"Ollama returned an invalid structured learning plan: {error}"
            ) from error


def _system_prompt() -> str:
    return (
        "Ты — методический ассистент преподавателя. Составь короткий реалистичный учебный "
        "план для школьника только по переданной карте знаний. Не ставь диагнозы, не "
        "выдумывай результаты и не повторяй уже выполненные пункты. Все человекочитаемые "
        "поля пиши по-русски. Ответ должен строго соответствовать JSON Schema."
    )


def _user_prompt(context: LearningPlanContext, schema: dict[str, object]) -> str:
    topics = [
        {
            "topic_id": str(topic.id),
            "title": topic.title,
            "mastery_score": topic.mastery_score,
            "confidence": topic.confidence,
            "trend": topic.trend,
            "needs_attention": topic.needs_attention,
            "evidence_count": topic.evidence_count,
        }
        for topic in context.topics
    ]
    return (
        f"Курс: {context.course_title}\n"
        f"Ученик: {context.student_name}\n"
        f"Карта знаний: {json.dumps(topics, ensure_ascii=False)}\n"
        f"Текущие рекомендации: {json.dumps(context.recommendations, ensure_ascii=False)}\n"
        f"Уже выполнено: {json.dumps(context.completed_items, ensure_ascii=False)}\n\n"
        "Сформируй от 2 до 7 конкретных пунктов. Начни со слабых тем с достаточной "
        "уверенностью, но учитывай ухудшающуюся динамику. Используй только переданные "
        "topic_id; если пункт общий, укажи topic_id=null. Для каждого пункта укажи "
        "проверяемый ожидаемый результат, разумное время и срок в днях. Не создавай "
        "полноценную контрольную работу: assessment означает короткую самопроверку.\n\n"
        f"JSON Schema: {json.dumps(schema, ensure_ascii=False)}"
    )
