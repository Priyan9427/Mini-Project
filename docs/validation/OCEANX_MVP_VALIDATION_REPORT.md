# OceanX MVP Validation Report

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-MVP-VALIDATION-REPORT`
- **Date:** 2026-12-11
- **Branch:** `reconcile/local-improvements`
- **Base HEAD before this remediation:** `19865019f9d2ce061560b6c26bb3b40a209aaa68`
- **Release commit:** `276524479bac1486333535dc2cc3623aefd2cf87` (full identity in §11)
- **Final hardening commits:** `be9c0310ec1ba5e77b3c17529969f1444618f09f` (frontend), `831d2d8909db10709a653bcee6511c923aec888a` (backend import fix)
- **Final classification:** **DEMONSTRABLE WITH LIMITATIONS** (software readiness; scientific validity not established)

This report is the top-level acceptance record for the OceanX academic MVP. It
states what was implemented, what was executed, what passed, what could not be
verified, and which scientific claims remain unsupported. It does not change any
threshold, calibration parameter, holdout result, canonical RSI value, or
governance classification.

---

## 1. Executive verdict

The MVP is **demonstrable with limitations**. Within the declared scope — Bay of
Bengal, NOAA OISST v2.1, 2021–2025, surface SST, local single-tenant execution —
the system runs end to end on a byte-identical copy of the real research
database, classifies representation sensitivity, separates `UNSUPPORTED` from
`INCONCLUSIVE`, records spatial-support qualifications, and produces traceable
reports and provenance. The approved decisions O3, O5, O6, O10, O12 (and the
already-completed O1, O2, O11) are implemented and covered by regression tests.

It is **not** scientifically validated. The overall finding remains
`INCONCLUSIVE`, the seasonal calibration gate remains `CALIBRATION_NOT_ACCEPTED`,
`SCIENTIFICALLY_VALIDATED = 0`, and the RSI remains provisional. The live pilot
produces `STABLE` and `INCONCLUSIVE` comparisons only; `WEAKENED`,
`DISAPPEARED`, `DIRECTIONAL_REVERSAL`, and `DIFFERENTLY_EXPLAINED` are
demonstrated on deterministic fixtures and benchmarks, not presented as
empirical NOAA evidence. No depth-stability, cross-sensor, ARGO/RAMA/BOBOA, or
causal claim is made.

---

## 2. Scope and acceptance rules

| Rule | Application |
|---|---|
| Work only in `C:\Users\admin\Desktop\Mini-Project-reconciliation` | Followed; the original checkout was never modified |
| Real database immutable | `data/oceanx_experiments.db` hashed before and after every acceptance stage; unchanged |
| Real artifact tree integrity | No existing artifact modified or repaired (`--apply` never run). Final live-UI acceptance added two new experiment directories (30 files) under `tenant_alpha`; see §5.4 and §9 item 13 |
| No skipped test counted as passed | Skips are listed with reasons in §5 |
| No synthetic result presented as empirical evidence | Live vs fixture outcomes separated in §6 and §7 |
| No merge / PR / force-push / history rewrite | The user authorized pushing this branch at the final step; the push is a fast-forward publication of the existing commits |
| Governance unchanged | `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, RSI provisional |

---

## 3. Decision status

