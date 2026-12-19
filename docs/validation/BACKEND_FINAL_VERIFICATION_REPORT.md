# OceanX Backend Final Verification Report

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

| Field | Value |
|---|---|
| Document ID | `DOC-BACKEND-FINAL-VERIFICATION` |
| Date | 2026-12-11 |
| Branch | `reconcile/local-improvements` |
| Base commit at start | `2e92e0d3e3f0245b9b7abda62c1c20a5a940057a` |
| Code-correction commit | `d106f6c46c6a7945db200a5be62df3166430f075` |
| Release verdict | **READY WITH DOCUMENTED LIMITATIONS** |
| Open P0/P1 defects | **None** |
| Scientific governance | **Unchanged** — `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, provisional RSI |

**Evidence labels used in this report**

- `VERIFIED BY TEST` — asserted by an executed test whose log is referenced.
- `VERIFIED IN CODE` — confirmed by reading the implementation in this worktree.
- `INFERRED` — logically derived from verified evidence, not directly asserted.
- `REPORTED BUT NOT INDEPENDENTLY VERIFIED` — carried from prior evidence without a new run.
- `UNVERIFIED` — no execution evidence exists on this host.

Status vocabulary: `PASS`, `FAIL`, `BLOCKED`, `NOT RUN`, `UNVERIFIED`.

---

## 1. Executive verdict and release decision

**Status: PASS (release gate) — READY WITH DOCUMENTED LIMITATIONS.**

1. The complete non-NOAA backend suite was rerun after the code correction:
   **1,340 passed, 4 skipped, 0 failed, exit code 0, 1,969.3 s**
   (`scratch/final_audit/backend_full_postfix_20261211.txt`).
2. The authoritative real-NOAA suite was rerun after the correction:
   **17 passed, 0 failed, exit code 0, 611.6 s**
   (`scratch/final_audit/noaa_real_data_postfix_20261211.txt`).
3. One genuine latent defect class was discovered and remediated in this
   verification: four tenant-scoped persistence upserts could overwrite another
   tenant's row when a globally unique identifier collided. The paths
   (`controlled_investigations`, `controlled_investigation_runs`,
   `replay_verifications`, `experiment_evidence_links`) now fail closed with
   `PermissionError`, with four database-level regression tests. See section 6.
4. No open P0/P1 defect remains. The defect was P1-severity data integrity, but
   it was latent: the public API generates these identifiers server-side, so it
   was not reachable through the current HTTP surface. It is recorded here rather
   than being used to downgrade the prior release verdict.
5. Scientific values, thresholds, and governance status were not changed. The
   canonical RSI remains provisional and non-reproducible as previously
   documented.
6. Docker/Compose runtime verification remains `BLOCKED` on this host because
   Docker is not installed; this is a pre-existing, documented limitation, not a
   new regression.

---

## 2. Scope, constraints, and environment

**Status: PASS.**

The verification was constrained as follows and every constraint was honored:

| Constraint | Handling |
|---|---|
| Work only in the reconciliation worktree | All commands ran in `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Do not push | No push, force-push, merge, or history rewrite performed |
| Do not reset/revert/discard work | No `reset --hard`, `clean -fd`, or checkout discard used |
| Do not edit the original checkout | Original tree read only for hash comparison |
| Do not modify the real experiment database | Real DB SHA-256 and byte size unchanged before/after (section 17) |
| Never run artifact repair `--apply` against real data | No repair `--apply` executed |
| Write tests only against scratch databases | New tests use `tmp_path`; probes use `scratch/final_audit/tmp_tenant_probe` |
| Do not weaken/delete tests | No test assertion removed or relaxed; one new suite added |
| Do not alter scientific values to pass tests | No scientific constant, threshold, or outcome changed |
| No background subagents | None started |
| No duplicate full-suite processes | Suites were run sequentially; concurrency was checked before each full run |

