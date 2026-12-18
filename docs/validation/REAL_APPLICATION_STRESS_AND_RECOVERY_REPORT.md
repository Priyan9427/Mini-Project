# Real-Application Stress, Recovery, and Reliability Report

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

| Field | Value |
|---|---|
| Document ID | `DOC-REAL-APPLICATION-STRESS-RECOVERY-2Y` |
| Date | 2026-12-11 |
| Branch | `reconcile/local-improvements` |
| Starting HEAD documented in the phase-2 instruction | `53e64ed792a746339e8910627a5c674df62fe8b9` |
| Actual starting HEAD for this phase | `bc59d7b4b9a75792256a547b8704fd60d8649e30` |
| Code correction commit | `461b4372fe84c10e223a3caa5a9de61367025dfb` |
| Earlier report commit | `bc59d7b4b9a75792256a547b8704fd60d8649e30` |
| Application | OceanX V2 Stability Engine, API `0.5.0` |
| Stress environment | Scratch copy of the acceptance database on `127.0.0.1:8022` |
| Scientific governance | **Unchanged** — pilot `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, provisional canonical RSI |
| Open P0/P1 application defects | **None after remediation** |
| Final verdict | **PASS WITH DOCUMENTED LIMITATIONS** |

**Evidence labels.** `VERIFIED BY TEST` = asserted by an executed test or probe whose
log is cited. `VERIFIED IN CODE` = confirmed by reading the implementation in this
worktree. `INFERRED` = derived from verified evidence. `REPORTED BUT NOT
INDEPENDENTLY VERIFIED` = carried from prior evidence without a new execution.
`UNVERIFIED` = no execution evidence on this host.

**Status vocabulary.** `PASS`, `FAIL`, `BLOCKED`, `NOT RUN`, `UNVERIFIED`.

---

## A. Executive summary

**Status: PASS WITH DOCUMENTED LIMITATIONS. Reliability behavior is accepted; the
remaining limitations are environmental, performance-scope, and UX, not open
reliability defects.**

### A.1 What was exercised

| Area | Executed result | Evidence |
|---|---|---|
| Existing persisted application data | **28/28 checks passed** | `scratch/stress_e2/evidence/api_read_existing_summary.json` |
| Primary end-to-end investigation | **64/64 checks passed** | `scratch/stress_e2/evidence/api_main_summary.json` |
| Second workflow, concurrent duplicates, synthetic artifacts | **27/27 checks passed** | `scratch/stress_e2/evidence/api_second_summary.json` |
| Failure handling and input hardening | **23/23 checks passed** | `scratch/stress_e2/evidence/api_failure_summary.json` |
| Tenant isolation through the HTTP API | **25/25 checks passed** | `scratch/stress_e2/evidence/api_tenant_summary.json` |
| Cancellation and resume | **21/21 checks passed** | `scratch/stress_e2/evidence/api_cancel_resume_summary.json` |
| Two-year empirical workbench (new in this phase) | **47/47 checks passed** | `scratch/stress_e2/evidence/ui_2y/ui_2y.json` |
| Full browser flow, 14 tabs, prior phase | **85/86 passed**; the single failure was the test harness's detached restart launcher, not the application | `scratch/stress_e2/evidence/ui_flow.json` |
| Browser recovery after manual cold restart | **10/10 checks passed** | `scratch/stress_e2/evidence/ui_recovery.json` |
| Crash → restart → resume (fixed path) | **16/16 checks passed** | `scratch/stress_e2/evidence/crash_resume_verify.json` |
| Four tenant-scoped persistence upserts | **14/14 checks passed** | `scratch/stress_e2/evidence/tenant_upsert_probe.json` |
| Required tenant-upsert regression suite | **4/4 passed**, 498.9 s | `scratch/final_audit/backend_tenant_regression_postfix_20261211.txt` |
| Scientific governance consistency | **11/11 checks passed** | `scratch/stress_e2/evidence/scientific_consistency.json` |
| Targeted regressions for changed code | **10/10 passed** (investigation engine 4, stability report 6) | `scratch/stress_e2/evidence/targeted_regression_postfix.txt` |
| Other tests importing the report generator | **37/37 passed** | `scratch/stress_e2/evidence/targeted_report_consumers_postfix.txt` |

The six API stages total **188/188 passed checks**. The new two-year browser
scenario adds **47/47 passed checks** without repeating those API suites.

### A.2 Repository-state reconciliation

The phase-2 instruction assumed the working tree would be at
`53e64ed792a746339e8910627a5c674df62fe8b9` with the code fix and regression test
uncommitted. The actual repository state was already ahead of that assumption:

- HEAD at inspection: `bc59d7b4b9a75792256a547b8704fd60d8649e30`.
- The P1 crash-resume fix, the P2 calibration-disclosure fix, and their regression
  tests were already committed in `461b4372fe84c10e223a3caa5a9de61367025dfb`.
- `bc59d7b` contained the earlier 472-line stress/recovery report.
- The worktree was clean. No reset, rebase, history rewrite, or branch replacement
  was performed.

Because the fixes were already committed together, the requested split into a
separate code commit was not possible without rewriting history, which was
prohibited. The existing code commit is therefore recorded as the correction
commit, and this phase adds only documentation.

### A.3 Defects found and remediated

1. **P1 — crash-resume lost the baseline contract.** A backend killed while an
   investigation was `RUNNING` could leave it `FAILED` with
   `baseline_finding = NULL` but a persisted `baseline_config_id`. `POST /resume`
   then returned **HTTP 422**, and the report endpoint returned **HTTP 422**.
   Fixed in `461b4372fe84c10e223a3caa5a9de61367025dfb`.
2. **P2 — legacy stability report omitted the calibration gate.** The legacy
   experiment Markdown report contained no `CALIBRATION_NOT_ACCEPTED` disclosure.
   Fixed in the same commit; the regenerated pilot Markdown contains the gate and
   still asserts no `SCIENTIFICALLY_VALIDATED` result.

No additional product defect was found in the two-year browser run. The P1 and P2
corrections are described in section D. The initial 85/86 full-flow result was a
harness failure, not a product failure, and is described in section C.4.

### A.4 Protected state

The real database, cache, acceptance database, source catalogue, source tree, and
original artifact tree were re-hashed and remain unchanged:

| Artifact | Expected | Observed |
|---|---|---|
| `C:\Users\admin\Desktop\Mini-Project\data\oceanx_experiments.db` | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` | **Match** |
| `data/cache/cache_manifest.json` | `C29E54668DE799363CA2650A0D22D1E3E86AE0B867EF0BFE53CB6C76F62BE1A5` | **Match** |
| `scratch/acceptance_e1/oceanx_experiments.db` | `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A` | **Match** |
| `data/sources/multisource_catalog.db` | `C7E91FFBFEF76B4691D07677197CC2B1ED6F5E0D1509154156272BE055A6EF43` | **Match** |
| Original artifact tree | `3,906` files / `16,770,623,219` bytes | **Match** |

