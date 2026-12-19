# OceanX UI Workflow Phase 5A — Schema v3 → v7 Migration Readiness (Independent Re-verification)

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-UI-WORKFLOW-PHASE5A-MIGRATION-READINESS`
- **Date:** 2026-12-14
- **Branch:** `reconcile/local-improvements`
- **HEAD:** `26c756090eaae06cd4a15acec73342bba72f3d18`
- **Worktree:** `C:\Users\admin\Desktop\Mini-Project-reconciliation`
- **Scope:** Independent inspection, migration audit, backup/rollback verification and
  disposable-copy rehearsal only.
- **Release migration executed in this pass:** **No.** `data/oceanx_experiments.db`
  was opened read-only throughout this pass and remains byte-identical to its
  recorded state.
- **Current release database state:** **schema v7** — migrated in the previously
  authorized Phase 5B. It is **not** v3.
- **Final classification:** **`READY FOR EXPLICIT MIGRATION APPROVAL`**

> **Scope of the classification.** This result applies to the **v3 → v7 migration
> procedure** and is supported by a verified recovery point, a verified disposable
> rehearsal, rollback evidence and application-compatibility evidence. It does
> **not** mean a migration is pending: the current release database is already
> schema v7, so no v3 → v7 migration remains for it. This classification authorizes
> nothing by itself. Any future migration of a different v3 database requires a
> fresh pre-migration backup and separate explicit written approval.

---

## 1. Purpose and correction of the stale Phase 5A premise

The earlier version of this document reported the release database as schema v3 and
concluded that the migration was ready for a separate authorization. That premise is
no longer true. After that report, Phase 5B was explicitly authorized and executed
the release migration on 2026-12-14 (schema version rows 4–7 were inserted at
`2026-12-14T06:01:47Z`).

This document is a full rewrite based on fresh, independent inspection of the
current tree. It does not assume the prior Phase 5A or Phase 5B reports are accurate.
Every claim below is tied to an executed command, an independent inventory or a
digest comparison. The prior Phase 5B record
(`docs/validation/UI_WORKFLOW_PHASE5B_RELEASE_MIGRATION.md`) was checked against the
current database and is consistent with what was independently observed.

This pass performed **no migration against the release database** and changed no
migration script, database, artifact, manifest or evidence file. The only files
written in this pass are this report, the independent verification evidence and
tools under `scratch/phase5a_recheck/` and the fresh verified v7 backup under
`data/backups/phase5a_recheck_20261214/`.

---

## 2. Repository, branch and working-tree state

| Item | Verified value |
|---|---|
| Worktree | `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Branch | `reconcile/local-improvements` |
| HEAD | `26c756090eaae06cd4a15acec73342bba72f3d18` |
| Uncommitted entries at final check | **72** |
| Modified tracked files | 31 |
| Untracked files | 41 |
| Staged changes | 0 |
| Deleted files | 0 |

The pre-existing uncommitted work was preserved. No commit, push, merge, pull
request, reset, clean, stash or branch switch was performed. Both Phase 5 validation
documents (`UI_WORKFLOW_PHASE5A_MIGRATION_READINESS.md` and
`UI_WORKFLOW_PHASE5B_RELEASE_MIGRATION.md`) are untracked in the working tree.

---

## 3. Current release database inventory (read-only)

| Property | Verified value |
|---|---|
| Path | `data/oceanx_experiments.db` |
| Size | 21,360,640 bytes |
| SHA-256 | `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` |
| Schema version | **7** (`schema_version` table, rows 1–7) |
| `PRAGMA user_version` | 0 (version is tracked in `schema_version`, not the header field) |
| `PRAGMA application_id` | 0 |
| Journal mode | `wal` |
| WAL file | `data/oceanx_experiments.db-wal`, 0 bytes (idle; no uncheckpointed content) |
| SHM file | `data/oceanx_experiments.db-shm`, 32,768 bytes (idle WAL index) |
| Page size / page count / free pages | 4,096 / 5,215 / 2 |
| `PRAGMA integrity_check` | **`ok`** |
| `PRAGMA foreign_key_check` | **0 violations** |
| Tables | **15** |
| Indexes | 31 total (18 user-defined, 13 SQLite autoindexes) |

### 3.1 Migration history

| Version | Applied at (UTC) | Source |
|---|---|---|
| 1 | `2026-11-16T10:53:18.392924+00:00` | Original v1 baseline |
| 2 | `2026-11-20T12:02:54.214310+00:00` | Multi-tenant baseline |
| 3 | `2026-11-25T18:17:31.583192+00:00` | Replay/provenance baseline |
| 4 | `2026-12-14T06:01:47.459039+00:00` | Phase 5B v3→v7 migration |
| 5 | `2026-12-14T06:01:47.459039+00:00` | Phase 5B v3→v7 migration |
| 6 | `2026-12-14T06:01:47.459039+00:00` | Phase 5B v3→v7 migration |
| 7 | `2026-12-14T06:01:47.465097+00:00` | Phase 5B v3→v7 migration |

