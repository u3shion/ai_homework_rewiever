from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class SpeakerTurn:
    start: float
    end: float
    speaker_label: str


@dataclass(frozen=True, slots=True)
class DiarizationResult:
    turns: list[SpeakerTurn]
    provider: str
    model_name: str


class SpeakerDiarizer(Protocol):
    def diarize(self, audio_path: Path) -> DiarizationResult: ...
