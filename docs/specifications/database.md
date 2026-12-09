# Async PostgreSQL configuration, schema, lifecycle, seed and Compose service (CHK-002)

**Status:** Implemented — configuration, process lifecycle, ORM models, the initial Alembic
revision, the development-only administrator seed and the pinned PostgreSQL Compose service.
Applying the migration, repeat seeding, restart persistence and no-host-port evidence on real
PostgreSQL remain pending (Marty's live Civo test).
**Date:** 2026-11-22 · **Owner:** Wes Bramwell

This is the detailed contract for the database slice of [CHK-002](../../CHECKPOINTS.md).
[`SPEC.md`](../../SPEC.md) is the authoritative V1 design; this document adds the
implementation-level rules and records verification. CHK-002 is not complete.

## 1. Scope

Implemented:

- `DATABASE_URL` validation for the async psycopg driver.
- One SQLAlchemy `AsyncEngine` and `async_sessionmaker` per process.
- Async session lifecycle, a bounded `SELECT 1` probe, and engine disposal.
- Three durable ORM models: `admin_users`, `agents` and `tasks`.
- Alembic configuration and the `0001_initial` schema revision.
- Explicit development-only `python -m app.seed_admin` with Argon2id and conflict-safe
  insertion of `maestro`.
- A pinned `postgres` Compose service with an internal network, no published ports, a
  readiness check and a named data volume.
- Unit tests and offline SQL compilation that need no live PostgreSQL server.

Still required by CHK-002:

- Starting the Compose service and verifying its health, volume and lack of a host port.
- Applying `0001_initial` to a real PostgreSQL instance and verifying the resulting schema,
  constraints and indexes there.
- Real PostgreSQL repeat-seed, password, restart-persistence and no-host-port evidence.
- FastAPI request dependencies, API routes and worker wiring.

The watcher has no database dependency and does not import this layer.

## 2. Configuration contract

`app/settings.py` reads process configuration. There is no import-time database access, no
insecure default URL and no fallback to a local SQLite database.

| Setting | Source | Required | Default | Rule |
| --- | --- | --- | --- | --- |
| `url` | `DATABASE_URL` | Yes | — | Non-blank; stripped; `postgresql+psycopg://` only; database name required; port, when present, from 1 to 65535. |
| `pool_size` | code default | — | 5 | At least 1. |
| `max_overflow` | code default | — | 5 | At least 0. |
| `pool_timeout` | code default | — | 5.0 s | Greater than 0. |
| `connect_timeout` | code default | — | 5 s | At least 1. |
| `echo` | code default | — | false | SQL logging remains off by default. |

The URL must name the async psycopg driver explicitly:

```dotenv
DATABASE_URL=postgresql+psycopg://agent_platform:percent-encoded-password@postgres:5432/agent_platform
```

`postgresql://` (the sync driver), other databases and malformed URLs are rejected with a
`ValueError` that names `DATABASE_URL` but never echoes the URL or password. Unparsable ports and
ports outside 1–65535 are normalised into safe messages rather than leaking parser text. Credentials
with URL-reserved characters must be percent-encoded in `.env`; the value is not built from
`POSTGRES_*` by this layer. The `POSTGRES_*` keys remain the PostgreSQL container's configuration.
`.env` stays untracked; `.env.example` contains only blank placeholders. `DEV_MAESTRO` is not a
`.env` key.

`DatabaseSettings` carries the URL in a field excluded from representation. Its `redacted_url`
hides the password and replaces every query-string value with `***` while retaining parameter
names, so values such as `sslpassword` or `options` cannot appear in diagnostics. Configuration is
read explicitly by `DatabaseSettings.from_environment()`, so importing the application never
validates or connects.

## 3. Lifecycle contract

- `Database.from_settings()` creates one async engine with `pool_pre_ping=True`, the configured
  pool bounds, the psycopg `connect_timeout`, and an `async_sessionmaker` with
  `expire_on_commit=False`. Engine creation is lazy: it must not open a connection, so the API can
  start and report dependency failure while PostgreSQL is unavailable.
- API and worker processes each own one `Database` for their lifetime. Do not create an engine per
  request or job. `database_lifespan()` yields the database and disposes it on every exit path.
- `Database.session()` opens one `AsyncSession` per operation. A clean body commits; an exception
  or commit failure rolls back; the session is always closed. Callers keep transactions short and
  use explicit guarded updates where the task state machine requires them.
- `Database.probe()` runs `SELECT 1` under a five-second timeout. It returns `True` only when the
  statement completes, and `False` for expected database unavailability, OS failure or timeout.
  It does not retry and is not a health claim on its own.
- `Database.aclose()` disposes the engine and its pool once at process shutdown. Nothing calls
  `create_all()`; schema changes belong to Alembic.

No global engine or session is created at import time.

## 4. Schema and migration contract

`app/models.py` defines exactly three tables. Every table has an application-generated
`uuid.uuid4` primary key (no database default), non-null `TIMESTAMPTZ` `created_at`/`updated_at`
with `now()` server defaults, and ORM-level `updated_at` maintenance through
`onupdate=func.now()`. Bulk or direct SQL writes must update `updated_at` explicitly.

- `admin_users`: `username` varchar(64), `password_hash` text and `is_active` boolean default true.
  All fields are non-null. `username` is unique and normalised to lowercase by the ORM; a check
  constraint also requires `username = lower(username)`. No serialisation path exposes the hash.
- `agents`: `name` varchar(128) unique and `enabled` boolean default true. All fields are non-null.
  No credentials or execution configuration are stored.
- `tasks`: `job_id` varchar(64) unique, `task_type` varchar(64) and `status` varchar(16) non-null;
  nullable `completed_at` (`TIMESTAMPTZ`), `result` (`JSONB`) and `error_message` varchar(512).
  Checks restrict status to `pending`, `queued`, `running`, `completed` and `failed`; require
  `completed_at` exactly for terminal states; require a result for completed tasks and error text
  for failed tasks; and bound result text to 4096 bytes.
  Indexes: `(created_at DESC, id DESC)` for recent lists and `(status, created_at)` for recovery
  and counts.

`alembic.ini` and `migrations/env.py` configure Alembic from the same validated `DATABASE_URL`,
supporting async online migrations and offline SQL generation. The revision
`migrations/versions/0001_initial.py` creates the tables, constraints and indexes above and drops
them in reverse order. It is not a seed and contains no data inserts. A real database has not
applied it.

Offline SQL generation (no connection):

```sh
DATABASE_URL=postgresql+psycopg://offline:offline@127.0.0.1:5432/offline \
  uv run python -m alembic upgrade head --sql
```

## 5. Development administrator seed

`python -m app.seed_admin` is the only provisioning path for the development administrator. It is
not run by migrations, application startup or Compose.

**Configuration gate.** The command requires `APP_ENV` to be exactly `development`, a non-blank
`DEV_MAESTRO` and a valid `DATABASE_URL`. Missing, blank or non-development configuration prints a
safe message to standard error and exits `2` before an engine is constructed. `DEV_MAESTRO` is not
stored in `.env` or the Compose environment and is not accepted outside development. The password
is never printed, stored as plaintext or passed as a command argument value.

**Hashing.** `argon2-cffi` 25.1.0 uses `PasswordHasher(type=Type.ID)`, which produces a salted
Argon2id hash prefixed `$argon2id$`. Verification accepts the intended password and rejects a
wrong one; the hash is not deterministic across runs.

**Idempotent insertion.** The command issues one
`INSERT INTO admin_users ... ON CONFLICT (username) DO NOTHING RETURNING id` using the normalised
lowercase username `maestro` and `is_active=true`. A fresh database inserts the row. A repeat run
returns no row, leaves the existing hash, active state and timestamps untouched, and exits `0`.
The insert never uses `DO UPDATE`, so provisioning cannot reset a password or reactivate a
disabled account. A PostgreSQL failure rolls back through the normal session lifecycle, prints a
generic message and exits `1`; no exception text, hash, password or URL is printed.

**Exact commands for a reachable database.** Alembic receives `DATABASE_URL`; only the seed
process receives `DEV_MAESTRO`:

```sh
cp -n .env.example .env && chmod 600 .env
# Fill POSTGRES_PASSWORD and a reachable DATABASE_URL in .env with an editor.
uv run --env-file .env python -m alembic upgrade head

read -rsp 'maestro password: ' DEV_MAESTRO
export DEV_MAESTRO
uv run --env-file .env python -m app.seed_admin
unset DEV_MAESTRO
```

The Compose PostgreSQL service publishes no host port, so these host commands can target only a
different, reachable `DATABASE_URL`. To target the private Compose database, run the same modules
in a container attached to its network once the planned application image exists:

```sh
docker compose run --rm --no-deps api alembic upgrade head
read -rsp 'maestro password: ' DEV_MAESTRO
export DEV_MAESTRO
docker compose run --rm --no-deps -e DEV_MAESTRO api python -m app.seed_admin
unset DEV_MAESTRO
```

The `api` service does not exist yet, so this exact in-network form has not been executed.

## 6. PostgreSQL Compose service

`compose.yaml` defines one service, `postgres`, and nothing else:

| Item | Contract |
| --- | --- |
| Image | `postgres:17.12@sha256:223efeb196329b55b3b9a13db144956411dbc18e727e59f681c3e0aede6475cf` |
| Network | `private`, declared `internal: true`; no other network. |
| Ports | No `ports` mapping; PostgreSQL is not reachable from the host. |
| Volume | Named `postgres-data` mounted at `/var/lib/postgresql/data`. |
| Health | `pg_isready` against `127.0.0.1`, using the configured user and database; 5 s interval, 5 s timeout, 12 retries, 10 s start period. |
| Restart | `unless-stopped`. |
| Configuration | `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD` interpolated from `.env`; Compose fails when any is unset or blank. |

```sh
docker compose up -d --wait postgres
docker compose ps
```

The definition has not been parsed by a Compose engine, started, health-checked or restarted on
this host. No published port has been observed because no container ran.

## 7. Verification

`tests/test_seed_admin.py` was written before `app/seed_admin.py`. It covers the exact
`APP_ENV=development` gate, missing and blank `DEV_MAESTRO`, missing `DATABASE_URL`, Argon2id
verification and wrong-password rejection, lowercase `maestro` insertion with `ON CONFLICT
(username) DO NOTHING` and no reset, safe database-error reporting, and the module entry point.
Existing tests cover configuration, lifecycle, models and offline migration SQL.

**Verification results (2026-11-22 14:27 SAST):**

- Test-first collection failed with `ImportError: cannot import name 'seed_admin' from 'app'`
  (exit 2).
- `uv run pytest -q tests/test_seed_admin.py` passed 20 tests in 1.01 s.
- `uv run pytest -q` passed all 60 tests in 1.62 s on CPython 3.13.16.
- Offline `alembic upgrade head --sql` exited 0 and emitted 2,356 bytes containing four
  `CREATE TABLE` statements.
- `python -m compileall -q app tests` and `git diff --check` exited 0.
- No Docker command ran, no Compose service started and no PostgreSQL connection was opened.
  Compose readiness, migration application, repeat seeding, password checks and restart
  persistence remain unverified; see [`CHECKPOINTS.md`](../../CHECKPOINTS.md).

## 8. Independent live verification

The compose definition reached healthy on Civo Max, with PostgreSQL 17.12 and no published host port. An isolated verifier ran the test suite (60 passed), applied `0001_initial` and ran `alembic check` without detecting drift. An initial probe also verified the three tables and `SELECT 1` over the private bridge. A blank password and a non-development environment were rejected without creating a row; the first development seed created one active administrator, a repeat preserved the Argon2id hash, and the row and hash persisted across restart. The original passphrase verified and the wrong one was rejected. See [`CHECKPOINTS.md`](../../CHECKPOINTS.md) for the evidence. The future application-image migration/seed commands and real downgrade were not exercised.
