# E2E and Reproducibility Report

Owner: Agent 5 (quality and workflow validation). Audit date: 2026-12-17.
Tree: `reconcile/local-improvements` at `a7328db` plus the uncommitted work. Commit `43e6a35`
(documentation only) landed while this report was being written.
Governance is unchanged: `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`.

**Update, 2026-12-18.** Section 11 describes a new browser test that covers the whole chain on
synthetic data with a known trend. Sections 2 to 9 record the 2026-12-17 audit, which was
read-only. The replay problems R1 to R8 in section 2.1 describe the code before commit `0c73d1a`.

## 1. Task

Decide whether replay proves what it claims, find the missing links in the chain from
investigation creation to replay, give safe commands for the Playwright runs, map test
coverage, and list misleading tests and tests that CI hides.

## 2. Initial findings

### 2.1 Replay verdict

**Replay does recompute, and it does apply temporal windows. It compares too little, and it
can say "verified" when it should not.**

There are two separate replay paths.

| | Registered experiment | Controlled investigation |
|---|---|---|
| Endpoint | `POST /api/v1/experiments/{id}/replay` | `POST /api/v1/investigations/{id}/replay` |
| Recomputes? | Yes. A new process re-runs `ExperimentRunner` from the stored manifest into an empty temporary database (`oceanx_engine/orchestration/worker.py:430-482`) | Yes. It re-runs the baseline and every alternative in the same process (`investigation_engine.py:1794-1827`) |
| Tolerance | 1e-12 (`orchestration_service.py:163`) | 1e-12 for `EXACT_REPLAY`, 1e-6 for `COMPATIBLE_REPLAY` |
| Compared | Trend, HAC SE, seasonal amplitude and phase, delta trend, paired SE, TOST p-value, equivalence, stability status, reversal, RSI fields, scientific provenance hash | Effect estimate, delta trend, outcome status, stability status, lineage hash |
| Not compared | Comparison status, attribution, confidence intervals, effective SE, SE method | Any standard error, TOST p-value, confidence intervals, RSI, overall stability, attribution |

**Temporal windows.** The window is stored in the manifest and the replay worker uses the same
runner, so it is applied. I checked this on a temporary database with copied NOAA days for
2021-2022 and a JJAS alternative. Normal replay returned `VERIFIED` with a maximum difference
of 0.0. I then re-ran the replay worker with the window filter switched off: the alternative's
trend moved from -0.2806 to -0.0245 °C/yr, so the parity rules would reject it. (These numbers
come from a 10-replicate software probe. They are not scientific results.)

No committed or uncommitted test replays a windowed experiment.

**Problems confirmed by running the code on temporary databases:**

| # | What was done | Replay result |
|---|---|---|
| R1 | Real-data experiment that ended `FAILED`, with no comparison result and no RSI | `VERIFIED`, with numerical and classification parity both true. Two missing values count as a match (`orchestration_service.py:3520-3522`) |
| R2 | Stored comparison status changed to `FAILED` | `VERIFIED`. The worker returns the status but nothing compares it |
| R3 | Stored attribution dimension changed from `temporal_window` to `spatial_resolution` | `VERIFIED` |
| R4 | Investigation: all alternative SEs set to 99 | `EXACT_REPLAY` |
| R5 | Investigation: TOST p-value set to 0.999 and the 90% CI changed | `EXACT_REPLAY` |
| R6 | Investigation: RSI set to 0.01 and overall stability set to `UNSTABLE` | `EXACT_REPLAY` |
| R7 | Investigation: effect estimate and delta trend deleted | `EXACT_REPLAY`. A missing value is scored as zero difference (`investigation_engine.py:1859-1864`) |
| R8 | Investigation: lineage hash overwritten with zeros | `COMPATIBLE_REPLAY`, `replay_verified=true` |
| R9 | Control: effect estimate changed by 0.5 | `FAILED_MISMATCH`, correct |

R1 used copied 2021 data and replayed an unaltered run; R2 to R9 altered the stored result first.
For R2 and R4 to R6 I also confirmed that the API served the altered value. In R1 the replay
did reproduce the failure, but the UI shows a green `VERIFIED` panel
(`frontend/src/views/ProvenanceView.tsx:508`), which a reader will take as a verified finding.

Also found by reading, not executed:

- `COMPATIBLE_REPLAY` needs only matching classifications and a maximum difference under 1e-6
  (`investigation_engine.py:1881`). Baseline, run-count and lineage parity can all be false
  and `replay_verified` is still true.
- The comment at `investigation_engine.py:1804` says SE is compared. Lines 1806-1810 compare
  only trends.
- The scientific provenance hash does not include the window
  (`provenance.py:147-173, 301-344`). The manifest hash does.

### 2.2 The chain: what is missing

**When audited, no single test proved the whole chain** (section 11 adds one). The nearest was
`frontend/e2e/oceanx.spec.ts:3`, which uses the real UI, real API and real engine with no mocks,
from creation to a `VERIFIED` replay.

| Link | Proved by `oceanx.spec.ts`? | What is missing |
|---|---|---|
| Creation | Yes (lines 35-44) | - |
| Baseline | Partly (line 53) | Checks that a `REP_0` panel is visible. No baseline trend is checked |
| Representation change | Partly (lines 52-56) | Opens the comparison drawer. No value is checked |
| Comparison | **No** (lines 60-61) | Checks the margin label and a "Sampling Sub-Index" heading. Never reads a classification |
| Attribution | **No** (lines 64-65) | Checks two headings. Never reads a dimension or weight |
| Persistence | Partly | Run appears in history. Stored values are not compared with the UI |
| Replay | **No** (line 82) | Checks that the panel contains `VERIFIED`. The panel always contains that word in its fixed explanatory text, so a failed replay would pass too. `frontend.test.tsx:485` has the same weakness |

**The input data makes this weaker.** The synthetic dataset repeats the same map every day
(`oceanx/benchmarks/synthetic_oisst.py:37-41`, documented as DEF-042). Every trend is about
1e-15, every HAC SE is zero or degenerate, and comparisons come out `STABLE` with p = 0. These
runs prove that the software connects. They cannot show that instability is detected or that
attribution is right. The benchmark and analysis tests use varying data, but they call the
statistics directly instead of going through the API.

The opt-in real tests do not close the gap:

- `workbench_evaluation.spec.ts:23` uses real NOAA data for 2023-2024 and checks
  `EXACT_REPLAY` (line 147), but it checks no classification or attribution value, and its
  replay has the gaps in R4 to R8.
- `tests/integration/test_impl05_end_to_end_platform.py:52` covers the same path through the
  API. Its docstring promises "attribute instability", but it asserts no classification and no
  attribution. Line 170 checks only that the RSI is not null.

**Windows on the registered path cannot be reached from the UI.** The new runner support is
used by `POST /api/v1/evidence/experiments`, which the frontend never calls. The Workbench
offers seasons (`ResearchWorkbenchView.tsx:322`) through controlled investigations. No
Playwright test selects one.

### 2.3 Coverage matrix

Key: **V** checks scientific values, **S** checks status or structure, **R** checks only that
something renders, **M** mocked response or injected failure, **-** none found. "Static" means
the constant synthetic dataset. Unless marked M, cells use the real engine and API.

| Workflow | Backend | Playwright synthetic | Playwright real (opt-in) |
|---|---|---|---|
| Investigation creation | S `test_e2e_scenarios.py:62`; S `test_impl05...:84` (real data) | S `oceanx.spec.ts`, `phase4_final_verification.spec.ts:205` | S `workbench_evaluation.spec.ts` |
| Data selection | V `test_coverage_semantics.py` | V `oceanx.spec.ts` (day counts, ocean area) | S (422 for a span under 365 days) |
| Baseline analysis | V engine only; API tests check "not null" | R | V `phase4c_p1.spec.ts:39-40`, stored rows, not recomputed |
| Representation configuration | V `test_representation_generators.py` | S subdomain validation | S accepted and rejected counts |
| Execution | S static | S static | S real data |
| Stability comparison | V `tests/analysis`, `tests/benchmarks` (engine); API checks an allowed list | R; subdomain test accepts any of six categories (`:337-344`) | R |
| Attribution | S dimension name; weights sum to 1 (`test_phase3_multidim_pipeline.py:146`) | R; M in `phase3_scientific_scope.spec.ts` | V stored rows (`phase4c_p1.spec.ts:41-42`) |
| Persistence | V `test_persistence.py`, `test_reproducibility.py:120` | S results match exports (`phase4_final...:347-392`) | S replay history |
| Replay | V static (`test_backend_completion.py:358`); real data in `test_noaa_real_data_integration.py:126` | S `VERIFIED` text | S `EXACT_REPLAY` |
| Provenance and reporting | S | S | V stored rows |
| Failed runs | M injected failures; S real missing data (`test_e2e_scenarios.py:250`) | - for a failed run; M for HTTP errors | - |
| Partial runs and resume | M `test_controlled_investigation_engine.py:264,534` (engine level) | - | - |
| Several configurations in one run | S 8 representations, static (`test_phase3_multidim_pipeline.py:85`) | S default suite | S |
| Repeated-run reproducibility | V static (`test_reproducibility.py:29`) | - | - |
| Ingestion, then analysis | S OISST cache (real_noaa). ARGO ingest then colocation: V `test_phase4b_multisource.py:74` | - | S ingest only |
| Depth workflow | V `tests/multisource` (fixture data), descriptive | R labels only | V stored depth rows; S depth metadata |
| Multisource workflow | V `tests/multisource/test_pipeline.py` (fixture data) | R `multisource.spec.ts` | S `multisource_auth.spec.ts`; M for the 500 errors |