All writes during this phase targeted `scratch/stress_e2`. The original checkout
was not edited, no evidence was deleted, and nothing was pushed.

---

## B. Environment and exact application commits

**Status: PASS.**

### B.1 Git state

| Item | Value |
|---|---|
| Repository | `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Branch | `reconcile/local-improvements` |
| Starting HEAD | `bc59d7b4b9a75792256a547b8704fd60d8649e30` |
| Code correction commit | `461b4372fe84c10e223a3caa5a9de61367025dfb` |
| Its parent | `53e64ed792a746339e8910627a5c674df62fe8b9` |
| Code commit contents | P1 engine fix, P2 report caveat, P1 regression test, P2 assertions |
| Earlier report commit | `bc59d7b4b9a75792256a547b8704fd60d8649e30` |
| Worktree before this report | Clean |
| Push | None |

### B.2 Host and runtime

| Item | Value |
|---|---|
| OS | Windows 11 (`10.0.26300`), AMD64 |
| Python | 3.13.12 |
| Interpreter | `C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe` |
| pytest | 9.2.0 |
| Node.js / npm | `v24.12.0` / `11.6.2` |
| Backend | `uvicorn oceanx.api.main:app` on `127.0.0.1:8022` |
| Frontend | Built `frontend/dist`, served by the API |
| Browser automation | Playwright Chromium, 1440×960 viewport, headless |
| API auth | Development tenant keys in `sessionStorage` / `X-API-Key` |
| Environment flags | `OCEANX_ENV=development`, `OCEANX_DEV_MODE=1`, `OCEANX_DB_MIGRATION_POLICY=manual`, `OCEANX_ENFORCE_TEST_ISOLATION=0` |

### B.3 Scratch data set

- Working stress DB: `scratch/stress_e2/oceanx_experiments.db`. This is a mutable
  copy used only for generated test data. Its current SHA-256 is
  `605046B055EF4A5170FE5934E2C997646341937569976DC6C303C5DC7D9A5DA6`; it is
  **not** the protected acceptance database.
- Protected acceptance DB: `scratch/acceptance_e1/oceanx_experiments.db`,
  SHA-256 `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A`.
- Scratch source copy: `scratch/stress_e2/sources_live` (25 files,
  21,891,379 bytes).
- Scratch artifact tree: `scratch/stress_e2/artifacts`.
- Cache: the original `C:\Users\admin\Desktop\Mini-Project\data\cache` mounted
  read-only by policy; no cache writes were performed.
- Tenant probe: separate scratch DB `scratch/stress_e2/tenant_upsert_probe.db`.

### B.4 Scientific test windows and the `min_observations` constraint

| Purpose | Window | Points | Minimum observations |
|---|---|---|---|
| Two-year UI workbench | `2021-01-01` to `2022-12-31` | 730 daily; 24 monthly | **20** for monthly alternatives |
| Two-year API stages | `2021-01-01` to `2022-12-31` | 24 monthly | 20 (explicit) |
| Prior three-year UI flow | `2021-01-01` to `2023-12-31` | 36 monthly | 30 (default) |
| One-year failure probe | one calendar year | 12 monthly / 364.0-day span | default; correctly rejected |

The workbench UI exposes dates and representation choices but **does not expose an
`analysis_spec` or `min_observations` control**. Its launch payload contains only
name, baseline ID, alternative IDs, execution mode, workers, retries, and the
synthetic flag. To exercise the approved two-year monthly scenario without changing
the application default, the Playwright harness intercepted the UI's own
`POST /api/v1/investigations` request and added
`analysis_spec: { "min_observations": 20 }`. The UI workflow, baseline registration,
representation generation, launch, inspection, replay, report, and downloads all
remained the real application paths. The backend default of 30 was not modified.

The two-year monthly alternatives have 24 observations. Under the explicit
threshold of 20 they are analyzed; under the default 30 they would be rejected as
`INSUFFICIENT_OBSERVATIONS`. That default remains a safe guardrail and is documented
as a limitation of the current UI, not bypassed in production behavior.

A 365-day calendar window spans 364.0 days, below the 365.2-day annual-cycle
identifiability minimum. Its rejection as `INSUFFICIENT_OBSERVATIONS` is correct
scientific behavior, not an application failure. No threshold was reduced to force
a pass.

---

## C. Test results, with counts and evidence

**Status: PASS, with one carried harness failure and two environment-level gaps.**

### C.1 API workflows — 188/188

| Stage | Checks | Key result | Wall time |
|---|---:|---|---:|
| `read_existing` | 28 | Existing pilot experiment, results, provenance, artifacts, report, exports, existing investigation/profile/report, multisource, representations, evaluation all readable | 8.65 s |
| `main` | 64 | Full empirical baseline → alternatives → compare → launch → poll → profile → report → exports → replay → reopen | 61.52 s |
| `second` | 27 | Independent workflow, concurrent duplicate submissions, synthetic experiment + artifacts, cross-tenant denial | 54.82 s |
| `failure` | 23 | One-year guard, malformed/invalid inputs, path traversal, revoked/expired keys, tenant mismatch | 13.04 s |
| `tenant` | 25 | Beta denied every alpha investigation/experiment surface with normalized 404s | 3.41 s |
| `cancel_resume` | 21 | Cancel mid-run, idempotent repeated cancel, resume to completion, report | 52.11 s |

No application check in these stages failed. This evidence is carried from the
completed phase and was not re-run.

### C.2 Two-year empirical workbench — 47/47 (new)

| Item | Result |
|---|---|
| Investigation | `inv_37d68b4bb6f3` |
| Baseline | `evcfg_7ac06e33bb3e3650` |
| Window | `2021-01-01` to `2022-12-31` (730 daily observations) |
| Alternatives | 6 accepted, 3 rejected |
| Monthly alternatives | 3 (temporal; spatial+temporal; temporal+sampling) |
| Monthly sample size | 24 observations each, above the approved minimum of 20 |
| Runs | 7 total: 1 baseline + 6 alternatives |
| Outcomes | 1 baseline `SUCCESS` / `BASELINE_REFERENCE` (reference finding, not a comparison), 3 `SUCCESS` / `STABLE` (daily alternatives), 3 `STATISTICAL_INCONCLUSIVE` / `INCONCLUSIVE` (monthly alternatives), 0 failed, 0 unsupported, 0 insufficient-observation, 0 invalid-config |
| Overall stability | `INCONCLUSIVE` |
| Investigation RSI | `0.5918686947695138` (persisted for this two-year investigation; distinct from the canonical pilot RSI `0.5959143907173985`) |
| Replay | `EXACT_REPLAY`, `max_abs_diff=0`, baseline/runs/lineage verified |
| Tenant | `tenant_alpha` |
| Checks | **47/47 passed** |

The three rejected configurations were the expected spatial-upsampling guard
rejections (`0.1°` requested from a `0.25°` native source). None was rejected for
observation count. The monthly `INCONCLUSIVE` classification is a statistical
outcome at 24 monthly points, not an `INSUFFICIENT_OBSERVATIONS` failure and not an
`UNSUPPORTED` result. The baseline `REP_0` run is a reference finding: its
`BASELINE_REFERENCE` label records that role and is not a stability verdict, so it
is excluded from the six scientific comparisons while remaining part of the
verified 7-run accounting.

Workflow checks covered baseline registration, alternative generation, launch,
run-table rendering, evidence inspection, stability profile, interpretation,
replay, report generation, JSON/CSV/Markdown downloads, repeated downloads, browser
refresh, switching between investigations, direct `?tab=workbench&exp=<inv>` routing,
navigation during active execution, backend outage, and recovery. The run table
matched the backend's 7 runs; switching to another investigation loaded that
investigation's own run set (7 rows) and switching back restored the two-year set
with no stale rows.

### C.3 All 14 tabs

The full-flow browser evidence exercised all 14 workspace tabs through the real
application navigation. Each tab rendered expected content, had no fatal error text,
and reported no unhandled page error:

| Tab | Result | Load time | Tab | Result | Load time |
|---|---|---:|---|---|---:|
| Overview | PASS | 455 ms | Stability Analysis | PASS | 790 ms |
| Dataset Explorer | PASS | 2,594 ms | Attribution | PASS | 742 ms |
| Multisource | PASS | 824 ms | Interpretation | PASS | 1,247 ms |
| Experiments | PASS | 759 ms | Provenance | PASS | 726 ms |
| Configure Experiment | PASS | 738 ms | Reports | PASS | 765 ms |
| Execution Monitor | PASS | 1,253 ms | Research Workbench | PASS | 820 ms |
| Representations | PASS | 1,299 ms | Evaluation | PASS | 1,272 ms |

Dataset Explorer is the slowest first load because it fetches grid samples plus
coverage/info. All tabs remained usable after recovery. The new two-year run also
confirmed that exactly 14 navigation buttons render and that the workbench tab
loads with the `CALIBRATION_NOT_ACCEPTED` banner.

### C.4 Full browser flow — 85/86, and recovery rerun — 10/10

The prior full-flow artifact contains 86 checks: **85 passed, 1 failed**. The sole
failure was `backend health restored after cold restart`. The detached PowerShell
launcher used by the harness never produced a restart log, so the health poll
expired and `page.reload()` failed with `net::ERR_CONNECTION_REFUSED`. The artifact
is retained unedited.

The application was restarted manually with the same canonical
`scratch/stress_e2/start_backend.ps1`, and a recovery-only browser rerun passed
**10/10** checks: healthy backend, clean reload, restored authentication, persisted
investigation, stability profile, replay history, report preview, calibration
caveat, no validation claim, and `COMPLETED` status. This confirms the failure was a
harness launcher defect, not a product recovery defect. The new two-year run also
performed its own stop/start cycle and recovered successfully.

The same full-flow evidence also covered repeated submission, direct routes, and
persistence:

- A second, distinct investigation was launched after regenerating alternatives;
  cancellation reached a terminal `CANCELLED` state with no duplicate run rows or
  fabricated success rows.
- Direct routes `?tab=experiments`, `?tab=evaluation`, `?tab=workbench`, and
  `?tab=provenance` rendered correctly on cold navigation.
- `?tab=reports&exp=exp_noaa_oisst_20210101_20251231` restored the intended report
  context, and `?tab=<tab>&exp=<experiment_id>` preserved the requested tab.
- Browser refresh preserved the selected investigation's inspector, stability
  profile, replay history, report preview, and tenant session.
- Repeating the same export download produced semantically identical JSON after
  volatile timestamps were excluded; CSV and Markdown content was stable.

### C.5 Crash → restart → resume — 16/16

`inv_2a82c6c3cc2c` was killed while `RUNNING`, reconciled to `FAILED` with the
explanatory restart message and `baseline_finding = NULL`, then resumed:

- `POST /resume` returned **200**.
- Final status `COMPLETED`, **9/9 runs**, 2 `SUCCESS` + 6 `STATISTICAL_INCONCLUSIVE`.
- No failed, unsupported, insufficient-observation, invalid-config, cancelled, or
  pending runs.
- Baseline finding restored, run identifiers unique, report **200**.
- Report preserves `CALIBRATION_NOT_ACCEPTED` and does not assert
  `SCIENTIFICALLY_VALIDATED`.

The pre-fix reproduction `inv_968827823751` remains in the record with the original
422 responses. The pre-fix evidence was intentionally not overwritten.

### C.6 Tenant and persistence probes — 25/25, 14/14, 4/4

- **HTTP tenant isolation: 25/25.** Beta was denied every alpha investigation,
  report, stability profile, export, replay, cancel, resume, experiment, artifact,
  provenance, and shared-configuration surface with normalized 404s. No alpha
  identifiers, findings, hashes, or report content appeared in beta responses.
- **Persistence-boundary probe: 14/14.** Same-tenant updates apply, one physical row
  is retained, identical replays are no-ops, and cross-tenant collisions roll back
  without mutating the owner's row for all four paths.
- **Required regression suite: 4/4**, 498.9 s.

### C.7 Scientific consistency — 11/11

The pilot experiment remains `COMPLETED` / `INCONCLUSIVE`, with 5 representations,
4 comparisons, all representations `SUCCESS`, and the reproducible four-score mean
`0.5995581764290283`. The existing controlled investigation remains a synthetic
benchmark (`is_synthetic = true`, origin `SYNTHETIC_BENCHMARK`) with `STABLE`. The
profile and report preserve `CALIBRATION_NOT_ACCEPTED`; no report asserts
`SCIENTIFICALLY_VALIDATED`.

### C.8 Targeted tests, full suite, and Docker

- Targeted regressions: **10/10** (investigation engine 4, stability report 6).
- Other report consumers: **37/37**.
- Full backend suite: **NOT RUN** in this phase. The carried, verified baseline is
  **1,340 passed / 4 skipped / 0 failed**, exit code 0, 1,969.3 s
  (`scratch/final_audit/backend_full_postfix_20261211.txt`). The four skips are the
  known Windows symlink and wheel-build environment skips.
- Docker/Compose: **BLOCKED**. Neither `docker` nor `docker compose` is installed or
  available on this host, so the containerized path was not executed.

---

## D. Defect register, root causes, corrections and regression tests

**Status: PASS after two remediations; no additional product defect found in the
two-year browser run.**

### D.1 P1 — crash-resume baseline contract

- **Reproduction:** `inv_968827823751` was killed while `RUNNING`. Startup
  reconciliation set it to `FAILED` and preserved `baseline_config_id`, but
  `baseline_finding` was `NULL`. `POST /resume` returned **422** after 19.5 s with
  `"Investigation '…' has no baseline finding metadata."`; `GET /report` returned
  **422** with `"Cannot build stability profile … baseline finding missing."`
- **Root cause (`VERIFIED IN CODE`):**
  `ControlledInvestigationEngine.resume_investigation()` required
  `prior.baseline_finding` before it would consider the persisted
  `baseline_config_id`. A crash between baseline execution and terminal
  investigation persistence leaves exactly that state, making a recoverable
  investigation permanently unresumable.
- **Correction:** derive the baseline configuration ID from
  `prior.baseline_config_id` first, falling back to the finding's evidence
  configuration only when needed; fail only when neither exists. Resume then
  re-executes the baseline deterministically and continues the missing runs.
  Eight lines changed in
  `oceanx/oceanx_engine/orchestration/investigation_engine.py`.
- **Regression test:**
  `test_resume_after_restart_interruption_without_persisted_baseline_finding`
  constructs the exact post-crash state, runs startup recovery, and asserts
  `FAILED → resume → COMPLETED`, baseline restoration, three unique reps,
  preserved run IDs, and no pending runs.
- **Verification:** fresh probe `inv_2a82c6c3cc2c` passed **16/16** checks; the
  orchestration test file passed **4/4**.

### D.2 P2 — missing calibration disclosure in legacy reports

- **Reproduction:** the legacy pilot Markdown was 17,392 bytes and contained no
  calibration string, while the controlled-investigation report already included
  it. A reader could interpret the legacy report as methodologically accepted.
- **Root cause (`VERIFIED IN CODE`):** `_build_caveats_data()` enumerated domain
  and method caveats but did not include the governed method status.
- **Correction:** import `METHOD_STATUS_CALIBRATION_NOT_ACCEPTED` and append one
  explicit caveat to Section G. No scientific value, threshold, or classification
  changed.
- **Tests:** JSON and Markdown assertions were added to
  `tests/test_stability_report.py`; **6/6** passed. The 37 tests in the other
  report-generator consumers passed. The live pilot Markdown now contains the gate
  once and still asserts no validation.

### D.3 Defect-register summary

| ID | Severity | Status | Correction commit | Evidence |
|---|---|---|---|---|
| P1 | P1 | **Fixed and verified** | `461b4372fe84c10e223a3caa5a9de61367025dfb` | 16/16 crash-resume probe; 4/4 engine tests |
| P2 | P2 | **Fixed and verified** | `461b4372fe84c10e223a3caa5a9de61367025dfb` | 6/6 report tests; 37/37 consumers; live Markdown |
| Harness restart launcher | Test harness | **Documented, not a product defect** | None | 85/86 retained; 10/10 recovery rerun |
| Restart stdout-pipe capture | Test harness | **Documented, not a product defect** | None | Crash probe corrected; 16/16 passed |
| Post-refresh alternative reset | UX limitation | **Documented** | None | Repeat launch disabled until regeneration |
| Outage lazy-route blank state | Delivery limitation | **Documented** | None | Browser alive; reload recovers after restart |

No new application defect was manufactured to justify a code change. The two-year
run exercised the existing code paths and found no additional P0/P1.

### D.4 Expected negative-test behavior (not defects)

- A one-year window is rejected as `INSUFFICIENT_OBSERVATIONS`; this is the correct
  annual-cycle guard.
- Three `0.1°` spatial alternatives are rejected as invalid upsampling from the
  `0.25°` native source; this is the correct spatial guard.
- Invalid report IDs return 404 with an actionable message.
- Revoked, expired, and cross-tenant credentials return normalized 404/403
  responses without internals.
- Rapid SPA navigation aborts superseded requests (`net::ERR_ABORTED`); these are
  benign cancellations.

---

## E. Performance measurements

All measurements are from a single Windows host with a local SQLite database and
the scratch data set. They are descriptive, not production-scale guarantees or
benchmarks.

### E.1 Two-year browser run (new)

| Measurement | Observed | Context |
|---|---:|---|
| Workbench cold load | **902 ms** | Fresh browser context; `domContentLoaded` 479 ms |
| Workbench warm reload | **538 ms** | Same browser context, after completion |
| Direct `?tab=workbench&exp=<inv>` load | **380 ms** | Cold navigation within the run |
| Baseline registration | **2,166 ms** | Empirical baseline `evcfg_7ac06e33bb3e3650` |
| Monthly representation generation | **646 ms** | 6 accepted, 3 rejected |
| Launch acknowledgement | **407 ms** | `POST /investigations` returned 202 |
| Navigation during execution | **510 ms** | Overview → Workbench while queued |
| Launch → terminal completion | **32.2 s** | 7 runs, parallel mode, 2 workers |
| Per-run analysis duration | **1.33–10.71 s** | Sum across runs ≈ 32.3 s; engine wall clock 15.75 s |
| First deterministic replay | **21.4 s** | `EXACT_REPLAY`, `max_abs_diff=0` |
| Investigation profile load | **329 ms** | Stability profile after terminal |
| Report generation API | **184 ms** | 55,605-character report |
| JSON export download | **434–932 ms** | 65,920 bytes, repeated twice |
| CSV export download | **386 ms** | 2,000 bytes, 7 data rows |
| Markdown export download | **500 ms** | 4,660 bytes |
| Stop script | **4.17 s** | Includes PowerShell process teardown |
| Restart script to health | **6.40 s** | Canonical `start_backend.ps1` |
| UI recovery after restart | **1.10 s** | Reload, select investigation, profile + replay history |

### E.2 Carried measurements from the earlier phases

| Measurement | Observed |
|---|---:|
| Initial backend cold start to health | 14.1 s (full script 18.8 s) |
| Warm restart to health | 4.76–6.33 s |
| Crash restart to health | 14.53 s first run; 4.76 s later |
| Stop script | 2.21–4.20 s |
| 5-run, 2-year API investigation | 19.89 s |
| 7-run, 3-year UI investigation | 25.4 s |
| 9-run, 5-year resumed investigation | 12.41 s of run time; 21.51 s synchronous resume path |
| First replay (main / prior UI) | 27.39 s / 19.4 s |
| Idempotent repeat replay | 0.03 s |
| Investigation detail API | p50 28–37 ms, p95 55–86 ms |
| Report API | p50 126 ms, p95 203 ms |
| Investigation exports | p50 137–215 ms |
| Pilot report/export | ~0.43–1.39 s |
| 39.8 MB artifact download | p50 533 ms, max 693 ms |
| Tab navigation | 455–2,594 ms (Dataset Explorer first load slowest) |
| Browser JS heap | 31.2 MB used / 37.3 MB total |
| DOM / resources / navigation | 731 nodes / 27 resources / 303 ms |

The two-year run's launch-to-terminal time includes queueing and polling; the
engine-reported investigation duration was shorter because runs execute in
parallel. No concurrent heavy analysis was running during the new measurements
except the investigation itself. No production-scale or multi-host performance is
claimed.

---

## F. Database, cache, source and artifact integrity

**Status: PASS. All protected artifacts match their pre-phase identities.**

### F.1 Protected hashes

| Artifact | Expected SHA-256 | Observed | Size | Result |
|---|---|---|---:|---|
| Real experiment DB (`data/oceanx_experiments.db`) | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` | Match | 21,262,336 B | Unchanged |
| NOAA cache manifest (`data/cache/cache_manifest.json`) | `C29E54668DE799363CA2650A0D22D1E3E86AE0B867EF0BFE53CB6C76F62BE1A5` | Match | 1,257,234 B | Unchanged |
| Acceptance DB (`scratch/acceptance_e1/oceanx_experiments.db`) | `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A` | Match | 21,843,968 B | Unchanged |
| Multisource catalog (`data/sources/multisource_catalog.db`) | `C7E91FFBFEF76B4691D07677197CC2B1ED6F5E0D1509154156272BE055A6EF43` | Match | 577,536 B | Unchanged |

