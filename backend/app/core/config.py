from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="EDULENS_",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Edulens API"
    environment: Literal["development", "test", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://edulens:edulens@localhost:5432/edulens"

    session_cookie_name: str = "edulens_session"
    session_ttl_days: int = Field(default=14, ge=1, le=90)
    session_secure_cookie: bool = False
    allowed_origins: list[str] = [
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:5500",
    ]

    password_reset_ttl_minutes: int = Field(default=30, ge=5, le=1440)
    expose_reset_token_in_response: bool = False

    storage_endpoint_url: str = "http://localhost:9100"
    storage_access_key: str = "edulens"
    storage_secret_key: str = "edulens-development-secret"
    storage_bucket: str = "edulens"
    storage_region: str = "us-east-1"
    max_upload_size_bytes: int = Field(default=100 * 1024 * 1024, ge=1)
    allowed_upload_content_types: list[str] = [
        "application/pdf",
        "application/zip",
        "application/json",
        "application/octet-stream",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "text/",
        "image/",
        "audio/",
    ]

    redis_url: str = "redis://localhost:6380/0"
    job_queue_name: str = "edulens:jobs"
    job_poll_timeout_seconds: int = Field(default=5, ge=1, le=60)

    transcription_model_name: str = "small"
    transcription_device: str = "cpu"
    transcription_compute_type: str = "int8"
    transcription_language: str | None = "ru"
    transcription_beam_size: int = Field(default=5, ge=1, le=10)

    huggingface_token: str | None = None
    diarization_model_name: str = "pyannote/speaker-diarization-community-1"
    diarization_device: str = "cpu"
    diarization_min_speakers: int = Field(default=1, ge=1, le=10)
    diarization_max_speakers: int = Field(default=2, ge=1, le=10)

    ollama_base_url: str = "http://localhost:11434"
    ollama_model_name: str = "qwen3:4b"
    ollama_timeout_seconds: int = Field(default=900, ge=30, le=3600)
    ollama_keep_alive: str = "10m"
    ollama_context_length: int = Field(default=16_384, ge=4096, le=262_144)
    ollama_max_output_tokens: int = Field(default=2048, ge=256, le=8192)
    analysis_max_transcript_chars: int = Field(default=60_000, ge=1000, le=500_000)
    max_board_state_bytes: int = Field(default=2 * 1024 * 1024, ge=1024)
    board_revision_limit: int = Field(default=50, ge=2, le=500)

    livekit_url: str = "ws://localhost:7880"
    livekit_api_key: str = "devkey"
    livekit_api_secret: SecretStr = SecretStr("edulens-local-livekit-secret-change-me")
    livekit_token_ttl_minutes: int = Field(default=120, ge=5, le=1440)
    livekit_egress_s3_endpoint: str = "http://minio:9000"
    livekit_egress_stop_timeout_seconds: int = Field(default=60, ge=10, le=300)

    @model_validator(mode="after")
    def validate_diarization_speaker_limits(self) -> "Settings":
        if self.diarization_max_speakers < self.diarization_min_speakers:
            raise ValueError(
                "diarization_max_speakers must be greater than or equal to "
                "diarization_min_speakers"
            )
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
