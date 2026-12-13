"""Unit tests for the CHK-002 PostgreSQL ORM schema."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from app.models import AdminUser, Base, Task


def test_metadata_defines_exactly_three_tables() -> None:
    assert set(Base.metadata.tables) == {"admin_users", "agents", "tasks"}


def test_common_columns_use_application_uuid_and_utc_timestamps() -> None:
    for table_name in ("admin_users", "agents", "tasks"):
        table = Base.metadata.tables[table_name]

        assert table.c.id.primary_key is True
        assert table.c.id.server_default is None
        assert isinstance(table.c.id.default.arg(None), uuid.UUID)

        for column_name in ("created_at", "updated_at"):
            column = table.c[column_name]
            assert isinstance(column.type, DateTime)
            assert column.type.timezone is True
            assert column.nullable is False
            assert column.server_default is not None

        assert table.c.updated_at.onupdate is not None


def test_admin_user_columns_defaults_and_constraints() -> None:
    table = Base.metadata.tables["admin_users"]

    assert table.c.username.type.length == 64
    assert isinstance(table.c.password_hash.type, Text)
    assert table.c.password_hash.nullable is False
    assert table.c.is_active.default.arg is True
    assert table.c.is_active.server_default is not None

    unique_names = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    check_names = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert unique_names == {"uq_admin_users_username"}
    assert check_names == {"ck_admin_users_username_lowercase"}

    assert AdminUser(username="  Maestro  ", password_hash="hash").username == "maestro"


def test_agent_columns_defaults_and_unique_name() -> None:
    table = Base.metadata.tables["agents"]

    assert table.c.name.type.length == 128
    assert table.c.name.nullable is False
    assert table.c.enabled.default.arg is True
    assert table.c.enabled.server_default is not None

    unique_names = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert unique_names == {"uq_agents_name"}


def test_task_columns_are_nullable_only_where_documented() -> None:
    table = Base.metadata.tables["tasks"]

    assert table.c.job_id.type.length == 64
    assert table.c.task_type.type.length == 64
    assert table.c.status.type.length == 16
    assert table.c.job_id.nullable is False
    assert table.c.task_type.nullable is False
    assert table.c.status.nullable is False

    assert table.c.completed_at.nullable is True
    assert table.c.completed_at.type.timezone is True
    assert isinstance(table.c.result.type, JSONB)
    assert table.c.result.nullable is True
    assert table.c.error_message.type.length == 512
    assert table.c.error_message.nullable is True


def test_task_constraints_cover_identity_status_timestamps_and_result_size() -> None:
    table = Base.metadata.tables["tasks"]

    unique_names = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert unique_names == {"uq_tasks_job_id"}

    checks = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert set(checks) == {
        "ck_tasks_status",
        "ck_tasks_completed_at_matches_status",
        "ck_tasks_completed_result",
        "ck_tasks_failed_error",
        "ck_tasks_result_size",
    }
    for status in ("pending", "queued", "running", "completed", "failed"):
        assert f"'{status}'" in checks["ck_tasks_status"]
    assert "completed_at IS NOT NULL" in checks["ck_tasks_completed_at_matches_status"]
    assert "completed_at IS NULL" in checks["ck_tasks_completed_at_matches_status"]
    assert "result IS NOT NULL" in checks["ck_tasks_completed_result"]
    assert "error_message IS NOT NULL" in checks["ck_tasks_failed_error"]
    assert "4096" in checks["ck_tasks_result_size"]


def test_task_indexes_cover_recent_lists_and_status_recovery() -> None:
    indexes = {index.name: index for index in Task.__table__.indexes}

    assert set(indexes) == {
        "ix_tasks_created_at_desc_id_desc",
        "ix_tasks_status_created_at",
    }
    assert [str(expression) for expression in indexes[
        "ix_tasks_created_at_desc_id_desc"
    ].expressions] == ["tasks.created_at DESC", "tasks.id DESC"]
    assert [expression.name for expression in indexes[
        "ix_tasks_status_created_at"
    ].expressions] == ["status", "created_at"]