### F.2 Source, mask, and artifact trees

| Artifact | Observed | Result |
|---|---|---|
| Original source tree (`data/sources`) | 25 files / 21,862,707 bytes; catalogue hash above matches | Present; no workflow wrote here |
| Ancillary mask (`data/ancillary/lsmask.oisst.nc`) | 4,157,776 bytes; SHA-256 `91205A24D3F11CE285BF47D5B046A26C4BDF845CBA14E54FFD7C20C434755966` | Present; no workflow wrote here |
| Original artifact tree (`data/artifacts`) | 3,906 files / 16,770,623,219 bytes | Matches the recorded tree inventory; no writes directed here |
| Scratch artifact tree (`scratch/stress_e2/artifacts`) | 28 files / 117,341,986 bytes | Contains generated stress data only |

No artifact repair `--apply` was executed against the real database or the
acceptance copy. All write workflows used the scratch DB, scratch source copy, and
scratch artifact tree. The acceptance database was verified by hash but was not
stress-written.

### F.3 Scratch-versus-protected distinction

The earlier version of this report labeled the working scratch DB's copied hash as
`6164…`. That hash belongs to the protected acceptance copy at
`scratch/acceptance_e1/oceanx_experiments.db`. The working stress DB has since
accumulated generated investigations and is correctly reported as
`605046B055EF4A5170FE5934E2C997646341937569976DC6C303C5DC7D9A5DA6`.
This correction prevents the scratch working copy from being confused with
protected acceptance data.

