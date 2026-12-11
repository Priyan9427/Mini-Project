# Real-Application Stress, Recovery, and Reliability Report

| Field | Value |
|---|---|
| Document ID | `DOC-REAL-APPLICATION-STRESS-RECOVERY` |
| Date | 2026-12-11 |
| Branch | `reconcile/local-improvements` |
| Base commit at start | `53e64ed792a746339e8910627a5c674df62fe8b9` |
| Correction commit | `461b4372fe84c10e223a3caa5a9de61367025dfb` |
| Application | OceanX V2 Stability Engine, API `0.5.0` |
| Stress environment | Scratch copy of the acceptance database on `127.0.0.1:8022` |
| Scientific governance | **Unchanged** — pilot `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, provisional RSI |
| Open P0/P1 application defects | **None after remediation** |
| Final verdict | **PASS WITH DOCUMENTED LIMITATIONS** |

**Evidence labels.** `VERIFIED BY TEST` = asserted by an executed test or probe whose log is cited. `VERIFIED IN CODE` = confirmed by reading the implementation in this worktree. `INFERRED` = derived from verified evidence. `REPORTED BUT NOT INDEPENDENTLY VERIFIED` = carried from prior evidence without a new execution. `UNVERIFIED` = no execution evidence on this host.

**Status vocabulary.** `PASS`, `FAIL`, `BLOCKED`, `NOT RUN`, `UNVERIFIED`.

---

## A. Executive summary

**Status: PASS WITH DOCUMENTED LIMITATIONS. Reliability behavior is accepted; the remaining limitations are environmental, performance-scope, and UX, not open reliability defects.**

### A.1 What was exercised

| Area | Executed result | Evidence |
|---|---|---|
| Existing persisted application data | **28/28 checks passed** | `scratch/stress_e2/evidence/api_read_existing_summary.json` |
| Primary end-to-end investigation | **64/64 checks passed** | `scratch/stress_e2/evidence/api_main_summary.json` |
| Second workflow, concurrent duplicates, synthetic artifacts | **27/27 checks passed** | `scratch/stress_e2/evidence/api_second_summary.json` |
| Failure handling and input hardening | **23/23 checks passed** | `scratch/stress_e2/evidence/api_failure_summary.json` |
| Tenant isolation through the HTTP API | **25/25 checks passed** | `scratch/stress_e2/evidence/api_tenant_summary.json` |
| Cancellation and resume | **21/21 checks passed** | `scratch/stress_e2/evidence/api_cancel_resume_summary.json` |
| Four tenant-scoped persistence upserts | **14/14 checks passed** | `scratch/stress_e2/evidence/tenant_upsert_probe.json` |
| Scientific governance consistency | **11/11 checks passed** | `scratch/stress_e2/evidence/scientific_consistency.json` |
| Full browser flow, 14 tabs | **85/86 passed**; the single failure was the test harness's detached restart, not the application | `scratch/stress_e2/evidence/ui_flow.json` |
| Browser recovery after manual cold restart | **10/10 checks passed** | `scratch/stress_e2/evidence/ui_recovery.json` |
| Crash → restart → resume (fixed path) | **16/16 checks passed** | `scratch/stress_e2/evidence/crash_resume_verify.json` |
| Targeted regressions for changed code | **10/10 passed** (investigation engine 4, stability report 6) | `scratch/stress_e2/evidence/targeted_regression_postfix.txt` |
| Other tests importing the report generator | **37/37 passed** | `scratch/stress_e2/evidence/targeted_report_consumers_postfix.txt` |
| Required tenant-upsert regression suite | **4/4 passed**, 498.9 s | `scratch/final_audit/backend_tenant_regression_postfix_20261211.txt` |

The six API stages total **188/188 passed checks**. No application check in those stages failed.

### A.2 Defects found and remediated

1. **P1 — crash-resume lost the baseline contract.** A backend killed while an investigation was `RUNNING` could leave the investigation `FAILED` with `baseline_finding = NULL` but a persisted `baseline_config_id`. `POST /resume` then returned **HTTP 422** with `"Investigation '…' has no baseline finding metadata."`, and the report endpoint returned **HTTP 422** with `"baseline finding missing."` Reproduction: `inv_968827823751`. Fixed in `461b4372fe84c10e223a3caa5a9de61367025dfb`; fresh crash probe `inv_2a82c6c3cc2c` now resumes to `COMPLETED` with 9/9 runs, the baseline finding restored, and report `200`.
2. **P2 — legacy stability report omitted the calibration gate.** The legacy experiment Markdown report was 17,392 bytes and contained no calibration string, while the controlled-investigation report did include it. This was a scientific-disclosure gap, not a value change. Fixed in the same commit; the regenerated pilot Markdown is 17,611 bytes, contains `CALIBRATION_NOT_ACCEPTED` exactly once, and still asserts no `SCIENTIFICALLY_VALIDATED` result.

No other P0/P1 application defect was found. One UX limitation (post-refresh repeat requires regenerating alternatives) and one test-harness defect (detached restart launcher) are documented but are not product reliability failures.

### A.3 Protected state

The real acceptance database and cache were not modified:

| Artifact | Expected | Observed |
|---|---|---|
| `C:\Users\admin\Desktop\Mini-Project\data\oceanx_experiments.db` | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` | **Match** |
| `C:\Users\admin\Desktop\Mini-Project\data\cache\cache_manifest.json` | `C29E54668DE799363CA2650A0D22D1E3E86AE0B867EF0BFE53CB6C76F62BE1A5` | **Match** |