| ID | Decision | Status | Evidence |
|---|---|---|---|
| O1 | Tenant-scoped transformation records, schema v7 | **Complete** | `orchestration/persistence.py`; `tests/orchestration/test_transformation_tenant_isolation.py` |
| O2 | Subdomain candidates labelled `spatial_subdomain` | **Complete** | `representation/generators/protocol.py`; `tests/orchestration/test_spatial_subdomain_generation.py` |
| O3 | Nested-subdomain eligibility with explicit different-estimand qualification; incompatible support rejected; support metadata recorded | **Complete** | `stability/normalizer.py`, `comparator.py`, `profile.py`, `reporting.py`; `tests/analysis/test_spatial_support_and_unsupported.py` |
| O5 | Reversal requires opposite signs and both estimates distinguishable from zero under `max(noise_floor, 1.96*SE)` | **Complete** | `analysis/stability.py`; `tests/analysis/test_uncertainty_aware_reversal.py` |
| O6 | `UNSUPPORTED` distinct from `INCONCLUSIVE` through profile, API, report, frontend; excluded from stability counts | **Complete** | engine/normalizer/profile/reporting, frontend client/components/views; backend and frontend regressions |
| O10 | Production-safe Compose defaults; development requires explicit override | **Complete (static verification)** | `docker-compose.yml`, `docker-compose.dev.yml`, `README.md`; `tests/security/test_production_hardening.py`; fail-closed startup check |
| O11 | Canonical capability map with corrected subdomain path scope and limitation | **Complete** | `representation/dimensions.py`, `api/services/dataset_service.py`; `tests/representation/test_capability_map_contract.py` |
| O12 | Source catalogue stays authenticated; banner corrected; frontend/backend/E2E aligned | **Complete** | `api/routes/sources.py`, `frontend/src/views/MultisourceView.tsx`; API and frontend tests |
| E1 | Acceptance on a byte-identical DB copy, read-only artifacts | **Executed and passed** | `docs/validation/LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md`; §4 below |

### 3.1 O3 semantics

Nested support is eligible only when the alternative bounding box is strictly
inside the baseline bounding box **and** the alternative declares
`dimension_role="spatial_subdomain"`. The comparison is then qualified as a
different geographic estimand (area-weighted mean over restricted support), and
the profile/report emit a nested-subdomain warning. A nested result is never
labelled as same-estimand stability. Partial overlap, disjoint, larger
alternative, or a declared subdomain without verifiable bounding boxes are
`INCOMPATIBLE_SUPPORT` and ineligible. Exactly one missing bbox with no declared
spatial change is `UNKNOWN_SUPPORT`: eligible, but explicitly qualified as
"identical support unconfirmed" with a profile warning.

The comparison record stores both bounding boxes, both areas, nesting status,
alternative area fraction, changed-support status, sample-size change, and the
human-readable qualification.

### 3.2 O5 semantics

`check_directional_reversal` receives both per-trend standard errors from the
paired bootstrap. A reversal requires opposite signs, practical significance,
and `abs(effect) >= max(noise_floor, 1.96 * SE)` on **both** sides. A missing,
non-finite, zero, or negative SE returns "no reversal" with an explicit reason.
Production call sites pass `se_baseline` and `se_alternative`; absence of
uncertainty can never silently confirm a reversal.

### 3.3 O6 boundaries

`UNSUPPORTED` is a distinct run outcome and comparison category. Unsupported
runs are excluded from valid-comparison, stability, instability, and RSI
evidence — including the RSI coverage denominator — and are reported through
`unsupported_count`. Historical records are read as stored and are not
rewritten. The frontend renders `UNSUPPORTED_ANALYSIS` distinctly from
`INCONCLUSIVE`.

---

## 4. E1 database acceptance

Acceptance ran only against:
- the byte-identical copy `scratch/acceptance_e1/oceanx_experiments.db`, and
- the original artifact tree under
  `C:\Users\admin\Desktop\Mini-Project\data\artifacts`, read-only.

