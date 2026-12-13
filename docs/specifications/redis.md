# Redis infrastructure (CHK-003)

Partner Bot uses Redis for short-lived operational state, not as the durable record of task outcomes. This checkpoint establishes the service and client only. The BullMQ worker (CHK-004) and sessions (CHK-006) are separate.

## Service

`compose.yaml` pins the official Redis 8.10.3 image by digest and runs `redis-cli ping` as a health check. Redis joins the private internal Compose network without publishing a port. The development service assumes a private, trusted network; do not publish it or place untrusted workloads on that network. The named `redis-data` volume backs `/data`. AOF is enabled with `appendfsync everysec`. The Redis `maxmemory` budget is 256 MiB, with `noeviction` so the service rejects writes at the limit rather than evicting operational keys. This is not a container memory limit: leave headroom for overhead and persistence. AOF and an orderly restart are not proof of zero data loss on a crash or a substitute for backups.

## Client

Set `REDIS_URL=redis://redis:6379/0` for the development Compose network. `RedisSettings` requires a `redis://` or `rediss://` URL with a host and validates ports; there is no fallback endpoint. Do not log connection URLs. `app/redis.py` creates a lazy async redis-py client with bounded socket timeouts, exposes a bounded, read-only `PING` probe and closes the client/pool on lifespan exit. Failed or timed-out probes return false rather than claiming readiness. Broker and worker probes will be distinct in later checkpoints.

## Verification

On Civo Max, disposable Compose reached healthy with the pinned image. Using the application client, the independent check observed a successful `PING`, a TTL write/read, the configured AOF and memory policies, persistence of the TTL key across a normal restart, and no host port bindings. All 88 tests passed. Crash recovery and pressure at the actual memory ceiling were not exercised. See [CHECKPOINTS.md](../../CHECKPOINTS.md) for the handoff.
