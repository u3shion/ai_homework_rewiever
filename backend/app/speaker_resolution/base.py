from dataclasses import dataclass
from typing import Protocol

from app.speaker_resolution.schemas import SpeakerResolutionOutput


@dataclass(frozen=True, slots=True)
class SpeakerResolutionContext:
    transcript: str
    speaker_labels: list[str]
    teacher_name: str
    student_name: str


class SpeakerRoleResolver(Protocol):
    provider: str
    model_name: str
    prompt_version: str

    async def resolve(
        self, context: SpeakerResolutionContext
    ) -> SpeakerResolutionOutput: ...
