import asyncio
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.ai_review.base import (
    AI_REVIEW_VERSION,
    SubmissionAIReviewContext,
)
from app.ai_review.schemas import SubmissionAIReviewOutput


class OllamaSubmissionAIReviewer:
    provider = "ollama"
    prompt_version = f"submission-ai-review-{AI_REVIEW_VERSION}"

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

    async def analyze(
        self, context: SubmissionAIReviewContext
    ) -> SubmissionAIReviewOutput:
        return await asyncio.to_thread(self._analyze_sync, context)

    def _analyze_sync(
        self, context: SubmissionAIReviewContext
    ) -> SubmissionAIReviewOutput:
        schema = SubmissionAIReviewOutput.model_json_schema()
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
            raise RuntimeError("Ollama returned an empty AI review")
        try:
            return SubmissionAIReviewOutput.model_validate_json(content)
        except ValueError as error:
            raise RuntimeError(f"Ollama returned invalid structured AI review: {error}") from error


def _system_prompt() -> str:
    return (
        "Ты — ассистент преподавателя. Подготовь только черновик проверки домашней работы. "
        "Опирайся на условие, ответ ученика, эталон и рубрику; не выдумывай факты. "
        "Не утверждай, что код запускался. Все человекочитаемые поля пиши по-русски. "
        "Ответ должен строго соответствовать JSON Schema."
    )


def _user_prompt(
    context: SubmissionAIReviewContext,
    schema: dict[str, object],
) -> str:
    items = [
        {
            "item_id": str(item.id),
            "answer_id": str(item.answer_id),
            "type": item.item_type,
            "title": item.title,
            "prompt": item.prompt,
            "max_score": str(item.max_score),
            "reference_answer": item.reference_answer,
            "student_answer": item.answer,
            "attachments": [
                {
                    "filename": attachment.filename,
                    "content_type": attachment.content_type,
                    "text": attachment.text,
                }
                for attachment in item.attachments
            ],
        }
        for item in context.items
    ]
    criteria = [
        {
            "criterion_id": str(criterion.id),
            "item_id": str(criterion.item_id) if criterion.item_id else None,
            "title": criterion.title,
            "description": criterion.description,
            "teacher_guidance": criterion.guidance,
            "max_score": str(criterion.max_score),
        }
        for criterion in context.criteria
    ]
    return (
        f"Задание: {context.assignment_title}\n"
        f"Описание: {context.assignment_description or 'не задано'}\n"
        f"Инструкции: {context.assignment_instructions or 'не заданы'}\n"
        f"Максимальный балл: {context.assignment_max_score}\n"
        f"Ученик: {context.student_name}\n"
        f"Попытка: {context.attempt_number}\n\n"
        f"Вопросы и ответы: {json.dumps(items, ensure_ascii=False)}\n\n"
        f"Критерии: {json.dumps(criteria, ensure_ascii=False)}\n\n"
        "Верни оценку для каждого criterion_id и не создавай новые идентификаторы. "
        "suggested_score не должен превышать max_score критерия. Если текст ответа ученика "
        "доступен, обязательно предложи числовой suggested_score: ошибки и неполное решение "
        "являются основанием снизить балл, а не отказаться от оценки. Не требуй сведений о "
        "ходе мысли сверх написанного ответа. Используй suggested_score=null только когда "
        "содержимое ответа действительно отсутствует или недоступно для чтения; в этом "
        "случае confidence должен быть не выше 0.25 и needs_review=true. Во всех случаях "
        "неопределённость дополнительно отражай через confidence и needs_review. "
        "В evidence приводи короткие фрагменты ответа ученика. Findings должны ссылаться "
        "только на переданные item_id/answer_id. Код анализируй только как текст. "
        "Это черновик: формулируй замечания спокойно и предметно.\n\n"
        f"JSON Schema: {json.dumps(schema, ensure_ascii=False)}"
    )
