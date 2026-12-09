import uuid

import redis.asyncio as redis


class RedisJobBroker:
    def __init__(self, redis_url: str, queue_name: str) -> None:
        self.queue_name = queue_name
        self.client = redis.from_url(
            redis_url,
            decode_responses=True,
            socket_timeout=None,
            socket_connect_timeout=5,
        )

    async def enqueue(self, job_id: uuid.UUID) -> None:
        await self.client.lpush(self.queue_name, str(job_id))

    async def dequeue(self, *, timeout_seconds: int) -> uuid.UUID | None:
        item = await self.client.brpop(self.queue_name, timeout=timeout_seconds)
        if item is None:
            return None
        _, raw_job_id = item
        return uuid.UUID(raw_job_id)

    async def close(self) -> None:
        await self.client.aclose()
