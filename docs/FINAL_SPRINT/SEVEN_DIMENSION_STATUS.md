# Seven-Dimension Status

- **Last updated:** 2026-12-18 by the lead, after the audit defects were fixed
- **Governance unchanged:** `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`

## Current status (2026-12-18)

**Five of seven dimensions are fully executable.** This says what the software can run. None of the
seven is scientifically validated.

| Dimension | Status in code | What that means |
|---|---|---|
| `spatial_resolution` | `IMPLEMENTED_AND_EXECUTABLE` | Runs and is compared on both paths |
| `temporal_resolution` | `IMPLEMENTED_AND_EXECUTABLE` | Runs and is compared on both paths. With five years of data, weekly and monthly comparisons cannot reach a conclusion |
| `sampling_density` | `IMPLEMENTED_AND_EXECUTABLE` | Runs and is compared on both paths |
| `spatial_subdomain` | `IMPLEMENTED_AND_EXECUTABLE` | Runs and is compared on both paths. It asks about a smaller region, so it shows geographic sensitivity |
| `temporal_window` | `IMPLEMENTED_AND_EXECUTABLE` | Runs on both paths, on daily data only. It asks about different days, so it shows sensitivity to the period |
| `depth_regime` | `PARTIALLY_IMPLEMENTED` | Depth slices can be viewed and described. No depth comparison runs in the application. A separate experiment script compares depths at one RAMA mooring (`DEPTH_SENSITIVITY_EXPERIMENT.md`) |
| `source_composition` | `PARTIALLY_IMPLEMENTED` | Independence checks, feasibility assessments, and materialization validation run via `multisource/composition_pipeline.py`. API routes `/sources/composition/status` and `/sources/composition/assess` expose the feasibility verdict. No comparison executes end-to-end: current archive sources are all insufficient (ARGO: 30 days vs. 365.25 required; OISST+ARGO non-independent). A separate experiment script compared OISST with ARGO (`REAL_DATA_EXPERIMENT_REPORT.md`). |

**Why `temporal_window` moved up.** The acceptance test set in section 8 passes: on genuine OISST, a
`JJAS` baseline against `JJAS` at 0.5 degree gives the same comparison on both paths. It is
`test_genuine_oisst_jjas_comparison_agrees_on_both_paths` in
`tests/orchestration/test_temporal_window_integrity.py`. The whole file passed on 2026-12-18 (41 tests).

**Remaining limits of `temporal_window`.** The application refuses, before running:

- a window or season combined with weekly or monthly averaging;
- a selection that keeps one calendar month, or spans less than 365.25 days;
- a selection that keeps every day, no day, or the same days as the baseline.

The Workbench offers seasons only. Dated windows, and windowed registered experiments, are available
through the API only.

**Changing two dimensions at once.** Investigations accept a combined change, such as a season plus a
coarser grid, and report it as multi-factor. Registered experiments are expected to fail on the same
configuration, because attribution has no rule for combined dimensions (`analysis/attribution.py:131`).
This comes from reading the code and was not run. The "5 of 7" count is about one change at a time.

### What happened to each audit defect

| Defect | State |
|---|---|
| D1 baseline representation ignored | Fixed |
| D2 wrong support description | Fixed. The record now gives the real relationship and the number of shared days |
| D3 the 2022 window | Fixed. A one-year window is refused before it runs, and the validation document says so |
| D4 cadence combined with season | Refused before it runs |
| D5 repeated month `[6, 6]` | Fixed |
| D6 misleading names and counts | Fixed |
| D7 window uncertainty too small | **Open.** It is a change of statistical method and needs the project owner's approval |
| D8 bins crossing season edges | No longer reachable, because the combination is refused |
| D9 blank output identifier | Fixed for depth. The source-composition code can still store a blank |
| Subdomain investigations failing (found later, by synthetic Case A) | Fixed |

---

# Original audit (2026-12-17)

Everything below describes the code **before** these fixes and is kept as the record of what was
found. Where it disagrees with the section above, the section above is current.

- **Date:** 2026-12-17
- **Author:** Agent 1 (evidence dimensions), read-only audit
- **Tree audited:** `reconcile/local-improvements` at `a7328db` plus the uncommitted work
- **Governance unchanged:** `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`