| Environment item | Value |
|---|---|
| OS | Windows 11 (AMD64) |
| Python | 3.13.12 |
| pytest | 9.2.0 |
| Interpreter | `C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe` |
| Import resolution | `oceanx` resolved to the reconciliation worktree, not the original checkout |
| Test configuration | `pyproject.toml`: `testpaths=["tests"]`, `addopts='-ra -q --strict-markers --basetemp=.pytest_temp -m "not real_noaa"'` |

---

## 3. Authoritative backend suite execution

**Status: PASS.**

Exact command (run from the worktree root):

```powershell
C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe -m pytest tests/ -q
```

The command is the authoritative non-NOAA backend suite. Because `addopts`
already supplies `-q`, pytest suppresses the final `N passed` summary; counts
below were derived mechanically from the 19 progress lines (each line is 72 test
tokens) plus the explicit skip lines, and cross-checked against
`--collect-only` (`1,344/1,361 collected, 17 deselected`).

| Run | Passed | Skipped | Failed | Selected | Deselected | Exit | Duration | Log |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Before correction (baseline) | 1,336 | 4 | 0 | 1,340 | 17 | 0 | 1,960.6 s | `scratch/final_audit/backend_full_complete_20261211.txt` |
| After correction (authoritative) | 1,340 | 4 | 0 | 1,344 | 17 | 0 | 1,969.3 s | `scratch/final_audit/backend_full_postfix_20261211.txt` |

The +4 passed tests are exactly the four new tenant-upsert regression tests. No
test failed, errored, or xfailed in either run. The four skips are explicit
environment skips (section 16), not silent omissions.

A focused rerun of the two most affected packages after the correction also
passed:

```powershell
pytest tests/security tests/orchestration -q
```

| Passed | Skipped | Failed | Exit | Duration | Log |
|---:|---:|---:|---:|---:|---|
| 345 | 2 | 0 | 0 | 526.1 s | `scratch/final_audit/backend_targeted_security_orchestration_postfix_20261211.txt` |

`VERIFIED BY TEST`.

---

## 4. Failure investigation and flake disposition

**Status: PASS, with one documented timing flake in a supplemental run.**

### 4.1 Interrupted prior rerun

An earlier full-suite attempt was interrupted at 48%. It is not counted as a
failure or a pass. The complete rerun in section 3 replaced it; no partial result
is used as evidence.

### 4.2 Supplemental scientific run timing flake

A supplemental run of `tests/analysis tests/benchmarks` (not the authoritative
suite) produced one failure:

- Test: `tests/benchmarks/test_scientific_regression_matrix.py::test_tier1_benchmarks_pass[T1-PMBB-SEED-DETERMINISM]`
- Run: 404 passed, 1 failed, 0 skipped, exit 1, 1,883.1 s
  (`scratch/final_audit/backend_scientific_postfix_20261211.txt`).
- Failure detail: all scientific validation criteria passed; the failure was
  only the benchmark's runtime-budget criterion — `30.821744 s` against a
  `30.0 s` budget.
- Isolated rerun of the exact node: **1 passed, exit 0**
  (`scratch/final_audit/backend_benchmark_flake_recheck_20261211.txt`).
- The same test passed inside both authoritative full-suite runs (pre- and
  post-correction).

**Disposition:** host-load timing variance, not a product defect and not a
scientific failure. The runtime budget was not weakened or removed. The residual
fact is recorded: this machine cannot guarantee the 30.0 s budget under all load
conditions. `VERIFIED BY TEST` for the scientific criteria; the runtime-budget
criterion is `UNVERIFIED` as a stable environmental property.

No other failure occurred in any authoritative run.

---

## 5. Transactions, rollback, and terminal-state atomicity

**Status: PASS.**

`VERIFIED IN CODE`:

- `ExperimentDatabase` uses SQLite WAL with `_AutoClosingConnection`, which
  commits on clean exit and rolls back on exception.
