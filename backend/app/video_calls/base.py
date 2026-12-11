import uuid
from typing import Protocol


class VideoCallGateway(Protocol):
    provider: str
    server_url: str

    def room_name(self, lesson_id: uuid.UUID) -> str: ...

    def create_join_token(
        self,
        *,
        room_name: str,
        identity: str,
        display_name: str,
    ) -> str: ...