"Registered path" means `ExperimentRunner` (`orchestration/runner.py`). "Investigation path"
means `orchestration/investigation_engine.py`. Every result below was produced in this audit
unless it is marked as a document claim.

## 1. Summary

| Dimension | Code claims | Audit status | Registered path | Investigation path | UI control |
|---|---|---|---|---|---|
| `spatial_resolution` | IMPLEMENTED_AND_EXECUTABLE | **FULLY_EXECUTABLE** | Runs, compared | Runs, compared | Both screens |
| `temporal_resolution` | IMPLEMENTED_AND_EXECUTABLE | **FULLY_EXECUTABLE** | Runs, compared | Runs, compared | Both screens |
| `sampling_density` | IMPLEMENTED_AND_EXECUTABLE | **FULLY_EXECUTABLE** | Runs, compared | Runs, compared | Both screens |
| `spatial_subdomain` | IMPLEMENTED_AND_EXECUTABLE | **FULLY_EXECUTABLE** | Runs, compared | Runs, compared | Configure Experiment only |
| `temporal_window` | IMPLEMENTED_AND_EXECUTABLE | **PARTIALLY_EXECUTABLE** | Runs, compared, replayed; API only | Runs, compared, replayed | Seasons only, Workbench only |
| `depth_regime` | PARTIALLY_IMPLEMENTED | **ANALYTICAL_ONLY** | Rejected | Rejected | Viewing only, plus one rejection probe |
| `source_composition` | PARTIALLY_IMPLEMENTED | **CONFIGURATION_ONLY** | Rejected | Rejected | Compatibility report only |

The four `FULLY_EXECUTABLE` ratings assume a native baseline (daily, 0.25 degree, full
sampling, no season). Defect D1 breaks any other baseline on the investigation path.

`temporal_window` does execute on both paths, so "5 of 7 execute" is a fair statement about the
engine. It is rated partial here because of the open defects D1 to D4 and because the new
registered route has no UI caller. A fair public statement today is: "four dimensions work end
to end; the time-window dimension runs through the API, with known limits; depth and source
composition are not yet comparable representations."

## 2. Can an identical alternative still be labelled STABLE?

**No case was found.** Every identical-data input that was executed returned `INVALID`:

| Input | Data | Path | Result |
|---|---|---|---|
| Window equal to the whole record | Genuine OISST | Registered | delta 0.0, SE 0.0, `INVALID` |
| All four seasons selected | Genuine OISST | Registered | delta 0.0, SE 0.0, `INVALID` |
| Baseline `JJAS`, alternative months `[6,7,8,9]` | Genuine OISST | Registered | delta 0.0, SE 0.0, `INVALID` |
| Whole-record window; all seasons | Synthetic | Both | `INVALID` |
| Baseline `JJAS`, alternative with no season | Synthetic | Investigation | `INVALID` (but see D1) |

The protection is indirect. Identical arrays give a bootstrap SE of exactly zero, and
`classify_finding_stability` returns `INVALID` when SE is not positive. Nothing compares the data
itself. The validator passes these inputs as `VALID / COMP_VALID`, so the user waits for a full
run and then sees a failed experiment. It also lowers the RSI through the coverage factor.

Two comments, in `test_registered_experiment_window_guard.py` and the code it replaced, say the
old behaviour was "trivially STABLE". Under the current classifier, identical data gives
`INVALID`. The old labelling was still wrong, because the window was ignored.

A window that drops one day out of 1,826 is accepted. On genuine data it gave
delta `+3.45e-06` and SE `0.0842`, `INCONCLUSIVE`.

## 3. Windows, seasons and replay: what actually happens

Synthetic runs used a 3-year, 16x16 cell baseline of 1,095 days, submitted through the HTTP API.