- Write-critical transitions use `BEGIN IMMEDIATE`: experiment claim, terminal
  failure, controlled-investigation save/status/replay, and replay persistence.
- `record_terminal_failure` marks a non-terminal experiment `FAILED` and appends
  the lifecycle event in one transaction, so pollers never observe `FAILED`
  without its transition record.
- `claim_experiment_for_execution` serializes claims with `BEGIN IMMEDIATE`, and
  all new fail-closed guards call `rollback()` before raising.
- Replay persistence keeps its status-transition guard: terminal states cannot be
  silently reopened, and legitimate no-op transitions remain non-raising
  (section 6 explains the tenant-specific extension).

`VERIFIED BY TEST`:

- `tests/test_audit_remediation_regressions.py::test_persistence_terminal_and_replay_guards`
- `tests/orchestration/test_migration_v3_to_v6.py::test_failed_migration_rolls_back_pending_transaction_and_keeps_fixture`
- Replay cancellation/persistence tests in `tests/orchestration/` and `tests/api/`
- All passed in the post-correction full suite.

---

## 6. Tenant isolation and the cross-tenant overwrite defect

**Status: PASS after remediation. One latent P1-class defect found and fixed.**

### 6.1 Defect description

Four `INSERT ... ON CONFLICT ... DO UPDATE` statements used conflict keys that
are globally unique but lacked an ownership predicate on the update branch. If a
row with the same key already existed under another tenant, the update branch
mutated the other tenant's row. Read paths are tenant-filtered, so the original
owner would then read the attacker's state under its own identity.

| Path | Conflict key | Observed pre-fix mutation |
|---|---|---|
| `save_controlled_investigation` | `investigation_id` | Alpha status `QUEUED → RUNNING`; beta row never created |
| `save_controlled_investigation_run` | `(investigation_id, rep_id, config_id)` | Alpha `run_a/SUCCESS` replaced by `run_b/ANALYSIS_FAILURE` |
| `save_replay_verification` | `replay_id` | Alpha `RUNNING` replaced by `VERIFIED` with beta details |
| `link_experiment_evidence_config` | `(experiment_id, rep_id)` | Alpha link `cfg_alpha` re-pointed to `cfg_beta` |

Pre-fix reproduction: `scratch/final_audit/probe_tenant_upsert.py` exited 1 with
all four overwrite confirmations. Post-fix the same probe exits 0 with all four
attempts rejected (`scratch/final_audit/probe_tenant_upsert_after_fix.txt`):

```text
beta save raised: PermissionError Controlled investigation 'inv_shared' belongs to a different tenant
beta run save raised: PermissionError Controlled investigation run for 'inv_shared' belongs to a different tenant
beta replay save raised: PermissionError Replay verification 'rep_shared' belongs to a different tenant
beta evidence link save raised: PermissionError Evidence link for experiment 'exp_shared' rep 'REP_1' belongs to a different tenant
alpha after: QUEUED Inv inv_shared
alpha runs after beta attempt: [('run_a', 'tenant_alpha', 'SUCCESS')]
alpha replay after beta attempt: RUNNING {"status": "RUNNING", "owner": "tenant_alpha"}
alpha evidence links after beta attempt: [('tenant_alpha', 'cfg_alpha')]
```

### 6.2 Remediation

Commit `d106f6c46c6a7945db200a5be62df3166430f075`:

- Adds `WHERE <table>.tenant_id = excluded.tenant_id` to each update branch.
- Checks `cursor.rowcount == 0` and fails closed with `PermissionError` after
  rollback.
- For `save_replay_verification`, a zero rowcount is only treated as a security
  violation when the existing row belongs to another tenant; a same-tenant status
  no-op keeps its prior non-raising behavior.
- The API's global `PermissionError` handler maps this to HTTP 403 with a generic
  `"Access denied."` body, so no tenant data leaks in the error response.

### 6.3 Regression evidence

