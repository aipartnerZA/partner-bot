# Partner Bot — V1 Technical Specification

**Status:** V1 in progress; CHK-001 scaffold, CHK-002 PostgreSQL and CHK-003 Redis verified; application not runnable · **Owner:** Wes Bramwell · **Date:** 2026-11-22

This is the authoritative V1 technical design. [`CHECKPOINTS.md`](CHECKPOINTS.md) is the implementation and handoff record. The [Admin Dashboard UI/UX spec](docs/specifications/admin-dashboard.md) defines the dashboard presentation and System Health data contract within this architecture. The [database configuration, schema and lifecycle spec](docs/specifications/database.md) records the CHK-002 database contract and evidence. The previous `BUILD-PLAN.md` and [detailed FileMonitor design](docs/specifications/file-monitor.md) are historical reference; they do not define V1 scope or sequence.

## 1. Product and scope

Partner Bot is an open-source, self-hosted foundation for an AI agent platform on Linux. V1 gives one administrator a dashboard that opens on the machine’s storage, memory and processor readings. The administrator can also see registered agents, inspect task history and infrastructure, and submit one safe test job, `system.ping`. It also provides a separately runnable, single-workspace filesystem watcher. Agents are database records in V1, not running processes. An empty installation is valid.

Prioritise clarity and semantic naming, simplicity, reliability/security/recoverability, modularity, resource use, then throughput. A clean install, one verified end-to-end test job, honest failure reporting, data that survives restarts, and a documented handoff matter more than additional features.

**Out of scope:** LLMs, autonomous or coding-agent execution, arbitrary commands or tool execution, browser automation as a product feature, multi-agent orchestration and messaging, full agent lifecycle, plugins, vector stores/embeddings, multi-tenancy/RBAC, billing, WebSockets, full filesystem indexing, content hashing, advanced audit or telemetry, custom Rust, Kubernetes and distributed deployment. No placeholder packages for any of these.

### Separate character workstream

Partner Bot's original ten-character collection is developed independently of the V1 backend in [`characters/`](characters/README.md). The [character design specification](docs/specifications/Partner-Bot-Character-Spec.md) owns the art and presentation rules; [CHARACTER-CHECKPOINTS.md](CHARACTER-CHECKPOINTS.md) is the build and review ledger. This workstream is not a V1 runtime dependency and does not add agent creation, dashboard routes, schema changes or Android packaging. When agent creation is built later, a user can select any approved character regardless of agent role. Store the stable `character_id` separately from the agent's ID and name; copies of a character keep independent expression and light state. Approve integration separately after the standalone collection is reviewed.

The [starter companion preview](docs/specifications/starter-companion.md) is the default fresh-install user-facing screen, also published as a standalone static preview at `/bots/` on Wes's instance. Its local Nunito type uses 1000 for the wordmark, 400 for body copy, and 300 for light supporting copy; decorative text is non-selectable. The original round cyan low-poly companion rests facing the viewer, with the later cream-to-aqua eye gradient. Its eyes and head follow the pointer on the stage. It does not expose onboarding inputs, API keys, agents or backend routes. It does not modify the ten-character catalogue, private gallery, V1 admin dashboard, backend or delivery order.

## 2. Architecture and stack

The character studio may be published separately as a [password-gated static review gallery](docs/specifications/character-gallery.md). This hosts only preview assets and has an operator-issued, one-time password setup/reset for the gallery owner. Neither is a Partner Bot runtime or V1 feature dependency.

```text
Browser: HTML / CSS / JS
    │ same-origin HTTP(S), cookie session
    ▼
FastAPI / Uvicorn ─────────── PostgreSQL (admins, agents, durable task history)
    │                               ▲
    ├── session / rate limits ──┐   │
    └── BullMQ producer ────────┼── Redis (queue, heartbeat, short-lived state)
                               │                │ job delivery
                               │                ▼
                               └────── Python BullMQ worker ── persists outcomes

Optional watcher process: configured Linux workspace → watchfiles → local event batches
                          (no dependency on API, PostgreSQL, Redis, or BullMQ)
```