| Case | Result |
|---|---|
| Window outside the study period, or partly outside | Rejected at registration, HTTP 422 `TEMP_WINDOW_OUTSIDE_PERIOD` |
| Overlapping windows | Union taken, no double counting (730 days) |
| Two windows plus two seasons | Union of windows, intersected with union of seasons (424 days) |
| Window and season with no days in common | Accepted as `VALID`, then fails at run time: "retained zero observations" |
| `[6]` (one month) | Rejected, `TEMP_SINGLE_MONTH_SEASON_COLLAPSE` |
| `[6, 6]` (same month twice) | **Accepted and classified.** Bypasses the rule above (D5) |
| Weekly plus `JJAS` | Investigation: succeeds. Registered: comparison **fails** in attribution (D4) |
| Monthly plus `JJAS` | Fails: 12 observations, 30 required. Registered path also names it `REP_2` (D6) |
| Calendar year 2022, genuine data | Registered path **fails**: span 364.0 days, 365.25 required (D3) |
| Replay, registered experiment with `JJAS` and an 18-month window | `VERIFIED`, maximum difference 0.0 |
| Replay, investigation with five dimensions | `EXACT_REPLAY`, all parity checks true |

Genuine OISST through the real `ExperimentRunner` (1,826 days, 500 bootstrap replications):

| Representation | Days | Trend (deg C/yr) | Delta | Result |
|---|---|---|---|---|
| Baseline | 1,826 | +0.080738 | | |
| `JJAS` | 610 | +0.040764 | -0.039975 | `INCONCLUSIVE` |
| 2022 to 2023 | 730 | +0.264297 | +0.183559 | `INCONCLUSIVE` |
| 2022 | 365 | +0.632749 | none | `FAILED` (span) |

## 4. Defects

Severity refers to the risk of a wrong or misleading scientific statement. "New" means the
defect was introduced or first exposed by the uncommitted work.

### D1. HIGH, existing. Investigations ignore the baseline's own representation

`orchestration/investigation_engine.py:371`. The baseline step applies the bounding box and
study dates only. It ignores the baseline's season, window, cadence, resolution and sampling, but
still records them as the baseline configuration. The public baseline endpoint accepts weekly,
monthly and coarser baselines, so users can reach this.

Same configuration on both paths, genuine data, baseline `JJAS` against `JJAS` at 0.5 degree:

| Path | Baseline days | Delta | Reported result |
|---|---|---|---|
| Registered (correct) | 610 | -0.0000478 | `STABLE` |
| Investigation (wrong) | 1,826 | -0.0400227 | `INCONCLUSIVE`, attributed to `spatial_resolution` only |

The seasonal effect is reported as a resolution effect. A weekly baseline shows the same fault on
synthetic data: 1,095 daily steps were used instead of 157 weekly ones.

### D2. HIGH, new on the registered path. Window comparisons are recorded as "identical_support"

`orchestration/runner.py:897`. `support_relationship` changes only when the bounding box changes.
For `JJAS` on genuine data the stored summary reads `identical_support`,
`daily_regional_mean_series`, `paired_timesteps: 610`. None of that describes the calculation.
The baseline was fitted on all 1,826 days, the alternative on 610, and they were not paired by day:
the method was "Multi-scale Cadence MBB (Quantile-Synchronized Approximation)". The 610 is only
the smaller of two sample sizes (`analysis/paired.py:417`). The API's own capability text says
windows are "not an identical-support replicate". The frontend does not display this field; it is in the
API response and the stored record.

### D3. HIGH, new. The published 2022-window evidence cannot be reproduced by the product

`docs/validation/REPRESENTATION_DIMENSION_VALIDATION.md` section 2.4 describes the registered
runner and then cites a 2022 window, trend `+0.632749`, as `INCONCLUSIVE`. The real runner
rejects that window. The evidence script never calls `ExperimentRunner`; it calls the materializer
and statistics directly and skips the span check. The frontend glossary repeats the claim.
The validator also checks only the outer study period (`evidence/validator.py`, minimum-span
rule), so short windows are accepted and fail later.

### D4. MEDIUM, newly exposed. Combined cadence and season fails on the registered path

`analysis/attribution.py:131` raises "Attribution not configured" for
`temporal_resolution+temporal_window`, after all the computation is done. The investigation path
accepts the same configuration. The validator's multi-factor warning (`evidence/validator.py:1058`)
does not count windows or seasons, so it reports the combination as a clean single-factor change.
`runner.py:1001` would also record the lineage of any combined change as `apply_sampling_density`.

### D5. MEDIUM, existing. The single-month rule is bypassed by `[6, 6]`

`evidence/validator.py`, just above line 636, tests the list length rather than the distinct
months. On genuine data the runner accepted 150 June days and returned a trend of `+0.021437`
and an `INCONCLUSIVE` classification. Single-month inference is what the rule exists to prevent.