New file `tests/security/test_persistence_tenant_upsert_isolation.py` seeds
tenant-alpha rows, attempts the same keys as tenant beta, and asserts the alpha
rows and tenant-beta invisibility are preserved.

- Before the fix: all four tests failed with `DID NOT RAISE PermissionError`.
- After the fix: **4 passed, exit 0**
  (`scratch/final_audit/backend_tenant_regression_postfix_20261211.txt`).
- The pre-existing 17-test adversarial tenant matrix still passes in the
  security/orchestration run (345 passed, section 3).
- `VERIFIED BY TEST` and `VERIFIED IN CODE`.

Reachability note: `ControlledInvestigationCreateRequest` and replay creation do
not accept caller-supplied IDs; IDs are generated server-side. The defect was
therefore an internal persistence-API boundary weakness, not a demonstrated
remote exploit. It still violated the tenant-isolation invariant and is fixed
fail-closed.

---

## 7. Authentication and authorization

**Status: PASS.**

`VERIFIED IN CODE`:

- API keys are hashed and validated against a registry; tenant IDs are
  pattern-validated (`^[a-zA-Z0-9_\-]{3,64}$`).
- `TenantContext` is derived from the authenticated key; roles
  (`admin`/`researcher`/`auditor`) are enforced with `require_role`.
- Development API keys are rejected when `OCEANX_DEV_MODE` is disabled;
  production startup fails closed without `OCEANX_API_KEYS`.
- Cross-tenant experiment, artifact, diagnostics, cache, export, replay, and
  cancel requests are rejected (404/403) by tenant-scoped service checks.
- The global `PermissionError` handler returns 403 without echoing internals.

`VERIFIED BY TEST`:

- `tests/security/test_adversarial_tenant_isolation_suite.py` (17 tests, 14-point
  matrix)
- `tests/security/test_production_hardening.py`
- `tests/test_tenant_cache_remediation.py`
- All passed in the post-correction runs.

---

## 8. Transformation ownership and deterministic replay provenance

**Status: PASS.**

`VERIFIED IN CODE`:

- `TransformationRegistry.get/list/replay_gridded_transformation` are
  tenant-scoped; `get` reads by `(tenant_id, transformation_id)`.
- `save_transformation_record` is immutable: `ON CONFLICT(tenant_id,
  transformation_id) DO NOTHING`.
- Replay validates the stored parent config hash, re-executes deterministically,
  and compares data SHA-256, provenance SHA-256, observation counts, and
  numerical drift.
- `link_experiment_evidence_config` now also enforces tenant ownership on
  update (section 6).

`VERIFIED BY TEST`: transformation provenance/replay tests in
`tests/orchestration/test_evidence_configuration_engine.py`,
`tests/representation/`, and the API replay suites passed in the full run.

---

## 9. Artifact integrity, ownership, and path safety

**Status: PASS.**

`VERIFIED IN CODE`:

- `save_artifact_metadata` resolves the path and rejects symlink/junction and
  traversal escapes outside the artifact root.
- The artifact upsert uses a conditional update keyed to the owning experiment,
  checks `rowcount`, rolls back, and raises `ValueError` on attempted
  reassignment. This is the house pattern the tenant fix mirrors.
- Artifact trees are tenant-partitioned, and identical bytes in two experiments
  are both retained.

`VERIFIED BY TEST`:

- `tests/security/test_artifact_tenant_isolation.py` (5 tests, including
  traversal rejection and legacy migration)
- `tests/orchestration/test_artifact_identity_isolation.py` (4 tests, including
  the raced-reassignment guard)
- `tests/orchestration/test_repair_orphaned_artifacts.py`
- No artifact repair `--apply` was run against real data.

---

## 10. Database migrations, backup, and rollback

**Status: PASS for SQLite migrations. BLOCKED for containerized deployment.**

`VERIFIED BY TEST`:

