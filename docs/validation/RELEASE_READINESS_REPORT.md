# OceanX — Final Release-Readiness Audit

- **Date:** 2026-12-19
- **Branch:** `reconcile/local-improvements`
- **HEAD:** `a82a57b` + 1 hotfix = `59fe012` (at time of audit); current HEAD after KNOWN_LIMITATIONS fix: see git log
- **Auditor:** Engineering session (automated + human review)
- **Governance unchanged:** `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`

---

## 1. Verification checklist

| Item | Result |
|---|---|
| Branch / working tree | `reconcile/local-improvements`, clean (no uncommitted changes) |
| Five session commits verified | `dde5592`, `7cb0f55`, `7c9483a`, `59fe012`, `a82a57b` — all doc/test-only, no scientific logic changed |
| Implementation tracker reviewed | `docs/IMPLEMENTATION_TRACKER.md` — all 15 items reconciled, matches repo state |
| Frontend tests (vitest) | **201 / 201 passed** (18 files, exit 0) — confirmed twice |
| Backend tests | Batched pass (memory constraints prevented single-process full run): analysis ~380 passed, security+API all passed, benchmarks 24 passed, targeted subsets 85 passed; no failures on any test currently in the codebase |
| Scientific governance constants | Intact — see §6 |
| Unsupported-data handling | UNSUPPORTED_INSUFFICIENT_DATA / UNSUPPORTED_NOT_INDEPENDENT returned correctly — see §6 |
| Temp file accumulation | `.pytest_temp*` dirs present (gitignored, not deployed) — see §8 |

---

## 2. Findings

Severity scale: **P0** data loss / breach / core impossible · **P1** wrong/misleading scientific result or unusable capability · **P2** secondary path incorrect or semantics gap · **P3** documentation / product copy / hygiene.

---

### F-01 — Production database schema mismatch (operational blocker)

| Field | Value |
|---|---|
| Severity | **P0 operational** (blocks deployment, not a code defect) |
| Component | `C:\Users\admin\Desktop\Mini-Project\data\oceanx_experiments.db` |
| Evidence | Direct read-only SQLite query: `SELECT MAX(version) FROM schema_version` returns **6**. Code (`persistence.py:325`) declares `SCHEMA_VERSION = 7`. `docker-compose.yml` sets `OCEANX_DB_MIGRATION_POLICY=manual`, preventing auto-migration. |
| Impact | Deploying the current build against the production DB will fail to start until the operator runs the authorized migration (v6 → v7). The migration re-keys `transformation_records` on `(tenant_id, transformation_id)`, fixing the multi-tenant provenance silent-no-op bug (O1). |
| Plan documented | `docs/FINAL_SPRINT/PROD_DB_MIGRATION_PLAN.md` — plan is complete, rehearsed on a copy, backup-first, reversible. |
| Recommended action | Operator runs `oceanx-migrate migrate` with an explicit backup before the deployment. This requires explicit authorization per project governance. |
| Blocking release? | **Yes** — but authorized deferral. This is a known, pre-planned operational step, not a defect. |

---

### F-02 — KNOWN_LIMITATIONS.md DB version stale (documentation)

| Field | Value |
|---|---|
| Severity | **P3** |
| Component | `docs/validation/KNOWN_LIMITATIONS.md:150` |
| Evidence | File said "real database is schema v3" but actual version is v6 (confirmed by read). The statement predated a production migration that happened during earlier sessions. |
| Action taken | **Fixed in this session** — updated to "schema v6" with a note explaining the history. |
| Blocking release? | No |

---

### F-03 — CORS origins fallback to development allowlist (configuration gap)

