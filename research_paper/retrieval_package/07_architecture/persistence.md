# OceanX Persistence — SQLite Schema

**Source:** oceanx/oceanx_engine/orchestration/persistence.py, grep for SCHEMA_VERSION and table names.

---

## Schema version

Current: **v7** (SCHEMA_VERSION = 7 in persistence.py line 325)

Upgrade path: v1 → v2 → v3 → v4 → v5 → v6 → v7
Migration CLI: `python -m oceanx.oceanx_engine.orchestration.migrate --db-path data/oceanx_experiments.db`

---

## Mode

SQLite WAL (Write-Ahead Logging) mode enabled for concurrent reads.
Database path: `data/oceanx_experiments.db` (default; overridden by OCEANX_DB_PATH env var).

---

## Tables (from _TABLES_BY_SCHEMA_VERSION in persistence.py)

| Table | Purpose |
|---|---|
| schema_version | Migration version log |
| experiments | Experiment records: id, tenant, status, config, timestamps |
| lifecycle_events | Experiment lifecycle event timeline |
| artifacts | Artifact metadata: experiment_id, type, path, checksum |
| representations | Representation specifications and provenance |
| results | Experiment results: comparisons, stability classifications, RSI |
| tenants | Tenant registry |
| investigations | Controlled investigation records |
| multisource_datasets | In-situ source dataset records |
| audit_log | Security and operation audit log |

(Exact column details derivable from CREATE TABLE statements in persistence.py _TABLES_BY_SCHEMA_VERSION.)

---

## Artifact storage

Evidence artifacts stored as JSON files in configured artifact directory (default: `data/artifacts/`).
Each artifact is registered in the `artifacts` table with SHA-256 checksum for integrity verification.
Deterministic artifact identity: same experiment config + seed always produces same artifact path.

---

## Migration policy

Default: MANUAL (`OCEANX_DB_MIGRATION_POLICY=manual`).
Application startup fails with SchemaMigrationRequiredError if migration is pending.
Operator must run migration CLI explicitly; automatic migration is never applied to production databases.
Pre-migration backup is created and verified before any schema changes.

---

## Tenant isolation

All experiment and result records are scoped by tenant_id.
API requests supply X-Tenant-ID header; server validates against authenticated role.
Tenant cache separation: each tenant's cached representations and artifacts are isolated.