### 2.4 Test counts

Counted from source. There are no parametrised Playwright tests.

| Mode | Tests | Files |
|---|---|---|
| Synthetic (default) | **39** | beginner_experience 9, workflow_navigation 9, phase2_data_states 8, prompt4_workflow 5, phase4_final_verification 4, and one each in multisource, oceanx, phase3_scientific_scope, responsive_layout |
| Real (opt-in) | **9** | multisource_auth 5, prompt4_real_reliability 2, phase4c_p1 1, workbench_evaluation 1 |

The "39/39" claim matches the number of tests in the code. It is *recorded*, not re-verified:
the specs and the UI have changed since. One synthetic test can skip itself at run time
(`workflow_navigation.spec.ts:392`), so a pass may read "38 passed, 1 skipped". Only two of the
39 launch an experiment from the UI and wait for it to finish. Most of the rest cover
navigation, layout and wording.

### 2.5 Weak or misleading tests

1. `tests/representation/test_seven_dimension_evidence_package.py` (new, uncommitted). It
   compares a stored results file with constants matching that file (for example lines 96-117).
   It recomputes nothing. A pass means the file has not changed, not that the results are right.
2. The same file will probably **fail** in CI. Line 342 requires ARGO and RAMA files that git
   ignores, and the test has no `real_noaa` marker. (Inferred from `git ls-files data`; not run
   in a clean checkout.)
3. `frontend/e2e/beginner_experience.spec.ts:158`, "unsupported capabilities stay unsupported",
   now expects `PARTIALLY_IMPLEMENTED`.
   `test_unsupported_capabilities_are_never_advertised_as_executable` in
   `test_capability_map_contract.py` has the same problem. Both names are now wrong.
4. Capability expectations were edited together with the code in four backend and frontend
   areas (4/7 to 5/7 executable). These tests pin a declaration. They are not evidence that the
   capability works. `temporal_window` does have separate execution evidence (section 2.1).
5. `test_registered_experiment_window_guard.py` replaced a refusal test with execution tests.
   The new checks are sound: 122 retained days and months 6 to 9. They use static data, so they
   cannot show a changed trend, and they do not cover replay.
6. `tests/analysis/test_phase7_4_multisource.py` reads a stored JSON file. The line 64 docstring
   says the stress tests "execute". They do not.
7. `phase4_final_verification.spec.ts:337-344` accepts any of six categories, and
   `test_phase6_api_authenticated.py:176` accepts "unavailable" as an attribution.
8. `prompt4_real_reliability.spec.ts:99-117` passes whether the download works or fails, and
   skips the check if the button is absent.
9. Timing: `test_coverage_cache.py:269` (`warm_s < cold_s`), `test_stress_and_performance.py:148`
   (50 fits under 2 s), and `test_backend_completion.py` lines 203, 221, 234 and 1196, which
   allow 10 to 30 s for real worker processes. These can fail on a busy machine with no defect.
10. Shared state: `test_backend_completion.py:881-898, 942, 1215-1229, 1438-1456`,
    `test_phase2_progress_and_replay.py:377-420` and `test_phase2_targeted_remediation.py:255-293`
    list `oceanx_replay_*` folders in the shared temp directory. Any other replay on the machine
    can break them.

Broad `except Exception` in tests is limited to cleanup and junction-permission handling. I
found no test that hides a failed assertion that way.

