"""Async PostgreSQL engine, session, probe and shutdown lifecycle."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.settings import DatabaseSettings

DEFAULT_PROBE_TIMEOUT_SECONDS = 5.0


@dataclass(slots=True)
class Database:
    """One process's async engine and session factory."""

    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]

    @classmethod
    def from_settings(cls, settings: DatabaseSettings) -> Database:
        """Create a lazy engine and session factory; no connection is opened."""
        engine = create_async_engine(
            settings.url,
            echo=settings.echo,
            pool_pre_ping=True,
            pool_size=settings.pool_size,
            max_overflow=settings.max_overflow,
            pool_timeout=settings.pool_timeout,
            connect_args={"connect_timeout": settings.connect_timeout},
        )
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        return cls(engine=engine, session_factory=session_factory)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Commit a clean operation, roll back a failed one, and always close."""
        session = self.session_factory()
        try:
            yield session
            await session.commit()
        except BaseException:
            await session.rollback()
            raise
        finally:
            await session.close()

    async def probe(
        self, *, timeout_seconds: float = DEFAULT_PROBE_TIMEOUT_SECONDS
    ) -> bool:
        """Run a bounded `SELECT 1`; expected unavailability returns False."""
        try:
            async with asyncio.timeout(timeout_seconds):
                async with self.engine.connect() as connection:
                    await connection.execute(text("SELECT 1"))
        except (SQLAlchemyError, OSError, TimeoutError):
            return False
        return True

    async def aclose(self) -> None:
        """Dispose the engine and its connection pool."""
        await self.engine.dispose()


@asynccontextmanager
async def database_lifespan(settings: DatabaseSettings) -> AsyncIterator[Database]:
    """Yield one database for a process lifetime and always dispose it."""
    database = Database.from_settings(settings)
    try:
        yield database
    finally:
        await database.aclose()
