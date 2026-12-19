# Production Database Migration Plan: v6 → v7

**Prepared:** 2026-12-18  
**Status:** PLAN ONLY — migration has NOT been executed on production  
**Authorization required** before running

---

## Current state

| Location | Schema version | Notes |
|---|---|---|
| `C:\Users\admin\Desktop\Mini-Project-reconciliation\data\` (worktree) | **v7** | Fully migrated, in use |
| `C:\Users\admin\Desktop\Mini-Project\data\` (production) | **v6** | One migration behind |

The code (`persistence.py:SCHEMA_VERSION = 7`) requires v7. When the application
connects to the production DB, `DatabaseManager.migrate()` will attempt to run the
v6→v7 migration automatically before serving requests.

---

## What v7 changes

`_apply_schema_v7` re-keys the `transformation_records` table on
`(tenant_id, transformation_id)` instead of `transformation_id` alone.

**Why:** Two tenants generating identical transformations (same evidence config)
derive the same content-addressed `transformation_id`. The v6 primary key on
`transformation_id` alone meant the second tenant's insert was a **silent no-op**
(O1 bug). The v7 key includes `tenant_id`, so each tenant's record is stored
independently.

**Data preserved:** All existing rows are migrated via `INSERT INTO … SELECT` from
the old table. No rows are lost or modified.

**Reversibility:** The migration creates `transformation_records_v7`, inserts all
existing rows, drops the old `transformation_records`, and renames. If a fresh
backup is taken first, it is fully reversible by restoring that backup.

---

## Migration steps

1. **Stop the application** (or take it offline for the duration of migration).
2. **Verify the production DB is at v6:**
   ```
   SELECT MAX(version) FROM schema_version;  -- must return 6
   ```
3. **Back up the production database** to a time-stamped file before running.
   The migration script does this automatically; verify the backup exists before proceeding.
4. **Run the migration via the CLI:**
   ```
   python -m oceanx.oceanx_engine.orchestration.migrate migrate \
       --db-path "C:\Users\admin\Desktop\Mini-Project\data\oceanx_experiments.db"
   ```
   The script will:
   - Create a backup named `oceanx_experiments__v6_to_v7__<timestamp>.db`
   - Apply `_apply_schema_v7` in a transaction
   - Write version 7 to `schema_version`
   - Verify the backup row counts match the source
5. **Verify migration succeeded:**
   ```
   SELECT MAX(version) FROM schema_version;  -- must return 7
   PRAGMA integrity_check;  -- must return 'ok'
   SELECT COUNT(*) FROM transformation_records;  -- must equal the pre-migration count
   ```
6. **Restart the application.**

---

## Risk assessment

| Risk | Mitigation |
|---|---|
| Data loss | Automatic backup created before migration; row counts verified |
| Concurrent writes during migration | Stop application before running |
| Backup corruption | Backup verified with `PRAGMA integrity_check` and row counts |
| Migration fails halfway | Full transaction rollback; application can retry after reviewing the error |

---

## What does NOT need authorization

The worktree DB (`data/oceanx_experiments.db` in the reconciliation checkout) is
already at v7. Test suites use isolated temporary databases and are unaffected.

---

## Remaining concern

After migration the O1 bug is fixed (silent no-ops for second-tenant inserts no
longer occur). However, any `transformation_records` rows written by a second
tenant before migration may need to be re-inserted. In the current single-tenant
setup this is not a concern.
