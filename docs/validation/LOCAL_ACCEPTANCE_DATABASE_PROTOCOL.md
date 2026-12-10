# Local Acceptance Database Protocol (E1)

**Status:** Executed and passed on 2026-12-10.
**Scope:** Local academic MVP acceptance against a migrated copy of the real
research database. This document records exactly which database was used, how it
was copied and migrated, and the evidence that the original checkout and
production database were never modified.

The real research database in `data/oceanx_experiments.db` is **read-only for
this protocol**. Acceptance runs use only:

- a byte-identical copy at `scratch/acceptance_e1/oceanx_experiments.db`, and
- the existing artifact tree at
  `C:\Users\admin\Desktop\Mini-Project\data\artifacts` in **read-only** mode.

No artifact repair (`--apply`) was run on the real database or the copy. No
acceptance step writes to `C:\Users\admin\Desktop\Mini-Project`.

---

## 1. Source database identity (before copy)

| Property | Value |
|---|---|
| Path | `data/oceanx_experiments.db` (worktree) |
| Size | `21,262,336` bytes |
| SHA-256 | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` |
| Schema history | v1, v2, v3 (`schema_version` rows) |
| Integrity check | `ok` |
| Foreign-key violations | `0` |
| Experiments | `286` (39 `default_tenant`, 247 `tenant_alpha`) |
| Result artifacts | `2,517` |

The source database is at schema **v3**; the application requires schema **v7**.
It must therefore be migrated on the copy, never in place.

## 2. Copy procedure and verification

```powershell
$src = 'data\oceanx_experiments.db'
$dst = 'scratch\acceptance_e1\oceanx_experiments.db'
Copy-Item $src $dst -Force
(Get-FileHash $src -Algorithm SHA256).Hash
(Get-FileHash $dst -Algorithm SHA256).Hash
```

| Check | Result |
|---|---|
| Source SHA-256 | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` |
| Copy SHA-256 | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` |
| Source size | `21,262,336` bytes |
| Copy size | `21,262,336` bytes |
| Hashes match | **yes** |

`scratch/` is git-ignored, so the copy, backups, and acceptance scripts never
enter the repository history.

## 3. Pre-migration validation on the copy

Read-only inspection (`scratch/acceptance_e1_inspect.py`) confirmed:

- `schema_version` rows: `1`, `2`, `3`
- `PRAGMA integrity_check`: `ok`
- `PRAGMA foreign_key_check`: `0` violations
- `result_artifacts`: `2,517` rows; paths point at
  `C:\Users\admin\Desktop\Mini-Project\data\artifacts\...`

## 4. Explicit migration (copy only)

Dry run first:

```powershell
python -m oceanx.oceanx_engine.orchestration.migrate `
  --db-path "scratch\acceptance_e1\oceanx_experiments.db" `
  --artifact-dir "C:\Users\admin\Desktop\Mini-Project\data\artifacts" `
  --backup-dir "scratch\acceptance_e1\backups" `
  --dry-run --json
```

Dry-run result: `source_schema_version=3`, `target_schema_version=7`,
`would_migrate=true`, `ok=true`, pre-validation `integrity_check=ok`,
`foreign_key_violations=0`.

Then the explicit migration:

```powershell
python -m oceanx.oceanx_engine.orchestration.migrate `
  --db-path "scratch\acceptance_e1\oceanx_experiments.db" `
  --artifact-dir "C:\Users\admin\Desktop\Mini-Project\data\artifacts" `
  --backup-dir "scratch\acceptance_e1\backups" `
  --json
