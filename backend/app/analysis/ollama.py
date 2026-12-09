import asyncio
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.analysis.base import LESSON_ANALYSIS_VERSION, LessonAnalysisContext
from app.analysis.schemas import LessonAnalysisOutput


class OllamaLessonAnalyzer:
    provider = "ollama"
    prompt_version = f"lesson-analysis-{LESSON_ANALYSIS_VERSION}"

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

    async def analyze(self, context: LessonAnalysisContext) -> LessonAnalysisOutput:
        return await asyncio.to_thread(self._analyze_sync, context)

    def _analyze_sync(self, context: LessonAnalysisContext) -> LessonAnalysisOutput:
        schema = LessonAnalysisOutput.model_json_schema()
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
                {
                    "role": "user",
                    "content": _user_prompt(context, schema),
                },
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
            raise RuntimeError("Ollama returned an empty analysis")
        try:
            return LessonAnalysisOutput.model_validate_json(content)
        except ValueError as error:
            raise RuntimeError(f"Ollama returned invalid structured analysis: {error}") from error


def _system_prompt() -> str:
    return (
        "Ты — методический ассистент преподавателя. Анализируй только предоставленный "
        "транскрипт и не выдумывай факты. Ответ должен строго соответствовать JSON Schema. "
        "Пиши все человекочитаемые поля по-русски. Оценки усвоения — гипотезы, а не диагнозы."
    )


def _user_prompt(context: LessonAnalysisContext, schema: dict[str, object]) -> str:
    topics = [
        {"topic_id": str(topic.id), "title": topic.title, "goal": topic.goal}
        for topic in context.topics
    ]
    speaker_note = (
        "В транскрипте есть метки говорящих."
        if context.transcript_has_speaker_labels
        else (
            "В транскрипте нет меток говорящих. Все реплики принадлежат неизвестным "
            "говорящим. Не используй в summary, evidence, strengths и difficulties слова "
            "'ученик', 'учитель' или 'преподаватель' и не делай выводов об участии конкретного "
            "человека. Для персональных выводов ставь confidence не выше 0.55 и обязательно "
            "добавь это ограничение в limitations."
        )
    )
    student_label = (
        context.student_name
        if context.transcript_has_speaker_labels
        else "не раскрывается: говорящие в транскрипте не размечены"
    )
    duration_note = (
        f"Длительность записи: {context.transcript_duration_seconds / 60:.2f} мин. "
        "Сумма minutes в time_allocation не должна превышать эту длительность."
        if context.transcript_duration_seconds is not None
        else "Длительность записи неизвестна."
    )
    student_speech_note = (
        "Речь ученика: "
        f"{context.student_speech_segment_count} сегментов, "
        f"{context.student_speech_seconds:.1f} секунд. "
        "Если реплик недостаточно для прямой проверки знаний, не делай вывод о понимании "
        "по самим вопросам или речи преподавателя: ставь mastery_score=null."
    )
    return (
        f"Занятие: {context.lesson_title}\n"
        f"Ученик: {student_label}\n"
        f"Темы из учебного каталога: {json.dumps(topics, ensure_ascii=False)}\n"
        f"{duration_note}\n"
        f"{student_speech_note}\n"
        f"{speaker_note}\n\n"
        "Составь: краткое содержание, ключевые моменты, сильные стороны, трудности с "
        "доказательствами и таймкодами, распределение времени, оценку усвоения тем 0–100, "
        "рекомендации и конкретный план дальнейшего обучения. Поля topic_assessments, "
        "time_allocation и recommendations не должны быть пустыми. Выдели центральные темы "
        "самостоятельно, даже если каталог пуст; для новой темы укажи topic_id=null. Оценивай "
        "только темы, которые явно обсуждаются в транскрипте. Не добавляй тему из каталога, "
        "если она не обсуждалась, и никогда не ставь 0 только из-за отсутствия темы в записи. "
        "Если нет персональных доказательств усвоения, укажи mastery_score=null, низкую "
        "confidence и объясни ограничение, но не оставляй список тем пустым. Не утверждай, что "
        "конкретный человек отвечал, участвовал или понял материал, если метки говорящих этого "
        "не доказывают. "
        "Распределение времени строй по "
        "таймкодам основных фрагментов транскрипта. Используй непустой topic_id только из "
        "каталога выше. Не считай отсутствие реплики доказательством незнания. Сильные стороны "
        "и трудности можно оставить пустыми, если для них нет прямых доказательств.\n\n"
        f"JSON Schema: {json.dumps(schema, ensure_ascii=False)}\n\n"
        f"Транскрипт:\n{context.transcript}"
    )