| Item | Result |
|---|---|
| Real DB size | `21,262,336` bytes |
| Real DB SHA-256 (before and after) | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` |
| Copy SHA-256 before migration | identical to the real DB hash |
| Copy size | `21,262,336` bytes |
| Migration | v3 → v7 with verified durable backup |
| Backup SHA-256 | `fe257560aa1850b747b092ca782cf653e48e1fd4b11cf19af1f620cc93ac7a63` |
| Structural acceptance | **PASS** — integrity `ok`, 0 FK violations, 0 orphans, 2,517/2,517 artifact files present |
| API acceptance | **PASS** — health, dataset, catalogue auth (401 unauthenticated / 200 authenticated), experiments, summary, artifacts, results, comparisons, report |
| Real DB after acceptance | hash unchanged |
| Artifact repair `--apply` | not run |
| Post-migration copy SHA-256 | `D025BFA817845D1ADD043062D2F59BBE22889BF3D5A208F4774C297F13BDA76F` |

Full command ledger: `docs/validation/LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md`.

---

## 5. Verification results

Environment: Windows 11, Python 3.13.12, pytest 9.2.0, Node 24.12.0,
npm 11.6.2. Project interpreter:
`C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe`. Docker is not
installed.

### 5.1 Backend

| Gate | Command | Result |
|---|---|---|
| Full backend (excluding opt-in real NOAA) | `pytest tests/ -m "not real_noaa"` | **1,334 passed, 4 skipped, 17 deselected, exit 0** (4,125.97 s) |
| Collection identity | `pytest tests/ -m "not real_noaa" --collect-only` | 1,338 selected of 1,355 collected (17 deselected) |
| Focused regression batch (final tree) | `pytest` over the O1/O3/O5/O6/O10/O11 regression files, RSI, migration, and multisource auth tests | **118 passed, exit 0** (34.19 s) |
| Load-sensitive retry | `test_os_process_identity_helper_real_process_and_pid_reuse`, `test_committed_terminal_result_cannot_be_downgraded_by_stale_live_status`, `test_api_phase3_capabilities_and_validation` | **3 passed in isolation, exit 0** (the first two had failed once under concurrent demo load) |

**Final-tree re-verification (2026-12-11).** After the frontend responsive work
and the import-cycle fix, the API + security suites passed **231 tests with 2
symlink skips** (`233 selected, 1 real_noaa deselected`), and the regression
suite passed **96/96**. A fresh full-suite run was started but exceeded the
40-minute shell command limit at 48% with zero failures; it is therefore not
counted as a completed pass. The authoritative complete full-suite result
remains the **1,334 passed, 4 skipped** run above; the changed backend lines are
covered by the API/security and regression reruns.

A latent **circular-import defect** was found during this re-verification:
running `pytest tests/regression` alone failed collection with
`ImportError: cannot import name 'HarmonicRegression' from partially initialized
module 'oceanx.oceanx_engine.regression.harmonic'`. The cycle was
`regression.harmonic → analysis.contracts → analysis.__init__ → analysis.hac /
bootstrap / paired → regression.harmonic`. It did not affect normal application
startup because another import order initialized the packages first, but it made
the regression package non-standalone. The three analysis modules now import
`HarmonicRegression` lazily inside the functions that use it, and
`test_regression_package_imports_standalone_without_cycle` guards the behavior.
No numerical code or scientific value changed.

Skipped tests (not counted as passes):

| Test | Reason |
|---|---|
| `tests/ingestion/test_cache.py:339` | Symlink creation not permitted on Windows |
| `tests/security/test_local_source_path_hardening.py:114` | Symlink creation not permitted on Windows |
| `tests/security/test_local_source_path_hardening.py:128` | Symlink creation not permitted on Windows |
| `tests/packaging/test_distribution_assets.py:57` | Wheel build backend unavailable in this interpreter |

An earlier attempt on this same tree stopped at 96% with 15 cascading
`sqlite3.OperationalError: disk I/O error` failures confined to
`tests/test_p0_remediation.py`. The cause was environmental: the host volume
reached 0 bytes free because old generated pytest/venv temp trees had
accumulated. After removing those generated temp trees, that file passed
**11/11** in isolation and the suite was rerun; the result above is the
authoritative run. The invalidated attempt is not counted as a pass.

### 5.2 Real NOAA archive

| Run | Command | Result |
|---|---|---|
| Final-tree attempt | `pytest tests/ -m real_noaa` | 16 passed, **1 failed**, 1,338 deselected — the fixed 120 × 0.25 s (30 s) poll in `test_real_cached_noaa_oisst_api_orchestration_and_replay` observed `QUEUED` |
| Widened test alone | same node id | **1 passed in 69.65 s**, exit 0 |
| Final-tree authoritative rerun | `pytest tests/ -m real_noaa` | **17 passed, 1,338 deselected, exit 0** (552.58 s; 1,826 genuine daily files) |

Two wall-clock guards were widened during acceptance, with no assertion change:
the end-to-end platform poll (60 s → 240 s) and the orchestration test's fixed
120 × 0.25 s loop (→ 300 s time-based deadline). The archive is the genuine
1,826-file `data/cache` tree; no synthetic substitute was used.

### 5.3 Frontend, E2E, reproducibility, static checks

| Gate | Command | Result |
|---|---|---|
| Frontend unit/component | `npm run test` | **9 files, 83/83 tests passed, exit 0** (final-tree rerun, 213.65 s; includes the new responsive-selector regressions) |
| Frontend production build | `npm run build` | **exit 0** (tsc + Vite; only the pre-existing Plotly chunk-size warning) |
| Responsive E2E guard | `npx playwright test e2e/responsive_layout.spec.ts` | **passed, exit 0**; durable narrow-viewport regression in `frontend/e2e/responsive_layout.spec.ts` |
| Responsive production sweep | headless sweep of every view at 320/390/768/1024 px | **56/56 views checked, 0 overflows, 0 console errors, 0 page errors** (`scratch/final_audit/prod/responsive_sweep.json`) |
| E2E (synthetic) | `$env:OCEANX_PYTHON="C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe"; npm run test:e2e` | **2/2 passed, exit 0** (2.5 m final-tree rerun; `oceanx.spec.ts`, `multisource.spec.ts`). The override is required on this host because the repository-relative `.venv` does not exist here. |
| Replay guard regression (new) | `pytest tests/api/test_phase2_targeted_remediation.py::test_replay_rejects_non_terminal_experiment -q` | **1 passed, exit 0** |
| Replay regression file | `pytest tests/api/test_phase2_progress_and_replay.py -q` | **4 passed, exit 0** |
| Reproducibility tier 1 | `python scripts/run_reproducibility_harness.py --tier tier_1 --out scratch/reproducibility_acceptance/tier_1_final` | **8/8 passed, 0 failed, 0 blocked, exit 0** (final tree) |
| Reproducibility tier 2 | same `--tier tier_2 --out scratch/reproducibility_acceptance/tier_2_final` | **5/5 passed, 0 failed, 0 blocked, exit 0** (final tree) |
| Python compile | `python -m compileall -q oceanx tests scripts` | exit 0 |
| Whitespace | `git diff --check` | exit 0 (LF→CRLF warnings only) |

One typecheck defect was found and fixed during this gate: two existing
`research_workbench_evaluation.test.tsx` profile fixtures predated the O6
`unsupported_count` and `spatial_support_qualifications` fields. The fixtures
were completed; the build then passed. No assertion was changed.

The O10 static Compose regression uses PyYAML, which was already pinned in
`requirements.txt`; it is now also declared in the `dev` extra in
`pyproject.toml` so a clean development install can run the test.

### 5.4 Live application acceptance (final tree)

The running application was exercised end to end against the E1 database copy
and the original artifact tree (development key `key-tenant-alpha`), not the
real database. Existing artifacts were only read; the two newly launched
experiments each added a new directory. Evidence is retained under
`scratch/final_audit/prod/`, `scratch/final_audit/e2e/`,
`scratch/final_audit/recovery/`, and `scratch/final_audit/artifacts/` (untracked;
not part of the release).

| Gate | Method | Result |
|---|---|---|
| Section sweep | All 14 sections at 1440x900 and 390x844, authenticated | **PASS** - every section rendered substantive content; 0 console errors, 0 page errors, 0 HTTP 4xx/5xx after authentication |
| Mobile layout | `scrollWidth` vs viewport at 390 px, before/after fix | **PASS** - initial 512 px document width traced to the demonstration-stepper control row; after the responsive fix 390/390 px, 0 unclipped offenders |
| Dataset Explorer | `/info`, `/coverage`, `/grid-sample` timed directly | **PASS** - 178 ms, 1,532 ms, 4,113 ms; view ready in 4.7 s; 2 Plotly panels rendered at 562x340 |
| Dashboard launch | "Run Synthetic Benchmark" | **PASS** - `5f7de959-3206-4268-9cbf-583059ea0d42` COMPLETED, STABLE, RSI `0.9999999992163141`, 25.43 s |
| Report downloads | Markdown / JSON / CSV buttons | **PASS** - 15,341 B / 94,917 B / 870 B with correct filenames and substantive content |
| Input validation | Dataset date range, Configure date range | **PASS** - "End date must be strictly after start date." and "End date (2021-01-01) must be strictly after start date (2025-12-31)." |
| Workbench | baseline -> generate -> execute -> report -> replay | **PASS** - baseline `evcfg_89d9be73e9ffeba4`; 6 alternatives accepted, 3 invalid 0.1-degree upsamples rejected; `inv_d661db6a2e67` COMPLETED, STABLE, RSI `0.9856018249215123`; replay `EXACT_REPLAY`, `max_abs_diff=0`, all parity flags true across 6 runs |
| Replay guard | replay started while experiment non-terminal | **PASS** - `POST /replay/jobs` returned **400** for a QUEUED/RUNNING run; UI showed disabled "Awaiting Run Completion"; after completion it showed enabled "Verify Replay" |
| Restart recovery | backend killed and restarted mid-run, page reloaded | **PASS** - URL state (`?tab=provenance&exp=...`) preserved, run completed, 15 artifact rows, replay re-enabled; no console/network failures after completion |

Three defects were fixed during this gate:

1. **P1 reproducibility hazard** - replaying a non-terminal experiment could
   produce a false `NUMERICAL_MISMATCH` while artifacts were still being
   written (observed max diff 2.8356 during `RUNNING`; the same experiment
   later replayed `VERIFIED` at 0.0). Both synchronous and asynchronous replay
   now reject non-terminal experiments at the service layer (HTTP 400), and
   the Provenance button is disabled until the run is terminal. A deterministic
   regression test was added.
2. **P2 mobile overflow** - the stepper control row escaped the 390 px viewport
   by 122 px on every page. The row now wraps below `xl`, the stage select is
   width-constrained, and the reference pill is displayed only at `xl` and
   above. Re-measured overflow: 0.
3. **P3 blank chart placeholder** - the lazy Plotly fallback was an empty box
   during the first ~15 s chunk load. It now displays "Loading chart runtime...".
   Charts rendered correctly once loaded; no chart logic changed.

The previously suspected Dataset Explorer "hang" was a sweep-timing artifact:
the view needs 4.7 s cold, longer than the 2.2 s audit window.

### 5.5 Final acceptance-instance demonstration (`127.0.0.1:8021`)

The last run used the production frontend build served by the API, the
acceptance DB copy, the **original** 1,826-file NetCDF cache and artifact tree
read-only, and `scratch/acceptance_e1/sources_live` (a copy of the original
sources catalogue) so the ARGO/RAMA inventories were non-empty without opening
the original catalogue for writes.

| Check | Result |
|---|---|
| Browser execution of the 15-step script | **16/16 checks passed** (session plus 15 steps); 0 console errors, 0 page errors, 0 failed responses |
| Dataset definition | 5°–15°N / 80°–90°E; 1,600 cells / 1,517 ocean / 83 land; 2021-01-01 to 2025-12-31; 1,826 files, 100% coverage |
| Pilot retrieval | `exp_noaa_oisst_20210101_20251231` found via `#history-search`; COMPLETED; 5 representations; trend span `0.07944–0.08182 °C/yr` |
| Stability | 2 `STABLE`, 2 `INCONCLUSIVE`, 0 reversals, PROT ±0.010 |
| RSI | `0.600` displayed on Stability; 4/4 coverage; temporal 0.200 / spatial 0.999; provisional |
| Attribution | 98.2% temporal vs 1.8% spatial; DOMINANT `TEMPORAL_AGGREGATION`; explicit no-causality note |
| Multisource | ARGO 18 floats / 57 profiles / 8,152 QC levels; RAMA 1,141 profiles; colocation `UNSUPPORTED` |
| Interpretation | All 8 sections rendered; replay status `NOT_RUN` shown |
| Downloads | Markdown `17,392 B`; JSON `285,845 B`; CSV `895 B` |
| Security probes | **48/48 passed**, including cross-tenant ARGO/RAMA source reads returning 404 |
| Acceptance DB | SHA-256 `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A`, `21,843,968 B` — unchanged |
| Real DB / cache manifest / original catalogue | `687C280D...4089D` / `C29E5466...BE1A5` / `C7E91FFB...EF43` — all unchanged |