### D6. MEDIUM, newly exposed. Misleading names and metadata for windowed alternatives

- `_resolve_rep_id_for_spec` (`orchestration_service.py`) ignores windows. Monthly plus `JJAS`
  is stored as `REP_2`, the frozen plain-monthly identifier.
- After filtering, dataset attributes are stale. Weekly plus `JJAS` has 51 steps but reports
  `n_temporal_bins = 157` and all 280,320 contributing observations.
- Generated season candidates carry `dimension_role="temporal_resolution"`
  (`generators/temporal.py:143`; `generators/protocol.py`, the 1D temporal block). The comparison
  itself is labelled correctly.

### D7. MEDIUM, existing method, now reachable from more places. Window uncertainty is too small

`analysis/paired.py:344` shortens the bootstrap block in proportion to the number of samples.
That is right when the cadence changes, but a season keeps the daily cadence. On genuine `JJAS`
data the block fell from 79 to 26 days and the alternative's SE was `0.0251`, against `0.0370`
with the 79-day block. The total SE is dominated by the baseline, so no classification in this
audit changed. This is a statistical-method question. It needs owner approval and Agent 6's
review, and should not be changed as a side effect of another fix.

### D8. LOW, existing. Weekly and monthly bins cross season edges

Filtering happens after aggregation and uses the bin's first day. In the 3-year weekly `JJAS` run,
the first 4 to 6 days of June were dropped each year and three bins included October days.

### D9. LOW, existing. Depth and source provenance has a blank output identifier

`DepthRepresentationGenerator` and `SourceCompositionGenerator` both store `output_config_id = ''`.

## 5. Per-dimension detail

### Spatial resolution: FULLY_EXECUTABLE

- **Route:** Configure Experiment or Workbench, then `ScientificEvidenceValidator`, then
  `coarsen_spatial_representation`.
- **Data change shown:** 16x16 grid became 8x8; genuine ocean cells went from 1,517 to 383.
- **Comparison:** paired bootstrap and TOST. Genuine data at 0.5 degree: delta `-0.0000342`, `STABLE`.

### Temporal resolution: FULLY_EXECUTABLE

- **Route:** both screens, then `aggregate_temporal_resolution` (weekly or monthly).
- **Data change shown:** 1,095 daily steps became 157 weekly steps.
- **Comparison:** independent SE, because days and weeks cannot be paired one to one.
- **Document error:** the validation document also claims annual aggregation. The schema allows
  only daily, weekly, monthly and raw.

### Sampling density: FULLY_EXECUTABLE

- **Route:** both screens, then `apply_sampling_density` with a fixed seed.
- **Data change shown:** valid observations fell from 280,320 to 140,160.
- **Comparison:** paired bootstrap and TOST, synthetic delta `+0.000235`. Genuine-data execution was
  not repeated here.

### Spatial subdomain: FULLY_EXECUTABLE

- **Route:** Configure Experiment, then a nested-box check, then `_slice_spatial_subdomain` or the
  builder. The Workbench has no control for it; the API accepts it on that path.
- **Data change shown:** 16x16 became 8x8, observations fell from 280,320 to 70,080.
- **Comparison:** recorded as `nested_subdomain`. This asks about a smaller region, so it is
  geographic sensitivity and not same-question stability.

### Temporal window: PARTIALLY_EXECUTABLE

- **Route:** `_filter_seasonal_and_windows`, called at `runner.py:411` and `protocol.py:230`.
- **UI:** the Workbench offers season tick boxes. There is no control for dated windows. The
  frontend never calls `POST /evidence/experiments`, so the newly enabled registered route is
  API only.
- **Persistence:** windows are stored in the manifest and covered by its hash. Replay was verified
  on both paths.
- **Limit:** changing the months or years changes the scientific question. It is a sensitivity
  check, not a repeat measurement.

### Depth regime: ANALYTICAL_ONLY

- **What runs:** real profiles can be filtered by depth. In the stored January 2024 ARGO record,
  8,152 observations became 294 at 0 to 5 m (mean 28.224 C) and 425 at 50 to 100 m (mean 24.324 C).
