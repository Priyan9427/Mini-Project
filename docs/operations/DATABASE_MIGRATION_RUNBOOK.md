# Database Migration Runbook

**Scope:** the OceanX SQLite database (`data/oceanx_experiments.db`) on schema
versions 1–6 (`ExperimentDatabase.SCHEMA_VERSION = 6`).

**Rule:** application startup never upgrades an existing production database.
Pending upgrades require the explicit migration command.

---

## 1. Policy model

| Policy | Selected when | Pending upgrade of an existing DB |
|---|---|---|
| `auto` | `OCEANX_DB_MIGRATION_POLICY=auto`, or development mode / test isolation with no explicit value | applied during construction |
| `manual` | `OCEANX_DB_MIGRATION_POLICY=manual`, or the production default | construction raises `SchemaMigrationRequiredError` |

Precedence: explicit constructor argument → `OCEANX_DB_MIGRATION_POLICY` →
`auto` when `OCEANX_DEV_MODE` is on or test isolation is enforced → `manual`.

The policy affects **only** pending upgrades of an existing database. Fresh
database creation and already-current databases behave identically under both
policies.

Docker and Docker Compose set `OCEANX_DB_MIGRATION_POLICY=manual` and
`OCEANX_ENV=production`.

---

## 2. Pre-flight checklist

1. Confirm the durable `data/` volume is mounted and has free space for at least
   twice the database size.
2. Confirm `OCEANX_MIGRATION_BACKUP_DIR` (default `data/backups`) is writable by
   the runtime user.
3. Capture the current version:

   ```bash
   python -m oceanx.oceanx_engine.orchestration.migrate --dry-run --json
   ```

   `source_schema_version` must be `<= 6`. A value above 6 is a hard stop
   (`SchemaVersionMismatchError`) — the database was written by a newer build.
4. Stop the API writers (scale the service down or stop the container). SQLite
   WAL tolerates readers, but an idle writer makes the snapshot deterministic.

---

## 3. Migration procedure

```bash
# Inside the container or the deployment virtualenv:
python -m oceanx.oceanx_engine.orchestration.migrate \
  --db-path /app/data/oceanx_experiments.db \
  --backup-dir /app/data/backups \
  --json
```

Or use the installed console script:

```bash
oceanx-migrate --db-path /app/data/oceanx_experiments.db --json
```

The command:

1. Opens the database read-only and reports source/target versions.
2. Runs `PRAGMA integrity_check` and `PRAGMA foreign_key_check` **before** any
   write. Failure aborts with `MigrationValidationError`.
3. Creates a pre-migration snapshot via SQLite's backup API, verifies its schema
   version and per-table row counts, computes its SHA-256, and writes a JSON
   metadata sidecar. Existing backups are never overwritten; a unique timestamped
   name is chosen.
4. Proves the backup directory is writable before copying. Failure aborts with
   `MigrationBackupError` and no schema change.
5. Applies pending migrations inside a single transaction, re-checking the
   SQLite `data_version` token against the snapshot to reject concurrent writes.
6. Re-runs integrity and foreign-key validation. Failure surfaces as a non-zero
   exit code; nothing is silently retried.

Exit codes: `0` success/already-current, `2` controlled migration failure,
`1` unexpected failure.

---

## 4. Post-migration checks

```bash
python -m oceanx.oceanx_engine.orchestration.migrate --dry-run --json
# expect source_schema_version == target_schema_version == 6

sqlite3 /app/data/oceanx_experiments.db "PRAGMA integrity_check; PRAGMA foreign_key_check;"
```

Then start the service and confirm:

- `GET /health` returns `healthy`
- logs contain `Database integrity verified`
- no `SchemaMigrationRequiredError` at startup

---

## 5. Failure handling

| Failure | Meaning | Action |
|---|---|---|
| `SchemaMigrationRequiredError` | startup blocked; pending upgrade under `manual` | run the migration command |
| `MigrationValidationError` | database structurally invalid before/after | restore from the backup recorded in the sidecar; investigate |
| `MigrationBackupError` | snapshot or backup directory failed | fix permissions/space; no schema change occurred |
| `MigrationSchemaError` | post-migration table/column inventory incomplete | restore from backup; treat as a build defect |
| `SchemaVersionMismatchError` | database newer than the running build | deploy the matching build; never downgrade by hand |

Do **not** delete `-wal` / `-shm` files to force a reset, and do not edit the
`schema_version` table manually.

---

## 6. Tests that guard this behavior

- `tests/orchestration/test_migration_policy.py` — policy resolution, refusal to
  auto-upgrade, explicit migration, dry-run, failed-backup abort, CLI exit codes.
- `tests/orchestration/test_migration_v3_to_v6.py` — ordered v3→v6 upgrade,
  idempotency, backup metadata, row preservation.
- `tests/orchestration/test_persistence.py` — persistence invariants.

Run them with:

```bash
python -m pytest tests/orchestration/test_migration_policy.py \
  tests/orchestration/test_migration_v3_to_v6.py \
  tests/orchestration/test_persistence.py -q
```
