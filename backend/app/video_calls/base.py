import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class VideoRecordingResult:
    egress_id: str
    object_key: str
    size_bytes: int
    duration_seconds: int | None


class VideoCallGateway(Protocol):
    provider: str
    server_url: str

    def room_name(self, lesson_id: uuid.UUID) -> str: ...

    async def ensure_room(self, room_name: str) -> None: ...

    async def start_recording(self, *, room_name: str, object_key: str) -> str: ...

    async def stop_recording(
        self, *, egress_id: str, object_key: str
    ) -> VideoRecordingResult: ...

    def create_join_token(
        self,
        *,
        room_name: str,
        identity: str,
        display_name: str,
    ) -> str: ...