- `tests/orchestration/test_migration_v3_to_v6.py` (24 tests): v3→v7 record
  preservation, v4–v6 schema/columns/indexes, foreign keys, idempotent
  reinitialization, transactional rollback on failure, fresh bootstrap, future
  and non-contiguous version rejection, backup consistency, WAL-frame capture,
  backup-failure aborts, unique backup paths, concurrent initializers, and
  no-lost-write races.
- `tests/orchestration/test_migration_policy.py` (13 tests): auto/manual policy,
  explicit dry-run, already-current reporting, backup containment, unwritable
  target fail-closed, and CLI JSON/error behavior.
- All passed in the post-correction full suite.

Environment disposition:

- The real production database remains schema v3 by design; this build requires
  v7 and production defaults to `OCEANX_DB_MIGRATION_POLICY=manual`. No migration
  was run against the real database.
- The acceptance database is a byte-identical copy migrated v3→v7 in prior
  evidence; its hash is unchanged by this verification (section 17).
- Docker/Compose could not be launched: `BLOCKED` (Docker not installed). Compose
  definitions remain covered only by YAML regression tests and code review.

---

## 11. Persistence, restart recovery, and worker failure handling

**Status: PASS.**

`VERIFIED IN CODE`:

- Controlled investigations are upserted transactionally; status transitions
  guard terminal states; interrupted `RUNNING` rows are reconciled on startup
  inside `BEGIN IMMEDIATE`.
- Replay verification persistence is atomic and status-aware; cancelled/failed
  terminal states are not reopened by late progress writes.
- Worker failure paths write terminal status plus diagnostics; worker workspaces
  are only cleaned up after a confirmed exit and reap.
- Tenant-scoped reads never return another tenant's rows; the new write guards
  close the corresponding mutation gap (section 6).

`VERIFIED BY TEST`: persistence, orchestration remediation, worker-recovery,
replay-atomicity, and restart tests in `tests/orchestration/` and
`tests/integration/` passed in the post-correction full suite.

---

## 12. Concurrent execution, NetCDF serialization, and replay cancellation

**Status: PASS.**

`VERIFIED BY TEST`:

- `tests/orchestration/test_netcdf_lock_coverage.py` (6 tests): every native
  NetCDF call holds the shared process-wide lock; unlocked calls are detected;
  allowlisted helpers are lock-protected; production modules import the shared
  lock.
- `tests/orchestration/test_ingest_netcdf_serialization.py` (2 tests): ingestor
  reuses the process-wide lock and concurrent batch access is serialized.
- Migration concurrency tests (section 10) cover concurrent initializers and
  no-lost-write behavior.
- Replay cancellation/persistence and worker-process tests verify that
  cancellation reaches terminal state without deleting an unconfirmed workspace.
- Windows `spawn` safety is preserved by top-level worker entry points with
  primitive payloads.

No concurrent pytest processes were run during verification; suite runs were
sequential to avoid shared `.pytest_temp` interference.

---

## 13. API validation and error propagation

**Status: PASS.**

`VERIFIED IN CODE`:

- Request models enforce bounded latitude/longitude, date patterns, list sizes,
  worker limits, retry limits, and run limits.
- Global handlers map failures without leaking internals:
  `ValueError → 422` (path/source escapes sanitized), `KeyError → 404`,
  `PermissionError → 403` with generic `"Access denied."`, and unexpected
  exceptions → 500 with a correlation ID and no exception text.
- API route modules contain no bare `except Exception` blocks that swallow
  errors.
- Tenant and role checks are applied before service calls.

`VERIFIED BY TEST`: API suites, including adversarial isolation and cache
remediation, passed in the post-correction runs.

---

## 14. Scientific calculations, representations, and spatial support

**Status: PASS for scientific correctness. Timing criterion: UNVERIFIED as a stable environmental property.**

Supplemental `tests/analysis tests/benchmarks` run (post-correction):