Version history is contiguous (1–7); there are no gaps. No version newer than 7 is
present.

### 3.2 Table row counts (release v7)

| Table | Rows |
|---|---:|
| `schema_version` | 7 |
| `experiments` | 286 |
| `comparisons` | 1,128 |
| `representations` | 1,410 |
| `result_artifacts` | 2,517 |
| `provenance_records` | 282 |
| `lifecycle_events` | 1,421 |
| `validation_diagnostics` | 3,083 |
| `replay_verifications` | 0 |
| `transformation_records` | 0 |
| `evidence_configurations` | 0 |
| `evidence_validation_history` | 0 |
| `experiment_evidence_links` | 0 |
| `controlled_investigations` | 0 |
| `controlled_investigation_runs` | 0 |

Status distributions:

| Entity | Status counts |
|---|---|
| Experiments | `COMPLETED` = 181, `FAILED` = 105 |
| Comparisons | `SUCCESS` = 848, `FAILED` = 280 |

### 3.3 Artifact references

- `result_artifacts` holds 2,517 rows, all with absolute paths.
- A read-only reference check resolved **2,517 / 2,517** files on disk for both the
  release v7 database and the disposable migrated copy: **0 missing, 0 relative**.
- The referenced files live under
  `C:\Users\admin\Desktop\Mini-Project\data\artifacts` (already partitioned by
  tenant and experiment); the worktree's `data/artifacts` directory is empty.

### 3.4 Current application compatibility

- The application requires schema v7 and uses migration policy `manual` by default;
  startup against a non-v7 database fails closed with
  `SchemaMigrationRequiredError` rather than migrating implicitly.
- Phase 4 verified the production frontend against the v7 database.
- This pass independently exercised the FastAPI application against the disposable
  migrated v7 copy: **16 / 16 endpoint checks passed** (see §7.6).

---

## 4. Backup verification

All backups below were actually created and verified; none are asserted from the
prior reports alone.

### 4.1 Verified v3 recovery point (pre-migration state)

| Property | Verified value |
|---|---|
| Path | `data/backups/phase5b_20261214T054757Z/release_v3_verified_backup.db` |
| Size | 21,262,336 bytes |
| SHA-256 | `1F91F12255E3D4EB5F4AEF524B0ACB66F3D7893AE00CECD1AE676CBE215057A9` |
| Schema version | **3** (`schema_version` rows 1–3) |
| Tables | 9 |
| Indexes | 16 total (10 user-defined, 6 SQLite autoindexes) |
| Journal mode | `delete` |
| `PRAGMA integrity_check` | **`ok`** |
| `PRAGMA foreign_key_check` | **0 violations** |
| Row counts | experiments 286, comparisons 1,128, representations 1,410, result_artifacts 2,517, provenance_records 282, lifecycle_events 1,421, validation_diagnostics 3,083, replay_verifications 0 |

This file is also byte-identical to the backup created by the migration CLI during
the disposable rehearsal and to the backup created during Phase 5B (same SHA-256).
It is a genuine, integrity-verified v3 recovery point. It was used as the source for
the disposable rehearsal.

### 4.2 Fresh current-state v7 backup (created and verified in this pass)

| Property | Verified value |
|---|---|
| Path | `data/backups/phase5a_recheck_20261214/current_v7_verified_backup.db` |
| Size | 21,360,640 bytes |
| SHA-256 | `DDEBD96833F6288FEE91EB4D3E6A97C77D2480EE7B1717A37442626B6F84BE15` |
| Schema version | **7** |
| Tables | 15 (matches source) |
| Row counts | all match source |
| `PRAGMA integrity_check` | **`ok`** |
| `PRAGMA foreign_key_check` | **0 violations** |
| Per-table content digests | **all match source** |
| Byte-identical to source | No — the online backup API normalizes physical layout; logical content is identical |
| Verification report | `data/backups/phase5a_recheck_20261214/current_v7_backup_verification.json` |

### 4.3 Artifact recovery point

| Property | Verified value |
|---|---|
| Path | `data/backups/phase5b_20261214T054757Z/artifacts_backup/` |
| Files | 3,906 |
| Total bytes | 16,770,623,219 |
| Referenced artifacts verified | 2,517 |
| Referenced bytes verified | 16,273,546,325 |
| Missing files / hash mismatches / size mismatches | 0 / 0 / 0 |
| Manifest SHA-256 | `e22ec6d17f2e7d6f58da6229789da011c9630cfa9c9994c3bb7b9719a402b3ea` |
| Verification reports | `artifact_backup_verification.json`, `artifact_backup_recheck.json` |

### 4.4 Free space

