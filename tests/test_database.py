"""Unit tests for async PostgreSQL configuration and lifecycle (CHK-002)."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.database import Database, database_lifespan
from app.settings import DatabaseSettings

VALID_URL = (
    "postgresql+psycopg://agent_platform:s3cr3t-password@127.0.0.1:5432/agent_platform"
)


class FakeSession:
    """Minimal async session double that records lifecycle calls."""

    def __init__(self, *, commit_error: BaseException | None = None) -> None:
        self.commit_error = commit_error
        self.committed = False
        self.rolled_back = False
        self.closed = False

    async def commit(self) -> None:
        if self.commit_error is not None:
            raise self.commit_error
        self.committed = True

    async def rollback(self) -> None:
        self.rolled_back = True

    async def close(self) -> None:
        self.closed = True


class FakeConnection:
    """Minimal async connection double."""

    def __init__(
        self, *, error: BaseException | None = None, delay: float = 0.0
    ) -> None:
        self.error = error
        self.delay = delay
        self.statements: list[str] = []

    async def __aenter__(self) -> FakeConnection:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        return None

    async def execute(self, statement: object) -> None:
        self.statements.append(str(statement))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error


class FakeEngine:
    """Minimal async engine double."""

    def __init__(self, connection: FakeConnection | None = None) -> None:
        self.connection = connection or FakeConnection()
        self.disposed = False

    def connect(self) -> FakeConnection:
        return self.connection

    async def dispose(self) -> None:
        self.disposed = True


def _database_with_fakes(
    session: FakeSession, *, engine: FakeEngine | None = None
) -> Database:
    return Database(engine=engine or FakeEngine(), session_factory=lambda: session)


def test_database_url_is_required() -> None:
    with pytest.raises(ValueError, match="DATABASE_URL"):
        DatabaseSettings.from_environment({})


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_database_url_is_rejected(value: str) -> None:
    with pytest.raises(ValueError, match="DATABASE_URL"):
        DatabaseSettings.from_environment({"DATABASE_URL": value})


def test_database_url_is_trimmed() -> None:
    settings = DatabaseSettings(url=f"  {VALID_URL}\n")

    assert settings.url == VALID_URL


def test_environment_url_is_used() -> None:
    settings = DatabaseSettings.from_environment({"DATABASE_URL": VALID_URL})

    assert settings.url == VALID_URL


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://agent_platform:s3cr3t-password@127.0.0.1:5432/agent_platform",
        "sqlite+aiosqlite:///agent_platform.db",
        "mysql+asyncmy://agent_platform:s3cr3t-password@127.0.0.1:3306/agent_platform",
    ],
)
def test_non_async_psycopg_urls_are_rejected(url: str) -> None:
    with pytest.raises(ValueError, match=r"postgresql\+psycopg"):
        DatabaseSettings(url=url)


def test_parse_error_does_not_echo_the_url() -> None:
    with pytest.raises(ValueError) as exc_info:
        DatabaseSettings(url="not a database url s3cr3t-password")

    assert "s3cr3t-password" not in str(exc_info.value)


def test_invalid_port_parse_error_is_normalised_without_echoing_input() -> None:
    with pytest.raises(ValueError, match="DATABASE_URL") as exc_info:
        DatabaseSettings(
            url=(
                "postgresql+psycopg://agent_platform:s3cr3t-password@127.0.0.1:"
                "not-a-port/agent_platform"
            )
        )

    message = str(exc_info.value)
    assert "not-a-port" not in message
    assert "s3cr3t-password" not in message


@pytest.mark.parametrize("port", ["0", "-1", "65536"])
def test_out_of_range_port_is_rejected_without_echoing_input(port: str) -> None:
    with pytest.raises(ValueError, match="valid port") as exc_info:
        DatabaseSettings(
            url=(
                "postgresql+psycopg://agent_platform:s3cr3t-password@127.0.0.1:"
                f"{port}/agent_platform"
            )
        )

    assert port not in str(exc_info.value)
    assert "s3cr3t-password" not in str(exc_info.value)


def test_database_name_is_required() -> None:
    with pytest.raises(ValueError, match="database name"):
        DatabaseSettings(
            url="postgresql+psycopg://agent_platform:s3cr3t-password@127.0.0.1:5432/"
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("pool_size", 0),
        ("max_overflow", -1),
        ("pool_timeout", 0),
        ("connect_timeout", 0),
    ],
)
def test_invalid_pool_settings_are_rejected(field: str, value: int) -> None:
    with pytest.raises(ValueError, match=field):
        DatabaseSettings(url=VALID_URL, **{field: value})


def test_pool_defaults_are_bounded() -> None:
    settings = DatabaseSettings(url=VALID_URL)

    assert (settings.pool_size, settings.max_overflow) == (5, 5)
    assert (settings.pool_timeout, settings.connect_timeout) == (5.0, 5)
    assert settings.echo is False


def test_repr_and_redacted_url_hide_password() -> None:
    settings = DatabaseSettings(url=VALID_URL)

    assert "s3cr3t-password" not in repr(settings)
    assert "s3cr3t-password" not in settings.redacted_url
    assert "***" in settings.redacted_url


def test_repr_and_redacted_url_hide_query_values() -> None:
    settings = DatabaseSettings(
        url=(
            f"{VALID_URL}?sslmode=require&sslpassword=query-secret"
            "&options=-c%20search_path%3Dprivate"
        )
    )

    rendered = settings.redacted_url

    assert "query-secret" not in rendered
    assert "search_path" not in rendered
    assert "private" not in rendered
    assert "require" not in rendered
    assert "sslmode=" in rendered
    assert "sslpassword=" in rendered
    assert "query-secret" not in repr(settings)
    assert "search_path" not in repr(settings)


def test_from_settings_builds_lazy_async_psycopg_engine() -> None:
    settings = DatabaseSettings(
        url=VALID_URL, pool_size=3, max_overflow=2, pool_timeout=4.0
    )

    database = Database.from_settings(settings)
    try:
        assert database.engine.url.drivername == "postgresql+psycopg"
        assert database.engine.pool.size() == 3
        assert database.engine.pool.timeout() == 4.0
        assert database.engine.echo is False
    finally:
        asyncio.run(database.aclose())


def test_session_commits_and_closes() -> None:
    session = FakeSession()
    database = _database_with_fakes(session)

    async def scenario() -> None:
        async with database.session() as yielded:
            assert yielded is session

    asyncio.run(scenario())

    assert session.committed is True
    assert session.rolled_back is False
    assert session.closed is True


def test_session_rolls_back_and_closes_on_error() -> None:
    class OperationFailed(Exception):
        pass

    session = FakeSession()
    database = _database_with_fakes(session)

    async def scenario() -> None:
        with pytest.raises(OperationFailed):
            async with database.session():
                raise OperationFailed

    asyncio.run(scenario())

    assert session.committed is False
    assert session.rolled_back is True
    assert session.closed is True


def test_session_rolls_back_when_commit_fails() -> None:
    session = FakeSession(commit_error=SQLAlchemyError("commit failed"))
    database = _database_with_fakes(session)

    async def scenario() -> None:
        with pytest.raises(SQLAlchemyError):
            async with database.session():
                pass

    asyncio.run(scenario())

    assert session.committed is False
    assert session.rolled_back is True
    assert session.closed is True


def test_probe_runs_select_1() -> None:
    connection = FakeConnection()
    database = _database_with_fakes(
        FakeSession(), engine=FakeEngine(connection)
    )

    assert asyncio.run(database.probe()) is True
    assert connection.statements == ["SELECT 1"]


def test_probe_reports_unavailable_database() -> None:
    connection = FakeConnection(error=SQLAlchemyError("database unavailable"))
    database = _database_with_fakes(
        FakeSession(), engine=FakeEngine(connection)
    )

    assert asyncio.run(database.probe()) is False


def test_probe_reports_timeout() -> None:
    connection = FakeConnection(delay=1.0)
    database = _database_with_fakes(
        FakeSession(), engine=FakeEngine(connection)
    )

    assert asyncio.run(database.probe(timeout_seconds=0.01)) is False


def test_aclose_disposes_engine() -> None:
    engine = FakeEngine()
    database = _database_with_fakes(FakeSession(), engine=engine)

    asyncio.run(database.aclose())

    assert engine.disposed is True


def test_database_lifespan_disposes_engine_after_body_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = FakeEngine()
    database = _database_with_fakes(FakeSession(), engine=engine)
    monkeypatch.setattr(
        Database, "from_settings", classmethod(lambda cls, settings: database)
    )
    settings = DatabaseSettings(url=VALID_URL)

    async def scenario() -> None:
        with pytest.raises(RuntimeError):
            async with database_lifespan(settings):
                raise RuntimeError("body failed")

    asyncio.run(scenario())

    assert engine.disposed is True
