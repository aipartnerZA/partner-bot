"""Durable PostgreSQL models for Partner Bot."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, validates

_NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base with deterministic constraint names."""

    metadata = MetaData(naming_convention=_NAMING_CONVENTION)


class TimestampedUUIDMixin:
    """Application-generated UUID key and UTC timestamps shared by all tables."""

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class AdminUser(TimestampedUUIDMixin, Base):
    """One dashboard administrator; credentials are never serialised."""

    __tablename__ = "admin_users"

    username: Mapped[str] = mapped_column(String(64), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )

    __table_args__ = (
        UniqueConstraint("username", name="uq_admin_users_username"),
        CheckConstraint(
            "username = lower(username)", name="ck_admin_users_username_lowercase"
        ),
    )

    @validates("username")
    def _normalise_username(self, _key: str, value: str) -> str:
        return value.strip().lower()


class Agent(TimestampedUUIDMixin, Base):
    """A registered agent record; V1 stores no execution configuration."""

    __tablename__ = "agents"

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )

    __table_args__ = (UniqueConstraint("name", name="uq_agents_name"),)


class Task(TimestampedUUIDMixin, Base):
    """A durable task record; broker state is deliberately not stored here."""

    __tablename__ = "tasks"

    job_id: Mapped[str] = mapped_column(String(64), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(512), nullable=True)

    __table_args__ = (
        UniqueConstraint("job_id", name="uq_tasks_job_id"),
        CheckConstraint(
            "status IN ('pending', 'queued', 'running', 'completed', 'failed')",
            name="ck_tasks_status",
        ),
        CheckConstraint(
            "((status IN ('completed', 'failed')) AND completed_at IS NOT NULL) "
            "OR ((status IN ('pending', 'queued', 'running')) AND completed_at IS NULL)",
            name="ck_tasks_completed_at_matches_status",
        ),
        CheckConstraint(
            "status <> 'completed' OR result IS NOT NULL",
            name="ck_tasks_completed_result",
        ),
        CheckConstraint(
            "status <> 'failed' OR error_message IS NOT NULL",
            name="ck_tasks_failed_error",
        ),
        CheckConstraint(
            "result IS NULL OR octet_length(result::text) <= 4096",
            name="ck_tasks_result_size",
        ),
    )


Index(
    "ix_tasks_created_at_desc_id_desc",
    Task.created_at.desc(),
    Task.id.desc(),
)
Index("ix_tasks_status_created_at", Task.status, Task.created_at)
