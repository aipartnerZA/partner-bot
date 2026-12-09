# Partner Bot

Partner Bot, by [AI Partner](https://aipartner.co.za/), is an open-source, self-hosted foundation for an AI agent platform on Linux.

**Status: Python scaffold, PostgreSQL and Redis verified (CHK-001 through CHK-003).** Disposable Compose runs verified service health and restart persistence without published database or Redis ports. The application server, BullMQ worker, dashboard and standalone `watchfiles` watcher are not runnable yet. Running agents and indexing workspaces are outside V1.

After sign-in, the dashboard opens on System Health: free storage, available memory and processor usage/count for the machine running Partner Bot. Technical service status has its own Infrastructure view. Light and dark mode share one layout, with vanilla CSS and no frontend build.

## Development setup (CHK-001 and CHK-002)

Prerequisites: Git, [`uv`](https://docs.astral.sh/uv/) and the system libpq runtime for Psycopg (for example `libpq5` on Debian/Ubuntu). `uv` provisions Python 3.13 for this checkout if needed.

```sh
uv lock --check
uv sync --locked
uv run pytest -q tests/test_database.py tests/test_models.py tests/test_migration.py tests/test_seed_admin.py
uv run pytest -q
```

This installs the candidate runtime pins recorded in `pyproject.toml` and `uv.lock` and verifies that the `app` package imports on Python 3.13. The focused tests cover configuration validation, the async engine/session/probe/disposal lifecycle, the three ORM models, offline migration SQL, and the development-only `maestro` seed's gating, Argon2id hashing and conflict-safe insertion. The full run adds the smoke tests. No PostgreSQL connection is opened by these tests.

`.env.example` documents the configuration keys; copy it to `.env` when local configuration is needed. `.env` is ignored by Git. See [CHECKPOINTS.md](CHECKPOINTS.md) for the live verification and remaining phases.

### Database configuration (CHK-002)

Set `DATABASE_URL` in the process environment to an async psycopg URL:

```dotenv
DATABASE_URL=postgresql+psycopg://agent_platform:percent-encoded-password@postgres:5432/agent_platform
```

The value is required and must include a database name and, when present, a port from 1 to 65535; `postgresql://`, SQLite and other drivers are rejected. There is no fallback, and diagnostics redact the password and every query-string value. Nothing loads `.env` automatically.

The initial schema can be rendered without a server:

```sh
DATABASE_URL=postgresql+psycopg://offline:offline@127.0.0.1:5432/offline uv run python -m alembic upgrade head --sql
```

This prints SQL only and opens no connection. Applying it with `uv run alembic upgrade head` requires a reachable PostgreSQL database. See [`docs/specifications/database.md`](docs/specifications/database.md).

### PostgreSQL Compose service (CHK-002)

```sh
cp -n .env.example .env && chmod 600 .env
# Fill POSTGRES_PASSWORD in .env with an editor, then:
docker compose up -d --wait postgres
docker compose ps
```

`compose.yaml` pins `postgres:17.12` by digest, stores data in the named `postgres-data` volume, and joins the internal `private` network. It publishes no host port. The container uses `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD` from `.env` and must become healthy via `pg_isready`. Use an approved runner with access to the private network rather than publishing a port for migrations.

### Alembic and administrator seed (exact commands)

Use these against a `DATABASE_URL` the process can reach. The migration receives `DATABASE_URL` and never `DEV_MAESTRO`; only the seed command is given the password, from its own environment:

```sh
uv run --env-file .env python -m alembic upgrade head

read -rsp 'maestro password: ' DEV_MAESTRO
export DEV_MAESTRO
uv run --env-file .env python -m app.seed_admin
unset DEV_MAESTRO
```

`app.seed_admin` requires `APP_ENV=development`, a non-blank `DEV_MAESTRO` and a valid `DATABASE_URL`. It stores an Argon2id hash and inserts `maestro` with `ON CONFLICT (username) DO NOTHING`; repeat runs leave the existing hash and active state unchanged. The password is not stored in `.env`, Compose configuration, a command argument or logs. Configuration errors exit `2`; a PostgreSQL failure exits `1` without printing the exception.

The PostgreSQL port is not published. The acceptance test used an isolated bridge address from its Docker host; don't assume this is portable. Once the planned application image exists, the same commands run in-network instead:

```sh
docker compose run --rm --no-deps api alembic upgrade head
read -rsp 'maestro password: ' DEV_MAESTRO
export DEV_MAESTRO
docker compose run --rm --no-deps -e DEV_MAESTRO api python -m app.seed_admin
unset DEV_MAESTRO
```

The `api` service and image are planned, not present; those two commands are documented but not runnable or verified yet.

### Private Redis (CHK-003)

With the required PostgreSQL settings present in `.env` for Compose file interpolation, run `docker compose up -d --wait redis`. Redis stays on the private Compose network with no published host ports. Use `REDIS_URL=redis://redis:6379/0` from that network. The client lifecycle and restart checks are documented in [Redis infrastructure](docs/specifications/redis.md). No worker or session logic uses Redis yet.

## Start here

- [`SPEC.md`](SPEC.md) — authoritative V1 technical design and planned local setup.
- [`CHECKPOINTS.md`](CHECKPOINTS.md) — implementation order, verified progress and handoff.
- [`docs/specifications/admin-dashboard.md`](docs/specifications/admin-dashboard.md) — dashboard layout, themes, behaviour and System Health measurements.
- [`docs/specifications/database.md`](docs/specifications/database.md) — CHK-002 configuration, lifecycle, schema/migration, seed and Compose contract with evidence.
- [`AGENTS.md`](AGENTS.md) — documentation and verification rules for every feature change.
- [`docs/specifications/file-monitor.md`](docs/specifications/file-monitor.md) — historical watcher
  research and deferred design. The old `BUILD-PLAN.md` is historical.

## Starter companion: first-run web UI

From the repository root, run `npm --prefix characters ci` then `python3 -m http.server 8787 --bind 127.0.0.1 --directory characters`. Open http://127.0.0.1:8787/companion/ for development. The starter is the original round cyan low-poly companion with cream-to-aqua eyes. To serve the same screen as the root of a fresh install, run `bash deploy/build-starter-companion.sh /path/to/new-web-root` (the destination must not exist) and point a static web server at that directory. See the [starter companion spec and deployment runbook](docs/specifications/starter-companion.md). The companion faces forward when idle and follows the pointer on the stage unless reduced motion is enabled. The screen needs no application server, account, database, or external font service. The release includes the local Nunito font and its licence; a custom CSP must permit same-origin fonts. The private gallery below is unchanged. Wes's static instance is at https://aipartner.co.za/bots/.

## Character preview (development only)

The [character studio](characters/README.md) previews the original Partner Bot roster outside the application, with no API, database or product build. See the [character design spec](docs/specifications/Partner-Bot-Character-Spec.md) and [separate character checkpoints](CHARACTER-CHECKPOINTS.md). The ten character entries start pending; a real model appears in the preview when its project supplies a factory. This is not yet the bot creation screen.

The private review copy at https://aipartner.co.za/bot/gallery/ follows the [gallery deployment and owner password reset runbook](docs/specifications/character-gallery.md). It is not an installation of Partner Bot.

## Licence

Apache-2.0. See [`LICENSE`](LICENSE).