Evidence: `scratch/final_audit/demo/` (JSON, 13 screenshots, three downloaded
reports) and `scratch/final_audit/security_acceptance/security_probe.json`.

---

## 6. Fifteen-step demonstration

The demonstration was executed against the E1 copy with the real artifact tree
read-only, and repeated on the final tree. The API-level script passed **15/15
checks**, and the final browser execution against the acceptance instance passed
**16/16 checks** (session + 15 steps) with zero console errors, page errors, or
failed HTTP responses. The real database hash was re-checked at the end of each
run and was unchanged. Final browser evidence is under
`scratch/final_audit/demo/`; the runbook notes the deep-link/search path because
the pilot is older than the recent-50 selector.

| Step | Check | Result |
|---|---|---|
| 01 | API health | 200 |
| 02 | Dataset info (global and bbox) | 200 / 200 |
| 03 | Cache archive identity | 1,826 files + manifest |
| 04 | Persisted pilot experiment | direct experiment + status 200 |
| 05 | Representation results | 200; 5 representations |
| 06 | Trend estimates | span `0.07944`–`0.08182 °C/yr` |
| 07 | TOST stability | 2 `STABLE`, 2 `INCONCLUSIVE`, 0 reversal |
| 08 | Capability map | 7 canonical dimensions; 4 executable |
| 09 | Attribution | present for 4 comparisons |
| 10 | Catalogue authentication | 401 unauthenticated / 200 authenticated |
| 11 | Deterministic scenarios | S1 stable, S2 attenuation, S3 disappearance, S4 reversal, S5 inconclusive, S6 interaction all as declared |
| 12 | Report | 200; overall `INCONCLUSIVE` |
| 13 | Provenance and artifacts | 200 / 200; 15 artifacts |
| 14 | Markdown export | 200; 15,278 bytes |
| 15 | Classification matrix | Stable, Weakened, Disappeared, Reversed, Different explanation, Inconclusive, Unsupported all distinguishable |