### 2.6 What a green CI hides

- **Playwright never runs on a push or pull request.** The job needs a manual
  `workflow_dispatch`, and then runs only the synthetic mode.
- 17 tests are marked `real_noaa`. CI runs 3 of them on an 11-day archive. The other 14 never
  run in CI, including every real-data analysis and replay test.
- Two data-dependent tests have no marker, so CI skips them quietly:
  `test_p1_remediation.py:232` (production database) and
  `test_representation_generators.py:315` (2024 cache).
- Both real-data end-to-end tests named in section 2.2 are in the group that never runs.

## 3. Changes

The audit itself changed nothing. Later changes are in section 11.

## 4. Files affected

`docs/FINAL_SPRINT/E2E_AND_REPRODUCIBILITY_REPORT.md`. Probe scripts and temporary databases were
kept outside the repository.

## 5. Tests

### 5.1 Run during this audit

| Command | Result |
|---|---|
| `.venv/Scripts/python.exe -m pytest tests/orchestration/test_registered_experiment_window_guard.py tests/representation/test_seven_dimension_evidence_package.py --basetemp=<scratch>/pt -p no:cacheprovider -q` | All passed |
| `... -m pytest tests --collect-only -m real_noaa ...` | 17 tests collected, none run |
| `probe_replay.py`, `probe2.py` (scratch) | Section 2.1. The first `probe2.py` run stopped on an error in the script after R1; it was corrected and completed on the second run |

### 5.2 Safe Playwright commands

What a run touches:

- **Port** 8019, one worker, no server reuse. The run fails if the port is busy.
- **Database, artifacts, sources:** a new `oceanx-e2e-*` folder in the temp directory. The
  seeder refuses any target inside the repository.
- **`data/oceanx_experiments.db` and `data/artifacts`:** the synthetic mode does not read them.
  `npm run test:e2e:real` reads them but does not write them. It opens the database read-only
  and copies one experiment (`scripts/seed_e2e_fixtures.py:237`).
- **`data/cache`:** the real mode reads it directly. Remote downloads are on by default, so a
  missing day could be downloaded into it. All 731 days for 2023-2024 are present.
- **Git-tracked files can be overwritten.** The synthetic run saves screenshots to
  `docs/validation/phase2-assets`, `phase3-assets` and `phase4-assets` (63 tracked files, all
  clean on 2026-12-17 at 23:02), although
  `frontend/e2e/README.md` describes full isolation.
- The server serves `frontend/dist`, and the test command does not rebuild it. Build first.

Wait until the backend suite has finished: both start replay workers (section 2.5, item 10).

```powershell
# from the repository root
Get-NetTCPConnection -LocalPort 8019 -ErrorAction SilentlyContinue   # must print nothing
git status --short docs/validation                                   # record the state before the run
Get-FileHash data\oceanx_experiments.db, data\cache\cache_manifest.json, data\sources\multisource_catalog.db

cd frontend
npm run build
$env:OCEANX_E2E_KEEP_RUN_DIR = '1'
Remove-Item Env:OCEANX_E2E_RUN_DIR, Env:OCEANX_E2E_RUN_ID, Env:OCEANX_E2E_REAL_FIXTURES -ErrorAction SilentlyContinue

npx playwright test e2e/oceanx.spec.ts e2e/phase4_final_verification.spec.ts   # core workflow first
npm run test:e2e                                                               # all 39
npm run test:e2e:real                                                          # 9 real-fixture tests

cd ..
Get-FileHash data\oceanx_experiments.db, data\cache\cache_manifest.json, data\sources\multisource_catalog.db
git status --short docs/validation
```

The three hashes must match before and after. Review changed screenshots before deciding
whether to keep or restore them. The matching Chromium build (1255) is already installed, and
the real-mode database, catalogue and cache are present in this worktree.

### 5.3 Final runs (2026-12-18, by the lead)

All runs used commit `3d85357` with a fresh UI build and no other agents active.