All writes during this phase targeted `scratch/stress_e2` copies. The original checkout was not edited, no history was rewritten, and nothing was pushed.

---

## B. Scope, constraints, environment, and test data

**Status: PASS.**

### B.1 Constraints honored

| Constraint | Handling |
|---|---|
| Work only in the reconciliation worktree | All commands ran in `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Do not push or rewrite history | No push, merge, reset, force-push, or rebase |
| Do not edit the original checkout | Original tree read only for hash comparison |
| Do not modify the real experiment database | Real DB hash unchanged (section A.3) |
| Do not run artifact repair `--apply` | No repair `--apply` executed |
| Write tests only against scratch data | Scratch DB, scratch artifact tree, copied source tree, isolated tenant probe DB |
| Do not delete tracked evidence | None deleted |
| Do not weaken tests or scientific outcomes | One new regression test added; two disclosure assertions added; no assertion relaxed; no scientific constant changed |
| Do not repeat the full backend suite without cause | Full baseline carried from the prior accepted run; targeted suites rerun after code changes |
| Do not run concurrent pytest processes | All suites ran sequentially; `.pytest_temp` was never shared concurrently |
| No background agents or Docker installation | None started; Docker was not installed |

### B.2 Environment

| Item | Value |
|---|---|
| OS | Windows 11 (AMD64) |
| Python | 3.13.12 |
| Interpreter | `C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe` |
| pytest | 9.2.0 |
| Backend | `uvicorn oceanx.api.main:app` on `127.0.0.1:8022` |
| Frontend | Built `frontend/dist`, served by the API |
| Browser automation | Playwright Chromium, 1440×960 viewport |
| API auth | Development tenant keys in `sessionStorage`/`X-API-Key` |
| Environment flags | `OCEANX_ENV=development`, `OCEANX_DEV_MODE=1`, `OCEANX_DB_MIGRATION_POLICY=manual`, `OCEANX_ENFORCE_TEST_ISOLATION=0` |

### B.3 Scratch data set

- DB copy: `scratch/stress_e2/oceanx_experiments.db`, initial SHA-256 `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A`.
- Source tree copy: `scratch/stress_e2/sources_live` (23 files).
- Ancillary mask copy: 4,157,776 bytes.
- Artifact tree: fresh, initially empty; grew only through scratch experiments.
- Cache: original `C:\Users\admin\Desktop\Mini-Project\data\cache` mounted **read-only** by policy; no cache writes were performed.
- Controlled-investigation tenant probe: separate scratch DB `scratch/stress_e2/tenant_upsert_probe.db`.

### B.4 Scientific test windows

| Purpose | Window | Points | Minimum observations |
|---|---|---|---|
| API empirical stages | `2021-01-01` to `2022-12-31` | 24 monthly | 20 (explicit for monthly alternatives) |
| UI workbench | `2021-01-01` to `2023-12-31` | 36 monthly | 30 (default; UI does not expose the knob) |
| Failure guard probe | one calendar year | 12 monthly / 364.0-day span | default; correctly rejected |

A 365-day calendar window spans 364.0 days, below the 365.2-day annual-cycle identifiability minimum. Its rejection as `INSUFFICIENT_OBSERVATIONS` is correct scientific behavior, not an application failure. The two-year API window and three-year UI window were chosen so the annual cycle is identifiable; no threshold was reduced to force a pass. For the two-year monthly alternatives, `min_observations=20` matches the 24 available points; the default-30 behavior remains a safe guardrail and is documented as such.

---

## C. Startup, static delivery, restart, and browser recovery

**Status: PASS after distinguishing an application recovery defect from a test-harness launcher defect.**

### C.1 Cold start and delivery

- The API started successfully against the scratch environment and reported `healthy` with `scientific_engine = "OceanX V2 Stability Engine"`.
- First measured cold start to health: **14.1 s**; the full start script (including DB integrity checks and migrations) took **18.8 s**.
- Warm restarts later measured **4.76–6.33 s** to health; a crash restart measured **14.53 s** in the first recovery run. The range reflects import/OS cache state, not a correctness difference.
- The built SPA was served from the API; `GET /?tab=...` returned the application shell, and the 14-tab navigation rendered after each reload.
- Stop script: **2.21–4.20 s** to terminate the process and release port 8022.

### C.2 Application restart behavior

- Normal stop/start preserved all scratch experiments, investigations, reports, review history, and tenant data.
- Health returned `200` before the browser was reloaded, and the reloaded app rendered all 14 tabs, the persisted investigation, replay history, and report preview. Recovery-only browser run: **10/10 checks**, duration 3.29 s after navigation began.
- During a deliberate outage, the API was unreachable and the browser showed a visible error state (`Network Error`, actionable alert) while retaining the navigation shell; it did not blank the page.

### C.3 Crash recovery and resume (P1 fix verification)

The fixed path was exercised with a heavy five-year, nine-run sequential investigation:

1. Launch `inv_2a82c6c3cc2c` with 8 alternatives; it reached `RUNNING`.
2. Kill the listener process with `Stop-Process -Force`; the port became unreachable in **4.83 s**.
3. Restart with the canonical `scratch/stress_e2/start_backend.ps1`; startup reconciliation marked the investigation `FAILED` with `"Interrupted during RUNNING state: Application restarted while experiment execution was incomplete."`
4. At that point: `baseline_finding = NULL`, `baseline_config_id = cfg_stress_crashprobe_5y`, `overall_stability = UNAVAILABLE`, 5 of 9 runs persisted.
5. `POST /resume` returned **200**, re-executed the baseline deterministically, and finished `COMPLETED` with **9/9 runs**, 2 `SUCCESS` + 6 `STATISTICAL_INCONCLUSIVE`, no failed runs, all nine `rep_id` values unique, baseline finding restored, and report **200** (67,209 bytes).
6. Verification: **16/16 checks passed** (`crash_resume_verify.json`); total resume path **21.51 s** including the synchronous request and 0.81 s terminal polling.

The original pre-fix reproduction `inv_968827823751` remains in the record: `POST /resume` returned **422** after 19.5 s and the report returned **422** with `"baseline finding missing."` The pre-fix evidence is intentionally not overwritten (`api_recovery_verify.jsonl`).

### C.4 Test-harness restart defect (not an application defect)

The full UI flow's final phase stopped the backend, then spawned `start_backend.ps1` as a detached PowerShell process. The launcher never produced a new restart log, the health poll expired, and `page.reload()` failed with `net::ERR_CONNECTION_REFUSED`. The application was then started with the same canonical script, and the recovery-only browser check passed **10/10**. This is recorded as a harness defect: the full-flow artifact `ui_flow.json` retains the one failed check and is not edited. A separate harness defect (capturing the restart subprocess's stdout pipe while the server kept the handle open) caused the first crash probe to block; the probe script was corrected to discard those handles.

---

## D. End-to-end investigation workflows

**Status: PASS. 188/188 API checks; all required surfaces exercised.**

### D.1 Stage results

| Stage | Checks | Key result | Stage wall time |
|---|---:|---|---:|
| `read_existing` | 28 | Existing pilot experiment, results, provenance, artifacts, report, exports, existing investigation/profile/report, multisource, representations, evaluation all readable | 8.65 s |
| `main` | 64 | Full empirical baseline → alternatives → compare → launch → poll → profile → report → exports → replay → reopen | 61.52 s total; investigation itself 19.89 s |
| `second` | 27 | Independent workflow, concurrent duplicate submissions, synthetic experiment + artifacts, cross-tenant denial | 54.82 s |
| `failure` | 23 | One-year guard, malformed/invalid inputs, path traversal, revoked/expired keys, tenant mismatch | 13.04 s |
| `tenant` | 25 | Beta denied every alpha investigation/experiment surface with normalized 404s | 3.41 s |
| `cancel_resume` | 21 | Cancel mid-run, idempotent repeated cancel, resume to completion, report | 52.11 s |

### D.2 Primary investigation

`inv_7349f5977a2f` completed in **19.89 s**:

- Baseline `cfg_stress_42960b831c`; four accepted alternatives.
- Five runs: **3 SUCCESS + 2 STATISTICAL_INCONCLUSIVE**; no failed or pending runs.
- Report preview contained all **11** expected sections.
- Provenance, run lineage, comparison matrix, and stability profile were populated.
- JSON/Markdown/CSV exports were valid and stable; sizes 50,050 / 4,341 / 1,433 bytes.
- Replay: `EXACT_REPLAY`, `replay_verified = true`, `max_abs_diff = 0.0`; first replay **27.39 s**, identical repeat **0.03 s** with the same replay ID. Exactly one replay record was persisted, and the report included replay provenance.
- Reopen after navigation and after browser refresh preserved the investigation, profile, report, and replay history.

### D.3 Second workflow and synthetic artifacts

- Two identical submissions launched concurrently were both accepted and received distinct, isolated investigation IDs; neither corrupted the other's runs.
- Synthetic experiment `ee237a03-97e8-4eac-b67e-ed52983ac210` completed with **15 artifacts**.
- The 39.8 MB NetCDF artifact (`39,799,527` bytes, SHA-256 `0ee93b8e8d86a9779fd794382defafff75b370b7488c42af4786100888a932b4`) downloaded twice byte-identically.
- A beta-tenant request for that artifact returned **404** without exposing content.

### D.4 Failure handling

- A one-year investigation failed safely with `INSUFFICIENT_OBSERVATIONS` naming the annual cycle; the report endpoint correctly refused with `422`.
- Malformed payloads, invalid dates, invalid identifiers, path traversal, revoked keys, expired keys, and tenant-header mismatches were rejected without stack traces, data leakage, or partial writes.
- Errors were actionable and did not leave duplicate rows.

### D.5 Cancellation and resume

`inv_58c1ead28d24` was cancelled mid-run:

- Reached `CANCELLED` in **19.78 s**; one completed run was preserved, pending runs were not fabricated.
- Repeated cancel was idempotent and did not duplicate rows.
- `POST /resume` returned synchronously after ~25.1 s with `COMPLETED`; follow-up polling took 0.02 s. Final state: **4/4 runs**, report **200**.
- No duplicate run rows were created; run identifiers remained unique.

### D.6 Reopen and navigation

- Direct routes `?tab=experiments`, `?tab=evaluation`, `?tab=workbench`, and `?tab=provenance` rendered correctly on a cold navigation.
- URL state `?tab=<tab>&exp=<experiment_id>` restored the intended tab and experiment context.
- Browser refresh preserved the selected investigation's inspector, stability profile, replay history, and report preview.

---

## E. Concurrency, replay, and terminal-state integrity

**Status: PASS at the tested concurrency level. This is not a production-scale load test.**

### E.1 Concurrent reads and duplicate submissions

- Eight concurrent reads of the running investigation all returned **200**; p50 **31.9 ms**, max **56.0 ms**. Pollers observed coherent status transitions (`QUEUED` → `RUNNING` → `COMPLETED`).
- Two concurrent identical investigation submissions were both accepted with unique IDs; execution records remained isolated.
- Tenant-scoped reads and writes were serialized by the existing SQLite `BEGIN IMMEDIATE` discipline; rollback paths were exercised by the tenant collision probe (section F).

### E.2 Replay

- Replay was deterministic: `EXACT_REPLAY`, `max_abs_diff = 0.0`, baseline/runs/lineage all verified.
- The second replay request was an idempotent no-op (0.03 s) and did not append a duplicate record.
- The persisted replay history survived restart and browser refresh; the report included the replay provenance entry.

### E.3 Terminal-state integrity

- `COMPLETED`, `CANCELLED`, `FAILED`, and `PARTIAL_FAILURE` outcomes were never silently reopened by a later transition.
- Cancellation preserved already-finalized runs and left no fabricated `SUCCESS` rows.
- Crash reconciliation marked the interrupted investigation `FAILED` with an explanatory error and left no duplicate run rows; resume appended only missing work and preserved existing run IDs.
- The worker lifecycle (`NETCDF_IO_LOCK`, sequential/parallel modes, cancellation checks) behaved correctly in the exercised scenarios.

**Scope limit:** no high-concurrency stress (hundreds of parallel clients), sustained soak, or multi-process worker test was performed. The observed behavior is valid for the tested single-host, small-workload conditions only.

---

## F. Tenant isolation and the four persistence upserts

**Status: PASS. The four internal persistence boundaries now fail closed.**

### F.1 HTTP-level tenant isolation (25/25)

Beta was denied, with indistinguishable normalized **404** responses:

- Alpha investigation detail, report, stability profile, exports, replay history, cancel, resume, and replay creation.
- Alpha pilot and synthetic experiment detail/results/report/artifacts/provenance/replays.
- Shared evidence configurations.

No alpha names, findings, hashes, or report content appeared in beta responses. Alpha's data was unchanged after the probe. Tenant-header mismatch was also rejected.

### F.2 Persistence-boundary probe (14/14)

The scratch DB-level probe exercised all four paths:

| Path | Same-tenant update | One physical row | Cross-tenant collision |
|---|---|---|---|
| `controlled_investigations` | PASS | PASS | Rejected; alpha row preserved |
| `controlled_investigation_runs` | PASS | PASS | Rejected; alpha row preserved |
| `replay_verifications` | PASS | PASS | Rejected; alpha row preserved |
| `experiment_evidence_links` | PASS | PASS | Rejected; alpha row preserved |

The control case (same tenant) updates in place; identical replay is a no-op; a cross-tenant key collision raises and rolls back without mutating the owner's row.

### F.3 Boundary distinction

`VERIFIED IN CODE`: the four upserts use globally unique keys but the update branch requires tenant ownership. The public API generates those identifiers server-side, so this was a latent persistence-boundary defect rather than an externally reachable HTTP vulnerability in the current surface. It is still treated as P1 data-integrity hardening because future callers could supply identifiers.

### F.4 Regression suite

`tests/security/test_persistence_tenant_upsert_isolation.py` passed **4/4** in 498.9 s (`scratch/final_audit/backend_tenant_regression_postfix_20261211.txt`). This was the required rerun for the four tenant-upsert fixes; no tenant-persistence code changed afterward in this phase.

---

## G. Browser and UI validation across all 14 tabs

**Status: PASS on application behavior; one harness-level restart check failed and was recovered separately.**

### G.1 Tab coverage and load times

All 14 tabs rendered content with no fatal application text and no unhandled page errors:

| Tab | Load time | Tab | Load time |
|---|---:|---|---:|
| Overview | 455 ms | Stability Analysis | 790 ms |
| Dataset Explorer | 2,594 ms | Attribution | 742 ms |
| Multisource | 824 ms | Interpretation | 1,247 ms |
| Experiments | 759 ms | Provenance | 726 ms |
| Configure Experiment | 738 ms | Reports | 765 ms |
| Execution Monitor | 1,253 ms | Research Workbench | 820 ms |
| Representations | 1,299 ms | Evaluation | 1,272 ms |

Dataset Explorer is the slowest first load because it fetches grid samples (890–1,066 ms for `grid-sample` plus coverage/info). All tabs remained usable after backend recovery.

### G.2 Workbench end-to-end flow

- Empirical investigation `inv_4501b8d0a131` completed in **25.4 s** with 7 runs (mixed `SUCCESS` / `STATISTICAL_INCONCLUSIVE`).
- Inspector, run table, stability profile, comparison matrix, and attribution rendered.
- Replay: `EXACT_REPLAY`, `max_abs_diff=0`, verified in **19.4 s**; replay history persisted and rendered.
- JSON, CSV, and Markdown exports were valid; Markdown preserved `CALIBRATION_NOT_ACCEPTED` and did not assert `SCIENTIFICALLY_VALIDATED`.
- Refresh preserved the completed investigation, replay history, and report preview.
- A repeated submission `inv_4ec1d5a8d027` was cancelled cleanly and reached a terminal `CANCELLED` state without duplicate run rows.
- The pilot report rendered the empirical banner, preserved `INCONCLUSIVE`, preserved `CALIBRATION_NOT_ACCEPTED`, and asserted no validation.
- An invalid experiment report produced an actionable error state (`Experiment 'exp_does_not_exist_phase2' not found.`) without a blank page.

### G.3 Console and network diagnostics

- No unhandled page errors occurred.
- Invalid-report probes produced two expected **404** console messages.
- Outage/recovery probes produced expected `net::ERR_CONNECTION_REFUSED` messages while the backend was down.
- Rapid SPA tab/route transitions produced `net::ERR_ABORTED` for superseded requests; these are benign navigation cancellations, not application failures.
- The one full-flow failed check was `backend health restored after cold restart`; it was caused by the detached launcher, not by the app (section C.4).

### G.4 Direct routes, tenant switch, and outage states

- Direct URLs rendered the requested tab without a full-page error.
- Beta login showed no alpha investigation options or alpha workbench rows; alpha login restored the alpha investigation list.
- With the backend stopped, the UI displayed an error alert and retained the 14-tab shell. After restart, a clean reload restored authentication, 14 tabs, the completed investigation, replay history, and report preview (**10/10** recovery checks).

### G.5 UX limitation

After a browser refresh, the workbench's selected alternative IDs reset. The repeat-launch button stays disabled until **Generate & Validate** is clicked again. This is a UX/state-reset limitation, not a reliability defect; it was observed and documented, not “fixed” by changing scientific workflow semantics.

---

## H. Reports, downloads, and scientific consistency

**Status: PASS after the P2 disclosure fix.**

### H.1 Report formats and ownership

| Artifact | Size | Validity |
|---|---:|---|
| Workbench JSON | 69,897 B | Valid JSON; 11 required sections |
| Workbench CSV | 2,004 B | Exact expected header; rows match investigation runs |
| Workbench Markdown | 4,914 B | Valid Markdown; preserves calibration gate; no validation claim |
| Pilot JSON export | 285,841 B | Valid package (`experiment`, `provenance`, `multisource`, `exported_at_utc`, `export_version`) |
| Pilot CSV export | 895 B | Exact comparison header |
| Pilot Markdown report | 17,611 B | Valid Markdown; one `CALIBRATION_NOT_ACCEPTED`; zero `SCIENTIFICALLY_VALIDATED` |
| Main API exports | 50,050 / 4,341 / 1,433 B | JSON / Markdown / CSV valid and stable |

All downloads were generated as tenant alpha from alpha-owned data. Beta requests returned 404, and no export contained another tenant's content.

### H.2 Determinism

- JSON exports are not byte-identical because they embed generation timestamps. The observed differences were exactly the volatile fields: `exported_at_utc`, three `multisource.compatibility_matrix[*].evaluated_at_utc`, and `multisource.datasets[0].provenance.ingested_at_utc`.
- After stripping `*_at_utc` keys, the semantic payload hashes matched exactly:
  - Workbench JSON: `bfb873ba5a427ab083e3b5a040c3375f057e23067d4db5537ee26305b8cf173f` for both downloads.
  - Pilot report JSON: `95ee30346cd539af72b34802c092c133d1ffa912908ecb536b714e78a8121266` for both downloads.
- CSV headers and row content were stable; Markdown content was stable apart from volatile timestamps. This is expected and is documented rather than treated as nondeterminism.

### H.3 Calibration disclosure fix

Before the fix, the legacy pilot Markdown was 17,392 bytes and contained **no** calibration string; the controlled-investigation report did contain `CALIBRATION_NOT_ACCEPTED`. Root cause: `StabilityReportGenerator._build_caveats_data()` enumerated domain and method caveats but did not include the governed method status. The minimal fix imports `METHOD_STATUS_CALIBRATION_NOT_ACCEPTED` and appends one caveat stating that the conditional type-I error calibration is not accepted under the predeclared 0.005–0.015 corridor and that results are not presented as fully calibrated or authoritatively validated.

Retest through the running API: pilot Markdown **200**, **17,611 bytes**, `CALIBRATION_NOT_ACCEPTED = 1`, `INCONCLUSIVE = 11`, `SCIENTIFICALLY_VALIDATED = 0`. The UI download and preview preserve the caveat.

### H.4 Scientific governance values

| Quantity | Value | Status |
|---|---|---|
| Pilot experiment | `exp_noaa_oisst_20210101_20251231` | `COMPLETED`, `INCONCLUSIVE` |
| Pilot RSI | `0.5995581764290283` | Reproducible four-score mean |
| Pilot baseline trend | `0.08073837867954167` | Unchanged |
| Pilot representations | 5, all `SUCCESS` | Unchanged |
| Pilot comparisons | 4 | Unchanged |
| Canonical governance RSI | `0.5959143907173985` | Provisional, not ratified |
| `SCIENTIFICALLY_VALIDATED` | `0` | No validation claim |
| Calibration status | `CALIBRATION_NOT_ACCEPTED` | Preserved in profile, report, and exports |

The pre-existing controlled investigation remains a synthetic benchmark (`is_synthetic = true`, origin `SYNTHETIC_BENCHMARK`) with `STABLE`. It is not conflated with the empirical pilot.

`UNSUPPORTED` and `INCONCLUSIVE` remain distinct outcomes. The reports and UI contain both labels; neither is collapsed into the other. A one-year window is rejected as `INSUFFICIENT_OBSERVATIONS`, not mislabeled as `INCONCLUSIVE` or `UNSUPPORTED`.

### H.5 Acceptance data

The acceptance database and cache were never written. All new experiments, investigations, replays, reports, artifacts, and tenant probes live in `scratch/stress_e2`. The real DB and cache manifest hashes match the pre-phase values exactly (section A.3).

---

## I. Defects, measurements, limitations, and residual risk

**Status: PASS after two remediations; residual risks are documented and non-blocking.**

### I.1 P1 — crash-resume baseline contract

**Reproduction (pre-fix).** `inv_968827823751` was killed while `RUNNING`. Startup reconciliation set it to `FAILED` and preserved `baseline_config_id`, but `baseline_finding` was `NULL`. `POST /resume` returned **422** after 19.5 s with `"Investigation '…' has no baseline finding metadata."`; `GET /report` returned **422** with `"Cannot build stability profile … baseline finding missing."` Three of five runs remained persisted.

**Root cause (`VERIFIED IN CODE`).** `ControlledInvestigationEngine.resume_investigation()` required `prior.baseline_finding` before it would consider the persisted `baseline_config_id`. A crash between baseline execution and terminal investigation persistence leaves exactly that state, so a recoverable investigation became permanently unresumable.

**Fix (`461b4372fe84c10e223a3caa5a9de61367025dfb`).** Derive the baseline configuration ID from `prior.baseline_config_id` first, falling back to the finding's evidence configuration only when needed; fail only when neither exists. Resume then re-executes the baseline deterministically and continues the missing runs. Eight lines changed in `investigation_engine.py`.

**Regression test.** `test_resume_after_restart_interruption_without_persisted_baseline_finding` constructs the exact post-crash state (baseline finding cleared, one alternative missing, terminal record rewritten as `RUNNING`), runs startup recovery, and asserts `FAILED → resume → COMPLETED`, baseline restoration, three unique reps, preserved run IDs, and no pending runs.

**Retest.** Fresh probe `inv_2a82c6c3cc2c`: `FAILED` with the restart explanation, `baseline_finding = NULL`, persisted `baseline_config_id`, 5/9 runs → resume **200** → `COMPLETED`, 9/9 runs, baseline restored, report **200**. **16/16 checks passed**. The entire orchestration test file passed **4/4**; no test was weakened.

### I.2 P2 — missing calibration disclosure in legacy reports

**Reproduction.** Legacy pilot Markdown 17,392 B: zero occurrences of “calibrat” or `CALIBRATION_NOT_ACCEPTED`; the controlled-investigation report already included the gate. This could let a reader interpret the legacy report as methodologically accepted.

**Root cause (`VERIFIED IN CODE`).** `_build_caveats_data()` omitted the governed method status.

**Fix (same commit).** Import `METHOD_STATUS_CALIBRATION_NOT_ACCEPTED` and append one explicit caveat to Section G; no scientific value, threshold, or classification changed.

**Tests and retest.** JSON and Markdown assertions were added to `tests/test_stability_report.py`; **6/6** passed. The 37 tests in the other report-generator consumers passed. The live pilot Markdown now contains the gate once and still contains no validation claim.

### I.3 Harness defects (not application defects)

1. **Detached restart launcher.** The full UI flow spawned PowerShell detached, but no restart log appeared and health never returned; the subsequent reload failed. Manual start with the same script succeeded, and the recovery-only run passed 10/10. The full-flow artifact is retained unedited.
2. **Restart subprocess pipe capture.** The first crash probe captured the restart script's stdout while the server inherited the pipe, so the probe blocked until the shell timeout. The probe was corrected to discard the handles; the restart itself succeeded and the verification completed separately.
3. **Navigation aborts.** Rapid SPA route changes abort superseded requests (`net::ERR_ABORTED`); these are expected and are not counted as failures.

### I.4 Measurements

All measurements are from a single Windows host with a local SQLite database and a scratch data set. They are descriptive, not production-scale guarantees.

| Measurement | Observed |
|---|---|
| First cold start to health | 14.1 s (full script 18.8 s) |
| Warm restart to health | 4.76–6.33 s |
| Crash restart to health | 14.53 s (first run); 4.76 s later |
| Stop script | 2.21–4.20 s |
| 5-run, 2-year API investigation | 19.89 s |
| 7-run, 3-year UI investigation | 25.4 s |
| 9-run, 5-year resumed investigation | 12.41 s of run time; 21.51 s synchronous resume path |
| First replay (main / UI) | 27.39 s / 19.4 s |
| Idempotent repeat replay | 0.03 s |
| Investigation detail API | p50 28–37 ms, p95 55–86 ms |
| Report API | p50 126 ms, p95 203 ms |
| Investigation exports | p50 137–215 ms |
| Pilot report/export | ~0.43–1.39 s |
| 39.8 MB artifact download | p50 533 ms, max 693 ms |
| Tab navigation | 455–2,594 ms (dataset first load slowest) |
| Browser JS heap | 31.2 MB used / 37.3 MB total |
| DOM / resources / navigation | 731 nodes / 27 resources / 303 ms |

### I.5 Limitations

1. **Docker/Compose remains unavailable.** The containerized deployment path was not executed and is `BLOCKED` on this host. This is pre-existing and unrelated to the application changes.
2. **Single-host, small-workload performance only.** No production-scale load, multi-process workers, sustained soak, or network-latency injection was tested. The 8-read concurrency result and small investigations do not establish production capacity.
3. **Scratch data, not the acceptance DB.** All write workflows used copied data. The acceptance DB was verified unchanged but was not itself stress-written.
4. **Post-refresh UX reset.** Repeat launches require regenerating alternatives after refresh; this is a usability limitation.
5. **Test-harness restart issue.** The full UI flow's final check failed for harness reasons; the application recovery was verified separately. The raw artifact is preserved rather than rewritten.
6. **Browser coverage is functional, not exhaustive.** All 14 tabs, direct routes, refresh, tenant switch, invalid report, and outage were exercised; a full cross-browser or responsive matrix was not repeated in this phase.
7. **JSON byte determinism.** Volatile timestamps prevent byte-identical exports by design; semantic determinism was verified after normalization.

### I.6 Residual risk and next step

- **Residual risk: low.** The only P1 was in a recovery path and is fixed with a targeted regression plus a live crash/restart/resume probe. The P2 was disclosure-only and is fixed with two assertions and a live API check.
- **Recommended next step:** run the full backend suite once on a quiet machine before release to re-establish the global baseline including the new crash-resume regression test (expected 1,341 passed / 4 skipped), then run the containerized smoke test on a host with Docker. Neither is required to accept the reliability behavior observed here, but both close the two remaining environment-level gaps.

---

## Final verdict

**PASS WITH DOCUMENTED LIMITATIONS.**

The application met the phase-2 reliability acceptance criteria on the exercised surfaces:

- **188/188** API workflow checks passed across existing-data reads, the primary investigation, the second workflow, failure handling, tenant isolation, and cancel/resume.
- **85/86** full browser checks passed; the sole failure was a test-harness restart launcher, and the application passed **10/10** recovery checks after a manual restart with the canonical script.
- **14/14** tenant-upsert boundary checks passed, and the required tenant regression suite passed **4/4**.
- **11/11** scientific-consistency checks passed; `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, and the provisional RSI values are unchanged.
- The P1 crash-resume defect and the P2 calibration-disclosure defect were fixed in `461b4372fe84c10e223a3caa5a9de61367025dfb` and verified by targeted tests plus live probes.
- The real acceptance database and cache manifest hashes are unchanged.

No open P0/P1 application defect remains. The documented limitations are environmental (Docker unavailable), scope-related (single-host performance, scratch data), or UX-level (post-refresh alternative regeneration); none invalidates the observed reliability behavior.