- **What does not:** no depth configuration can enter either comparison path. The API returns
  `UNSUPPORTED`, which is correct for surface-only OISST. `DepthRepresentationGenerator` is called
  only by tests, benchmarks and the evidence script.
- **On the claimed status:** `PARTIALLY_IMPLEMENTED` is arguable, because real data is sliced, but
  no comparison comes out.

### Source composition: CONFIGURATION_ONLY

- **What runs:** configurations are built and validated. Leave-one-source-out returns
  `dataset=None` and `observations=None`: no evidence array is produced. No API route calls it.
  The compatibility report and ARGO-OISST co-location are useful, but they compare sources; they do
  not change the composition of an analysis.
- **On the claimed status:** `PARTIALLY_IMPLEMENTED` is not defensible. The code's own definition of
  `SCHEMA_ONLY`, "no execution path materializes it", still fits.

## 6. Could depth or source composition become executable?

**Depth: yes in design, within one in-situ source.** Hold the instrument, dates and locations
fixed and change only the depth layer, for example 0 to 5 m against 50 to 100 m from one mooring.
That avoids OISST entirely. It needs a point-series route beside the gridded one, a validator rule
that allows a same-source depth change, and a label saying the estimand changes with depth. The
blocker is data: ARGO on disk covers 31 days and RAMA 3 days, against a 365.25-day minimum. With
current data, only a descriptive comparison (difference in means with coverage) is possible. A trend
or stability result is not.

**Source composition: only weakly.** One source has no composition to vary. Adding or removing
platforms within ARGO is possible, but that is closer to sampling. A true test needs two
overlapping multi-year sources measuring the same quantity. OISST also uses in-situ data in its
bias correction, so agreement with ARGO is not independent confirmation.

## 7. Tests and test quality

| Run | Result |
|---|---|
| Window guard, generators, capability map, taxonomy, evidence package | Passed, 99 tests, 42 s |
| Multisource, depth, phase 3 pipeline, subdomain (`-m "not real_noaa"`) | Exit code 0: 63 passed, 0 skipped |
| API matrix, 20 configurations on both paths, plus replay | Completed; results in sections 2 and 3 |
| Genuine OISST runner and investigation scripts | Completed; results in sections 2 to 4 |

- **Real behaviour:** the rewritten window guard test checks the saved file has 122 days in months 6
  to 9, through both the runner and the API. Its refusal test was replaced because behaviour changed
  on purpose. The new materializer guard tests are also genuine.
- **Edited expectations:** the taxonomy, phase 3 and capability-map changes only update status
  strings and counts. They prove that the label changed, not that the dimension works.
- **Wrong explanation:** the guard test says 122 "common timesteps" prove pairing. That number is
  the smaller sample size.
- **Static evidence:** the evidence-package tests check stored JSON and hashes. They would still
  pass if the engine broke.
- **Missing:** whole-record windows, replay of a windowed experiment, non-native baselines, combined
  cadence and season, and repeated months. The synthetic fixture is almost noise-free, so its
  `STABLE` labels say nothing about stability.

## 8. Recommendation and open items

**The uncommitted code does not introduce a false STABLE, and replay works.** Commit it only after D2
and D3 are corrected, because both put untrue statements into the record. Set `source_composition`
back to `SCHEMA_ONLY` at the same time.

**Best 75-minute fix: finish `temporal_window`.**

1. Build the investigation baseline with the same materializer as the alternatives. Keep deriving
   alternatives from the unfiltered source, not from the filtered baseline (D1).
2. Record a true support relationship, such as `restricted_calendar_support`, and the real number of
   shared days (D2).
3. At validation, reject windows that remove nothing, retain nothing, span less than the minimum, or
   reduce to one distinct month (D3, D5).
4. Reject combined cadence and season on the registered path before it runs (D4).
5. Correct the 2022-window claim, or replace it with the 2022 to 2023 window that does run.

Acceptance test on genuine OISST: baseline `JJAS` against `JJAS` at 0.5 degree must give 610 baseline
days and the same delta on both paths, and replay must verify. D7 stays out of scope until the owner
approves a method change.

**NOT_ASSESSED:** browser execution of the UI (controls were traced in source only); genuine-data runs
of weekly, monthly, sampling and subdomain (the evidence package reports them); the full test suite.