- Free space on `C:` at the final check: **22.07 GB** (22.07 GiB reported by
  `Get-PSDrive`).
- DB-only migration requirement: at least 2× the source DB size for the working copy
  plus the pre-migration backup (about 64 MB for this database), with generous
  headroom for WAL and reporting. The verified migration backup consumes
  21,262,336 bytes per run.
- Full artifact restore requirement: 16,770,623,219 bytes for the 3,906-file backup.
  The current 22.07 GB free is sufficient, but leaves only about 5.3 GB of headroom;
  do not copy the artifact backup again without checking free space first.

---

## 5. Migration implementation audit (v3 → v7)

### 5.1 Entry point and policy

- Command: `python -m oceanx.oceanx_engine.orchestration.migrate`
  (`oceanx/oceanx_engine/orchestration/migrate.py`).
- Current schema constant: `ExperimentDatabase.SCHEMA_VERSION = 7`
  (`oceanx/oceanx_engine/orchestration/persistence.py`).
- Startup never upgrades an existing database implicitly under the default
  `OCEANX_DB_MIGRATION_POLICY=manual`; it raises `SchemaMigrationRequiredError`.
- The CLI constructs `ExperimentDatabase` with `initialize=False` and calls
  `migrate_explicit(dry_run=...)`.
- Exit codes: `0` success, `1` unexpected exception, `2` known migration error
  (`MigrationBackupError`, `MigrationSchemaError`, `MigrationValidationError`,
  `SchemaMigrationRequiredError`, `SchemaVersionMismatchError`, `ValueError`).

### 5.2 Preflight, backup and transaction guarantees

1. **Preflight validation** — `verify_database_integrity()` runs
   `PRAGMA integrity_check` and `PRAGMA foreign_key_check` on a read-only
   connection. The persisted version is read from `schema_version`. A database
   newer than v7 is refused. Version history must be contiguous 1..N.
2. **Dry run** — reports `source_schema_version`, `target_schema_version` and
   `would_migrate` without writing, creating a backup, or moving artifacts.
3. **Pre-migration backup** — opens a read-only guard connection, captures
   `PRAGMA data_version`, copies the database via SQLite's online backup API, and
   verifies the copy (integrity, schema version, table set, row counts, foreign
   keys, per-table content digest compared with the source). The backup and a JSON
   metadata file are written to the backup directory. Up to 3 attempts are made if
   the source changes between snapshot and migration; a stale backup is discarded.
   The backup is recorded before migration so it remains discoverable after a
   failure.
4. **Atomic transaction** — `BEGIN IMMEDIATE` acquires the write lock; the
   `data_version` token and backup row counts are re-checked; v4, v5, v6 and v7 are
   applied in order; each version row is inserted; `_verify_expected_schema_shape`
   verifies tables, columns and indexes inside the transaction; then `COMMIT`.
   Any exception raises, the context manager rolls back, and the database remains
   at its pre-migration version with no partial v4–v7 objects. This was proven by
   a forced-failure probe (§7.8).
5. **Post-commit artifact mover** — `_run_migration_transaction` calls
   `migrate_legacy_artifacts()` after commit. It moves unpartitioned directories
   under the configured artifact directory into
   `<artifact_dir>/<tenant_id>/<experiment_id>/`, checks SHA-256 before and after,
   updates `result_artifacts.file_path`, and moves unmapped directories to
   `unassigned/`. It is **outside** the SQL transaction. In this worktree the
   configured `data/artifacts` is empty, so it is a no-op; the external artifact
   store is already partitioned and was not touched.
6. **No reverse migrations** — there is no down-migration code. Rollback is by
   restoring the verified backup and, if needed, the artifact backup.
7. **Idempotency** — when `source_schema_version == 7`, both dry-run and real runs
   return `source=7`, `target=7`, `would_migrate=false`, `migrated=false`, create no
   backup and leave the file hash unchanged.

### 5.3 Migration-by-migration schema changes

| Step | New objects | Changes to existing data | Destructive DDL | Empty in this DB? |
|---|---|---|---|---|
| v3 → v4 | `evidence_configurations` (17 columns, `UNIQUE (tenant_id, config_id, version)`, 2 indexes); `evidence_validation_history` (11 columns, 1 index); `experiment_evidence_links` (10 columns, FK to `experiments` `ON DELETE CASCADE`, `UNIQUE (experiment_id, rep_id)`, 1 index) | None | None | Yes (0 rows each) |
| v4 → v5 | `transformation_records` (`transformation_id` TEXT PRIMARY KEY, 13 columns); `idx_trans_tenant_parent`, `idx_trans_tenant_dim` | None | None | Yes (0 rows) |
| v5 → v6 | `controlled_investigations` (18 columns, 1 index); `controlled_investigation_runs` (15 columns, FK to `controlled_investigations` `ON DELETE CASCADE`, `UNIQUE (investigation_id, rep_id, config_id)`, 1 index) | None | None | Yes (0 rows each) |
| v6 → v7 | Rebuilds `transformation_records` with `PRIMARY KEY (tenant_id, transformation_id)`; recreates `idx_trans_tenant_parent`, `idx_trans_tenant_dim` | Copies every column of `transformation_records` verbatim via `INSERT … SELECT` into `transformation_records_v7` | `DROP TABLE transformation_records` after the full copy, then `ALTER TABLE transformation_records_v7 RENAME TO transformation_records` | Yes (0 rows copied) |