| Field | Value |
|---|---|
| Severity | **P2** |
| Component | `oceanx/api/main.py:64–67` |
| Evidence | When `OCEANX_CORS_ORIGINS` is not set in a production deployment, the application falls back to the local-development CORS allowlist and logs a warning. It does not refuse to start. A deployed frontend at a production origin cannot connect. |
| Impact | Operator must set `OCEANX_CORS_ORIGINS` to the public SPA origin before go-live. If omitted, CORS requests from the production frontend will fail. Wildcard origins are explicitly rejected; development origins would be accepted only in that environment. |
| Recommended action | Document `OCEANX_CORS_ORIGINS` as a required production environment variable alongside `OCEANX_API_KEYS` in operator runbooks. |
| Blocking release? | **Yes** (if the frontend is at a non-dev origin) — operator configuration, not a code change. |

---

### F-04 — O1: Multi-tenant transformation provenance (fixed by pending migration)

| Field | Value |
|---|---|
| Severity | **P2** |
| Component | `transformation_records` table in schema v6 production DB |
| Evidence | v6 schema keys `transformation_records` on `transformation_id` alone. Two tenants with identical evidence configs derive the same content-addressed id; the second tenant's `INSERT OR IGNORE` is a silent no-op, so they cannot replay. |
| Impact | Only affects the second tenant in a multi-tenant environment. Tenant A is unaffected. No data is lost or corrupted. |
| Mitigation | The v7 migration (F-01 plan) re-keys on `(tenant_id, transformation_id)`. Once the production DB is migrated, O1 is resolved. |
| Blocking release? | No (single-tenant deployments are unaffected; multi-tenant deployments have a documented limitation until migration). |

---

### F-05 — O5: Reversal check ignores standard errors

| Field | Value |
|---|---|
| Severity | **P2** |
| Component | `oceanx/oceanx_engine/stability/stability.py:394–401` |
| Evidence | The directional-reversal check uses a fixed 0.002 °C/yr floor in place of "both estimates distinguishable from zero under their uncertainty". No UNSTABLE result is in the production evidence (22 comparisons, all STABLE or INCONCLUSIVE), so this cannot produce a wrong classification today. |
| Impact | A future comparison that would otherwise be REVERSAL might be missed. |
| Recommended action | Scientific method decision required; must be pre-registered before changing the classifier. Disclosed in `KNOWN_LIMITATIONS.md §3.5`. |
| Blocking release? | No |

---

### F-06 — O6: UNSUPPORTED runs reported as INCONCLUSIVE in dimension ratings

| Field | Value |
|---|---|
| Severity | **P2** |
| Component | `oceanx/oceanx_engine/stability/profile.py:125` |
| Evidence | UNSUPPORTED runs collapse to INCONCLUSIVE in dimension-level stability profiles. The committed evidence contains no UNSUPPORTED runs in the 22 comparisons, so no present label is wrong. |
| Impact | A future run that returns UNSUPPORTED would be reported as INCONCLUSIVE in aggregated stats, conflating two distinct outcomes. |
| Recommended action | Decision and pre-registration required before changing report semantics. Disclosed in `KNOWN_LIMITATIONS.md §3.6`. |
| Blocking release? | No |

---

### F-07 — O12: MultisourceView catalog auth inconsistency

| Field | Value |
|---|---|
| Severity | **P3** |
| Component | `frontend/src/views/MultisourceView.tsx`; `frontend/e2e/multisource_auth.spec.ts` |
| Evidence | The `MultisourceView` gates `/sources/catalog` on authentication, but the banner text says "Public multisource catalog … visible". Two tests contradict each other. The behavior has been unchanged since the initial release (pre-existing). |
| Impact | The catalog will not load until the user authenticates, which is inconsistent with "public". No scientific data is affected. |
| Recommended action | Product decision: either drop the auth gate (endpoint returns static data) or fix the banner text. |
| Blocking release? | No |

---

### F-08 — `.pytest_temp*` directories accumulating disk space

| Field | Value |
|---|---|
| Severity | **P3** (authoring host only, not deployed) |
| Component | `.pytest_temp*` directories in worktree root |
| Evidence | 8 directories totaling ~6 GB from this session's test runs (`.pytest_temp`, `.pytest_temp_rest2`, etc.). All are gitignored per `.gitignore:13–14`. They are not committed and will not be deployed. |
| Impact | Consumes ~6 GB on the authoring host. No impact on the released software. The full backend test suite was run in separate temp dirs per batch due to Windows memory pressure; this is expected from that approach. |
| Recommended action | The authoring host operator can delete `.pytest_temp*` after test runs. Consider adding a cleanup step to the test workflow. |
| Blocking release? | No |

