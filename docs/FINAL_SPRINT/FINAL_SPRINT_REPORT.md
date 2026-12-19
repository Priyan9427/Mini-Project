# Final Sprint Report

- **Sprint:** 2026-12-17 22:52 to 2026-12-18 04:52 (+0530)
- **Branch:** `reconcile/local-improvements`
- **Scientific status, unchanged:** `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, RSI provisional

> **Update, 18 December 2026, after the sprint.** Five open decisions were settled in `SCIENTIFIC_DECISIONS.md`. The reported RSI is 0.5995581764290283, and 0.5959143907173985 is withdrawn (SDR-010). The 0.010 °C/yr margin has no justification and is labelled exploratory; labels are the same for any margin from 0.001 to 0.020 (SDR-011). A planned test put the twice-yearly cycle in the primary trend model: +0.0575 °C/yr, not established as different from zero (SDR-012). Case C stays a documented failure (SDR-013). The paper corrections were updated (SDR-014). The rest of this report is as written at the end of the sprint.

## 1. Outcome

OceanX now runs five of its seven evidence dimensions from start to finish on genuine data, and its replay check compares every reported value. Two small experiments on genuine ocean records were completed. Neither found an effect that can be told apart from zero in its main analysis. **No scientific claim became stronger in this sprint, and several became weaker.**

| Kind of completion | Assessment |
|---|---|
| **Software** | The planned work is complete and all test suites pass. Known defects are listed in section 10 |
| **Experimental** | Two real-data experiments and three synthetic cases (plus three extra scenarios) were planned in writing before they were run, then completed and reported. Synthetic Case C fails its pass rule |
| **Scientific** | Not validated. The baseline trend depends on the error bandwidth and the seasonal model, calibration is not accepted, and the 0.010 °C/yr margin has no recorded derivation |

## 2. Findings that change what can be claimed

| Finding | Consequence |
|---|---|
| The baseline trend, +0.0807 °C/yr, has p = 0.0015 only at the default 8-day bandwidth. It is 0.064 at 30 days, 0.121 at 60 and 0.113 at 90 | Do not quote 0.0015 alone |
| The block bootstrap, a second error method already in the software, gives -0.051 to +0.184 for the same trend. That range includes zero | The warming trend is not established for 2021-2025 under every reasonable error method |
| Adding a twice-yearly cycle lowers the trend to +0.0575 °C/yr and fits much better (R² 0.82 against 0.44) | The size of the trend depends on the seasonal model. *Later settled by SDR-012: the primary estimate uses the twice-yearly cycle* |
| Weekly and monthly comparisons cannot be called STABLE with five years of data: their standard error is too large for the margin | Their `INCONCLUSIVE` result reflects the design, not the ocean |
| The quoted split of 98.17% temporal and 1.83% spatial divides two differences far below the margin | Withdrawn |
| Synthetic Case C: when two changes interact, one-at-a-time attribution gives 100% to one of them and the summary score still reads "Robustly Stable" | Attribution is described as association. The calculation was not changed |
| At the margin itself, the test calls a difference STABLE 10.8% of the time, against a nominal 5% | Listed as a limitation |

## 3. Real-data experiments

| Experiment | Data | Main result |
|---|---|---|
| Source: OISST against ARGO, Bay of Bengal, 2021-2025 | 1,826 OISST days, 3,003 ARGO profiles from 57 floats | Sampling effect -0.010 °C/yr (-0.032 to +0.012). Source effect +0.016 (-0.003 to +0.035). Neither is resolved. With night profiles only, both exclude zero |
| Depth: RAMA mooring 8°S 67°E, 2016-2020 | 1,827 daily means at seven depths, 20 to 500 m | No trend at any depth and no depth difference is resolved. This site is outside the Bay of Bengal study area |

- Plans were committed before computing: `3b3e60c` (source) and `1bdacb6` (depth).
- The headline intervals are narrower than 95% in synthetic checks: about 92% for the source experiment's effects, and 69% to 87% at the depth experiment's persistence levels.
- "Not resolved" does not mean "the same".
- Both ran as scripts outside the application, which still blocks trend inference on in-situ data.
- Details: `REAL_DATA_EXPERIMENT_REPORT.md`, `DEPTH_SENSITIVITY_EXPERIMENT.md`.

## 4. Synthetic validation

Expected results were written down first (`43e6a35`, `c7c48ae`).

| Case | Result |
|---|---|
| A, stable signal | Met. The first full engine run failed on a crash in subdomain comparisons. After the fix it completes with every expected label |
| B, unstable signal | Met |
| C, two interacting changes | **Failed its pass rule, and still would** |
| Three extra scenarios | Met, including the failures that were predicted |

The predictions came from studying the code, so agreement shows that the software does what was expected. It does not validate the method. Details: `SYNTHETIC_VALIDATION_REPORT.md`.

## 5. Software changes

| Area | Change |
|---|---|
| Replay | Every reported value is compared. Before, changed standard errors, p-values or stability labels could still replay as verified. A failed experiment can no longer replay as `VERIFIED` |
| `temporal_window` | Seasons and dated windows run on both execution paths. Selections that cannot give a trend are refused before running |
| Investigations | The baseline now uses its own season, cadence and grid. Before, it silently used the full record |
| Subdomain investigations | A crash that failed the run is fixed |
| ARGO and RAMA quality control | Tightened. Depth slices carry their own source identity |
| OISST import | Files that fail validation are no longer imported as verified |
| NetCDF | No missing lock was found. Details and one remaining limit are in `NETCDF_REGRESSION_REPORT.md` |
| Browser test | A new end-to-end test runs an experiment whose true trends are known, then checks the results, replay and exports. It caught a replay panel that said `DIVERGED` when there was nothing to compare |
| Wording | Attribution, stability and multisource text in the application and documents was corrected |

**Effect on stored results.** Investigations saved earlier with a seasonal, windowed or coarse baseline hold wrong values and should now replay as a mismatch. Run them again.

## 6. Seven dimensions

Fully executable: `spatial_resolution`, `temporal_resolution`, `sampling_density`, `spatial_subdomain`, `temporal_window` (daily data only). Partial: `depth_regime`. Schema only: `source_composition` at sprint time. **Correction (2026-12-19):** `source_composition` was promoted to `PARTIALLY_IMPLEMENTED` by commit `47043e3` (composition_pipeline with independence checks and feasibility API routes). See `SEVEN_DIMENSION_STATUS.md`.

## 7. Tests run

All final runs were made with no other agents active, on commit `3d85357`.

| Suite | Result |
|---|---|
| Backend, all tests that need no real data | **1,578 passed, 0 failed, 6 skipped** (35 min). The skips need symlinks or a wheel build |
| Backend, genuine NOAA data | **19 passed, 0 failed** |
| Frontend unit tests | **201 passed, 0 failed**. Typecheck and lint pass |
| Browser, synthetic data | **41 passed, 0 failed** |
| Browser, real fixtures | First run: 8 passed, **1 failed** on a timeout. The computer went into standby during that run. Rerun on the same code: **9 passed, 0 failed** |

The real database, cache manifest and source catalogue had the same hashes before and after.

## 8. Paper

`PAPER_CORRECTIONS.md` holds each correction, with replacement text for Methods, Results, Limitations and Conclusion. `CLAIM_TO_EVIDENCE_MATRIX.md` links each claim to its evidence. The most important corrections:

1. Describe OceanX as a methodological framework that applies existing multiverse and observing-system-experiment ideas to ocean records. It is not a new AI algorithm.
2. Give the bandwidth and seasonal-model dependence wherever the baseline trend appears.
3. Remove the attribution percentages.
4. Say that five of seven dimensions execute, and that none is scientifically validated.
5. Do not call ARGO independent confirmation of OISST. OISST uses ARGO data in its bias correction.

## 9. Decision log

The project owner asked the lead to make these decisions. Each can be reversed.

| # | Decision | Reason | To reverse |
|---|---|---|---|
| 1 | The production model, margin, thresholds and bootstrap are unchanged. *Superseded in part by SDR-011 and SDR-012 (18 December): the margin is labelled exploratory, and the primary trend estimate uses the semiannual model; the application default is unchanged.* | Changing a method after seeing results would be tuning | Approve a method change and rerun everything |
| 2 | No RSI value is chosen among 0.59591, 0.59956 and 0.58026. *Superseded by SDR-010: 0.5995581764290283 is reported and 0.5959143907173985 is withdrawn.* | The origin of 0.59591 is not recorded | Name the canonical value and its derivation |
| 3 | Attribution percentages are withdrawn where differences are below the margin | Their ratio carries no meaning | Restore the text from git |
| 4 | Calibration stays not accepted, and no new holdout was run | A second attempt after seeing the first would not be a fair test | Approve a new pre-registered holdout |
| 5 | `temporal_window` is raised to executable, `depth_regime` is partial and `source_composition` was schema only at sprint time (promoted to `PARTIALLY_IMPLEMENTED` by commit 47043e3 post-sprint) | Each label follows what actually runs | Edit `representation/dimensions.py` |
| 6 | Depth results carry no stability label or RSI | Two depths are different physical quantities | Define a depth comparison rule first |
| 7 | A window or season combined with weekly or monthly averaging is refused | Averaging bins would mix in excluded days | Add filtering before averaging |
| 8 | Failed experiments never replay as verified | Two missing results are not agreement | Not recommended |
| 9 | Case C is reported as failed, and the attribution calculation is unchanged | Fixing it needs a joint design and a wider ranking, which is a method change | Approve a factorial design |
| 10 | The real database was not changed, and the new ARGO and RAMA records are not registered in the application | Outside what the sprint needed | Register them through the normal route |

## 10. Blockers and risks

**Decisions settled on 18 December 2026** (`SCIENTIFIC_DECISIONS.md`)

- The margin has no justification and is labelled exploratory (SDR-011).
- The primary trend estimate includes the twice-yearly cycle, and the trend is not established as different from zero (SDR-012).
- The reported RSI is 0.5995581764290283; 0.5959143907173985 is withdrawn (SDR-010).

**Decisions only the project owner can make**

- Whether "Multisource" stays in the title.
- Whether the application default should change to the semiannual model, after its labels are calibrated.

**Known defects left open**

- Attribution ranks only cadence, grid and sampling changes. A larger effect from a time window or subdomain is left out of the ranking. The text and labels now say so; the calculation is unchanged.
- Registered experiments that change two dimensions at once are expected to fail in attribution. This comes from reading the code. Investigations accept them.
- Fixed on 18 December: `model_b` now applies to every fit in a run, including standard errors and paired comparisons, and the API accepts it. The interface does not offer it.
- For seasonal selections the bootstrap block is shortened too much, so the alternative's standard error is too small (defect D7).
- Saving a NetCDF file can fail when another process has it open. The existing file is kept.
- Committed `EXP_T01` to `EXP_T03` results hold standard errors from before the cadence fix. No classification changes.
- The comparator reported `SIGNIFICANCE_LOSS` for identical series in 2 of 20 synthetic seeds.
- Five lower-priority ingestion defects are listed in `REAL_DATA_EXPERIMENT_REPORT.md`.

**Risks**

- Five years of data cannot separate a long-term trend from year-to-year variability.
- The disk is 96% full (about 17 GB free).

## 11. Repository state

| | Start | End |
|---|---|---|
| Commit | `a7328db` | The commit that adds this report. The code is as tested at `3d85357`; only documents changed after it |
| Uncommitted files | 45 modified and 9 new, from earlier work | None |
| Pushed | `origin/main` at `4bf9d3e` | `origin/reconcile/local-improvements`; `origin/main` is still `4bf9d3e` |

- The earlier uncommitted work was reviewed and committed with this sprint's changes. A snapshot of it as found is in the local ref `refs/backup/wip-20261217`.
- `main` was not touched, and nothing was force-pushed.
- The branch was pushed to `origin/reconcile/local-improvements` at 03:07 on 2026-12-18, without force. To check, compare `git rev-parse HEAD` with `git rev-parse origin/reconcile/local-improvements` after `git fetch`.
- One git stash, "E2E run screenshots 2026-12-18", holds screenshots that the browser test overwrote. It can be dropped.

**Commits before this report**

| Commit | Change |
|---|---|
| `43e6a35` | Pre-register synthetic Cases A, B and C before any run |
| `3b3e60c` | Pre-specify the OISST and ARGO source experiment before computing it |
| `29b6e3b` | Report how the baseline trend depends on bandwidth and seasonal model |
| `ec0744e` | Pass the cadence explicitly in the phase 7.3 evaluation |
| `c7c48ae` | Register three extra synthetic scenarios before running them |
| `1bdacb6` | Pre-specify the RAMA 8S 67E depth-sensitivity experiment |
| `0c73d1a` | Make replay compare every reported value, not a subset |
| `e9f0eb3` | Tighten ARGO and RAMA quality control |
| `4155619` | Describe depth slices by their own source |
| `117fed8` | Stop unvalidated OISST files being imported as verified |
| `f3aca6f` | Report the OISST and ARGO source experiment, 2021-2025 |
| `ce7f946` | Report synthetic Cases A, B and C and three extra scenarios |
| `b2454b8` | Word attribution as association and disclose what was not tested |
| `8c34867` | Report the RAMA 8S 67E depth-sensitivity experiment |
| `0cc23d4` | Disclose interval coverage for the source experiment |
| `66830a0` | Run time windows on both execution paths and fix investigation baselines |
| `6a4568c` | Update the README and dimension status, and withdraw the attribution split |
| `2b12433` | Reconcile the documents with the current code and results |
| `f56978e` | Add the regenerated seven-dimension evidence package |
| `86cd56f` | Name dimensions left out of attribution shares and record the synthetic rerun |
| `9578be4` | Test the full chain in the browser against planted trends |
| `3d85357` | Align on-screen and report wording with the evidence |

## 12. How to reproduce

From the repository root, in PowerShell. The real-data commands need the files named in each report.

```powershell
$env:OCEANX_DEV_MODE='1'; $env:OCEANX_ENFORCE_TEST_ISOLATION='1'
.venv\Scripts\python.exe -m pytest tests -p no:cacheprovider
.venv\Scripts\python.exe -m pytest tests -o addopts="" -m real_noaa -p no:cacheprovider
.venv\Scripts\python.exe scripts\run_trend_robustness_check.py --help
.venv\Scripts\python.exe scripts\run_source_composition_experiment.py --help
.venv\Scripts\python.exe scripts\run_depth_sensitivity_experiment.py --help
.venv\Scripts\python.exe scripts\run_synthetic_validation_cases.py --case all --out <new folder>
.venv\Scripts\python.exe scripts\execute_seven_dimension_representation_evidence.py --output-dir <new folder>
cd frontend
npm run typecheck; npm run lint; npm run test
npm run build; npm run test:e2e; npm run test:e2e:real
```
