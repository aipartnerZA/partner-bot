"""Async Redis client, bounded read-only probe and shutdown lifecycle."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from redis.asyncio import Redis as RedisClient
from redis.exceptions import RedisError

from app.settings import RedisSettings

DEFAULT_PROBE_TIMEOUT_SECONDS = 5.0


@dataclass(slots=True)
class Redis:
    """One process's async Redis client."""

    client: RedisClient
    probe_timeout: float = DEFAULT_PROBE_TIMEOUT_SECONDS

    @classmethod
    def from_settings(cls, settings: RedisSettings) -> Redis:
        """Create a lazy client with bounded connect and socket waits."""
        client = RedisClient.from_url(
            settings.url,
            socket_connect_timeout=settings.connect_timeout,
            socket_timeout=settings.connect_timeout,
        )
        return cls(client=client, probe_timeout=settings.probe_timeout)

    async def probe(self, *, timeout_seconds: float | None = None) -> bool:
        """Run a bounded `PING`; expected unavailability returns False."""
        timeout = self.probe_timeout if timeout_seconds is None else timeout_seconds
        try:
            async with asyncio.timeout(timeout):
                return bool(await self.client.ping())
        except (RedisError, OSError, TimeoutError):
            return False

    async def aclose(self) -> None:
        """Close the client and its connection pool."""
        await self.client.aclose()


@asynccontextmanager
async def redis_lifespan(settings: RedisSettings) -> AsyncIterator[Redis]:
    """Yield one Redis client for a process lifetime and always close it."""
    redis = Redis.from_settings(settings)
    try:
        yield redis
    finally:
        await redis.aclose()