---

## G. Tenant-isolation verification, distinguishing internal persistence tests from externally reachable API behaviour

**Status: PASS. External HTTP isolation and internal persistence boundaries were
verified separately.**

### G.1 Externally reachable API behaviour — 25/25

With beta credentials, every alpha investigation and experiment surface returned a
normalized 404:

- Investigation detail, report, stability profile, exports, replay history,
  replay creation, cancel, and resume.
- Pilot and synthetic experiment detail, results, report, artifacts, provenance,
  and replays.
- Shared evidence configurations.

No alpha names, findings, hashes, or report content appeared in beta responses.
Alpha data was unchanged after the probe. Tenant-header mismatch was also rejected.
The UI tenant-switch check showed no alpha workbench rows under beta and restored
the alpha investigation list after switching back.

### G.2 Internal persistence boundaries — 14/14

| Path | Same-tenant update | One physical row | Cross-tenant collision |
|---|---|---|---|
| `controlled_investigations` | PASS | PASS | Rejected; alpha row preserved |
| `controlled_investigation_runs` | PASS | PASS | Rejected; alpha row preserved |
| `replay_verifications` | PASS | PASS | Rejected; alpha row preserved |
| `experiment_evidence_links` | PASS | PASS | Rejected; alpha row preserved |

The control case updates in place; identical replay is a no-op; a cross-tenant key
collision raises and rolls back without mutating the owner's row.

