"""Offline verification for the initial Alembic migration."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OFFLINE_DATABASE_URL = (
    "postgresql+psycopg://offline:offline@127.0.0.1:5432/offline"
)


def test_initial_migration_generates_offline_sql() -> None:
    environment = {**os.environ, "DATABASE_URL": OFFLINE_DATABASE_URL}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    sql = " ".join(result.stdout.split())

    for table in ("admin_users", "agents", "tasks"):
        assert f"CREATE TABLE {table}" in sql
    for constraint in (
        "pk_admin_users",
        "uq_admin_users_username",
        "ck_admin_users_username_lowercase",
        "pk_agents",
        "uq_agents_name",
        "pk_tasks",
        "uq_tasks_job_id",
        "ck_tasks_status",
        "ck_tasks_completed_at_matches_status",
        "ck_tasks_completed_result",
        "ck_tasks_failed_error",
        "ck_tasks_result_size",
    ):
        assert constraint in sql

    assert (
        "CREATE INDEX ix_tasks_created_at_desc_id_desc ON tasks "
        "(created_at DESC, id DESC)"
    ) in sql
    assert (
        "CREATE INDEX ix_tasks_status_created_at ON tasks (status, created_at)"
    ) in sql
    assert "JSONB" in sql
    assert "TIMESTAMP WITH TIME ZONE" in sql
    assert "INSERT INTO admin_users" not in sql
    assert "INSERT INTO agents" not in sql
    assert "INSERT INTO tasks" not in sql