| Passed | Failed | Exit | Duration | Log |
|---:|---:|---:|---:|---|
| 404 | 1 (runtime budget only) | 1 | 1,883.1 s | `scratch/final_audit/backend_scientific_postfix_20261211.txt` |

The single failure is the timing flake analyzed in section 4.2; all scientific
criteria in that benchmark passed, and the exact node passed on isolated rerun
and in both authoritative full suites.

Coverage exercised in the passing scientific suites:

- Harmonic regression, HAC/PMBB uncertainty, power analysis, and classification
  semantics.
- Exact spherical quadrangle areas on the authalic sphere
  (`A = R² · Δλ · [sin φₙ − sin φₛ]`, `R = 6,371.0072 km`), same-support,
  nested-subdomain, partial-overlap, and disjoint-support handling.
- Representation generation and deterministic transformation replay.
- `UNKNOWN_SUPPORT` is eligible but carries an explicit unconfirmed-support
  qualification; nested subdomains are treated as a different estimand.
- Four of seven representation dimensions remain fully executable; temporal
  window is partial, depth regime is unsupported for inference, and source
  composition is schema-only. These are pre-existing documented limits, not new
  regressions.

---

## 15. Reversal, UNSUPPORTED, INCONCLUSIVE, and RSI coverage

**Status: PASS for invariants. Canonical RSI reproducibility remains UNVERIFIED by design.**

`VERIFIED BY TEST` (all passed in the scientific/full runs):

- Directional reversal requires opposite signs and distinguishability from zero;
  reversal dominance caps the overall RSI at `0.30`
  (`test_rsi_directional_reversal_cap`, `test_rsi_reversal_cap_interaction_with_coverage`).
- `UNSUPPORTED` is excluded from stability, instability, and RSI evidence,
  including the coverage denominator; it is not conflated with missing or
  `INCONCLUSIVE`
  (`test_unsupported_run_is_not_missing_or_inconclusive`,
  `test_profile_excludes_unsupported_from_stability_evidence`,
  `test_unsupported_is_excluded_from_rsi_coverage_and_score`,
  `test_report_preserves_unsupported_boundary`).
- `INCONCLUSIVE` remains `INCONCLUSIVE` under wide uncertainty and overlapping
  zero (`test_classification_semantics_are_unchanged_inconclusive_stays_inconclusive`).
- RSI coverage states (full/partial/zero/historical NOAA) and bounds are tested
  (`test_rsi_coverage_states_full_partial_zero_and_historical_noaa`,
  `test_rsi_bounds_and_determinism`).

Governance values were not modified:

| Item | Value | Status |
|---|---|---|
| Seasonal calibration gate | `CALIBRATION_NOT_ACCEPTED` | Preserved |
| Fully validated claims | `SCIENTIFICALLY_VALIDATED = 0` | Preserved |
| Overall classification | `INCONCLUSIVE` | Preserved |
| Canonical RSI | `0.5959143907173985` | Provisional; not reproducible from the four committed scores |
| Reproducible four-score mean | `0.5995581764290283` | Unchanged reference value |

No threshold, calibration parameter, holdout result, or canonical value was
rewritten to make a test pass.

---

## 16. Test-suite audit: false confidence, negatives, order/import dependence, skips

**Status: PASS, with one coverage gap found and closed.**

1. **Duplicate test names:** none found. Static inventory of test function names
   found no duplicates.
2. **Assertions:** eight test functions have no direct `assert` or
   `pytest.raises`; review found they delegate to `numpy.testing` helpers,
   fixtures, or helper functions that assert. They were not treated as
   false-confidence tests.
3. **Missing negatives:** the audit found the tenant-upsert negative cases were
   absent. Four database-level negative tests were added (section 6). The
   existing adversarial suite already covers 14 cross-tenant/API attack points.