| Run | Started | Passed / failed / skipped | Hashes unchanged | Notes |
|---|---|---|---|---|
| Full backend suite | 01:33 | 1,578 / 0 / 6 | Yes | 35 min. Five skips need symlinks, one needs a wheel build |
| Backend, genuine NOAA data | 02:09 | 19 / 0 / 0 | Yes | 6 min |
| Synthetic browser suite, 41 tests | 02:15 | 41 / 0 / 0 | Yes | 7 min. Includes the two tests in section 11 and the core workflow |
| Real-fixture browser suite, first run | 02:22 | 8 / **1** / 0 | Yes | Test 4 of `multisource_auth.spec.ts` timed out waiting for a response. Windows logged brief standby events at 02:23 to 02:25, then slept until 02:59 |
| Real-fixture browser suite, rerun | 03:01 | 9 / 0 / 0 | Yes | 3 min, no standby events. No code was changed between the runs |
| Frontend unit tests | 01:31 | 201 / 0 / 0 | - | Typecheck and lint also pass; lint gives four warnings |

Standby is the likely cause of the one failure, because the same code then passed. It was not proved.
The synthetic run overwrote 37 tracked screenshots. They were put back to the committed versions.

### 5.4 Tests to add, in order

1. Replay of a `FAILED` experiment must not return `VERIFIED` (R1).
2. Investigation replay must report a mismatch when a stored SE, p-value, CI, RSI, overall
   stability or lineage hash differs, or when a value is missing (R4 to R8).
3. Experiment replay must report a mismatch when comparison status or attribution differs
   (R2, R3).
4. API test: run a JJAS window on data that varies in time, replay it, require `VERIFIED`, then
   disable the filter in the replay and require a mismatch.
5. API test on synthetic data with a known trend and a planted instability: assert the exact
   classification and attributed dimension. This needs a time-varying synthetic option.
6. Extend `oceanx.spec.ts` to fetch `/results` and compare classification, attribution and
   trend with the screen, then check the replay difference and parity flags.
7. Playwright: a failed run and a resumed partial run, seen in the UI.

Status on 2026-12-18: commit `0c73d1a` fixed the comparison and added backend tests for items 1
to 3 (not reviewed here). Section 11 covers items 5 and 6 in the browser, and the failed-run half
of item 7. Items 4 and the resumed-run half of 7 are still open.

## 6. Evidence

Code references are given inline. Section 2.1 comes from the probe scripts, which used temporary
databases and copies of the 2021-2022 NOAA files. After the probes, the modification times of
`data/oceanx_experiments.db`, `data/cache/cache_manifest.json` and
`data/sources/multisource_catalog.db` still predated this audit.

## 7. Limitations

- The existing Playwright specs were not run, so statements about them come from reading them.
- The R4 to R9 investigation cases used static synthetic data. They test the comparison rules,
  which do not depend on the data.
- A case that altered the stored effective SE of an experiment was inconclusive, because the API
  recalculates that value when serving it. It is not counted above.
- The matrix covers the suites named in the task. Not every backend test was read line by line.
- Whether the timing tests actually fail under load: NOT_ASSESSED.
- Replay across different machines or library versions: NOT_ASSESSED.

## 8. Dependencies

- The owner of replay code must decide what `VERIFIED` means for a failed run and which fields
  parity must cover.
- The new evidence-package test needs a marker or tracked inputs before it is committed.

## 9. Conflicts

- The probes ran replays between about 22:46 and 23:01 local time and used the shared temp
  directory. If the orchestrator's backend suite was running then and failed at one of the
  locations in section 2.5 item 10, rerun that test alone before treating it as a defect.
- `frontend/e2e/README.md` lists two synthetic specs. There are nine. It also omits
  `prompt4_real_reliability.spec.ts` from the real mode.

## 10. Final status

**PARTIALLY_COMPLETE.** The audit questions are answered and the full-chain test passes. The final runs
are in section 5.3.

## 11. Full-chain browser test (2026-12-18)

### 11.1 What was built

| File | Purpose |
|---|---|
| `frontend/e2e/full_chain.spec.ts` | Two tests: the full chain, and a run that cannot produce a finding |
| `tests/fixtures/synthetic_datasets.py` | New time-varying generator and a function that gives its true trend. Existing generators are unchanged |
| `frontend/e2e/harness/time_varying_synthetic/sitecustomize.py` | Switches one backend to the new generator. Used only by this spec |
| `frontend/src/views/ProvenanceView.tsx` | Display fix (section 11.4) |
| `frontend/src/test/frontend.test.tsx` | One new test for that fix |

The spec starts its own backend on a free port, with its own database and data folder inside the
isolated run directory. The shared Playwright backend and `playwright.config.ts` are unchanged, so
the other 39 tests still get the stock data.

