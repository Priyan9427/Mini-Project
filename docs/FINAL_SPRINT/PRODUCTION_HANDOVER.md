# OceanX — Production Operator Handover

- **Release baseline commit:** `349ebd9`
- **Branch:** `reconcile/local-improvements`
- **Prepared:** 2026-12-19
- **Software release assessment:** GO
- **Production go-live assessment:** CONDITIONAL GO — pending three operator steps (§3–§5)
- **Scientific governance:** `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0` — unchanged

---

## 1. Release summary

The OceanX platform software is verified and ready for production deployment. No software-level blockers exist. The three remaining items are operational prerequisites that require owner/operator authorization and secret management — not code changes.

| Item | Status |
|---|---|
| Software release assessment | **GO** |
| Production go-live | **CONDITIONAL GO** |
| All automated tests | Passing (see §8) |
| Scientific governance | Verified unchanged |
| Security hardening | 14/14 security tests passed |
| Production fail-closed behavior | Verified |
| Secret exposure in codebase | None found |

---

## 2. Database migration — COMPLETED ✓

**Executed 2026-12-19T11:54Z** with project-owner authorization.

| Verification check | Result |
|---|---|
| Schema version after migration | **v7** |
| Backup file | `oceanx_experiments__v6_to_v7__20261219T115401963786Z__pid28620__792950b76f59.db` |
| Backup SHA-256 | `7f55ca65ca54aa38fa99199640f350441ea0e50f5e13aea3702b765a6ccdc995` |
| Post-migration integrity | `ok` |
| FK violations | 0 |
| Experiments preserved | 286 |
| Transformation records | 0 (single-tenant) |
| App smoke test | Health 200, auth 401/200, schema_version 7, UNSUPPORTED endpoints correct |

The backup is at `C:\Users\admin\Desktop\Mini-Project\data\backups\oceanx_experiments\`. Do not delete it until the deployment is confirmed stable.

---

### Original migration reference (Step 1 of 3 — now complete)

### Pre-migration state

| Item | Verified value |
|---|---|
| Production database path | `C:\Users\admin\Desktop\Mini-Project\data\oceanx_experiments.db` |
| Current schema version | **6** |
| Required schema version | **7** (`persistence.py:325: SCHEMA_VERSION = 7`) |
| Integrity check | `ok` |
| Foreign-key violations | 0 |
| `experiments` rows | 286 |
| `transformation_records` rows | 0 (no multi-tenant usage; O1 bug never triggered) |
| Automated backup destination | `C:\Users\admin\Desktop\Mini-Project\data\backups\oceanx_experiments\` |

The dry-run (`--dry-run --json`) confirms `would_migrate: true` and `ok: true`.

### What v7 changes

Schema v7 re-keys `transformation_records` on `(tenant_id, transformation_id)` instead of `transformation_id` alone. This fixes the multi-tenant O1 provenance bug. All 286 existing experiment rows are preserved; no data is modified.

### Pre-migration checklist (operator)

```
[ ] Application is stopped or offline
[ ] Fresh filesystem backup of the database exists (the CLI creates one automatically)
[ ] Current schema confirmed: SELECT MAX(version) FROM schema_version;  → must return 6
[ ] Disk space available in backup directory (database is ~15 MB; backup is a full copy)
```

### Migration command

```powershell
python -m oceanx.oceanx_engine.orchestration.migrate `
    --db-path "C:\Users\admin\Desktop\Mini-Project\data\oceanx_experiments.db"
```

The CLI will automatically:
1. Create a time-stamped backup named `oceanx_experiments__v6_to_v7__<timestamp>.db`
2. Apply `_apply_schema_v7` in a single atomic transaction
3. Write version 7 to `schema_version`
4. Verify backup row counts match the source

### Post-migration verification

```sql
-- Connect read-only after migration
SELECT MAX(version) FROM schema_version;        -- must return 7
PRAGMA integrity_check;                          -- must return 'ok'
SELECT COUNT(*) FROM transformation_records;     -- must equal 0 (no change)
SELECT COUNT(*) FROM experiments;               -- must equal 286 (no change)
```

Alternatively run the CLI with `--dry-run` after migration — it should report `would_migrate: false` and `ok: true`.

### Rollback procedure

If migration fails (transaction rolls back automatically) or the application does not start correctly:

