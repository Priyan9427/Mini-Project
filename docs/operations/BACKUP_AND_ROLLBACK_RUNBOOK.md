# Backup and Rollback Runbook

**Applies to:** SQLite experiment database, artifact store, multisource catalog.

---

## 1. Backup layers

| Layer | Location | Created by | Survives container recreation |
|---|---|---|---|
| Pre-migration snapshot | `data/backups/<db stem>/<db stem>__v<src>_to_v<dst>__<UTC>.db` + `.json` sidecar | `python -m oceanx.oceanx_engine.orchestration.migrate` | **Yes** — inside the `/app/data` volume |
| Artifact store | `data/artifacts/` | experiment runner | Yes — inside the volume |
| Source cache | `data/cache/` (1,826 NetCDF files) | ingestion | Yes — inside the volume |
| Multisource catalog | `data/sources/multisource_catalog.db` | multisource service | Yes — inside the volume |

Resolution rule for the migration backup directory:

1. explicit `backup_dir` argument, else
2. `OCEANX_MIGRATION_BACKUP_DIR`, else
3. `<db parent>/backups/<db stem>` when the database's parent directory is named
   `data`, else
4. `<db parent>/migration_backups/<db stem>`.

Because the database itself lives in the persistent volume, rule 3 places backups
in that same volume (`/app/data/backups/...`) instead of the ephemeral image
layer. Docker Compose additionally pins
`OCEANX_MIGRATION_BACKUP_DIR=/app/data/backups`.

---

## 2. Verify a backup

Every snapshot is verified at creation time: schema version, per-table row
counts, file size, and SHA-256. To re-verify later:

```bash
sha256sum /app/data/backups/oceanx_experiments/oceanx_experiments__v3_to_v6__*.db
python - <<'PY'
import json, hashlib, pathlib
meta = json.loads(pathlib.Path("/app/data/backups/oceanx_experiments/<sidecar>.json").read_text())
digest = hashlib.sha256(pathlib.Path(meta["backup_path"]).read_bytes()).hexdigest()
assert digest == meta["sha256"], "backup corrupt"
print("backup verified", meta["source_schema_version"], "->", meta["target_schema_version"])
PY
```

A backup is only usable when the digest matches the sidecar and
`PRAGMA integrity_check` returns `ok` against a copy.

---

## 3. Restore / rollback procedure

1. Stop the service (scale to zero or `docker compose down`, keeping the volume).
2. Preserve the current state before restoring:

   ```bash
   cp -a /app/data/oceanx_experiments.db /app/data/oceanx_experiments.db.failed-$(date -u +%Y%m%dT%H%M%SZ)
   ```

3. Copy the chosen backup next to the live database, then replace it:

   ```bash
   cp /app/data/backups/oceanx_experiments/<backup>.db /app/data/oceanx_experiments.db
   ```

4. Remove stale `-wal` / `-shm` companions **only after** confirming the service
   is stopped. They belong to the replaced database and would otherwise replay
   against it.

   > Never delete `-wal`/`-shm` files on a running system: they contain committed
   > transactions.

5. Validate:

   ```bash
   python -m oceanx.oceanx_engine.orchestration.migrate --dry-run --json
   sqlite3 /app/data/oceanx_experiments.db "PRAGMA integrity_check; PRAGMA foreign_key_check;"
   ```

6. Start the service and confirm `/health`.

Rolling back is **schema-only**: artifacts and cached NetCDF files are immutable
by content hash and remain valid. Do not delete them.

---

## 4. Retention

- Keep every pre-migration snapshot until the next successful release has run in
  production for at least one full experiment cycle.
- Backups are never overwritten automatically; pruning is an operator decision.
- Store an off-host copy of `data/backups/` and `data/artifacts/` according to
  the institution's retention policy.

---

## 5. Failure modes

| Symptom | Cause | Action |
|---|---|---|
| `MigrationBackupError: ... cannot be created` | volume unmounted or read-only | fix mount/permissions; retry |
| `... is not writable` | probe write failed | check UID/GID ownership of `/app/data` |
| sidecar digest mismatch | truncated/corrupt snapshot | discard it; re-run migration |
| backup directory missing after container restart | pointed outside `/app/data` | set `OCEANX_MIGRATION_BACKUP_DIR=/app/data/backups` |
