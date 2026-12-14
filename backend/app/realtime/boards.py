import asyncio
import uuid
from dataclasses import asdict, dataclass
from typing import Any

from fastapi import WebSocket


@dataclass(frozen=True, slots=True)
class BoardParticipant:
    connection_id: str
    user_id: str
    full_name: str
    role: str


class BoardRealtimeHub:
    """Process-local relay for authenticated board collaborators.

    Board state is persisted by :class:`BoardService`; the hub only keeps the
    currently connected sockets and presence data. A deployment with multiple
    API workers can replace this relay with Redis pub/sub without changing the
    websocket protocol used by the frontend.
    """

    def __init__(self) -> None:
        self._rooms: dict[uuid.UUID, dict[str, tuple[WebSocket, BoardParticipant]]] = {}
        self._lock = asyncio.Lock()

    async def connect(
        self,
        board_id: uuid.UUID,
        websocket: WebSocket,
        participant: BoardParticipant,
    ) -> None:
        await websocket.accept()
        async with self._lock:
            self._rooms.setdefault(board_id, {})[participant.connection_id] = (
                websocket,
                participant,
            )
        await self.broadcast_presence(board_id)

    async def disconnect(self, board_id: uuid.UUID, connection_id: str) -> None:
        async with self._lock:
            room = self._rooms.get(board_id)
            if room:
                room.pop(connection_id, None)
                if not room:
                    self._rooms.pop(board_id, None)
        await self.broadcast_presence(board_id)

    async def broadcast(
        self,
        board_id: uuid.UUID,
        message: dict[str, Any],
        *,
        exclude_connection_id: str | None = None,
    ) -> None:
        async with self._lock:
            room = self._rooms.get(board_id, {})
            recipients = [
                (connection_id, websocket)
                for connection_id, (websocket, _participant) in room.items()
                if connection_id != exclude_connection_id
            ]

        stale: list[str] = []
        for connection_id, websocket in recipients:
            try:
                await websocket.send_json(message)
            except RuntimeError:
                stale.append(connection_id)

        if stale:
            async with self._lock:
                room = self._rooms.get(board_id)
                if room:
                    for connection_id in stale:
                        room.pop(connection_id, None)
                    if not room:
                        self._rooms.pop(board_id, None)

    async def broadcast_presence(self, board_id: uuid.UUID) -> None:
        participants = await self.participants(board_id)
        await self.broadcast(
            board_id,
            {"type": "presence", "participants": participants},
        )

    async def participants(self, board_id: uuid.UUID) -> list[dict[str, str]]:
        async with self._lock:
            participants_by_user = {
                participant.user_id: asdict(participant)
                for _websocket, participant in self._rooms.get(board_id, {}).values()
            }
        participants = list(participants_by_user.values())
        participants.sort(key=lambda item: (item["full_name"], item["connection_id"]))
        return participants


board_realtime_hub = BoardRealtimeHub()