1. Stop the application.
2. Locate the automatic backup: `C:\Users\admin\Desktop\Mini-Project\data\backups\oceanx_experiments\oceanx_experiments__v6_to_v7__*.db`
3. Copy the backup file back over the production database: `copy <backup_path> oceanx_experiments.db`
4. Verify: `SELECT MAX(version) FROM schema_version;` → must return 6
5. Restart the application against the restored v6 database.

The backup is a full SQLite copy. Recovery is deterministic and reversible.

### Failure handling

If the CLI reports an error during migration:
- The transaction is rolled back automatically — no partial migration occurs.
- Do not attempt manual table modifications.
- Restore from backup if the database is in an unexpected state.
- Record the full error output before any further action.

---

## 3. CORS configuration — Step 2 of 3 (operator action required)

### Problem

Without `OCEANX_CORS_ORIGINS`, the application uses development CORS origins (`http://localhost:5173`, `http://localhost:5174`) in production. API calls from the production frontend will be blocked.

### Configuration

Set the environment variable before starting the application or container:

```bash
export OCEANX_CORS_ORIGINS="https://<your-production-domain>"
```

Or in `docker-compose.yml` (or via your secret management system):
```yaml
environment:
  - OCEANX_CORS_ORIGINS=https://<your-production-domain>
```

### Rules

- Must be the exact origin of the production SPA (scheme + hostname + port if non-standard).
- Multiple origins: comma-separated, e.g. `https://app.example.com,https://www.example.com`.
- Wildcards (`*`) are **explicitly rejected** by the application.
- Dev origins must not appear in production settings.

### Verification (after deployment)

Send a CORS preflight from the production origin and confirm `Access-Control-Allow-Origin` matches:

```bash
curl -v -X OPTIONS https://<api-host>/api/v1/health \
  -H "Origin: https://<your-production-domain>" \
  -H "Access-Control-Request-Method: GET"
```

Expected: `Access-Control-Allow-Origin: https://<your-production-domain>` in the response headers.

---

## 4. API key configuration — Step 3 of 3 (operator action required)

### Problem

The application raises `RuntimeError: "API startup blocked: OCEANX_API_KEYS must be configured in production"` and refuses to start without API keys. This is correct fail-closed behavior.

### Configuration format

`OCEANX_API_KEYS` is a JSON string. Each entry requires `api_key`, `tenant_id`, and `username`. Example structure (use your own values):

```json
[
  {
    "api_key": "<unique-secret-key>",
    "tenant_id": "<tenant-id>",
    "username": "<username>",
    "role": "researcher"
  }
]
```

**Security requirements:**
- Keys must be cryptographically random, minimum 32 characters.
- Never commit keys to version control.
- Never print keys in logs.
- Use your organization's approved secret management system.
- The application hashes keys internally; raw keys are not persisted.

### Verification (without exposing secrets)

```bash
# Confirm startup succeeds
curl https://<api-host>/api/v1/health
# Expected: {"status": "healthy", "version": "0.5.0", ...}

# Confirm auth enforcement (unauthenticated)
curl https://<api-host>/api/v1/dataset/info
# Expected: HTTP 401

# Confirm auth works (authenticated)
curl https://<api-host>/api/v1/dataset/info \
  -H "X-API-Key: <your-configured-key>" \
  -H "X-Tenant-ID: <your-tenant-id>"
# Expected: HTTP 200
```

### Known development keys — blocked in production

The following keys are on the production blocklist and will be rejected even if supplied:
- `key-tenant-alpha`
- `key-tenant-beta`
- `key-tenant-auditor`
- `key-revoked-sample`
- `dev-key-replace-me`

---

## 5. Deployment verification checklist

After completing steps 1–3, run this checklist before serving traffic:

```
[ ] DB migration complete: SELECT MAX(version) FROM schema_version → 7
[ ] Application starts without RuntimeError
[ ] GET /api/v1/health → 200 {"status": "healthy", "version": "0.5.0"}
[ ] GET /api/v1/dataset/info (no key) → 401
[ ] GET /api/v1/dataset/info (valid key) → 200
[ ] CORS preflight from production origin → Access-Control-Allow-Origin matches
[ ] GET /api/v1/sources/composition/status → 200, status contains "UNSUPPORTED_INSUFFICIENT_DATA"
[ ] GET /api/v1/sources/depth/feasibility → 200, verdicts contain "UNSUPPORTED_"
[ ] Dev key (key-tenant-alpha) → 401
[ ] Interactive docs (/docs) → 404 (disabled in production)
[ ] (Optional) Run artifact repair: scripts/repair_orphaned_artifacts.py --dry-run
```