### 5.4 Destructive-operation findings

- The **only** destructive statement in the v3 → v7 path is
  `DROP TABLE transformation_records` in `_apply_schema_v7`. It occurs **after** a
  complete, column-for-column copy into `transformation_records_v7`, inside the same
  transaction.
- On this release database and its v3 backup, `transformation_records` has **0
  rows**, so the drop discards no records.
- On a populated v3 database, the copy preserves every stored value verbatim. The
  v3 table keys `transformation_id` alone, so duplicate `(tenant_id,
  transformation_id)` pairs cannot exist; the new composite primary key therefore
  cannot fail on existing rows. The intended semantic change is that two tenants
  may now store the same content-addressed `transformation_id` without the second
  insert being a silent no-op.
- No migration statement performs `DELETE`, `UPDATE`, `DROP` or `ALTER` on
  `experiments`, `representations`, `comparisons`, `provenance_records`,
  `result_artifacts`, `lifecycle_events`, `validation_diagnostics` or
  `replay_verifications`. The `ALTER TABLE experiments ADD COLUMN tenant_id …`
  statements exist only in the v1/v2 paths and are not part of a v3 → v7 upgrade.
- No migration changes experiment identifiers, tenant identifiers, manifest hashes,
  comparison results, representation results, provenance hashes, artifact paths or
  scientific classifications.

---

## 6. Scientific, provenance and identity preservation assessment

The reusable comparator (`scratch/phase5a_recheck/compare.py`) hashes each table's
full typed row set and snapshots key columns. Comparing the verified v3 backup with
the migrated disposable copy shows:

| Pre-existing table | Rows before / after | Content identical |
|---|---|---|
| `experiments` | 286 / 286 | Yes |
| `comparisons` | 1,128 / 1,128 | Yes |
| `representations` | 1,410 / 1,410 | Yes |
| `result_artifacts` | 2,517 / 2,517 | Yes |
| `provenance_records` | 282 / 282 | Yes |
| `lifecycle_events` | 1,421 / 1,421 | Yes |
| `validation_diagnostics` | 3,083 / 3,083 | Yes |
| `replay_verifications` | 0 / 0 | Yes |
| `schema_version` | 3 / 7 | Changed as expected (version rows 4–7 added) |

Key-identity snapshots are identical before and after for:

- `experiments` — `(experiment_id, tenant_id, manifest_hash, status)`
- `comparisons` — `(experiment_id, comparison_id, status)`
- `representations` — `(experiment_id, rep_id, provenance_hash)`
- `provenance_records` — `(experiment_id, record_type, canonical_sha256)`
- `result_artifacts` — `(artifact_id, experiment_id, file_path, sha256_checksum)`

New tables are empty, no table or index was removed, and no existing data row
changed. The separately created `controlled_investigations` key snapshot is a new
empty-table snapshot, not a changed record.

### 6.1 Governance and scientific tokens

Exact occurrence counts (every occurrence inside every text value) are identical
before and after migration, and identical between the release v7 database and the
migrated disposable v7 copy:

| Token / assertion | Occurrences (v3 backup) | Occurrences (v7 release and disposable) | Rows containing token |
|---|---:|---:|---:|
| `INCONCLUSIVE` | 1,584 | 1,584 | 792 |
| `UNSUPPORTED` | 17,000 | 17,000 | 3,106 |
| `CALIBRATION_NOT_ACCEPTED` | 0 | 0 | 0 |
| `SCIENTIFICALLY_VALIDATED` | 0 | 0 | 0 |

- `INCONCLUSIVE` is preserved as the overall stability classification.
- `CALIBRATION_NOT_ACCEPTED` remains in force; no row asserts calibration
  acceptance.
- `SCIENTIFICALLY_VALIDATED = 0` is preserved; no row asserts scientific
  validation.
- Canonical RSI `0.5959143907173985` and the four-score mean
  `0.5995581764290283` are governance constants recorded in documentation and
  tests, not database columns. They have 0 literal occurrences in the database and
  were not altered. The service-derived RSI for the sampled experiment is
  `0.59609753078591` on both v3 and v7; it is a separate computed value and must
  not be confused with the canonical governance RSI.
- No fabricated data was used in any check.

---

## 7. Disposable migration rehearsal

