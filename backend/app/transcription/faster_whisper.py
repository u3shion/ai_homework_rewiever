from pathlib import Path
from typing import Any

from app.transcription.base import TranscriptionResult, TranscriptSegment


class FasterWhisperTranscriber:
    """Local speech-to-text engine with lazy model loading."""

    def __init__(
        self,
        *,
        model_name: str,
        device: str,
        compute_type: str,
        language: str | None,
        beam_size: int,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self.language = language
        self.beam_size = beam_size
        self._model: Any | None = None

    def transcribe(self, audio_path: Path) -> TranscriptionResult:
        model = self._get_model()
        raw_segments, info = model.transcribe(
            str(audio_path),
            language=self.language,
            beam_size=self.beam_size,
            vad_filter=True,
        )
        segments = [
            TranscriptSegment(
                start=float(segment.start),
                end=float(segment.end),
                text=segment.text.strip(),
                avg_logprob=_optional_float(segment, "avg_logprob"),
                no_speech_probability=_optional_float(segment, "no_speech_prob"),
            )
            for segment in raw_segments
            if segment.text.strip()
        ]
        text = " ".join(segment.text for segment in segments).strip()
        return TranscriptionResult(
            text=text,
            segments=segments,
            language=getattr(info, "language", None),
            language_probability=_optional_float(info, "language_probability"),
            duration_seconds=_optional_float(info, "duration"),
            provider="faster-whisper",
            model_name=self.model_name,
        )

    def _get_model(self) -> Any:
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as error:
                raise RuntimeError(
                    "Local transcription dependencies are not installed; "
                    "run `uv sync --extra transcription`"
                ) from error
            self._model = WhisperModel(
                self.model_name,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model


def _optional_float(value: object, attribute: str) -> float | None:
    raw = getattr(value, attribute, None)
    return float(raw) if raw is not None else None