| Layer | Version target or resolved candidate | Responsibility |
| --- | --- | --- |
| Backend/runtime | CPython 3.13, latest supported patch in that line; `asyncio` | Python owns application logic and async I/O; asyncio is not durable job delivery. |
| HTTP and validation | FastAPI `0.165.0`, Uvicorn `0.54.0`, Pydantic `2.14.4` | Same-origin dashboard and JSON API, request/response validation and resource lifecycles. |
| Permanent storage | PostgreSQL 17, current patched official image | Authoritative store for admins, registered agents and task results/history. |
| DB access | SQLAlchemy `2.0.58`, Alembic `1.20.1`, Psycopg `3.3.9` | Async DB sessions and versioned schema changes. |
| Operational storage | Private Redis 8.10.3 (image digest pinned in Compose); redis-py `7.4.0` | Queue keys, expiring sessions, rate limits and worker heartbeat. Not the permanent task ledger. See [Redis infrastructure](docs/specifications/redis.md). |
| Job delivery | Official `bullmq` Python SDK `2.26.0`, Redis backend | Queue admission, retries and worker concurrency. No Node.js or `bullmq[postgres]`. |
| Password hashing | `argon2-cffi` `25.1.0` | Argon2id hashes; expensive hashing/verification runs off the API event loop. |
| Local watcher | `watchfiles` `1.3.0` | Python API to Rust `notify`, native Linux notifications where supported. |
| UI | Semantic HTML, vanilla CSS and JavaScript | One layout and CSS custom-property themes. No Tailwind, CSS preprocessor, frontend framework, client build or CDN dependency. |
| Install and deploy | `uv`/`uv.lock`, Docker Compose v2 | Repeatable Python install and one host with private service networking. |

