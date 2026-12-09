from app.queue.redis import RedisJobBroker


def test_redis_broker_allows_blocking_dequeue() -> None:
    broker = RedisJobBroker("redis://localhost:6380/0", "test:jobs")

    connection_options = broker.client.connection_pool.connection_kwargs

    assert connection_options["socket_timeout"] is None
    assert connection_options["socket_connect_timeout"] == 5
