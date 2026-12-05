# Production Deployment Configuration Guide

This guide covers the hardened production profile: migration policy, credentials,
documentation exposure, recovery behavior, rate limiting, and TLS termination.

---

## 1. Required environment

| Variable | Production requirement |
|---|---|
| `OCEANX_ENV` | `production` |
| `OCEANX_DEV_MODE` | unset or `0` — startup **fails** if `1` when `OCEANX_ENV=production` |
| `OCEANX_API_KEYS` | required; JSON object/array or `key:tenant:role` entries |
| `OCEANX_ADMIN_TOKEN` | required for administrative operations; absence logs a warning and admin calls fail closed |
| `OCEANX_CORS_ORIGINS` | required; comma-separated public SPA origins |
| `OCEANX_DB_MIGRATION_POLICY` | `manual` |
| `OCEANX_MIGRATION_BACKUP_DIR` | `/app/data/backups` |
| `OCEANX_ENABLE_DOCS` | `0` (unset also disables docs in production) |

Docker Compose already sets the safe defaults. Copy `.env.example` to `.env` for
local development only.

---

## 2. Credentials

Development credentials (`key-admin-global`, `key-tenant-alpha`,
`key-tenant-beta`, `key-expired-sample`, and the default admin tokens) are seeded
**only** when `OCEANX_DEV_MODE=1`. If they appear in `OCEANX_API_KEYS` while
development mode is off, key loading raises `ValueError` and the registry is
cleared — startup fails rather than silently accepting them.

Generate production keys with a CSPRNG, store them in the platform secret store,
and never place them in `.env` files committed to source control.

---

## 3. Interactive documentation

`/docs`, `/redoc`, and `/openapi.json` are **disabled by default** unless:

- `OCEANX_DEV_MODE=1`, or
- `OCEANX_ENABLE_DOCS=1`.

Enabling them in production exposes the full route/schema surface. If required,
front them with authentication at the reverse proxy.

---

## 4. Startup safety sequence

The lifespan handler, in order:

1. Rejects unsafe configuration (`OCEANX_DEV_MODE` under `OCEANX_ENV=production`).
2. Validates and creates runtime storage paths.
3. Initializes the auth registry (fail-closed without `OCEANX_API_KEYS`).
4. Constructs the orchestration service. A pending migration under `manual`
   raises `SchemaMigrationRequiredError` and **aborts startup** with a message
   naming the exact migration command.
5. Runs `PRAGMA integrity_check` / `foreign_key_check`. Failure raises
   `MigrationValidationError` and aborts startup.
6. Runs interrupted-job recovery. Any exception is logged at CRITICAL and
   re-raised — the service does not serve with uncertain state.

A container that exits with a migration or integrity error is behaving correctly.
Fix the database or run the migration; do not add retry loops that mask the
failure.

---

## 5. Rate limiting

Rate limiting is **per-process and in-memory** (sliding window keyed by
credential or peer address). Consequences:

- Multiple workers or replicas each enforce their own budget; effective limits
  multiply.
- Restarts reset window state.
- Limits are not shared across hosts.

For multi-worker deployments, terminate rate limiting at the reverse proxy or API
gateway (per-IP and per-token), and keep the in-process limiter as a backstop.
Tune `OCEANX_RATE_LIMIT_PER_MINUTE` and `OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE`
to the proxy budget.

Do not introduce a shared limiter service without an explicit dependency
approval.

---

## 6. TLS termination

The Docker image runs Uvicorn over plain HTTP on `:8000` and does **not** provide
TLS. Production must terminate TLS in front of the container:

- reverse proxy or ingress (nginx, Caddy, Traefik, cloud load balancer), or
- a service mesh with mTLS.

Requirements:

1. Redirect HTTP → HTTPS at the edge.
2. Forward `X-Forwarded-Proto`/`X-Forwarded-For` and configure trusted proxies.
3. Keep the container port unpublished on public interfaces; expose it only to
   the proxy network.
4. Set HSTS at the edge.

---

## 7. Storage and permissions

- Mount a persistent volume at `/app/data`.
- The runtime user is `oceanx` (uid/gid `10001`). Make the host directory
  writable by that identity.
- Backups live in `/app/data/backups` so container recreation cannot destroy
  them.
- Never mount `data/` read-only: artifacts, cache, WAL files, and backups need
  write access.

---

## 8. Deployment sequence

```bash
# 1. Build and start with writers stopped
docker compose build
docker compose run --rm oceanx oceanx-migrate --dry-run --json
docker compose run --rm oceanx oceanx-migrate --json     # only if pending
docker compose up -d

# 2. Confirm health and integrity log lines
curl -fsS https://oceanx.example.org/health
docker compose logs oceanx | grep -E "integrity verified|Startup blocked"
```

---

## 9. Explicit non-goals

- No automatic production migration.
- No development credentials in production.
- No interactive docs by default.
- No TLS, shared rate limiting, or multi-region coordination inside the app
  process.