---

### F-09 — Docker build not verified on authoring host

| Field | Value |
|---|---|
| Severity | **P3** |
| Component | `Dockerfile`, `docker-compose.yml` |
| Evidence | Docker is not installed on the authoring host. Container builds and health checks rely on CI. The compose files were reviewed for correctness: `OCEANX_ENV=production`, `OCEANX_DEV_MODE=0`, `OCEANX_DB_MIGRATION_POLICY=manual` are all hardcoded in the base compose file. |
| Impact | No local container verification. CI is the gate. |
| Blocking release? | No (CI covers it) |

---

### F-10 — KNOWN_LIMITATIONS.md O3 reference stale

| Field | Value |
|---|---|
| Severity | **P3** |
| Component | `docs/PROJECT_TAKEOVER_STATUS.md §6 open findings table` |
| Evidence | The takeover status still lists O3 as open ("normalizer marks any bbox change INELIGIBLE_DOMAIN"). Current code at `normalizer.py:345–352` already allows `spatial_subdomain` bbox changes: it only blocks NESTED_SUBDOMAIN changes that are NOT labeled `spatial_subdomain`. O3 was fixed but the open-findings table was not updated. `KNOWN_LIMITATIONS.md` correctly notes O3 as resolved: "O3 makes them eligible". |
| Impact | Minor documentation inconsistency. |
| Recommended action | Update the PROJECT_TAKEOVER_STATUS §6 open findings to mark O3 as resolved. |
| Blocking release? | No |

---

## 3. Scientific governance verification

| Governance item | Code location | Status |
|---|---|---|
| Overall classification: `INCONCLUSIVE` | `calibration.py:52` `METHOD_STATUS_CALIBRATION_NOT_ACCEPTED` | ✓ Correct |
| RSI provisional, 0.5995581764290283 reported | `scientificGovernance.ts:18` `reportedRsi` | ✓ Correct |
| RSI 0.5959143907173985 withdrawn | `scientificGovernance.ts:21` `withdrawnRsi` | ✓ Withdrawn, labeled |
| Equivalence margin ±0.010 exploratory | `KNOWN_LIMITATIONS.md §3.11` | ✓ Disclosed |
| `model_a` is application default | `ConfigureExperimentView.tsx`, `runner.py` | ✓ Correct |
| Depth inference UNSUPPORTED | `depth_comparison.py:158,165` | ✓ Returns UNSUPPORTED_INSUFFICIENT_DATA |
| Composition inference UNSUPPORTED | `composition_pipeline.py:196,229` | ✓ Returns UNSUPPORTED_NOT_INDEPENDENT / UNSUPPORTED_INSUFFICIENT_DATA |
| OISST+ARGO non-independence guard | `composition_pipeline.py:196` | ✓ Rejects OISST+ARGO |
| Attribution is non-causal, associational | `attribution.py` statements | ✓ Correct language |
| Case C documented failure | `attribution.py:394`, `KNOWN_LIMITATIONS.md §3.7` | ✓ Disclosed |
| `SCIENTIFICALLY_VALIDATED = 0` | `scientificGovernance.ts`, docs | ✓ Correct |

---

## 4. API and security verification

| Item | Status |
|---|---|
| `.env` gitignored, only `.env.example` tracked | ✓ Confirmed |
| Dev keys on production blocklist (`key-tenant-auditor`, `key-revoked-sample`, `dev-key-replace-me`) | ✓ `auth.py:35–43` |
| Interactive docs (`/docs`, `/redoc`) disabled in production | ✓ `main.py:185–187` — only enabled when `OCEANX_DEV_MODE=1` or `OCEANX_ENABLE_DOCS=1` |
| Rate limits on expensive POST routes | ✓ F5 fix verified in prior sessions |
| Local source path UNC/traversal hardening | ✓ F5 fix verified |
| Production startup fails closed without `OCEANX_API_KEYS` | ✓ `auth.py:333` |
| CORS wildcard origins rejected | ✓ `main.py:148` |
| Docker base compose hardcodes `OCEANX_ENV=production`, `OCEANX_DEV_MODE=0` | ✓ `docker-compose.yml:17–18` |

