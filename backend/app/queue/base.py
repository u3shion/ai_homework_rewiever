import uuid
from typing import Protocol


class JobBroker(Protocol):
    async def enqueue(self, job_id: uuid.UUID) -> None: ...

    async def dequeue(self, *, timeout_seconds: int) -> uuid.UUID | None: ...

    async def close(self) -> None: ...