Source copy: `scratch/phase5a_recheck/disposable_v3.db`, copied from
`data/backups/phase5b_20261214T054757Z/release_v3_verified_backup.db` and verified
byte-identical before migration (SHA-256
`1F91F12255E3D4EB5F4AEF524B0ACB66F3D7893AE00CECD1AE676CBE215057A9`).

### 7.1 Dry run

- Command: migration CLI with `--dry-run --json`, isolated artifact and backup
  directories.
- Exit code: **0**.
- Output: `source_schema_version = 3`, `target_schema_version = 7`,
  `would_migrate = true`, `migrated = false`, `backup = null`, integrity `ok`,
  0 foreign-key violations.
- No file was modified.

### 7.2 Genuine migration on the disposable copy

- Command: same CLI without `--dry-run`, `--json`.
- Exit code: **0**.
- Duration: **7.169 s**.
- Result: `migrated = true`; `source_schema_version = 3`, `target_schema_version = 7`;
  pre- and post-validation both `integrity_check = ok`, 0 foreign-key violations.
- The first backup attempt was logged as stale (`data_version 1 -> 3`, attempt 1/3),
  consistent with the WAL-mode switch on the disposable copy; the tool discarded
  that snapshot and succeeded on attempt 2. The retained migration backup has
  SHA-256 `1F91F12255E3D4EB5F4AEF524B0ACB66F3D7893AE00CECD1AE676CBE215057A9`,
  byte-identical to the verified v3 backup. No second migration run was needed.
- Output and stderr are recorded in `scratch/phase5a_recheck/migration_stdout.json`
  and `migration_stderr.txt`.

### 7.3 Post-migration validation

| Check | Result |
|---|---|
| Schema version | 7 |
| Tables | 15 |
| Indexes | 31 (18 user + 13 auto) |
| `integrity_check` | `ok` |
| Foreign-key violations | 0 |
| `transformation_records` primary key | `(tenant_id, transformation_id)` |
| Expected v4–v7 tables/FKs/indexes | Present |
| Removed tables / indexes | 0 / 0 |
| New tables | 6, all empty |
| Pre-existing non-version tables | All content-identical |

### 7.4 Equivalence to the current release v7 database

Comparing the migrated disposable v7 database with `data/oceanx_experiments.db`
(schema v7):

- All 15 table row counts and content digests are identical.
- All key snapshots are identical.
- No tables or indexes exist on only one side.
- Token occurrence counts are identical.
- The only differences are physical (file hashes and the `schema_version`
  application timestamps), which are expected because the disposable was migrated
  separately.

The rehearsal therefore reproduces the release v7 logical state from the verified
v3 backup.

### 7.5 Service parity

A read-only service-level comparison
(`data/backups/phase5b_20261214T054757Z/tools/service_parity_phase5b.py`) between
the verified v3 backup and the migrated disposable copy:

| Check | v3 backup | Migrated disposable v7 | Equal |
|---|---|---|---|
| Experiment results payload | — | — | Yes |
| Workspace summary payload | — | — | Yes |
| Experiment list payload | — | — | Yes |
| Sample experiment RSI | `0.59609753078591` | `0.59609753078591` | Yes |
| Overall stability | `INCONCLUSIVE` | `INCONCLUSIVE` | Yes |
| Comparison count | 4 | 4 | Yes |
| Tenant experiment count | 247 | 247 | Yes |

### 7.6 Application compatibility probe

The real FastAPI application factory was started with its lifespan against the
migrated disposable database, with isolated writable paths under
`scratch/phase5a_recheck/` (the release database and artifact store were never
referenced). **16 / 16 checks passed:**

| Probe | Expected | Observed |
|---|---|---|
| `GET /api/v1/health` | 200 | 200 |
| `GET /api/v1/experiments` | 200 | 200 |
| `GET /api/v1/experiments/workspace-summary` | 200 | 200 |
| `GET /api/v1/experiments/history?limit=5` | 200 | 200 |
| `GET /api/v1/experiments/{id}` | 200 | 200 |
| `GET /api/v1/experiments/{id}/artifacts` | 200 (15 artifacts) | 200 |
| `GET /api/v1/experiments/{id}/results` | 200 | 200 |
| `GET /api/v1/experiments/{id}/comparisons` | 200 | 200 |
| `GET /api/v1/experiments/{id}/provenance` | 200 | 200 |
| `GET /api/v1/experiments/{id}/report` | 200 | 200 |
| `GET /api/v1/experiments/{id}/export` | 200 | 200 |
| `GET /api/v1/representations` | 200 | 200 |
| `GET /api/v1/representations/capabilities` | 200 | 200 |
| `GET /api/v1/investigations` | 200, `[]` | 200, `[]` |
| `GET /api/v1/investigations/{nonexistent}/report` | 404 | 404 |
| `GET /api/v1/experiments` with invalid API key | 401 | 401 |

