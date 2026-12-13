import asyncio
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.speaker_resolution.base import SpeakerResolutionContext
from app.speaker_resolution.schemas import SpeakerResolutionOutput


class OllamaSpeakerRoleResolver:
    provider = "ollama"
    prompt_version = "speaker-role-resolution-v1"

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
        self.max_output_tokens = min(max_output_tokens, 1024)

    async def resolve(
        self, context: SpeakerResolutionContext
    ) -> SpeakerResolutionOutput:
        return await asyncio.to_thread(self._resolve_sync, context)

    def _resolve_sync(
        self, context: SpeakerResolutionContext
    ) -> SpeakerResolutionOutput:
        schema = SpeakerResolutionOutput.model_json_schema()
        prompt = (
            "Определи по педагогической роли реплик, какой SPEAKER является преподавателем, "
            "а какой учеником. Не пытайся узнавать людей по голосу. Преподаватель обычно "
            "объясняет, задаёт вопросы и направляет; ученик отвечает, рассуждает и сообщает "
            "о затруднениях. Используй только метки из списка. Если неоднозначно, снизь "
            "confidence.\n"
            f"Преподаватель: {context.teacher_name}\n"
            f"Ученик: {context.student_name}\n"
            f"Допустимые метки: {json.dumps(context.speaker_labels, ensure_ascii=False)}\n\n"
            f"Транскрипт:\n{context.transcript}\n\n"
            f"JSON Schema: {json.dumps(schema, ensure_ascii=False)}"
        )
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
                {
                    "role": "system",
                    "content": (
                        "Ты определяешь только роли говорящих в индивидуальном учебном "
                        "занятии и возвращаешь строго JSON по схеме."
                    ),
                },
                {"role": "user", "content": prompt},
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
            raise RuntimeError("Ollama returned an empty speaker resolution")
        try:
            return SpeakerResolutionOutput.model_validate_json(content)
        except ValueError as error:
            raise RuntimeError(
                f"Ollama returned invalid structured speaker resolution: {error}"
            ) from error
