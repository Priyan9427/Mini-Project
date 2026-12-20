# OceanX Backend API — Endpoint Inventory

**Source:** Grep of @router decorators in oceanx/api/routes/*.py. All endpoints are prefixed /api/v1.

---

## Health

| Method | Path | Purpose |
|---|---|---|
| GET | /api/v1/health | System health check |

## Dataset

| Method | Path | Purpose |
|---|---|---|
| GET | /api/v1/dataset/info | Dataset metadata and specifications |
| GET | /api/v1/dataset/coverage | Observational coverage and temporal completeness |
| GET | /api/v1/dataset/metadata | Alias for dataset metadata |
| GET | /api/v1/dataset/grid-sample | 2D spatial coordinate grid and mask for map rendering |

## Representations

| Method | Path | Purpose |
|---|---|---|
| GET | /api/v1/representations | List supported representations |
| GET | /api/v1/representations/capabilities | Representation capability matrix |
| POST | /api/v1/representations | Generate a new representation |
| GET | /api/v1/representations/{id} | Retrieve a single representation by ID |
| GET | /api/v1/representations/{id}/... | Representation detail sub-resources |
| POST | /api/v1/representations/{id}/... | Representation operations |

## Experiments

| Method | Path | Purpose |
|---|---|---|
| POST | /api/v1/experiments | Create and enqueue an experiment |
| GET | /api/v1/experiments | List all experiments |
| GET | /api/v1/experiments/workspace-summary | Dataset, lifecycle, and scientific overview |
| GET | /api/v1/experiments/history | Search, filter, sort, paginate experiment history |
| GET | /api/v1/experiments/{id} | Retrieve experiment summary |
| POST | /api/v1/experiments/{id}/cancel | Cancel an active or queued experiment |
| GET | /api/v1/experiments/{id}/status | Live status and progress |
| GET | /api/v1/experiments/{id}/events | Lifecycle event timeline |
| GET | /api/v1/experiments/{id}/artifacts | List experiment artifacts |
| GET | /api/v1/experiments/{id}/artifact/{artifact_id} | Download artifact |
| POST | /api/v1/experiments/{id}/replay | Replay experiment for parity verification |
| POST | /api/v1/experiments/{id}/... | Additional experiment operations |
| GET | /api/v1/experiments/{id}/... | Additional experiment sub-resources |

## Results

| Method | Path | Purpose |
|---|---|---|
| GET | /api/v1/{experiment_id}/results | Complete experiment results |
| GET | /api/v1/{experiment_id}/comparisons | Representation comparisons |
| GET | /api/v1/{experiment_id}/provenance | RFC 8785 provenance record |

## Export

| Method | Path | Purpose |
|---|---|---|
| GET | /api/v1/{experiment_id}/report | Preview rendered Markdown and JSON research report |
| GET | /api/v1/{experiment_id}/export | Export experiment research package |

## Sources (in-situ)

| Method | Path | Purpose |
|---|---|---|
| GET | /api/v1/sources/catalog | List supported observing system adapters |
| GET | /api/v1/sources/datasets | List NOAA baseline and ingested multisource datasets |
| GET | /api/v1/sources/datasets/{id} | Inspect a source dataset record |
| GET | /api/v1/sources/datasets/{id}/observations | Retrieve depth-filtered in-situ coordinates |
| POST | /api/v1/sources/ingest/argo | Ingest ARGO float profile observations |
| POST | /api/v1/sources/ingest/rama | Ingest RAMA/BOBOA mooring observations |
| POST | /api/v1/sources/compatibility/evaluate | Evaluate scientific compatibility across two sources |

## Evidence

| Method | Path | Purpose |
|---|---|---|
| POST | /api/v1/evidence/... | Evidence artifact registration and access (8 endpoints) |
| GET | /api/v1/evidence/... | Evidence retrieval endpoints |

## Investigations

| Method | Path | Purpose |
|---|---|---|
| POST | /api/v1/investigations | Start controlled multidimensional stability investigation |
| GET | /api/v1/investigations | List investigations |
| GET | /api/v1/investigations/{id} | Get investigation result |
| GET | /api/v1/investigations/{id}/... | Sub-resources (profile, benchmark, replay, platform evaluation) |
| POST | /api/v1/investigations/{id}/... | Investigation operations |

---

## Authentication

- API key authentication via X-API-Key header or Bearer token
- Role-based access control: ADMIN, SCIENTIST, VIEWER
- Multi-tenant isolation via X-Tenant-ID header
- Rate limiting: general limiter + expensive-request limiter (experiment creation, ingestion)
- Credentials: OCEANX_ADMIN_TOKEN, OCEANX_API_KEYS environment variables
- Dev mode: OCEANX_DEV_MODE=1 (never enable in production)