```

Result: `migrated=true`, `ok=true`, post-validation `integrity_check=ok`,
`foreign_key_violations=0`.

### Durable pre-migration backup

| Property | Value |
|---|---|
| Backup path | `scratch/acceptance_e1/backups/oceanx_experiments__v3_to_v7__20261210T030726884493Z__pid21064__d0cd1460a96a.db` |
| Backup size | `21,262,336` bytes |
| Backup SHA-256 | `fe257560aa1850b747b092ca782cf653e48e1fd4b11cf19af1f620cc93ac7a63` |
| Metadata | matching `.db.json` sidecar with row counts and verification |
| Snapshot state token | `2` |

The backup metadata records the pre-migration row counts:

```text
comparisons=1128, experiments=286, lifecycle_events=1421,
provenance_records=282, replay_verifications=0, representations=1410,
result_artifacts=2517, validation_diagnostics=3083
```

## 5. Structural acceptance of the migrated copy

Executed with `scratch/acceptance_e1_verify.py` (read-only URI connection).
Result: **STRUCTURAL_ACCEPTANCE: PASS**.

| Check | Result |
|---|---|
| `schema_version` rows | `[1, 2, 3, 4, 5, 6, 7]` |
| Current schema | **v7** |
| `PRAGMA integrity_check` | `ok` |
| `PRAGMA foreign_key_check` | `0` |
| Missing expected tables | none (14/14) |
| Missing expected columns | none |
| `representations -> experiments` orphans | `0` |
| `comparisons -> experiments` orphans | `0` |
| `result_artifacts -> experiments` orphans | `0` |
| `provenance_records -> experiments` orphans | `0` |
| `lifecycle_events -> experiments` orphans | `0` |
| `replay_verifications -> experiments` orphans | `0` |
| `controlled_investigation_runs -> controlled_investigations` orphans | `0` |
| `result_artifacts` rows with missing files on disk | `0 / 2,517` |

Post-migration table counts:

```text
comparisons=1128, controlled_investigation_runs=0, controlled_investigations=0,
evidence_configurations=0, evidence_validation_history=0,
experiment_evidence_links=0, experiments=286, lifecycle_events=1421,
provenance_records=282, replay_verifications=0, representations=1410,
result_artifacts=2517, transformation_records=0, validation_diagnostics=3083
```

## 6. API acceptance smoke (copy only)

Executed with `scratch/acceptance_e1_api_smoke.py`. Environment for the run:

```text
OCEANX_ENV=development
OCEANX_DEV_MODE=1
OCEANX_DB_MIGRATION_POLICY=manual      # startup performs no migration
OCEANX_DATA_DIR=scratch/acceptance_e1
OCEANX_DB_PATH=scratch/acceptance_e1/oceanx_experiments.db
OCEANX_ARTIFACT_DIR=C:\Users\admin\Desktop\Mini-Project\data\artifacts   # read-only
OCEANX_CACHE_DIR=scratch/acceptance_e1/cache
OCEANX_SOURCES_DIR=scratch/acceptance_e1/sources
```

The `manual` migration policy proves the application starts cleanly on a v7
copy without rewriting it. `create_app()` was exercised through the full
lifespan (startup integrity verification + clean shutdown).

> **Live demonstration note (2026-12-11).** The API smoke above used the
> scratch cache manifest only. The full 15-step UI demonstration must point
> `OCEANX_CACHE_DIR` at the original 1,826-file archive
> (`C:\Users\admin\Desktop\Mini-Project\data\cache`) and
> `OCEANX_SOURCES_DIR` at `scratch/acceptance_e1/sources_live` (copy of the
> original catalogue). See `MVP_DEMONSTRATION_RUNBOOK.md` §1.

| Endpoint | Status |
|---|---|
| `GET /api/v1/health` | `200` |
| `GET /api/v1/sources/catalog` (no credentials) | `401` |
| `GET /api/v1/sources/catalog` (`X-API-Key: key-tenant-alpha`) | `200` |
| `GET /api/v1/experiments` | `200` (50 returned; tenant-scoped page) |
| `GET /api/v1/experiments/{id}` | `200` |
| `GET /api/v1/experiments/{id}/artifacts` | `200` |
| `GET /api/v1/experiments/{id}/results` | `200` |
| `GET /api/v1/experiments/{id}/comparisons` | `200` |
| `GET /api/v1/experiments/{id}/report?format=json` | `200` |

Post-run checks:

| Check | Result |
|---|---|
| Real DB SHA-256 before | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` |
| Real DB SHA-256 after | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` |
| Real DB untouched | **yes** |
| Copy schema before | v7, `ok` |
| Copy schema after | v7, `ok` |
| Copy SHA-256 after migration | `D025BFA817845D1ADD043062D2F59BBE22889BF3D5A208F4774C297F13BDA76F` |
| API acceptance | **PASS** |

## 7. Guarantees and non-actions

1. `data/oceanx_experiments.db` was never opened writable by any acceptance
   step; its hash is identical before and after.
2. The original artifact tree was used read-only. No artifact was modified,
   renamed, repaired, or deleted.
3. Artifact repair (`--apply`) was not run on the real database or the copy.
4. Migration `--db-path` always pointed at
   `scratch/acceptance_e1/oceanx_experiments.db`. The implicit startup
   auto-migration path was disabled with `OCEANX_DB_MIGRATION_POLICY=manual`.
5. The real database remains at schema v3. This is intentional: it is the
   pristine production source of record for this MVP.
6. All acceptance databases, backups, and scripts live under git-ignored
   `scratch/`.

## 8. Reproduction

```powershell
# 1. copy and verify
Copy-Item data\oceanx_experiments.db scratch\acceptance_e1\oceanx_experiments.db -Force
(Get-FileHash data\oceanx_experiments.db -Algorithm SHA256).Hash
(Get-FileHash scratch\acceptance_e1\oceanx_experiments.db -Algorithm SHA256).Hash

# 2. dry-run, then migrate the copy
python -m oceanx.oceanx_engine.orchestration.migrate `
  --db-path "scratch\acceptance_e1\oceanx_experiments.db" `
  --artifact-dir "C:\Users\admin\Desktop\Mini-Project\data\artifacts" `
  --backup-dir "scratch\acceptance_e1\backups" --dry-run --json
python -m oceanx.oceanx_engine.orchestration.migrate `
  --db-path "scratch\acceptance_e1\oceanx_experiments.db" `
  --artifact-dir "C:\Users\admin\Desktop\Mini-Project\data\artifacts" `
  --backup-dir "scratch\acceptance_e1\backups" --json

# 3. structural + API acceptance
python scratch\acceptance_e1_verify.py
python scratch\acceptance_e1_api_smoke.py

# 4. prove the real database is untouched
(Get-FileHash data\oceanx_experiments.db -Algorithm SHA256).Hash
```
