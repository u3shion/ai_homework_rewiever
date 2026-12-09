import subprocess
from pathlib import Path
from typing import Any

from app.diarization.base import DiarizationResult, SpeakerTurn


class PyannoteSpeakerDiarizer:
    """Local pyannote Community-1 adapter with lazy model loading."""

    provider = "pyannote.audio"

    def __init__(
        self,
        *,
        model_name: str,
        token: str | None,
        device: str,
        min_speakers: int,
        max_speakers: int,
    ) -> None:
        self.model_name = model_name
        self.token = token
        self.device = device
        self.min_speakers = min_speakers
        self.max_speakers = max_speakers
        self._pipeline: Any | None = None

    def diarize(self, audio_path: Path) -> DiarizationResult:
        pipeline = self._get_pipeline()
        audio = self._decode_audio(audio_path)
        output = pipeline(
            audio,
            min_speakers=self.min_speakers,
            max_speakers=self.max_speakers,
        )
        annotation = getattr(output, "exclusive_speaker_diarization", None)
        if annotation is None:
            annotation = output.speaker_diarization
        turns = [
            SpeakerTurn(
                start=float(turn.start),
                end=float(turn.end),
                speaker_label=str(speaker),
            )
            for turn, speaker in annotation
            if float(turn.end) > float(turn.start)
        ]
        if not turns:
            raise RuntimeError("Speaker diarization returned no speech turns")
        return DiarizationResult(
            turns=turns,
            provider=self.provider,
            model_name=self.model_name,
        )

    def _get_pipeline(self) -> Any:
        if self._pipeline is not None:
            return self._pipeline
        if not self.token:
            raise RuntimeError(
                "EDULENS_HUGGINGFACE_TOKEN is required for the first download of the gated "
                "pyannote Community-1 model"
            )
        try:
            import torch
            from pyannote.audio import Pipeline
        except ImportError as error:
            raise RuntimeError(
                "Local diarization dependencies are not installed; "
                "install the diarization optional dependency"
            ) from error
        pipeline = Pipeline.from_pretrained(self.model_name, token=self.token)
        if pipeline is None:
            raise RuntimeError(
                "Unable to load the pyannote model; accept its Hugging Face conditions "
                "and verify EDULENS_HUGGINGFACE_TOKEN"
            )
        if self.device != "cpu":
            pipeline.to(torch.device(self.device))
        self._pipeline = pipeline
        return pipeline

    @staticmethod
    def _decode_audio(audio_path: Path) -> dict[str, Any]:
        try:
            import numpy as np
            import torch
        except ImportError as error:
            raise RuntimeError("Diarization audio dependencies are not installed") from error
        process = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(audio_path),
                "-f",
                "f32le",
                "-ac",
                "1",
                "-ar",
                "16000",
                "pipe:1",
            ],
            check=False,
            capture_output=True,
        )
        if process.returncode != 0:
            message = process.stderr.decode(errors="replace")[:2000]
            raise RuntimeError(f"ffmpeg could not decode recording: {message}")
        samples = np.frombuffer(process.stdout, dtype=np.float32).copy()
        if samples.size == 0:
            raise RuntimeError("ffmpeg decoded an empty recording")
        return {
            "waveform": torch.from_numpy(samples).unsqueeze(0),
            "sample_rate": 16_000,
        }