4. **Order and import-order dependence:** repeated full runs before and after the
   correction produced identical skip sets and no failures; standalone import
   coverage exists in
   `tests/regression/test_harmonic.py::test_regression_package_imports_standalone_without_cycle`,
   which guards the previously fixed `regression.harmonic ↔ analysis` import
   cycle. No collection errors occurred in any run.
5. **Silent skips:** none. The four post-correction skips are explicit
   environment prerequisites:
   - `tests/ingestion/test_cache.py:339` — symlink creation not permitted.
   - `tests/packaging/test_distribution_assets.py:57` — wheel build toolchain
     unavailable in this interpreter.
   - `tests/security/test_local_source_path_hardening.py:114` — symlink creation
     not permitted.
   - `tests/security/test_local_source_path_hardening.py:128` — symlink creation
     not permitted.
6. **Opt-in NOAA tests:** excluded by the default marker expression and run
   separately (section 17.2); this is deliberate and visible in configuration,
   not a silent skip.

---

## 17. Residual limitations, immutable data, and final Git state

**Status: PASS.**

### 17.1 Immutable data verification

| Artifact | Expected SHA-256 | Observed | Size | Result |
|---|---|---|---:|---|
| Real experiment DB (`C:\Users\admin\Desktop\Mini-Project\data\oceanx_experiments.db`) | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` | Match | 21,262,336 B | Unchanged |
| Acceptance DB (`scratch/acceptance_e1/oceanx_experiments.db`) | `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A` | Match | 21,843,968 B | Unchanged |
| NOAA cache manifest (`data/cache/cache_manifest.json`) | `C29E54668DE799363CA2650A0D22D1E3E86AE0B867EF0BFE53CB6C76F62BE1A5` | Match | 1,257,234 B | Unchanged |
| Multisource catalog (`data/sources/multisource_catalog.db`) | `C7E91FFBFEF76B4691D07677197CC2B1ED6F5E0D1509154156272BE055A6EF43` | Match | — | Unchanged |

The real database was not migrated, repaired, or written. The acceptance database
was not modified. `VERIFIED BY TEST` (file hashing).

### 17.2 NOAA data provenance

- Authoritative rerun after the persistence correction: **17 passed, 0 failed,
  exit 0, 611.6 s**; `17/1361` selected, `1,344` deselected.
- The suite requires the 1,826 genuine daily NOAA OISST v2.1 files; the cache
  manifest hash above confirms the source set was unchanged.
- Scientific assertions and provenance checks in the NOAA tests were preserved
  unchanged.

### 17.3 Residual limitations (unchanged)

- Scientific classification remains `INCONCLUSIVE`; no validated oceanographic
  claim is made.
- Canonical RSI remains provisional and non-reproducible from the four committed
  scores.
- Four of seven representation dimensions are fully executable; depth inference
  remains `UNSUPPORTED`.
- Real DB stays at schema v3 by design; deployment requires an approved operator
  migration with a verified backup.
- Docker/Compose runtime verification is `BLOCKED` (Docker absent).
- The benchmark runtime-budget test can flake under host load (section 4.2); the
  scientific criteria themselves are stable.
- Local single-host verification only; not a production load, multi-host, or
  external security audit.

### 17.4 Git state

| Item | Value |
|---|---|
| Branch | `reconcile/local-improvements` |
| Base HEAD at verification start | `2e92e0d3e3f0245b9b7abda62c1c20a5a940057a` |
| Code-correction commit | `d106f6c46c6a7945db200a5be62df3166430f075` — *Harden tenant-scoped persistence upserts against cross-tenant overwrite* |
| Prior release commits (unchanged) | `be9c0310` frontend, `831d2d89` import-cycle fix, `2e92e0d` release evidence |
| Report commit | This document's commit on `reconcile/local-improvements` |
| Push | **None** |

The working tree is committed locally; no push, merge, rebase, reset, or history
rewrite was performed. Final clean status is verified with `git status
--porcelain` after the report commit.