The data has a trend of 0.15 °C/yr south of 10°N and 0.25 °C/yr north of it, a 1.2 °C annual cycle
and daily noise. A northern subdomain therefore has a known, different trend.

### 11.2 Result

```powershell
cd frontend
npm run build      # required: the dist folder from 17 December lacks the display fix
npx playwright test e2e/full_chain.spec.ts
```

**2 passed in 1.9 minutes**, 2026-12-18 at 01:28, on `f56978e` plus the uncommitted work. This run
used a fresh UI build in a temporary folder (through `OCEANX_FRONTEND_DIST`), so
`frontend/dist` was not rebuilt. An identical spec also passed at 01:19. Two earlier runs failed on
mistakes in the test: it read a table before it had loaded, and it expected `VERIFIED` where the
report screen says `PASSED`.

The hashes of `data/oceanx_experiments.db`, `data/cache/cache_manifest.json` and
`data/sources/multisource_catalog.db` did not change, and no tracked screenshot changed. The
existing generator in `tests/fixtures/synthetic_datasets.py` gives byte-identical output to the
committed version in three configurations. The production generator file is unmodified, and its
existing contract test (`test_def042_synthetic_oisst_static_map_contract`) passes.

Values from an API run with the same settings as the first test:

| | True | Estimated | Label |
|---|---|---|---|
| Baseline trend (°C/yr) | 0.2018 | 0.2024 (HAC SE 0.0020) | - |
| Weekly minus baseline | 0 | -0.0004 | `STABLE` |
| Monthly minus baseline | 0 | +0.0004 | `STABLE` |
| Northern subdomain minus baseline | +0.0482 | +0.0481 | `UNSTABLE` |

Control: the same tests on the stock constant data and the 17 December UI build **both failed**, as
they should. The first failed on the baseline trend, the second on the missing `NOT ASSESSED` text.

### 11.3 What it proves, and what it does not

It proves, through the real UI, API, engine and worker processes, with no mocks:

- The displayed baseline trend is within 0.005 °C/yr of the true value, and its SE is above zero.
- Time averaging is labelled `STABLE` and the planted difference is labelled `UNSTABLE`, each
  consistent with the 90% interval on screen.
- The comparison table ties the instability to `spatial_subdomain`.
- Replay shows `VERIFIED` with numerical and classification parity both `MATCHED`.
- The downloaded JSON and CSV match the screen at the displayed precision.
- The synthetic label and governance status are visible on the results, replay and report screens,
  and none of a fixed list of validation claims appears there or in the Markdown report.
- A run without a finding shows `FAILED` on replay, with the reason, in the replay panel, the JSON
  export and the report.

It does not prove:

- Anything about real ocean data, calibration or scientific validity.
- That the "10 days available" check concerns the analysed data. That screen reads the seeded
  cache. The experiment generates its own three years.
- Correct classification in general. It covers one seed, one planted effect about five times the
  margin, and no `INCONCLUSIVE` or reversal case.
- Spatial coarsening, sampling, seasonal windows, depth, multisource, resume, or the Workbench
  investigation path with its separate replay.
- Every possible misleading phrase. The wording check is a fixed list.

### 11.4 Defects found

1. **Fixed.** For a run without a finding, the replay panel showed `DIVERGED`, `MISMATCHED` and
   "Max Diff: 0.000e+0" next to a message saying the replay reproduced the same outcome. It now
   shows `NOT ASSESSED`. Replays that list real mismatches still show `DIVERGED`.
2. **Open, backend.** The attribution summary ignores subdomain results. In this run it names
   `temporal_aggregation` as the largest observed difference with a 100% share, from a difference
   of 0.0004 °C/yr, while the subdomain difference is 0.0481. The cause is
   `oceanx_engine/analysis/attribution.py:290-310`, which ranks only temporal, spatial-coarsening
   and sampling differences. The Attribution screen and the exported `dominant_dimension` both
   carry the wrong value. The test does not assert this field, so it neither hides nor pins it.
   **Partly fixed afterwards** (`86cd56f`, `3d85357`): the sentence names the omitted dimensions, and
   every label now says "Largest among cadence, grid and sampling". The calculation and the exported
   field are unchanged.
3. **Fixed afterwards** (`9578be4`). `oceanx.spec.ts` and one frontend test could not fail on a bad
   replay. Both now read the verdict in the heading.