Observed scientific values through the API: experiment status `COMPLETED`, manifest
hash `296fc41424211e1152076cc2d0ea935281681fea06d6fbbfadfcd43fec3af992`,
overall stability `INCONCLUSIVE`, RSI `0.59609753078591`, 15 artifacts, 4
comparisons. Two app runs produced no logical content change; the disposable file
hash stayed at `63E36F0EE62F4441932C85F0E9178779BB8701D85B987999FE33BD8214F27AAB`
and its WAL was 0 bytes afterward.

### 7.7 Idempotency

- Dry-run on the migrated v7 copy: exit 0, `source=7`, `target=7`,
  `would_migrate=false`, `migrated=false`, no backup.
- Real run on the migrated v7 copy: exit 0, same no-op result, no new backup.
- File SHA-256 before and after both runs:
  `63E36F0EE62F4441932C85F0E9178779BB8701D85B987999FE33BD8214F27AAB`
  (unchanged).

### 7.8 Forced-failure atomicity probe

On a throwaway copy of the v3 backup, a conflicting `transformation_records_v7`
table was pre-created, then the migration CLI was run. It failed with
`OperationalError: table transformation_records_v7 already exists` during the v7
step. After the failure:

- Schema version remained **3**.
- No v4, v5 or v6 tables existed.
- All original tables and rows were intact (286 experiments, 1,128 comparisons,
  1,410 representations, 2,517 artifacts, 282 provenance, 1,421 lifecycle events,
  3,083 diagnostics).
- `integrity_check = ok`, 0 foreign-key violations.
- A migration backup was still recorded before the attempt.