The table above is the API-level script. The browser run follows the runbook's
15 screens and additionally verifies the RSI panel on Stability (`0.600`,
provisional), all eight interpretation sections, the `NOT_RUN` replay state, and
the three real report downloads.

Classification distinction:
- **Live empirical (pilot):** `STABLE` (2 spatial comparisons), `INCONCLUSIVE`
  (2 temporal comparisons).
- **Deterministic fixtures/benchmarks:** `WEAKENED`, `DISAPPEARED`,
  `DIRECTIONAL_REVERSAL`, `DIFFERENTLY_EXPLAINED`, `UNSUPPORTED`.
- **Not claimed:** that the empirical pilot contains a weakened, disappeared, or
  reversed finding.

Benchmark ground-truth accuracy: `1.0` across the six declared scenarios.
Unsupported-profile fixture: overall `UNSUPPORTED`, `unsupported_count=1`,
`valid_comparisons=0`.

Runbook: `docs/validation/MVP_DEMONSTRATION_RUNBOOK.md`.

---

## 7. Scientific governance position (unchanged)

| Item | Value |
|---|---|
| Overall finding | `INCONCLUSIVE` |
| Seasonal calibration gate | `CALIBRATION_NOT_ACCEPTED` |
| `SCIENTIFICALLY_VALIDATED` | `0` |
| RSI | provisional |
| Canonical RSI | `0.5959143907173985` |
| Reproducible RSI mean | `0.5995581764290283` |
| Canonical RSI reproducibility | **not reproducible**; disclosed, not rewritten |
| Depth stability | unsupported on surface-only OISST |
| ARGO / RAMA / BOBOA ingestion | not implemented |
| Causal attribution | not claimed |

