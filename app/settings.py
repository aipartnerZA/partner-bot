"""Validated process configuration for Partner Bot."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit, urlunsplit

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

_ASYNC_DRIVER = "postgresql+psycopg"
_REDIS_SCHEMES = {"redis", "rediss"}


@dataclass(frozen=True, slots=True)
class DatabaseSettings:
    """Validated PostgreSQL connection settings for one process."""

    url: str = field(repr=False)
    pool_size: int = 5
    max_overflow: int = 5
    pool_timeout: float = 5.0
    connect_timeout: int = 5
    echo: bool = False

    def __post_init__(self) -> None:
        url = self.url.strip()
        if not url:
            raise ValueError("DATABASE_URL must not be blank.")
        try:
            parsed = make_url(url)
        except (ArgumentError, ValueError):
            raise ValueError("DATABASE_URL is not a valid database URL.") from None
        if parsed.drivername != _ASYNC_DRIVER:
            raise ValueError("DATABASE_URL must use the postgresql+psycopg driver.")
        if not parsed.database:
            raise ValueError("DATABASE_URL must include a database name.")
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError(
                "DATABASE_URL must include a valid port between 1 and 65535."
            )
        if self.pool_size < 1:
            raise ValueError("pool_size must be at least 1.")
        if self.max_overflow < 0:
            raise ValueError("max_overflow must be at least 0.")
        if self.pool_timeout <= 0:
            raise ValueError("pool_timeout must be greater than 0.")
        if self.connect_timeout < 1:
            raise ValueError("connect_timeout must be at least 1 second.")
        object.__setattr__(self, "url", url)

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None
    ) -> DatabaseSettings:
        """Read settings from the process environment or an explicit mapping."""
        source = os.environ if environ is None else environ
        return cls(url=source.get("DATABASE_URL", ""))

    @property
    def redacted_url(self) -> str:
        """Return the URL with password and query values hidden for diagnostics."""
        parsed = make_url(self.url)
        redacted = parsed.set(query={key: "***" for key in parsed.query})
        return redacted.render_as_string(hide_password=True)

    def __repr__(self) -> str:
        return (
            "DatabaseSettings("
            f"url={self.redacted_url!r}, "
            f"pool_size={self.pool_size}, "
            f"max_overflow={self.max_overflow}, "
            f"pool_timeout={self.pool_timeout}, "
            f"connect_timeout={self.connect_timeout}, "
            f"echo={self.echo})"
        )


@dataclass(frozen=True, slots=True)
class RedisSettings:
    """Validated Redis connection settings for one process."""

    url: str = field(repr=False)
    connect_timeout: float = 5.0
    probe_timeout: float = 5.0

    def __post_init__(self) -> None:
        url = self.url.strip()
        if not url:
            raise ValueError("REDIS_URL must not be blank.")
        try:
            parsed = urlsplit(url)
            port = parsed.port
        except ValueError:
            raise ValueError("REDIS_URL is not a valid Redis URL.") from None
        if parsed.scheme not in _REDIS_SCHEMES:
            raise ValueError("REDIS_URL must use the redis:// or rediss:// scheme.")
        if not parsed.hostname:
            raise ValueError("REDIS_URL must include a host.")
        if port is not None and not 1 <= port <= 65535:
            raise ValueError(
                "REDIS_URL must include a valid port between 1 and 65535."
            )
        if self.connect_timeout <= 0:
            raise ValueError("connect_timeout must be greater than 0.")
        if self.probe_timeout <= 0:
            raise ValueError("probe_timeout must be greater than 0.")
        object.__setattr__(self, "url", url)

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None
    ) -> RedisSettings:
        """Read settings from the process environment or an explicit mapping."""
        source = os.environ if environ is None else environ
        return cls(url=source.get("REDIS_URL", ""))

    @property
    def redacted_url(self) -> str:
        """Return the URL with password and query values hidden for diagnostics."""
        parsed = urlsplit(self.url)
        host = parsed.hostname or ""
        if ":" in host:
            host = f"[{host}]"
        if parsed.port is not None:
            host = f"{host}:{parsed.port}"
        if parsed.username is not None:
            userinfo = parsed.username
            if parsed.password is not None:
                userinfo = f"{userinfo}:***"
            host = f"{userinfo}@{host}"
        query = "&".join(
            f"{key}=***"
            for key in parse_qs(parsed.query, keep_blank_values=True)
        )
        return urlunsplit((parsed.scheme, host, parsed.path, query, ""))

    def __repr__(self) -> str:
        return (
            "RedisSettings("
            f"url={self.redacted_url!r}, "
            f"connect_timeout={self.connect_timeout}, "
            f"probe_timeout={self.probe_timeout})"
        )