**Exit-code observation:** the process exited with code **1** (`OperationalError`
is an unexpected exception in the CLI's handler) rather than the documented
migration-failure code **2**. This is an operational classification gap; the data
safety and transaction rollback behaved correctly. It is recorded as a non-blocking
limitation.

### 7.9 Rollback candidate verification

A copy of the v3 backup was independently inventoried as a rollback candidate:
SHA-256 `1F91F12255E3D4EB5F4AEF524B0ACB66F3D7893AE00CECD1AE676CBE215057A9`,
schema v3, 9 tables, 16 indexes, `integrity_check = ok`, 0 foreign-key violations,
and all content and key snapshots identical to the v3 baseline.

### 7.10 Migration regression tests

Command:

```
pytest tests/orchestration/test_migration_policy.py tests/orchestration/test_migration_v3_to_v6.py
```

Result: **37 passed in 12.39 s**, exit code 0.

---

## 8. Backup and rollback plan

This plan is concrete and verified. It applies to any future v3 → v7 migration of a
database of this shape. It is **not** a pending action for the current release
database, which is already v7.

### 8.1 Verified recovery points

| Purpose | Path | SHA-256 |
|---|---|---|
| v3 database recovery point (pre-migration) | `data/backups/phase5b_20261214T054757Z/release_v3_verified_backup.db` | `1F91F12255E3D4EB5F4AEF524B0ACB66F3D7893AE00CECD1AE676CBE215057A9` |
| Fresh current v7 database backup | `data/backups/phase5a_recheck_20261214/current_v7_verified_backup.db` | `DDEBD96833F6288FEE91EB4D3E6A97C77D2480EE7B1717A37442626B6F84BE15` |
| Artifact recovery point | `data/backups/phase5b_20261214T054757Z/artifacts_backup/` | 3,906 files, 16,770,623,219 bytes; manifest `e22ec6d17f2e7d6f58da6229789da011c9630cfa9c9994c3bb7b9719a402b3ea` |

### 8.2 Pre-migration gates

1. Stop the application and any writer; confirm no process holds the database.
2. Confirm the source path and that it reports schema v3 with contiguous rows 1–3,
   `integrity_check = ok` and 0 foreign-key violations.
3. Confirm the v3 backup checksum matches the value above, or create and verify a
   fresh backup of the v3 source.
4. Confirm free space: at least 2× source DB size plus headroom for reports and WAL;
   for artifact operations, confirm space for the full artifact backup (currently
   22.07 GB free versus 16.77 GB artifact backup).
5. Run the dry run and require exit code 0 with
   `source_schema_version=3`, `target_schema_version=7`, `would_migrate=true`.
6. Run the migration once with the `--backup-dir` option pointing to a durable
   location. Require exit code 0, `migrated=true`, and a newly created backup whose
   SHA-256 equals the source database's pre-migration SHA-256.
7. If the configured artifact directory is non-empty and unpartitioned, ensure the
   artifact backup is current before running, because `migrate_legacy_artifacts()`
   runs after commit and moves files.

### 8.3 Exact migration command (for a future approved run)

> Running these commands against the current `data/oceanx_experiments.db` is a
> verified no-op because it is already schema v7. They are the concrete form for a
> future approved **v3 source**; substitute the actual v3 database path if a
> different source is intended.

Dry run:

```
python -m oceanx.oceanx_engine.orchestration.migrate \
  --db-path data/oceanx_experiments.db \
  --artifact-dir data/artifacts \
  --backup-dir data/backups/phase5a_recheck_20261214/migration_backups \
  --dry-run --json
```

Migration:

```
python -m oceanx.oceanx_engine.orchestration.migrate \
  --db-path data/oceanx_experiments.db \
  --artifact-dir data/artifacts \
  --backup-dir data/backups/phase5a_recheck_20261214/migration_backups \
  --json
```

Use the project interpreter that has the repository dependencies installed (in this
environment,
`C:\Users\admin\AppData\Local\Temp\opencode\oceanx-py312\Scripts\python.exe`; the
global Python lacks `xarray`).

### 8.4 Expected post-migration state

- Schema version **7**; `schema_version` rows 1–7.
- **15 tables**, **31 indexes** (18 user-defined).
- `integrity_check = ok`; **0** foreign-key violations.
- Row counts: experiments 286, comparisons 1,128, representations 1,410,
  result_artifacts 2,517, provenance_records 282, lifecycle_events 1,421,
  validation_diagnostics 3,083, replay_verifications 0, transformation_records 0,
  and all v4/v6 tables 0.
- Statuses: experiments 181 `COMPLETED` / 105 `FAILED`; comparisons 848 `SUCCESS` /
  280 `FAILED`.
- Token occurrences: `INCONCLUSIVE` 1,584 (792 rows), `UNSUPPORTED` 17,000 (3,106
  rows), `CALIBRATION_NOT_ACCEPTED` 0, `SCIENTIFICALLY_VALIDATED` 0.
- `transformation_records` primary key `(tenant_id, transformation_id)`.
- All 2,517 artifact references resolve.
- Service parity: identical results/summary/list payloads, RSI
  `0.59609753078591`, overall stability `INCONCLUSIVE`.

### 8.5 Rollback procedure

1. Stop the application and all writers.
2. Preserve the failed or post-migration database by renaming it to a new backup
   filename; do not delete it. Preserve any associated `-wal` and `-shm` files for
   diagnosis, then ensure they are not attached to the restored database.
3. Copy the verified v3 backup over the target database path (or restore the target
   from the verified backup while no process holds it). Ensure no stale `-wal` or
   `-shm` file remains beside the restored database.
4. Verify the restored database: SHA-256
   `1F91F12255E3D4EB5F4AEF524B0ACB66F3D7893AE00CECD1AE676CBE215057A9`, schema v3,
   9 tables, 16 indexes, `integrity_check = ok`, 0 foreign-key violations, row
   counts and key snapshots identical to the v3 baseline.
5. **Application startup caveat:** the current application requires schema v7 and
   defaults to `manual` migration policy. A restored v3 database will fail closed at
   startup with `SchemaMigrationRequiredError`. To return to service, either
   re-run the verified v3 → v7 migration (which takes a fresh backup) or deploy the
   matching v3-compatible application build. Do not run the v7 application against
   the restored v3 database without an explicit decision.
6. Artifacts: this migration path does not move or alter artifacts when the
   configured artifact directory is empty (as in this worktree). If the artifact
   mover did move files, restore the affected files from
   `data/backups/phase5b_20261214T054757Z/artifacts_backup/` and re-verify the
   `result_artifacts` paths and checksums.

### 8.6 Abort conditions

Abort before or during migration if any of the following occurs:

- Source is not schema v3, has non-contiguous version history, or has a version
  newer than 7.
- `integrity_check` is not `ok` or any foreign-key violation exists.
- Backup creation or verification fails, or the backup SHA-256 does not match the
  source.
- Free space is insufficient.
- Dry run does not report the expected source/target versions and pending status.
- The migration exits non-zero, reports `migrated=false` when a migration was
  expected, or fails to produce a verified pre-migration backup.
- Any post-migration check fails: schema shape, table/index inventory, row counts,
  table content digest, key snapshot, status distribution, token count, artifact
  resolution, service parity or API compatibility.
- Any uncertainty exists about scientific, historical or provenance preservation.

---

## 9. Limitations and items not verified in this pass

- **Browser-level end-to-end verification** was not re-run in this pass; application
  compatibility was verified through the real FastAPI application (16/16 checks)
  and service parity. Phase 4's browser evidence against the v7 database remains the
  reference.
- **Genuine populated controlled-investigation creation**, a real populated
  A → B → C flow, real ARGO/RAMA/BOBOA ingestion, native select-popup geometry and
  P3-5 per-record provenance remain **`NOT VERIFIED`** from earlier phases. They are
  unrelated to migration safety and are not new blockers.
- **CLI exit-code gap:** a forced `sqlite3.OperationalError` exits with code 1, not
  the documented migration-failure code 2. Data atomicity was verified; the CLI
  error classification remains a non-blocking operational limitation.
- **Artifact mover scope:** `migrate_legacy_artifacts()` is post-commit and not part
  of the SQL transaction. On this dataset it was a no-op because the configured
  worktree artifact directory is empty and the external artifact store is already
  partitioned. Any future run with a non-empty unpartitioned artifact directory must
  have an artifact backup first.
- **`PRAGMA user_version` is 0:** schema version is stored in the `schema_version`
  table, not in the SQLite header field. Tools must query the table, not
  `user_version`.
- **No pending migration:** because the release database is already v7, the literal
  request to migrate it from v3 to v7 cannot be executed again. Any run now is a
  verified no-op.

---

## 10. Final classification

**`READY FOR EXPLICIT MIGRATION APPROVAL`**

This is the single readiness result for this Phase 5A re-verification. It means:

1. The v3 → v7 migration implementation, audit, pre-migration backup, transaction
   atomicity, rollback recovery point and post-migration checks are verified on a
   byte-identical disposable copy of the real v3 database.
2. The migration preserves every pre-existing scientific table, experiment identity,
   comparison, representation, provenance record, artifact reference, status
   distribution and governance token.
3. The migrated copy is logically identical to the current release v7 database and
   passes service-parity and 16/16 API compatibility checks.
4. It does **not** authorize any action. No migration is pending for
   `data/oceanx_experiments.db`, which is already schema v7 and remains unchanged
   (`DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461`, WAL
   0 bytes).

If a different v3 database is ever presented for migration, it requires its own
fresh verified backup and separate explicit written approval before running the
commands in §8.3.

---

## 11. Evidence index

### 11.1 Independent Phase 5A re-check evidence (`scratch/phase5a_recheck/`)

| File | Content |
|---|---|
| `inventory.py` | Read-only SQLite inventory tool (`mode=ro`, `PRAGMA query_only`) |
| `compare.py` | Before/after table-digest, key-snapshot, token and index comparator |
| `token_breakdown.py` | Token location breakdown |
| `release_v7_inventory.json` | Current release database inventory |
| `v3_backup_inventory.json` | Verified v3 backup inventory |
| `disposable_after_inventory.json` | Migrated disposable inventory |
| `disposable_after_app_inventory.json` | Disposable inventory after app runs |
| `data_preservation.json` | v3 backup vs migrated disposable comparison |
| `data_preservation_after_app.json` | v3 backup vs post-app disposable comparison |
| `release_vs_disposable.json` | Release v7 vs migrated disposable comparison |
| `migration_dryrun.json` | Disposable dry-run report |
| `migration_stdout.json`, `migration_stderr.txt` | Disposable migration output |
| `service_parity.json` | v3 vs disposable service-parity results |
| `api_probe.py`, `api_compat.json` | Application compatibility probe and results |
| `idempotent_dryrun.json`, `idempotent_rerun.json` | v7 idempotency results |
| `atomicity_stdout.json`, `atomicity_stderr.txt`, `atomicity_after_failure.json` | Forced-failure atomicity probe |
| `rollback_inventory.json`, `rollback_comparison.json` | Rollback-candidate verification |
| `pytest_migration.log` | Migration regression test output (37 passed) |
| `migration_backups/` | Disposable migration-created backup and metadata |

### 11.2 Backups and prior-phase records

| Path | Content |
|---|---|
| `data/backups/phase5b_20261214T054757Z/release_v3_verified_backup.db` | Verified v3 recovery point |
| `data/backups/phase5a_recheck_20261214/current_v7_verified_backup.db` | Fresh verified v7 backup |
| `data/backups/phase5b_20261214T054757Z/artifacts_backup/` | Artifact recovery point |
| `data/backups/phase5b_20261214T054757Z/db_backup_verification.json` | Phase 5B backup verification |
| `data/backups/phase5a_recheck_20261214/current_v7_backup_verification.json` | Fresh v7 backup verification |
| `docs/validation/UI_WORKFLOW_PHASE5B_RELEASE_MIGRATION.md` | Authorized Phase 5B migration record |
| `docs/validation/UI_WORKFLOW_PHASE4_FINAL_VERIFICATION.md` | Phase 4 verification and v7 state |
| `docs/validation/UI_WORKFLOW_PHASES_0_TO_5B_CONSOLIDATED_REPORT.md` | Consolidated prior-phase record |

---

## 12. Stop point

Phase 5A re-verification is complete. No release migration was executed in this
pass. The release database remains schema v7 with SHA-256
`DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` and a 0-byte
WAL. Git remains on `reconcile/local-improvements` at HEAD
`26c756090eaae06cd4a15acec73342bba72f3d18` with 72 uncommitted entries and nothing
staged. No commit, push, merge, reset, clean, stash or branch switch was performed.
Await explicit instruction before any further action.