### G.3 Boundary distinction

`VERIFIED IN CODE`: the four upserts use globally unique keys, but the update branch
requires tenant ownership. The public API generates those identifiers server-side,
so this was a latent persistence-boundary defect rather than an externally
reachable HTTP vulnerability in the current surface. It remains a P1 data-integrity
hardening item because future callers could supply identifiers.

### G.4 Regression and browser evidence

- `tests/security/test_persistence_tenant_upsert_isolation.py`: **4/4**, 498.9 s.
- Two-year workbench investigation `inv_37d68b4bb6f3`: tenant `tenant_alpha`.
- Switching between investigations in the UI loaded each investigation's own run
  set (7 rows for the two-year run; the prior investigation's 7 rows), with no
  stale cross-investigation data.

---

## H. Limitations and unverified items

**Status: documented; none invalidates the observed reliability behavior.**

| # | Limitation / unverified item | Status | Impact |
|---|---|---|---|
| 1 | Docker/Compose is unavailable on this host | **BLOCKED** | Containerized deployment and smoke tests were not executed |
| 2 | Full backend suite was not re-run in this phase | **NOT RUN** | Carried baseline is 1,340 passed / 4 skipped / 0 failed |
| 3 | Workbench UI exposes no `min_observations` control | **Documented** | Two-year monthly test injected the approved value into the UI request; application default 30 unchanged |
| 4 | Backend outage prevents fetching unloaded lazy route chunks | **Documented** | Navigating to an uncached tab while the backend is down blanks the SPA; the browser stays alive and a reload after restart recovers. Loaded views retain the shell. Same-origin static delivery is the cause |
| 5 | Post-refresh workbench state resets selected alternatives | **Documented** | Repeat launches require regenerating alternatives; UX only, scientific workflow unchanged |
| 6 | Single-host, small-workload performance only | **Documented** | No production-scale load, multi-process workers, sustained soak, or network-latency injection |
| 7 | Scratch data, not the protected acceptance DB | **Documented** | All write workflows used copies; acceptance DB verified unchanged |
| 8 | Browser coverage is functional, not exhaustive | **Documented** | Chromium only; no cross-browser or responsive matrix in this phase |
| 9 | JSON exports embed volatile timestamps | **Documented** | Repeated downloads are semantically deterministic after stripping timestamps; not byte-identical by design |
| 10 | Initial full-flow restart check failed | **Documented** | Detached launcher harness defect; manual canonical restart and 10/10 recovery rerun passed |
| 11 | Full suite count is carried from the prior accepted run | **REPORTED BUT NOT INDEPENDENTLY VERIFIED** | The code changed only in the two remediated paths, both covered by targeted tests |
| 12 | Artifact repair `--apply` was not run | **NOT RUN** | Deliberate safety constraint; no repair was required or authorized |
| 13 | Actual starting Git state differed from the phase instruction | **Documented** | Fixes were already committed in `461b437`; history was not rewritten, and no uncommitted code remained |

### H.1 Explicitly unverified items

- Container image build, Compose startup, health checks, and containerized browser
  flow: **UNVERIFIED / BLOCKED** (Docker absent).
- Multi-host, multi-process, sustained-soak, and production-capacity behavior:
  **UNVERIFIED**.
- Full cross-browser rendering and a complete responsive viewport matrix:
  **UNVERIFIED** in this phase.
- A fresh full-suite execution including the new P1 regression test: **NOT RUN**;
  expected count would be 1,341 passed / 4 skipped, but that expectation is not
  claimed as executed evidence.

### H.2 Expected outage behavior

When the backend was stopped, navigating to the not-yet-loaded Overview chunk
produced the expected `Failed to fetch dynamically imported module` error and a
blank content area. This is not a browser crash or an indefinite loading state:
`document.readyState` was `complete`, the page stayed open, and a fresh navigation
after the canonical restart restored the workbench, persisted investigation, replay
history, and report in 1.10 s. The behavior is recorded as a same-origin
static-delivery limitation, not as a new P0/P1.

---

## I. Final verdict

**PASS WITH DOCUMENTED LIMITATIONS.**

The application met the phase-2 reliability acceptance criteria on the exercised
surfaces:

- **188/188** API workflow checks passed across existing-data reads, the primary
  investigation, the second workflow, failure handling, tenant isolation, and
  cancel/resume.
- **85/86** full browser checks passed; the sole failure was a test-harness restart
  launcher, and the application passed **10/10** recovery checks after a manual
  restart with the canonical script.
- The new **47/47** two-year workbench run passed with `2021-01-01`–`2022-12-31`,
  24-observation monthly alternatives at `min_observations=20`, 7/7 runs terminal
  (1 baseline `SUCCESS` / `BASELINE_REFERENCE`, 3 `SUCCESS` / `STABLE`, and
  3 `STATISTICAL_INCONCLUSIVE` / `INCONCLUSIVE`), no failed execution, no
  insufficient-observation or invalid-config runs, and `EXACT_REPLAY`. The
  investigation's persisted RSI is `0.5918686947695138`; it is distinct from the
  canonical pilot RSI below and neither value replaces the other.
- **16/16** live crash-resume checks passed; **14/14** tenant-upsert probe checks and
  **4/4** required tenant regression tests passed.
- **11/11** scientific-consistency checks passed. `INCONCLUSIVE`,
  `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, canonical provisional
  RSI `0.5959143907173985`, and reproducible four-score mean
  `0.5995581764290283` are unchanged. `UNSUPPORTED` remains distinct from
  `INCONCLUSIVE`.
- The P1 crash-resume defect and the P2 calibration-disclosure defect were fixed in
  `461b4372fe84c10e223a3caa5a9de61367025dfb` and verified by targeted tests plus
  live probes.
- The real DB, cache manifest, acceptance DB, multisource catalog, source tree, and
  original artifact tree match their protected identities.

No open P0/P1 application defect remains. The documented limitations are
environmental (Docker unavailable, full suite not re-run), scope-related
(single-host performance, scratch data), delivery-related (same-origin lazy chunks
during a full outage), or UX-level (post-refresh alternative regeneration and the
missing `min_observations` control). None invalidates the observed reliability
behavior or the protected scientific state.
