"""Unit tests for private Redis configuration, lifecycle and probe (CHK-003)."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.redis import Redis, redis_lifespan
from app.settings import RedisSettings

VALID_URL = "redis://:s3cr3t-password@redis:6379/0"


class FakeClient:
    """Minimal async redis-py client double that records calls."""

    def __init__(
        self,
        *,
        result: bool = True,
        error: BaseException | None = None,
        delay: float = 0.0,
    ) -> None:
        self.result = result
        self.error = error
        self.delay = delay
        self.pings = 0
        self.closed = False

    async def ping(self) -> bool:
        self.pings += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        return self.result

    async def aclose(self) -> None:
        self.closed = True


def _redis_with(client: FakeClient) -> Redis:
    return Redis(client=client)


def test_redis_url_is_required() -> None:
    with pytest.raises(ValueError, match="REDIS_URL"):
        RedisSettings.from_environment({})


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_redis_url_is_rejected(value: str) -> None:
    with pytest.raises(ValueError, match="REDIS_URL"):
        RedisSettings.from_environment({"REDIS_URL": value})


def test_redis_url_is_trimmed_and_read_from_environment() -> None:
    settings = RedisSettings.from_environment({"REDIS_URL": f"  {VALID_URL}\n"})

    assert settings.url == VALID_URL


@pytest.mark.parametrize(
    "url",
    [
        "redis://redis:6379/0",
        "rediss://redis:6380/1",
        "redis://:password@redis/0",
    ],
)
def test_supported_redis_urls_are_accepted(url: str) -> None:
    assert RedisSettings(url=url).url == url


@pytest.mark.parametrize(
    "url",
    [
        "http://redis:6379/0",
        "postgresql://redis:5432/redis",
        "redis+unix:///tmp/redis.sock",
    ],
)
def test_non_redis_schemes_are_rejected(url: str) -> None:
    with pytest.raises(ValueError, match="redis://"):
        RedisSettings(url=url)


def test_redis_host_is_required() -> None:
    with pytest.raises(ValueError, match="host"):
        RedisSettings(url="redis:///0")


@pytest.mark.parametrize("port", ["not-a-port", "65536"])
def test_parsable_port_errors_are_normalised_without_echoing_input(port: str) -> None:
    with pytest.raises(ValueError, match="REDIS_URL") as exc_info:
        RedisSettings(
            url=f"redis://:s3cr3t-password@redis:{port}/0"
        )

    message = str(exc_info.value)
    assert port not in message
    assert "s3cr3t-password" not in message


def test_port_zero_is_rejected_without_echoing_input() -> None:
    with pytest.raises(ValueError, match="valid port") as exc_info:
        RedisSettings(url=f"{VALID_URL.split(':6379')[0]}:0/0")

    assert "s3cr3t-password" not in str(exc_info.value)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("connect_timeout", 0),
        ("connect_timeout", -1),
        ("probe_timeout", 0),
        ("probe_timeout", -1),
    ],
)
def test_invalid_timeouts_are_rejected(field: str, value: int) -> None:
    with pytest.raises(ValueError, match=field):
        RedisSettings(url=VALID_URL, **{field: value})


def test_defaults_are_bounded() -> None:
    settings = RedisSettings(url=VALID_URL)

    assert settings.connect_timeout == 5.0
    assert settings.probe_timeout == 5.0


def test_repr_and_redacted_url_hide_password_and_query_values() -> None:
    settings = RedisSettings(
        url=f"{VALID_URL}?sslpassword=query-secret&options=private"
    )

    for rendered in (settings.redacted_url, repr(settings)):
        assert "s3cr3t-password" not in rendered
        assert "query-secret" not in rendered
        assert "private" not in rendered
        assert "sslpassword=" in rendered
        assert "options=" in rendered
        assert "***" in rendered


def test_from_settings_builds_a_lazy_client_with_bounded_timeouts() -> None:
    settings = RedisSettings(
        url=VALID_URL, connect_timeout=3.0, probe_timeout=4.0
    )

    redis = Redis.from_settings(settings)
    try:
        kwargs = redis.client.connection_pool.connection_kwargs
        assert kwargs["host"] == "redis"
        assert kwargs["port"] == 6379
        assert kwargs["db"] == 0
        assert kwargs["socket_connect_timeout"] == 3.0
        assert kwargs["socket_timeout"] == 3.0
        assert redis.probe_timeout == 4.0
    finally:
        asyncio.run(redis.aclose())


def test_probe_runs_ping_and_reports_success() -> None:
    client = FakeClient()
    redis = _redis_with(client)

    assert asyncio.run(redis.probe()) is True
    assert client.pings == 1


def test_probe_reports_failed_ping() -> None:
    redis = _redis_with(FakeClient(result=False))

    assert asyncio.run(redis.probe()) is False


def test_probe_reports_redis_errors_as_unavailable() -> None:
    redis = _redis_with(FakeClient(error=RedisConnectionError("unavailable")))

    assert asyncio.run(redis.probe()) is False


def test_probe_reports_os_errors_as_unavailable() -> None:
    redis = _redis_with(FakeClient(error=OSError("socket failed")))

    assert asyncio.run(redis.probe()) is False


def test_probe_reports_timeout() -> None:
    redis = _redis_with(FakeClient(delay=1.0))

    assert asyncio.run(redis.probe(timeout_seconds=0.01)) is False


def test_aclose_closes_the_client() -> None:
    client = FakeClient()
    redis = _redis_with(client)

    asyncio.run(redis.aclose())

    assert client.closed is True


def test_redis_lifespan_closes_client_after_body_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = FakeClient()
    redis = _redis_with(client)
    monkeypatch.setattr(
        Redis, "from_settings", classmethod(lambda cls, settings: redis)
    )
    settings = RedisSettings(url=VALID_URL)

    async def scenario() -> None:
        with pytest.raises(RuntimeError):
            async with redis_lifespan(settings):
                raise RuntimeError("body failed")

    asyncio.run(scenario())

    assert client.closed is True