Passing software tests do not validate the oceanographic hypothesis. The
decision thresholds, calibration corridor, and holdout results were not changed
by this work.

---

## 8. Documentation delivered

| Document | Purpose |
|---|---|
| `SCIENTIFIC_METHOD_AUDIT.md` | Implemented method vs specification |
| `SCIENTIFIC_DECISION_BRIEFS.md` | Approved decisions O3/O5/O6/O10/O12 and implementation |
| `REPRESENTATION_DIMENSION_VALIDATION.md` | Which dimensions execute and under what scope |
| `OCEANX_CLAIM_EVIDENCE_REGISTER.md` | Claim → evidence → permitted wording |
| `LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md` | E1 copy/migration/acceptance ledger |
| `REPRODUCIBILITY_PROTOCOL.md` | Tiers, commands, mismatch handling |
| `KNOWN_LIMITATIONS.md` | Scientific and operational limitations |
| `MENTOR_QA_EVIDENCE_MATRIX.md` | Questions a reviewer will ask, with evidence |
| `MVP_DEMONSTRATION_RUNBOOK.md` | Reproducible 15-step demonstration |
| `FINAL_EVIDENCE_INDEX.md` | Map of all evidence |
| `FINAL_REMAINING_ISSUES_AUDIT.md` §12 | Prompt 3 remediation log |

