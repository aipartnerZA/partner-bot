"""Explicit development-only provisioning of the Partner Bot administrator."""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Mapping

from argon2 import PasswordHasher, Type
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Database, database_lifespan
from app.models import AdminUser
from app.settings import DatabaseSettings

ADMIN_USERNAME = "maestro"
DEVELOPMENT_ENVIRONMENT = "development"
PASSWORD_HASHER = PasswordHasher(type=Type.ID)


class SeedConfigurationError(ValueError):
    """Raised when the seed command's configuration is unsafe or incomplete."""


def read_development_password(environ: Mapping[str, str] | None = None) -> str:
    """Return DEV_MAESTRO only in an explicitly development process."""
    source = os.environ if environ is None else environ
    if source.get("APP_ENV", "").strip() != DEVELOPMENT_ENVIRONMENT:
        raise SeedConfigurationError(
            "app.seed_admin runs only when APP_ENV=development."
        )
    password = source.get("DEV_MAESTRO", "")
    if not password.strip():
        raise SeedConfigurationError(
            "DEV_MAESTRO must be set and non-blank to seed the administrator."
        )
    return password


async def create_admin_user(
    session: AsyncSession,
    *,
    password: str,
    username: str = ADMIN_USERNAME,
) -> bool:
    """Insert the administrator once; never reset or reactivate an existing row."""
    if not password.strip():
        raise ValueError("Administrator password must not be blank.")

    statement = (
        postgres_insert(AdminUser)
        .values(
            username=username.strip().lower(),
            password_hash=PASSWORD_HASHER.hash(password),
            is_active=True,
        )
        .on_conflict_do_nothing(index_elements=[AdminUser.username])
        .returning(AdminUser.id)
    )
    result = await session.execute(statement)
    return result.scalar_one_or_none() is not None


async def seed_administrator(database: Database, *, password: str) -> bool:
    """Seed the development administrator through one committed session."""
    async with database.session() as session:
        return await create_admin_user(session, password=password)


async def seed_and_report(settings: DatabaseSettings, password: str) -> int:
    """Run the seed and print a safe result without the password or hash."""
    try:
        async with database_lifespan(settings) as database:
            created = await seed_administrator(database, password=password)
    except SQLAlchemyError:
        print(
            "seed_admin: PostgreSQL operation failed; "
            "no administrator was created or changed.",
            file=sys.stderr,
        )
        return 1

    if created:
        print(f"seed_admin: created administrator {ADMIN_USERNAME!r}.")
    else:
        print(
            f"seed_admin: administrator {ADMIN_USERNAME!r} already exists; "
            "left unchanged."
        )
    return 0


def main(environ: Mapping[str, str] | None = None) -> int:
    """Validate configuration, then seed the development administrator."""
    source = os.environ if environ is None else environ
    try:
        password = read_development_password(source)
        settings = DatabaseSettings.from_environment(source)
    except ValueError as error:
        print(f"seed_admin: {error}", file=sys.stderr)
        return 2
    return asyncio.run(seed_and_report(settings, password))


if __name__ == "__main__":
    raise SystemExit(main())
