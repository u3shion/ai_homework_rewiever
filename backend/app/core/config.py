from functools import lru_cache
from typing import Literal

from pydantic import Field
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
    allowed_origins: list[str] = ["http://localhost:3000"]

    password_reset_ttl_minutes: int = Field(default=30, ge=5, le=1440)
    expose_reset_token_in_response: bool = False

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
