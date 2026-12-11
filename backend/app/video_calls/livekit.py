import uuid
from datetime import timedelta
from typing import TYPE_CHECKING

from livekit import api

if TYPE_CHECKING:
    from app.core.config import Settings


class LiveKitVideoCallGateway:
    provider = "livekit"

    def __init__(
        self,
        *,
        server_url: str,
        api_key: str,
        api_secret: str,
        token_ttl_minutes: int,
    ) -> None:
        self.server_url = server_url.rstrip("/")
        self.api_key = api_key
        self.api_secret = api_secret
        self.token_ttl = timedelta(minutes=token_ttl_minutes)

    @classmethod
    def from_settings(cls, settings: "Settings") -> "LiveKitVideoCallGateway":
        return cls(
            server_url=settings.livekit_url,
            api_key=settings.livekit_api_key,
            api_secret=settings.livekit_api_secret.get_secret_value(),
            token_ttl_minutes=settings.livekit_token_ttl_minutes,
        )

    def room_name(self, lesson_id: uuid.UUID) -> str:
        return f"lesson-{lesson_id}"

    def create_join_token(
        self,
        *,
        room_name: str,
        identity: str,
        display_name: str,
    ) -> str:
        return (
            api.AccessToken(self.api_key, self.api_secret)
            .with_identity(identity)
            .with_name(display_name)
            .with_grants(
                api.VideoGrants(
                    room_join=True,
                    room=room_name,
                    can_publish=True,
                    can_subscribe=True,
                )
            )
            .with_ttl(self.token_ttl)
            .to_jwt()
        )
