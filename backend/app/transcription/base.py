from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class TranscriptSegment:
    start: float
    end: float
    text: str
    avg_logprob: float | None = None
    no_speech_probability: float | None = None


@dataclass(frozen=True, slots=True)
class TranscriptionResult:
    text: str
    segments: list[TranscriptSegment]
    language: str | None
    language_probability: float | None
    duration_seconds: float | None
    provider: str
    model_name: str


class Transcriber(Protocol):
    def transcribe(self, audio_path: Path) -> TranscriptionResult: ...