---

## 9. Limitations and what was not verified

1. **Scientific validation is not claimed.** The hypothesis remains
   `INCONCLUSIVE`; calibration is not accepted.
2. **Canonical RSI is non-reproducible.** The reproducible mean is
   `0.5995581764290283`, not `0.5959143907173985`. The canonical value is
   disclosed and preserved, never rewritten.
3. **Docker/Compose runtime was not executed.** Docker is not installed on this
   host. O10 was verified by static YAML regression tests, code review, and a
   production fail-closed startup check. No container launch is claimed.
4. **`.env.example` could not be edited.** The host permission layer denied the
   edit. The base Compose file hardcodes `OCEANX_ENV=production`,
   `OCEANX_DEV_MODE=0`, and manual migration, so a copied `.env` cannot switch
   the base stack to development mode. The example file is still labelled
   local-development-only in `README.md`.
5. **Surface-only evidence.** OISST is surface SST; no depth-resolved stability
   is claimed. ARGO/RAMA/BOBOA ingestion is not implemented.
6. **Environment skips.** Four test cases are skipped for host reasons: three
   symlink-creation tests (not permitted on Windows) and one wheel-build test
   (packaging backend unavailable in this interpreter). They are reported as
   skips, not passes.
7. **Two load-sensitive tests.** `test_os_process_identity_helper_real_process_and_pid_reuse`
   and `test_committed_terminal_result_cannot_be_downgraded_by_stale_live_status`
   failed once under concurrent load and passed when re-run in isolation. Their
   wait budgets were widened (seed/replay 45 s → 180 s; process join 30 s → 120 s)
   without changing any assertion; the authoritative full-suite result is
   recorded in §5.
8. **Live pilot scope.** The persisted pilot contains 5 representations and 4
   comparisons (2 `STABLE`, 2 `INCONCLUSIVE`). It does not empirically exhibit
   weakened, disappeared, or reversed behaviour; those are fixture/benchmark
   demonstrations.
9. **Real-NOAA suite timing.** On the first full real-NOAA run, the end-to-end
   platform test polled for 60 s while the investigation was still `RUNNING`;
   the test passed in isolation in 90 s. The poll budget was widened to 240 s
   with no change to the `COMPLETED` assertion, and the same test's replay/seed
   wait budgets were widened from 45 s to 180 s. A second fixed-iteration poll
   in `test_controlled_investigation_engine.py` (120 × 0.25 s = 30 s) observed
   `QUEUED` under the same host load; it now uses a 300 s time-based deadline,
   again with no assertion change. The authoritative rerun result is recorded
   in §5.2. These were wall-clock timeouts under suite load, not changed
   scientific assertions.