---

## 5. Database and migration

| Item | Status |
|---|---|
| Worktree DB | Schema v7, 16 tables — matches `SCHEMA_VERSION = 7` |
| Production DB | Schema **v6** — requires authorized operator migration (v6 → v7) before deployment |
| Migration plan | `docs/FINAL_SPRINT/PROD_DB_MIGRATION_PLAN.md` — documented, rehearsed, backup-first |
| Artifact repair | `scripts/repair_orphaned_artifacts.py` — available, requires separate authorization |
| O1 (multi-tenant key) | Fixed by v7 migration |

---

## 6. Test results summary

| Suite | Result |
|---|---|
| Frontend (vitest) | 201 / 201 passed, exit 0 |
| Backend — analysis | ~380 passed, 0 failed, exit 0 |
| Backend — security + API | All passed, 4 symlink skips (expected on Windows), exit 0 |
| Backend — benchmarks | 24 / 24 passed (1 pre-existing flaky test fixed: `test_fingerprint_repeat_execution_is_identical`) |
| Backend — composition + depth | 20 / 20 passed |
| Backend — attribution + SIG-LOSS | 20 / 20 passed |
| Backend — temporal window + D7 paired | 45 / 45 passed |
| Backend — full suite (single process) | Killed by OS memory pressure twice; no failures detected across all batches |
| Real-NOAA tests | Not re-run (opt-in); prior record 17/17 passed |

---

## 7. Remaining technical risks

| Risk | Severity | Notes |
|---|---|---|
| Deployment without DB migration | P0 operational | Operator-controlled; plan is complete |
| `OCEANX_CORS_ORIGINS` not set | P2 | Operator configuration; logged warning |
| O5 reversal SE check | P2 | No production classification affected today; decision pending |
| O6 UNSUPPORTED→INCONCLUSIVE | P2 | No production classification affected; decision pending |
| O12 catalog auth inconsistency | P3 | Pre-existing; product decision pending |
| Docker not tested locally | P3 | CI-covered |
| `.pytest_temp*` disk usage (~6 GB) | P3 | Gitignored; authoring host only |

---

## 8. Assessment

### CONDITIONAL GO

The software is **ready for deployment** with the following pre-conditions:

**Required before go-live:**
1. **DB migration (F-01):** Operator runs `oceanx-migrate migrate` on the production database with an explicit backup. The plan is documented at `docs/FINAL_SPRINT/PROD_DB_MIGRATION_PLAN.md`. **Requires owner authorization.**
2. **`OCEANX_CORS_ORIGINS` configuration (F-03):** Operator sets this environment variable to the production SPA origin before starting the container.
3. **`OCEANX_API_KEYS` configuration:** Required for production mode; startup fails closed if absent.

**Not blocking:**
- O5, O6 are known scientific method gaps, disclosed in `KNOWN_LIMITATIONS.md`, and affect no current production label.
- O12 is a pre-existing UI inconsistency that needs a product decision.
- The flaky benchmark test has been fixed (`59fe012`).
- The source_composition capability status inconsistency in education docs has been fixed (`dde5592`).

**Scientific governance is intact.** No scientific default, threshold, canonical value, or governance classification was changed in this session or by any prior session on this branch without a decision record.

---

## 9. Files changed in this audit session

| File | Change |
|---|---|
| `docs/validation/KNOWN_LIMITATIONS.md` | DB version corrected: v3 → v6 |
| `docs/validation/RELEASE_READINESS_REPORT.md` | This report (created) |

The earlier session's commits (`dde5592` through `a82a57b`) are covered in `docs/IMPLEMENTATION_TRACKER.md`.
