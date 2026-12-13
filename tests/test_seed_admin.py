"""Tests for explicit development administrator provisioning (CHK-002)."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy.exc import SQLAlchemyError

from app import seed_admin
from app.seed_admin import (
    ADMIN_USERNAME,
    SeedConfigurationError,
    create_admin_user,
    read_development_password,
    seed_administrator,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
VALID_URL = (
    "postgresql+psycopg://agent_platform:s3cr3t-password@postgres:5432/agent_platform"
)
PASSWORD = "correct horse battery staple"


class FakeResult:
    """Minimal SQLAlchemy result double for an insert with RETURNING."""

    def __init__(self, value: uuid.UUID | None) -> None:
        self.value = value

    def scalar_one_or_none(self) -> uuid.UUID | None:
        return self.value


class FakeSession:
    """Record executed statements and return a fixed insert result."""

    def __init__(self, result: FakeResult) -> None:
        self.result = result
        self.statements: list[object] = []

    async def execute(self, statement: object) -> FakeResult:
        self.statements.append(statement)
        return self.result


class FakeDatabase:
    """Minimal async database double yielding one recorded session."""

    def __init__(self, session: FakeSession) -> None:
        self.session_value = session

    @asynccontextmanager
    async def session(self):
        yield self.session_value


def _compiled(session: FakeSession) -> tuple[str, dict[str, object]]:
    statement = session.statements[0]
    compiled = statement.compile()
    return " ".join(str(compiled).split()), dict(compiled.params)


@pytest.mark.parametrize("app_env", [None, "", "production", "staging", "Development"])
def test_seed_requires_exactly_development(app_env: str | None) -> None:
    environ = {"DEV_MAESTRO": PASSWORD}
    if app_env is not None:
        environ["APP_ENV"] = app_env

    with pytest.raises(SeedConfigurationError, match="APP_ENV"):
        read_development_password(environ)


@pytest.mark.parametrize("value", [None, "", "   "])
def test_development_seed_requires_a_non_blank_password(value: str | None) -> None:
    environ = {"APP_ENV": "development"}
    if value is not None:
        environ["DEV_MAESTRO"] = value

    with pytest.raises(SeedConfigurationError, match="DEV_MAESTRO") as exc_info:
        read_development_password(environ)

    assert PASSWORD not in str(exc_info.value)


def test_development_password_is_returned_unchanged() -> None:
    assert (
        read_development_password(
            {"APP_ENV": "development", "DEV_MAESTRO": PASSWORD}
        )
        == PASSWORD
    )


def test_maestro_insert_uses_an_argon2id_hash() -> None:
    session = FakeSession(FakeResult(uuid.uuid4()))

    created = asyncio.run(
        create_admin_user(session, username="  Maestro  ", password=PASSWORD)
    )

    assert created is True
    _, params = _compiled(session)
    assert params["username"] == ADMIN_USERNAME == "maestro"
    assert params["is_active"] is True
    password_hash = params["password_hash"]
    assert isinstance(password_hash, str)
    assert password_hash.startswith("$argon2id$")
    assert PASSWORD not in password_hash

    hasher = PasswordHasher()
    assert hasher.verify(password_hash, PASSWORD) is True
    with pytest.raises(VerifyMismatchError):
        hasher.verify(password_hash, "wrong password")


def test_maestro_insert_is_conflict_safe_and_never_resets_the_account() -> None:
    session = FakeSession(FakeResult(uuid.uuid4()))

    asyncio.run(create_admin_user(session, password=PASSWORD))

    sql, _ = _compiled(session)
    assert "INSERT INTO admin_users" in sql
    assert "ON CONFLICT (username) DO NOTHING" in sql
    assert "DO UPDATE" not in sql


def test_existing_maestro_returns_unchanged() -> None:
    session = FakeSession(FakeResult(None))

    created = asyncio.run(create_admin_user(session, password=PASSWORD))

    assert created is False
    assert len(session.statements) == 1


def test_blank_password_is_rejected_before_any_statement() -> None:
    session = FakeSession(FakeResult(uuid.uuid4()))

    with pytest.raises(ValueError, match="password"):
        asyncio.run(create_admin_user(session, password="   "))

    assert session.statements == []


def test_seed_administrator_uses_one_session() -> None:
    session = FakeSession(FakeResult(uuid.uuid4()))
    database = FakeDatabase(session)

    created = asyncio.run(seed_administrator(database, password=PASSWORD))

    assert created is True
    assert len(session.statements) == 1


def test_main_rejects_non_development_without_using_the_database(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def unexpected_database_lifespan(settings: object):
        raise AssertionError("database must not be constructed")

    monkeypatch.setattr(seed_admin, "database_lifespan", unexpected_database_lifespan)

    exit_code = seed_admin.main(
        {
            "APP_ENV": "production",
            "DEV_MAESTRO": PASSWORD,
            "DATABASE_URL": VALID_URL,
        }
    )

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "APP_ENV" in captured.err
    assert PASSWORD not in captured.out + captured.err


def test_main_reports_missing_database_configuration(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = seed_admin.main(
        {"APP_ENV": "development", "DEV_MAESTRO": PASSWORD}
    )

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "DATABASE_URL" in captured.err
    assert PASSWORD not in captured.out + captured.err


def test_main_reports_a_created_administrator(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    @asynccontextmanager
    async def fake_lifespan(settings: object):
        yield object()

    async def fake_seed(database: object, *, password: str) -> bool:
        assert password == PASSWORD
        return True

    monkeypatch.setattr(seed_admin, "database_lifespan", fake_lifespan)
    monkeypatch.setattr(seed_admin, "seed_administrator", fake_seed)

    exit_code = seed_admin.main(
        {
            "APP_ENV": "development",
            "DEV_MAESTRO": PASSWORD,
            "DATABASE_URL": VALID_URL,
        }
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert ADMIN_USERNAME in captured.out
    assert PASSWORD not in captured.out + captured.err


def test_main_reports_an_existing_administrator(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    @asynccontextmanager
    async def fake_lifespan(settings: object):
        yield object()

    async def fake_seed(database: object, *, password: str) -> bool:
        return False

    monkeypatch.setattr(seed_admin, "database_lifespan", fake_lifespan)
    monkeypatch.setattr(seed_admin, "seed_administrator", fake_seed)

    exit_code = seed_admin.main(
        {
            "APP_ENV": "development",
            "DEV_MAESTRO": PASSWORD,
            "DATABASE_URL": VALID_URL,
        }
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "unchanged" in captured.out
    assert PASSWORD not in captured.out + captured.err


def test_main_hides_database_errors_and_the_password(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    @asynccontextmanager
    async def failing_lifespan(settings: object):
        raise SQLAlchemyError(f"connection failed for {settings}")
        yield

    monkeypatch.setattr(seed_admin, "database_lifespan", failing_lifespan)

    exit_code = seed_admin.main(
        {
            "APP_ENV": "development",
            "DEV_MAESTRO": PASSWORD,
            "DATABASE_URL": VALID_URL,
        }
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "PostgreSQL" in captured.err
    assert "s3cr3t-password" not in captured.out + captured.err
    assert PASSWORD not in captured.out + captured.err


def test_module_entry_point_fails_closed_outside_development() -> None:
    environment = {
        **os.environ,
        "APP_ENV": "production",
        "DEV_MAESTRO": PASSWORD,
        "DATABASE_URL": VALID_URL,
    }

    result = subprocess.run(
        [sys.executable, "-m", "app.seed_admin"],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    output = result.stdout + result.stderr
    assert result.returncode == 2
    assert "APP_ENV" in output
    assert PASSWORD not in output
    assert "s3cr3t-password" not in output