---

## 6. Test evidence (at release baseline `349ebd9`)

| Suite | Result | Conditions |
|---|---|---|
| Frontend (vitest, 18 files) | **201/201 passed** | Final freeze run: independent, no backend concurrency, `testTimeout: 10000`, jsdom avg 8.8 s/env |
| Backend analysis (~380 tests) | All passed | Isolated batch |
| Backend security + API | All passed, 4 expected symlink skips | Isolated batch |
| Backend benchmarks (24 tests) | 24/24 passed | Isolated batch |
| Backend adversarial security (17 tests) | 17/17 passed | Isolated batch |
| Backend taxonomy + phase3 (75 tests) | 75/75 passed | Isolated batch |
| Production fail-closed | **PASS** | `scratch/production_fail_closed_check.py` |
| Security hardening (14 tests) | **14/14 passed** | `tests/security/test_production_hardening.py` |
| Genuine NOAA tests | 17/17 (prior record) | Opt-in, not re-run this session |

**CPU-load-sensitive tests** (pass in isolation, may fail when two heavy test suites run concurrently):
- `test_explicit_synthetic_execution` (30 s timeout for experiment completion)
- `test_backend_completion.py` (two cases with async polling timeouts)
- `test_def028_manifest_compatibility.py` (three cases with async replay polling)

These are not code defects; they pass on a lightly loaded machine.

---

## 7. Known non-blocking limitations

| # | Limitation | Reference |
|---|---|---|
| 1 | `depth_regime` is PARTIALLY_IMPLEMENTED — no cross-depth inference | `KNOWN_LIMITATIONS.md §3.1` |
| 2 | `source_composition` is PARTIALLY_IMPLEMENTED — no end-to-end comparison | `KNOWN_LIMITATIONS.md §3.1` |
| 3 | UNSTABLE labels for subdomain comparisons may have elevated false-positive rate | `KNOWN_LIMITATIONS.md §3.13` |
| 4 | Weekly/monthly comparisons always INCONCLUSIVE with 5-year data | `KNOWN_LIMITATIONS.md §3.2` |
| 5 | Equivalence margin ±0.010 °C/yr is exploratory | `KNOWN_LIMITATIONS.md §3.11` |
| 6 | Nominal 95% intervals for Model B cover 37–85% in simulation | `KNOWN_LIMITATIONS.md §3.12` |
| 7 | Docker not tested on authoring host | CI-covered |
| 8 | O12: MultisourceView catalog auth inconsistency | Fixed in `9185ecc` |

---

## 8. Explicit owner/operator responsibilities

| Responsibility | Owner |
|---|---|
| Authorize and execute DB migration (v6→v7) | **Project owner** |
| Supply `OCEANX_CORS_ORIGINS` (production SPA origin) | **Operator / DevOps** |
| Supply `OCEANX_API_KEYS` via approved secret management | **Operator / DevOps** |
| Run post-deployment verification checklist (§5) | **Operator** |
| Decide whether to push branch to `origin/main` | **Project owner** |
| Decide whether to open a pull request | **Project owner** |
| Authorize artifact repair (`repair_orphaned_artifacts.py --apply`) if needed | **Project owner** |

---

## 9. Git delivery — COMPLETED ✓

**Branch:** `reconcile/local-improvements`  
**Current HEAD:** `81c7443`+ (commits added during execution)  
**Branch pushed:** ✓ to `origin/reconcile/local-improvements`  
**Pull request:** ✓ **https://github.com/Priyan9427/Mini-Project/pull/1**

The PR targets `main` and covers the complete engineering history from initial public release through audit, reconciliation, and production verification. No secrets were committed; no history was rewritten.

---

## 10. Quick reference

```
Release commit:    349ebd9
Migration target:  v6 → v7
Migration command: python -m oceanx.oceanx_engine.orchestration.migrate --db-path <db_path>
Migration plan:    docs/FINAL_SPRINT/PROD_DB_MIGRATION_PLAN.md
Health endpoint:   GET /api/v1/health
Auth test:         GET /api/v1/dataset/info (no key → 401, valid key → 200)
Governance:        INCONCLUSIVE · CALIBRATION_NOT_ACCEPTED · SCIENTIFICALLY_VALIDATED=0
RSI:               0.5995581764290283 provisional · 0.5959143907173985 withdrawn
Model default:     model_a
```