10. **Delivery is a branch push, not a merge.** The user authorized publishing
    `reconcile/local-improvements`; no merge, PR, force-push, or history rewrite
    was performed.
11. **Live-UI evidence is scratch-only.** Screenshots, JSON captures, and
    downloaded reports under `scratch/final_audit/` are untracked and excluded
    from the release. The in-app browser screenshot tool was unavailable (tab
    visibility), so headless Playwright was used for captures; console,
    page-error and network assertions came from the authenticated browser
    session.
12. **Cold-start latency is disclosed.** On the dev server the first Dataset
    Explorer load takes ~4.7 s (grid sample 4.1 s) and the first Plotly mount
    ~15 s while the 4.66 MB chart chunk loads. A visible "Loading chart
    runtime..." fallback now covers that interval. This is a performance
    limitation, not a correctness defect.
13. **The original artifact tree was additively extended.** The two live
    UI-launched synthetic experiments (`5f7de959-3206-4268-9cbf-583059ea0d42`
    and `26d3a9fc-f7b6-4195-9a8d-cf50059472b0`) created new directories with 15
    files each under `data/artifacts/tenant_alpha`. The final acceptance demo
    only read the tree. No existing artifact file was modified, and the real
    database hash is unchanged. The original source checkout was not edited.
14. **The final full-suite rerun was not completed.** It reached 48% with zero
    failures before the 40-minute shell limit stopped it. The complete
    full-suite pass from the prior tree plus the final API/security and
    regression reruns provide the verification basis; the incomplete run is
    reported as incomplete, not as a pass.

---

## 10. How to reproduce

1. Read `REPRODUCIBILITY_PROTOCOL.md`.
2. Reproduce E1 from `LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md`; never migrate the
   real database.
3. Run the focused suites, the full backend suite, the real-NOAA suite, frontend
   tests, E2E, and reproducibility tiers 1–2 with the exact commands in §5.
4. Run the demonstration with `MVP_DEMONSTRATION_RUNBOOK.md`.
5. Compare results with the committed evidence in
   `docs/evidence/reproducibility/`; do not overwrite it.

---

## 11. Release identity

| Item | Value |
|---|---|
| Branch | `reconcile/local-improvements` |
| Base HEAD before this remediation | `19865019f9d2ce061560b6c26bb3b40a209aaa68` |
| Release commit | `276524479bac1486333535dc2cc3623aefd2cf87` |
| Documentation commit | `ce13e2c7aa8e09e63b5ed733ee92530adcc13a0d` |
| Correction commit | `d59f778069bdc16da75f89b3285df4743146fc9e` |
| Final hardening commits | `be9c0310ec1ba5e77b3c17529969f1444618f09f` (six responsive views, E2E guard, frontend tests); `831d2d8909db10709a653bcee6511c923aec888a` (import-cycle fix, regression test) |
| Documentation commit (2026-12-11 release) | `2e92e0d3e3f0245b9b7abda62c1c20a5a940057a` |
| Original checkout | `C:\Users\admin\Desktop\Mini-Project` — source tree not modified; artifact root additively extended by 2 new experiment directories (no existing file changed) |
| Real database | unchanged (`687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D`, 21,262,336 bytes) |
| Prompt 6 audit base | `03b39cb485a5e5bbf3ed295f664dde36005edb83` |
| Final local release commit | this commit — final integration audit; local only, not pushed |
| Push / merge / PR | 2026-12-11 release pushed to `origin/reconcile/local-improvements` up to `2e92e0d`; no force, merge, or history rewrite. The Prompt 6 release commit is not pushed. |

---

## 12. Final classification

**DEMONSTRABLE WITH LIMITATIONS.**

This is a software-readiness classification, not a scientific validation claim.
The software is demonstrable end to end within its declared scope, with
traceable evidence and honest separation of empirical from synthetic results.
It is not a scientifically validated product: the finding is `INCONCLUSIVE`,
calibration is not accepted, the canonical RSI is not reproducible, Docker
runtime was not exercised, and only surface OISST is covered.