Python package versions above are pinned in `pyproject.toml` and resolved in `uv.lock`. CHK-001 verified a fresh CPython 3.13.16 install with `uv sync --locked` and the `app` package smoke test. The CHK-002 database slice adds validated `DATABASE_URL` settings, the async engine/session/probe/disposal lifecycle, the three ORM models, the initial Alembic revision, the development-only `app.seed_admin` command and a pinned `postgres` Compose service on an internal network with no published ports. The migration and seed are verified only by unit tests and offline SQL generation: no schema has been applied, no administrator has been seeded and no Compose service has started. The application stack remains unimplemented and unexercised. CHK-002/003 record exact image tags and digests for PostgreSQL/Redis; CHK-004 verifies the **pinned Python SDK** for stable custom job IDs, queue probes, retry/terminal-state introspection and graceful close against Redis. An SDK gap is a blocker to investigate, not permission to add a Node.js service or switch queue storage silently. Consult the [Python SDK guide](https://docs.bullmq.io/python/introduction), [job ID contract](https://docs.bullmq.io/guide/jobs/job-ids) and [Redis queue requirements](https://docs.bullmq.io/guide/going-to-production) when building it.

**Design choices:** API and worker are separate processes, not background work hidden inside HTTP handlers. Use Postgres plus Redis rather than using either for both permanent data and queue delivery. Keep the dashboard same-origin and polling; a frontend framework or WebSocket layer adds no value to the first operator flow. Keep the watcher off the queue and outside the API lifetime; it is a signal source, not an indexer or supervision service. Any change to these decisions needs a spec amendment and a checkpoint decision record.

## 3. Repository layout

Create code and directories only as checkpoints need them. No `utils`, `core`, factories, version folders or empty scaffold modules. Use names such as `create_admin_user`, `get_queue_status` and `submit_test_job`. Use type hints at boundaries; prefer functions over classes without state. Keep blocking I/O/CPU work off the API event loop, time out external calls, and close clients on shutdown.

The runtime implementation currently consists of `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore`, `app/__init__.py`, `app/settings.py`, `app/database.py`, `app/models.py`, `app/seed_admin.py`, `alembic.ini`, `compose.yaml`, `migrations/env.py`, `migrations/versions/0001_initial.py`, `tests/test_smoke.py`, `tests/test_database.py`, `tests/test_models.py`, `tests/test_migration.py` and `tests/test_seed_admin.py`. The CHK-002 database contract and evidence are recorded in `docs/specifications/database.md`. The schema exists as models and an unapplied migration; the development seed and the `postgres` Compose definition exist, but no API, worker, auth, queue or watcher module exists. The remaining paths in this table are planned and appear only as their checkpoints are implemented.

| Planned path | Responsibility |
| --- | --- |
| `app/__init__.py` | Importable application package. Exists after CHK-001. |
| `app/settings.py` | Centrally validated, process-specific configuration; currently `DatabaseSettings` only. |
| `app/main.py` | FastAPI entry point, lifespan, routes, and same-origin dashboard assets. |
| `app/database.py`, `app/models.py` | SQLAlchemy async engine/sessions and durable models; both exist, with the schema revision provided. |
| `app/seed_admin.py`, `app/auth.py` | The seed exists for explicit, idempotent development provisioning; authentication and sessions remain planned. |
| `app/redis.py`, `app/queues.py`, `app/worker.py` | Redis client lifecycle and bounded probe; planned BullMQ integration and task submission, separate worker entry point, heartbeat and bounded recovery. |
| `app/system_health.py` | Bounded read-only Linux resource sampling and in-memory snapshots; add in CHK-005. |
| `app/watcher.py` | Separate `watchfiles` entry point, root validation, filtering and batch output. |
| `dashboard/index.html`, `dashboard/styles.css`, `dashboard/app.js`, `dashboard/appearance.js` | Semantic UI, responsive styling, browser logic and minimal early theme initializer. Same-origin font assets and licences only as needed. |
| `alembic.ini`, `migrations/env.py`, `migrations/versions/0001_initial.py` | Migration configuration, environment and first schema revision; exists, but has not been applied to PostgreSQL. |
| `tests/` | Focused pytest tests plus real-service integration and browser checks as relevant checkpoints land. |
| `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore` | Build/dependencies, resolved versions, safe config template, and secret/local-artifact exclusions. |
| `Dockerfile`, `compose.yaml` | `compose.yaml` currently defines only the pinned private PostgreSQL service; the application image and API/worker services are planned. |
| `README.md`, `SPEC.md`, `CHECKPOINTS.md` | Operator entry point, design and progress. |

Keep the existing Apache-2.0 licence. Retain the old watcher research and gates as historical material, not V1 acceptance criteria. There is no pre-existing application schema to migrate.

## 4. Data model

Alembic owns schema changes; never call `create_all()` on application startup. Use application-generated UUID primary keys and UTC `TIMESTAMPTZ` timestamps (`created_at`/`updated_at` non-null; `updated_at` maintained on writes). Use short transactions and one async session per request or worker operation. Use explicit field allow-lists when serialising ORM records. `app/models.py` defines the three tables and `migrations/versions/0001_initial.py` mirrors them, including lowercase username, status, terminal-timestamp, terminal-payload and 4 KiB result constraints plus both task indexes. The revision has only been rendered offline; applying it to real PostgreSQL remains CHK-002 work. The database lifecycle layer does not call `create_all()`.

| Table | Fields beyond `id`, `created_at`, `updated_at` | Constraints/indexes |
| --- | --- | --- |
| `admin_users` | `username` varchar(64), `password_hash` text, `is_active` boolean default true | Not null; username unique, stored lowercase. Hash never exposed. |
| `agents` | `name` varchar(128), `enabled` boolean default true | Not null; unique name. No agent credentials or execution config in V1. |
| `tasks` | `job_id` varchar(64), `task_type` varchar(64), `status`, `completed_at` nullable, `result` nullable JSONB, `error_message` nullable varchar(512) | Non-null unique job ID; valid status check; `(created_at DESC, id DESC)` for recent lists, `(status, created_at)` for recovery and counts. Bound serialised result to 4 KiB. Only terminal states have `completed_at`; failed tasks carry safe error text, completed tasks carry the bounded result. |

Task states: `pending` (committed in Postgres, delivery not yet confirmed), `queued` (admitted or eligible for retry), `running` (worker started delivery), `completed` and `failed` (terminal). A retry may move `running` back to `queued`; a worker or retry can run before the producer writes the enqueue acknowledgement. Use guarded updates so late acknowledgements and duplicate jobs never regress `running` or terminal state. PostgreSQL status may briefly lag the broker; the UI labels it as task-record state, not live queue depth.

## 5. Background jobs and recovery

- One queue named `agent-tasks`; one separately supervised Python worker, concurrency `1` in V1. The only registered job is `system.ping`, with no user-supplied payload or command. Payload carries only `task_id`; successful result is `{"message":"pong"}`. Verify the job type and that UUID matches the durable record before processing.
- Create and commit a `pending` task row first. Use its UUID string for the BullMQ `jobId`; enqueue with a short timeout, then conditionally move `pending` to `queued`. When enqueue is unavailable or ambiguous after the commit, return `202` with the persisted record and leave it recoverable. When Postgres cannot commit, return `503` and do not enqueue.
- A bounded periodic pass in the worker retries enqueue of old `pending` records using the same IDs (first pass at startup, then every 10 s; at most 50 per pass, oldest first, with a short minimum age to avoid racing the producer). Existing queue IDs deduplicate while their jobs are retained; they do not guarantee exactly-once effects. Keep recent completed/failed BullMQ jobs with age and count limits. Durable history remains in Postgres.
- The worker conditionally marks the row `running` and commits a terminal result before acknowledging success. If already terminal, return the stored outcome without new permanent effects. Use three attempts total for retryable failures with backoff (start at 1 s). Final failures become `failed` with a redacted error. A bounded worker repair pass checks nonterminal rows against real broker state to repair a missed terminal DB update after an outage; absence/offline is not proof of failure. If a job is missing after broker data loss, document operator reconciliation; do not silently mark success or replay `running` jobs blindly. Integration tests must cover a Redis outage after DB commit and a Postgres outage during worker processing.
- Worker heartbeat: a dedicated Redis key with a 15 s TTL, refreshed every 5 s while the worker is ready and its heartbeat loop is responsive. Stop refreshing when shutting down or disconnected; close worker, queue, DB and Redis resources gracefully with bounded shutdown. An expired key proves there is no fresh heartbeat, not why. Never infer worker health from a configured service name.
- Queue state and PostgreSQL are not one transaction. The pending-task retry closes the common commit/enqueue gap, not all failure windows. A transactional outbox and explicit reconciliation are future improvements, not V1 dependencies. No exactly-once or cross-store atomicity promise.

## 6. HTTP API and operational data

Use Pydantic request/response models. JSON errors have `{ "error": { "code": "machine_code", "message": "safe human message" } }` (including validation errors; omit raw login input, request secrets and exception strings). Timestamps use ISO 8601 UTC. Protected responses use `Cache-Control: no-store`.

| Method and path | Access | Success and response |
| --- | --- | --- |
| `GET /api/health/live` | Public | `200 {status: "alive"}`; checks only the HTTP process. |
| `POST /api/auth/login` | Anonymous, same origin, throttled | JSON `{username, password}` → `200 {username, expires_at, csrf_token}` and session cookie. `401` for invalid/inactive login; `429` if rate limited. |
| `GET /api/auth/session` | Admin session | `200 {username, expires_at, csrf_token}`; `401` if missing, expired or invalid. |
| `POST /api/auth/logout` | Admin session + CSRF | `204`, invalidates session server-side then clears cookie. |
| `GET /api/admin/system-health` | Admin session | `200 {checked_at, storage, memory, cpu}` with real host readings or explicit unavailable states. See [measurement contract](docs/specifications/admin-dashboard.md#4-measurement-contract-chk-005). |
| `GET /api/admin/overview` | Admin session | `200 {agent_count, task_counts, infrastructure}`. `task_counts` contains `pending`, `queued`, `running`, `completed`, `failed`. Operator API, not fetched on the landing view. |
| `GET /api/admin/infrastructure` | Admin session | `200 {checked_at, postgres, redis, bullmq, worker}`; each component has `{status, reason}` with safe optional reason. |
| `GET /api/admin/agents` | Admin session | `200 {items, next_cursor}`; items `{id, name, enabled, created_at, updated_at}`. No mutations. |
| `GET /api/admin/tasks` | Admin session | `200 {items, next_cursor}`; items `{id, job_id, task_type, status, created_at, updated_at, completed_at, result, error_message}`. |
| `POST /api/admin/tasks/test` | Admin session + CSRF | No job arguments. `202` with the task item; inspect the returned ID in Tasks. Use a bounded per-admin submission rate. |
| `GET /api/admin/settings` | Admin session | `200 {environment, application_version, component_versions}`. Allow-listed fields only; unavailable versions are `null`. |

Lists default to `limit=25` (maximum 100), cursor nullable, ordered by `(created_at DESC, id DESC)`; optionally filter Tasks by status. Invalid input gives `422`, absent session `401`, invalid origin or CSRF `403`, rate limit `429`, unavailable required dependency `503`. Serve OpenAPI/docs in local development only by default. During CHK-005, protected routes must fail closed until CHK-006 wires real sessions; tests may override the auth dependency in-process only, never through a deployment flag.

Counts come from PostgreSQL: all registered agents regardless of `enabled`; current records by `pending/queued/running` and lifetime records by `completed/failed` as of the query. A pending-plus-queued tile may sum the two and must say so. Never add BullMQ counts into these totals. A missing metric is not zero.

Probe dependencies independently with bounded timeouts: Postgres runs `SELECT 1`; Redis runs `PING`; BullMQ executes a read-only queue operation; worker checks heartbeat freshness. `healthy` means probe passed, `degraded` means the signal is partial or at risk, `offline` means a probe failed or heartbeat is not fresh, and `unknown` means probe not run or a prerequisite made it uninterpretable. E.g. if Redis is down, report Redis `offline` and Worker `unknown`, not an inferred worker crash. Where a valid session can be checked, return real per-component states even if one service fails. If a session cannot be validated due to Redis or Postgres, fail closed with `503`; the dashboard must label data unavailable rather than inventing statuses.

System Health is separate from live HTTP and infrastructure probes. It shows storage from one explicitly configured Linux host filesystem, available host RAM and recent aggregate CPU use with a logical CPU count. Collect read-only, off the request path; do not persist history or substitute container/browser readings for unavailable host readings. A partial sample with a valid session is a `200`, not invented zeros. No new service, privileged container or broad host mounts.

## 7. Authentication and security

- Seed `maestro` explicitly with `python -m app.seed_admin` against a migrated database in development. The command requires `APP_ENV=development`, a non-blank `DEV_MAESTRO` in its own process environment and a valid `DATABASE_URL`; missing, blank or non-development configuration exits non-zero before connecting. Store an Argon2id hash, never plaintext, and keep the password and hash out of diagnostics. Enforce uniqueness in Postgres with `ON CONFLICT (username) DO NOTHING`; repeats leave the existing hash and active state unchanged. No seed in migrations or startup, `DEV_MAESTRO` is not stored in `.env` or the Compose environment, and there is no fallback outside development. Non-development provisioning and secret configuration must be explicitly documented and verified before external exposure.
- Use unpredictable opaque server-side sessions, stored in Redis with an eight-hour absolute expiry (no sliding renewal in V1). Verify account is still active; rotate the session on login, revoke on logout, and reject stale/deactivated sessions. Cookie: `HttpOnly`, `SameSite=Lax`, `Path=/`, no `Domain`, and `Secure` outside explicit loopback HTTP development. No tokens/passwords in `localStorage` or `sessionStorage`; the CSRF token returned by the session endpoint lives only in JS memory and is not an authentication credential.
- Require exact, configured same-origin `Origin` on login and authenticated mutations (missing or foreign fails closed); require an additional per-session CSRF token in `X-CSRF-Token` on authenticated mutations. Use Redis-backed login rate limits by source and normalised username, with expiring keys; no proxy header trust outside an explicitly trusted proxy. Use generic invalid-login errors and rate limiting that fails closed. Return `503` on dependency failure rather than bypassing protection.
- Development host binding is loopback; DB and Redis have no host port publication. Require HTTPS and explicit secure configuration outside development. Separate the API, worker and watcher privileges; no Docker socket, privileged container, broad host mounts or unrestricted filesystem access. The watcher gets only its configured workspace and minimum read permissions. Path filtering is not a sandbox for untrusted agents.
- Neither the API nor the logs expose secrets, stack traces, absolute workspace paths, file contents or full environment values. Use structured logs, small bounded request bodies/queries, no credentialed cross-origin CORS, same-origin assets, a restrictive content security policy, and text rendering for untrusted UI values. Never serve the repository root as static files.

## 8. Admin Dashboard V1

FastAPI serves the dashboard and same-origin assets. An anonymous page can render the login shell but never includes protected data. On reload check the server session; on expiry or logout clear protected view data. `503` is a service error, not bad credentials. Use **Partner Bot** as the product wordmark with a small **by AI Partner** credit. The detailed [Admin Dashboard UI/UX spec](docs/specifications/admin-dashboard.md) defines the flows, copy, tokens, accessibility and freshness states.

| Navigation | Real behaviour |
| --- | --- |
| System Health | The first screen after successful sign-in: free storage, available memory and processor use with logical CPU count. No agent counts, task counts or infrastructure checks on this screen. |
| Agents | Read-only table. Empty copy: `No agents registered.` No dummy agents. |
| Tasks | Recent IDs, types, statuses, creation/completion times and outcome; paging and a `Run Test Job` button that calls the real API and follows the returned task. Disable while submitting; show pending and failures explicitly. |
| Infrastructure | Separate Postgres, Redis, BullMQ and Worker states. This is an explicit technical view, not a machine-health summary. |
| Settings | Read-only environment, application and available component versions; no editable or fake controls. |

Use one responsive layout: very dark slate with bright blue in Dark, white with deep jade in Light. Default to System, with Light/Dark overrides; only the non-sensitive preference is persisted client-side. Use text for states, visible keyboard focus, and explicit loading, unavailable, stale and error behaviours. Poll only visible System Health/Infrastructure views and while following an outstanding test job, back off on error and stop hidden-tab reads. No decorative charts, invented values or watcher management UI in V1.

## 9. Filesystem watcher (CHK-008)

Optional `python -m app.watcher`, with a single explicit `WATCH_WORKSPACE_ROOT` set by the operator, never a browser argument. Require an existing readable directory; reject unsafe roots such as `/` and virtual filesystems. Use one recursive `watchfiles.awatch` call with explicit debounce and quiet-window bounds (initially 200 ms and 50 ms), `ignore_permission_denied=False` and an orderly stop event. Do not watch each file separately or change host kernel settings automatically. The [watchfiles API](https://watchfiles.helpmanual.io/api/watch/) yields sets of observed `(change, path)` values, not an ordered event log.

Map `added`, `modified`, `deleted` to `created`, `modified`, `deleted`. Emit local batches of at most 256 events, each with only a workspace-relative path and change kind, no contents or absolute paths. Suppress excluded directory entries/subtrees such as `.git`, `.venv`, `__pycache__`, and sensitive `.env`/private-key names. Reject escaping paths and do not traverse symlinked subtrees outside the real root; verify actual backend behaviour in CHK-008 and enforce filesystem permissions/mount isolation independently. Keep no application-side unbounded queue; limits on emitted batches do not bound the backend's raw allocation. On SIGINT/SIGTERM close the watch; on failure log a safe reason and exit nonzero, without a tight restart loop. No job per notification.

Document `fs.inotify.max_user_watches`, `max_user_instances` and `max_queued_events`; counts are per Linux configuration, not a portable capacity claim. Changes can coalesce, renames may appear as delete/create, and backend overflow may not be visible. Notifications can be absent on some mounts or during startup/restart; no complete, durable or exactly-once change stream. Real filesystem tests must cover creation, modification, deletion, batching, exclusions, path/symlink containment, startup failure and shutdown. Reconciliation scans, SQLite manifests, rename inference, indexing, subscriptions and multi-root monitoring are **deferred**. The older FileMonitor spec has useful probes and later-design ideas, not a contract to implement now.

## 10. Local deployment (planned commands)

One Linux host, Git, Docker Engine/Compose v2, `uv` for local development. The development host bind is `127.0.0.1:8000`; PostgreSQL and Redis are only on a private Compose network.

CHK-001 verified only the local `uv` path: `uv sync --locked` on uv-managed CPython 3.13.16 installs the pinned dependencies and imports `app`. Docker Engine/Compose is not installed on the specification host. `compose.yaml` now defines only the pinned `postgres` service, and it has not been started or validated by a Compose engine; the migration, seed, API and worker procedures below remain planned, not exercised. The `postgres-data` named volume persists PostgreSQL; Redis will use a separate persistent volume, AOF with `appendfsync everysec`, a documented memory budget with overhead headroom, and `maxmemory-policy noeviction`. Monitor write failures under memory pressure. Use health checks, internal service DNS names and restart policies for long-lived services. The watcher is optional and not a fifth always-on service. `DEV_MAESTRO` belongs only in the seed process environment; project `.env` is the local configuration source for `POSTGRES_*` and `DATABASE_URL`, not a reason to inject every secret into every container.

```dotenv
APP_ENV=development
APP_ORIGIN=http://127.0.0.1:8000
POSTGRES_DB=agent_platform
POSTGRES_USER=agent_platform
POSTGRES_PASSWORD=
DATABASE_URL=
REDIS_URL=redis://redis:6379/0
WATCH_WORKSPACE_ROOT=
SYSTEM_HEALTH_STORAGE_PATH=
SYSTEM_HEALTH_HOST_PROC=false
```

`.env` is untracked and mode `0600`; `.env.example` has no real secrets. Required values fail validation without insecure fallbacks; a temporarily unreachable service is distinct from malformed config. `DATABASE_URL` must be a non-blank `postgresql+psycopg://` URL that includes a database name; reserved characters in credentials must be percent-encoded. `DatabaseSettings.from_environment()` fails closed and never logs the password. `DATABASE_URL` is used by Alembic and the application; `DEV_MAESTRO` is absent from `.env` and the Compose environment and is supplied only to the seed process (silently prompted, exported for that command, then unset), so it appears in no command argument value, Compose configuration or log. `app.seed_admin` requires `APP_ENV=development` and fails before connecting on a missing or blank secret. Proposed flow once the application image and services exist:

```sh
cp -n .env.example .env && chmod 600 .env
# Fill POSTGRES_* and DATABASE_URL in .env with an editor, then:
docker compose up -d --wait postgres
# The api image and worker service are planned, not present.
docker compose run --rm --no-deps api alembic upgrade head
read -rsp 'maestro password: ' DEV_MAESTRO
export DEV_MAESTRO
docker compose run --rm --no-deps -e DEV_MAESTRO api python -m app.seed_admin
unset DEV_MAESTRO
docker compose up -d --wait api worker
```

The `postgres` service exists; `api` and `worker` do not. Because PostgreSQL publishes no host port, migration and seed must run in a container attached to the private network once the application image exists; a host `uv run --env-file .env ...` works only when `DATABASE_URL` names an otherwise reachable database. The host-run exact commands are recorded in `README.md` and [`docs/specifications/database.md`](docs/specifications/database.md).

Before enabling System Health readings, follow the [measurement contract](docs/specifications/admin-dashboard.md#4-measurement-contract-chk-005): configure the single filesystem probe directory and verify the API’s Linux host CPU/RAM view. Open `http://127.0.0.1:8000`, log in as `maestro`, check System Health, then open **Tasks**, run **Run Test Job**, and confirm `pong`. Use `docker compose logs` (redacted by design), `docker compose restart api worker`, and `docker compose down` to stop without removing volumes. Document backups and a deliberate, explicitly destructive reset for disposable local data in CHK-010; do not use a reset to fix normal startup. These are planned procedures, not runtime results.

## 11. Verification, limitations and sequencing

**CHK-002 live evidence:** Civo Max ran a disposable private PostgreSQL 17.12 Compose stack: 60 tests passed, Alembic reached `0001_initial` with no model drift, the development administrator was seeded without resets or reactivation, and the record survived a restart. No database port was published. See [CHECKPOINTS.md](CHECKPOINTS.md#chk-002--provision-postgresql-and-seed-the-administrator) for the scope and limitations.

**CHK-003 live evidence:** Civo Max verified Redis `PING`, TTL write/read, persistence across normal restart, the configured AOF and memory policy, and no host port bindings. The full suite passed 88 tests. BullMQ and session integration were not exercised.

- **Automated:** `uv lock --check`, `uv sync --locked` and `uv run pytest`; real PostgreSQL/Redis/BullMQ integration in a disposable Compose project; watcher tests use a local Linux test tree with time-bounded assertions rather than exact notification counts. Validate migration on an empty DB, repeat seeding without reset, wrong password, authenticated/anonymous and CSRF cases, real Redis reads/writes, a real `pong` persisted in Postgres, duplicate deliveries, restart recovery, and Redis/Postgres outages independently and after restoration.

**CHK-001 evidence:** `uv lock --check` and a fresh `uv sync --locked` succeeded on CPython 3.13.16, and `uv run pytest -q tests/test_smoke.py` passed 2 tests. No other automated checks or operator/browser verification has run.

**CHK-002 database-slice evidence:** test-first collection failed with `ModuleNotFoundError: No module named 'app.database'` (exit 2). After implementation, `uv run pytest -q tests/test_database.py` passed 25 tests in 0.31 s and `uv run pytest -q` passed all 27 tests in 0.35 s on CPython 3.13.16 with SQLAlchemy 2.0.58 and psycopg 3.3.9. These unit tests use fakes and opened no PostgreSQL connection; no Compose service, schema, seed or restart was exercised. CHK-002 remains IN_PROGRESS.

**CHK-002 schema-slice evidence (2026-11-22 SAST):** the new redaction and port regression tests first failed 5 of 30 database tests, then passed after `app/settings.py` was fixed. `uv run pytest -q` passed all 40 tests in 0.87 s. `DATABASE_URL=postgresql+psycopg://offline:offline@127.0.0.1:5432/offline uv run python -m alembic upgrade head --sql` exited 0 and emitted 2,355 bytes of PostgreSQL DDL for `alembic_version`, `admin_users`, `agents` and `tasks`, including all constraints and both task indexes. No PostgreSQL connection, Compose service, seed, migration application or restart was exercised. CHK-002 remains IN_PROGRESS.

**CHK-002 seed and Compose-slice evidence (2026-11-22 14:27 SAST):** test-first collection failed with `ImportError: cannot import name 'seed_admin' from 'app'` (exit 2). After implementing `app/seed_admin.py`, `uv run pytest -q tests/test_seed_admin.py` passed 20 tests in 1.01 s and `uv run pytest -q` passed all 60 tests in 1.62 s. The tests cover exact-development gating, missing/blank secrets without constructing a database, Argon2id verification and wrong-password rejection, conflict-safe insertion without reset, and safe database-error reporting. Offline `alembic upgrade head --sql` exited 0 with 2,356 bytes and four `CREATE TABLE` statements. `python -m compileall -q app tests` and `git diff --check` exited 0. No Docker command ran, no container started and no PostgreSQL connection was opened, so the Compose service and seed remain unverified against real PostgreSQL. CHK-002 remains IN_PROGRESS pending Marty's live Civo test.
- **Operator/browser witness:** log in straight to System Health, verify real readings and partial/stale states, reload, navigate, submit a job, see its actual outcome, log out and confirm data access is revoked. Check desktop and mobile in both themes, accessible controls and load/empty/error states. Verify backing services have no published host ports and volumes survive restarts. Test failures in an isolated environment, never by stopping a shared deployment.
- **Limitations:** One host and operator, no HA. Redis loss may invalidate login sessions and lose broker state; AOF reduces the crash window but is not backup. DB and broker state can diverge. The dashboard cannot display authenticated outage data while its session dependencies are down. The watcher cannot reconstruct missed activity. Linux/ARM64 wheel/image support must be verified before promising a Pi deployment; the Pi file view is not a runtime target commitment.
- **Extension seams:** Future authenticated agent lifecycle and isolated supervision, persisted execution checkpoints/cancellation, a transactional outbox, watcher reconciliation/indexer, and real-time operational delivery when polling stops being enough. None is scaffolded in V1.

Resume from the first incomplete checkpoint in [`CHECKPOINTS.md`](CHECKPOINTS.md). Finish and verify one checkpoint before the next. For each feature request, amend this spec, the relevant docs and the checkpoint ledger together as described in [AGENTS.md](AGENTS.md). Never infer a pass from a file's presence, a mock, or a written procedure. A specification pass does not authorise implementation.
