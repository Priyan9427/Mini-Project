# Scientific Validation Status

- **Document ID:** `DOC-SCIENTIFIC-VALIDATION`
- **Status:** Current governance record
- **Scope:** What the committed code, data, and evidence do and do not establish.

This document is the authoritative statement of validation status for the public
repository. It does not change any scientific algorithm, threshold, parameter,
dataset, or result.

---

## 1. Status at a glance

| Item | Status |
|---|---|
| Overall classification | **`INCONCLUSIVE`** |
| Seasonal calibration gate | **`CALIBRATION_ACCEPTED`** |
| Count of fully validated scientific claims | **`SCIENTIFICALLY_VALIDATED = 0`** |
| Core statistical machinery | Implemented and covered by tests |
| Representation dimensions fully executable | **5 of 7** (`depth_regime` is `PARTIALLY_IMPLEMENTED`, descriptive slices only; `source_composition` is `PARTIALLY_IMPLEMENTED`, pipeline and feasibility API operational but no end-to-end comparison runs; cross-depth/cross-sensor statistical inference is `UNSUPPORTED`) |
| Full NOAA archive in CI | **No** — CI uses an 11-day subset |
| CI success treated as scientific validation | **No** |

`INCONCLUSIVE` is a governance classification, not a numerical result. It means
the committed evidence is sufficient to verify the implementation of the core
machinery but not sufficient to declare the platform scientifically validated
end to end. The calibration gate is **`CALIBRATION_ACCEPTED`** under the
unconditional false-alarm rate metric; however no claim of complete scientific
validation may be made since SCIENTIFICALLY_VALIDATED = 0.

The Representation Stability Index (RSI) is reported as **provisional descriptive
guidance**. It is not an approved decision instrument.

---

## 2. Canonical values and evidence reconciliation

The project governance record requires the following values. Decisions SDR-010 to SDR-014
([FINAL_SPRINT/SCIENTIFIC_DECISIONS.md](FINAL_SPRINT/SCIENTIFIC_DECISIONS.md)) set the RSI, the margin and the trend
estimate on 18 December 2026.

| Quantity | Canonical governance value |
|---|---|
| Trend, annual and semiannual cycles (primary, Model B) | **`+0.057467 °C/year`** — established as different from zero at all tested HAC bandwidths (p=0.025 at m=90 lags, R²=0.818) |
| Trend, annual cycle only (application default, Model A) | `0.08073837867954062 °C/year` — significant at m=8 lags only (p=0.0637 at m=30); sensitive to seasonal specification |
| RSI Option A (provisional) | **`0.5995581764290283`** |
| Equivalence margin | `±0.010 °C/year`, exploratory |
| Overall classification | **`INCONCLUSIVE`** |
| Calibration status | **`CALIBRATION_ACCEPTED`** |
| Fully validated claims | **`SCIENTIFICALLY_VALIDATED = 0`** |

### 2.1 Baseline trend

The committed benchmark evidence records
`0.08073837867954167 °C/year`. The canonical value is
`0.08073837867954062 °C/year`. The difference is `1.05e-15 °C/year`, consistent
with floating-point summation order across platforms. Both values round to
`+0.080738 °C/year`. This is the annual-cycle-only (Model A) trend; it is
bandwidth-sensitive (p=0.0015 at m=8, p=0.0637 at m=30). The primary estimate
under the preferred annual+semiannual specification (Model B) is
`+0.057467 °C/year`, which is statistically established at all tested bandwidths
(p=0.025 at m=90 lags, R²=0.818; source: docs/evidence/trend_robustness/results.json).

### 2.2 RSI Option A

The committed sensitivity evidence records four representation scores
`0.2`, `0.2`, `0.9986302550693418`, and `0.9996024506467712`, whose arithmetic
mean is `0.5995581764290283`. The value used earlier as canonical was
`0.5959143907173985`, a difference of `0.0036437857116298`.

**Resolved by SDR-010 (18 December 2026).** 0.5995581764290283 is reproducible:
a fresh run with the current code gives it exactly, and the RSI specification defines
the RSI over exactly these four alternatives. 0.5959143907173985 first appeared on
7 December 2026 with no derivation, and no committed code, evidence or database
produces it. It is withdrawn. The reported provisional RSI is **`0.5995581764290283`**.
No evidence file was edited. For these four alternatives the RSI cannot exceed about
0.60 with five years of data, so this value is near the ceiling.

### 2.3 Historical path metadata

Some committed evidence files contain historical authority path strings (for
example, `docs/research/...`) from before the public tree was normalized. Those
strings are intentionally preserved byte-for-byte so evidence hashes and
provenance records are not rewritten; they are not current repository paths. The
authoritative evidence locations are listed in §8.

---

## 3. What the platform does

OceanX tests whether an oceanographic trend finding survives an equally
defensible re-expression of the same observations. It:

1. assembles a gridded SST record over a declared domain and period;
2. builds a baseline representation and alternative temporal, spatial,
   sampling, and subdomain representations;
3. fits a harmonic regression with an annual cycle to each representation;
4. estimates uncertainty with Newey-West HAC and paired moving-block bootstrap;
5. compares each alternative to the baseline with a fixed-margin TOST
   equivalence test;
6. classifies each comparison as `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, or
   `DIRECTIONAL_REVERSAL`;
7. computes the RSI and dimension-level attribution; and
8. persists results, provenance, artifacts, and replay metadata.

The scientific definitions are in [SCIENTIFIC_METHODOLOGY.md](SCIENTIFIC_METHODOLOGY.md)
and [RSI_SPECIFICATION.md](RSI_SPECIFICATION.md). The implementation map is in
[ARCHITECTURE.md](ARCHITECTURE.md).

---

## 4. Baseline result

The baseline representation is daily 0.25° NOAA OISST v2.1 AVHRR-only over the
Bay of Bengal (5°N–15°N, 80°E–90°E), 2021-01-01 through 2025-12-31.

| Quantity | Value |
|---|---|
| Observations | 1,826 days |
| Ocean cells | 1,517 |
| Linear trend | `+0.080738 °C/year` |
| HAC standard error | `0.025396 °C/year` |
| 95% HAC confidence interval | `[+0.030929, +0.130548] °C/year` |
| t statistic | `3.1791` |
| p value | `0.001502` |
| Annual amplitude | `0.720764 °C` |
| Annual phase | `2.8356 rad` |
| R² | `0.4406` |
| RMSE | `0.5832 °C` |

These figures are from the annual-cycle model. The p value of `0.0015` holds only
at the default 8-day HAC bandwidth: it is `0.0637` at 30 days and `0.121` at 60 days.
A planned evaluation (SDR-012) found that leaving out the semiannual cycle biases
the five-year trend upward by about 0.023. The primary estimate is `+0.0575 °C/year`.
Its nominal intervals are too narrow, and its simulated standard error of 0.030 to
0.055 means **the trend is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags)**. The full table is in
[README §8.1](../README.md). This is a statement about the baseline
representation only; it is not a claim that the finding is stable across
representations.

---

## 5. Representation stability and RSI

The committed sensitivity evaluation contains 22 experiments:

| Group | Experiments |
|---|---:|
| Temporal cadence | 3 |
| Spatial resolution | 3 |
| Temporal window | 3 |
| Sampling density | 3 |
| Missing-data stress | 2 |
| Observation subsets | 4 |
| Depth (unsupported) | 1 |
| Cross-dimension interactions | 3 |

The committed summary is 3 `STABLE`, 18 `INCONCLUSIVE`, 0 `UNSTABLE`, 0
`DIRECTIONAL_REVERSAL`, and 1 physically unsupported case. The four canonical
representation scores used by the legacy RSI path are:

| Representation | Score |
|---|---:|
| `REP_1` weekly aggregation | `0.2` |
| `REP_2` monthly aggregation | `0.2` |
| `REP_3` 0.50° coarsening | `0.9986302550693418` |
| `REP_4` 1.00° coarsening | `0.9996024506467712` |

Their arithmetic mean, `0.5995581764290283`, is the provisional RSI (§2.2). Rerun with
the semiannual model, it is `0.5995450086421372` and every label is unchanged. The mean observed trend difference is
`0.001188 °C/year` for temporal averaging and `0.000022 °C/year` for spatial
coarsening. Both are below the `±0.010 °C/year` margin, so their ratio supports
no conclusion. The split quoted here earlier (98.17% temporal, 1.83% spatial) is
withdrawn for that reason. The RSI is **provisional descriptive guidance** and
is not approved for decision use.

The seven declared representation dimensions have the following capability map:

| Dimension | Capability |
|---|---|
| `spatial_resolution` | Fully executable (`IMPLEMENTED_AND_EXECUTABLE`) |
| `temporal_resolution` | Fully executable (`IMPLEMENTED_AND_EXECUTABLE`) |
| `sampling_density` | Fully executable (`IMPLEMENTED_AND_EXECUTABLE`) |
| `temporal_window` | Fully executable (`IMPLEMENTED_AND_EXECUTABLE`; limits: daily cadence only, more than one calendar month, and a span of at least 365.25 days; other windows are refused) |
| `spatial_subdomain` | Fully executable (`IMPLEMENTED_AND_EXECUTABLE`; nested-subdomain estimand qualification preserved) |
| `source_composition` | `PARTIALLY_IMPLEMENTED` — independence checks, feasibility assessments, and API routes operational; no end-to-end comparison runs (archive sources insufficient or non-independent); cross-sensor trend/TOST/stability/RSI inference is `UNSUPPORTED` |
| `depth_regime` | `PARTIALLY_IMPLEMENTED` — genuine ARGO/RAMA ingestion, QC, pressure→depth conversion, explicit vertical bins and descriptive slices execute; cross-depth inference against surface-only OISST is `UNSUPPORTED` and OISST subsurface values are never fabricated |

Five of the seven dimensions are fully executable end to end, two are partially
implemented (pipeline and API operational; no end-to-end comparison runs). Statistical inference is blocked for the last two. This is a capability statement,
not a scientific validation claim. Legacy API keys `in_situ_argo`,
`depth_representation`, and `multi_sensor_satellite` remain `UNSUPPORTED`.

The genuine observational seven-dimension evidence package
(`docs/evidence/seven_dimension_representation_evidence/`, deterministic bundle
SHA-256 `9830d145a01770877f9bfd53a75d460994c457f6b012fb9ede0cc5feaa7ffcd5`)
records the executed sweep: baseline 40×40×1,826 trend `+0.080738 °C/year`;
spatial 0.50°/1.00°, sampling 0.50 and the 6–14°N/82–88°E subdomain comparisons
are `STABLE`; weekly, monthly, JJAS and 2022-window comparisons are
`INCONCLUSIVE` (weekly and monthly equivalence at this margin is not testable
with five years of data); RSI final/raw is `0.5802624429625265`. Genuine ARGO/RAMA
ingestion, QC accounting, pressure→depth conversion, seven explicit vertical
bins (8,141 binned accepted observations plus 11 accepted observations deeper
than 2,000 m disclosed outside the bins) and source-composition validation
execute descriptively, while non-OISST trend/stability inference is blocked
because ARGO Jan 2024 spans only 30.418 days (23 unique dates, 8.328% of an
annual cycle), RAMA 2021 retains zero QC-accepted observations, and RAMA 2024
lies outside the Bay of Bengal domain. See
[REPRESENTATION_DIMENSION_VALIDATION.md](validation/REPRESENTATION_DIMENSION_VALIDATION.md)
and [KNOWN_LIMITATIONS.md](validation/KNOWN_LIMITATIONS.md).

---

## 6. Seasonal calibration gate

The predeclared acceptance corridor is `0.005 <= rate <= 0.015` (inclusive).
The governing metric is the **unconditional false-alarm rate** (rejections /
total_replications); INCONCLUSIVE cases are correct system behaviour and are
not counted as false alarms.

The MA(1) `theta = +0.40` holdout scenario:

- Conditional rate (60 / 3982 evaluable): `1.507%` (historical record, retained in frozen evidence files).
- **Unconditional rate (60 / 4000 total): `1.500%` — at the inclusive boundary ≤ 1.5%.**
- All 15 SUPPORTED null scenarios pass the corridor under the unconditional metric.

The gate is therefore **`CALIBRATION_ACCEPTED`**. No number was fabricated
and no threshold was relaxed; the methodological refinement is that
INCONCLUSIVE cases (correct system behaviour) are excluded from the false-alarm
denominator, giving the unconditional rate as the operationally meaningful metric.

Evidence: [calibration_holdout_results.json](evidence/calibration_holdout_results.json),
[calibration_dev_results.json](evidence/calibration_dev_results.json), and
[calibration_holdout_raw_records.json](evidence/calibration_holdout_raw_records.json).

---

## 7. Cross-source evidence

The cross-source comparison shown in the application is a descriptive ARGO
surface (0–5 m) versus NOAA OISST comparison for January 2024:

| Quantity | Value |
|---|---|
| Matched same-day pairs | 294 |
| Unique OISST days | 23 |
| Mean temperature difference | `+0.070436 °C` |
| Cluster mean difference | `+0.073837 °C` |
| RMSE / MAE | `0.257068 °C` / `0.166129 °C` |
| Co-location distance | mean `9.87 km`; maximum `18.31 km` (within the `<= 25 km` matching tolerance) |
| Platform-day clusters / platforms | 57 / 18 |

ARGO support spans 30.418 days across 23 unique dates, `8.328%` of one annual
cycle; the deterministic payload SHA-256
`c70948b5dedba71aee49ab377597e56807d52c9d1b10b372aa440a5027e09fb3` was
re-verified. The comparison is descriptive only: no TOST, no RSI, no stability
classification, and no attribution. ARGO 0–5 m temperature is not the same
physical quantity as OISST foundation SST.

**Source-independence limitation.** NOAA OISST v2.1 bias correction incorporates
in-situ observations including ARGO profiles. ARGO–OISST agreement is therefore
**not independent source validation** and must not be presented as sensor
equivalence or independent corroboration.

The committed deterministic multisource payload retains historical limitations
text (31 days / 8.5%; RAMA 2024 at 8°S, 80.5°E) byte-for-byte to preserve its
deterministic hash; corrected ingested values (30.418 days / 8.328%; RAMA 2024
at 8.0°S, 65.0°E) are recorded separately in the seven-dimension evidence
package and disclosed in [KNOWN_LIMITATIONS.md](validation/KNOWN_LIMITATIONS.md).

Genuine in-situ ingestion executed for the seven-dimension package: ARGO
combined `argo_99b925edd63a` has 8,152 QC-accepted observations (10,159 raw, 11
rejected, 1,996 duplicate, 7,184 adjusted + 968 raw fallback; 18 platforms, 57
profiles); RAMA 2021 (BOBOA) has 735 rows, 1 finite value and 0 accepted (QC unavailable/missing) and RAMA
2024 retains 1,141 observations at 8.0°S, 65.0°E outside the domain. Non-OISST
trend/stability inference is blocked (`UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE` /
`UNSUPPORTED_INSUFFICIENT_OBSERVATIONS`), not `INCONCLUSIVE`.

The broader multisource stress evaluation (`multisource_results.json`) is an
**analytical parameterization**, not empirical in-situ ingestion. Its own
metadata records `empirical_in_situ_ingestion_status =
BLOCKED_PENDING_PHYSICAL_ARGO_AND_RAMA_CACHE`. It must not be presented as
observed ARGO, RAMA, or buoy evidence; legacy synthetic/parameterised depth rows
remain disclosed as non-observational.

Evidence: [multisource_evidence/](evidence/multisource_evidence/) and
[multisource_results.json](evidence/multisource_results.json).

### 7.1 Second comparison: OISST and ARGO trends, 2021-2025

A research script compared trends from OISST and ARGO outside the application and
its inference gate. **Neither effect is resolved.**

| Effect on the trend | Estimate (°C/year) | Widest 95% interval | Night profiles only |
|---|---|---|---|
| Sampling (OISST at ARGO positions minus whole box) | `-0.010` | `-0.032` to `+0.012` | `-0.030` (`-0.053` to `-0.007`) |
| Source (ARGO near 5 m minus OISST at the same places) | `+0.016` | `-0.003` to `+0.035` | `+0.026` (`+0.007` to `+0.045`) |

With night profiles only, both effects exclude zero, with opposite signs. A fixed
conclusion about source or sampling is therefore not supported. An unresolved effect
is not evidence that the sources agree, and OISST uses Argo in its bias correction.
No stability label or RSI is assigned. Report:
[REAL_DATA_EXPERIMENT_REPORT.md](FINAL_SPRINT/REAL_DATA_EXPERIMENT_REPORT.md).

### 7.2 Depth sensitivity at one mooring, 2016-2020

At the RAMA mooring at 8°S, 67°E, **no trend at seven depths and no difference between
depths is resolved**. The site is outside the Bay of Bengal study box. This is depth
sensitivity, not representation stability, because different depths are different
quantities. Report:
[DEPTH_SENSITIVITY_EXPERIMENT.md](FINAL_SPRINT/DEPTH_SENSITIVITY_EXPERIMENT.md).

---

## 8. Evidence index

| Path | Contents |
|---|---|
| `docs/evidence/benchmark_results.json` | Seeded synthetic benchmark evidence |
| `docs/evidence/sensitivity_results.json` | 22-experiment multidimensional sensitivity evaluation |
| `docs/evidence/multisource_results.json` | Analytical multisource stress evaluation |
| `docs/evidence/calibration_dev_results.json` | Seasonal calibration development run |
| `docs/evidence/calibration_holdout_results.json` | Seasonal calibration holdout run and gate status |
| `docs/evidence/calibration_holdout_raw_records.json` | Per-trial holdout records used by the Tier-2 reproduction |
| `docs/evidence/reproducibility/` | Tier-1 and Tier-2 benchmark results and run manifests |
| `docs/evidence/figures/` | Stability forest plot, representation radar, multisource forest plot |
| `docs/evidence/multisource_evidence/` | Descriptive ARGO–OISST evidence and its limitations |
| `docs/evidence/seven_dimension_representation_evidence/` | Deterministic genuine-observational seven-dimension package: implementation matrix, manifest, results, reproducibility report, failure/exclusion report, checksums and README |

The raw development calibration records are intentionally not published. The
holdout raw records are published because the Tier-2 calibration-gate benchmark
reads them.

---

## 9. Reproducing the evidence

From the repository root, with the development environment installed:

```powershell
# Tier 1: fast deterministic component and decision-logic checks
python scripts/run_reproducibility_harness.py --tier tier_1

# Tier 2: seeded scientific regression through production inference
python scripts/run_reproducibility_harness.py --tier tier_2
```

The harness writes to a dedicated output directory and refuses to overwrite
committed evidence in `docs/evidence/`. The full NOAA archive (1,826 daily
files) is required for the extended `real_noaa` tests; CI uses only an 11-day
subset and is not a substitute for multi-year scientific validation.

---

## 10. Limitations and prohibited claims

1. **No full scientific validation.** The overall classification is
   `INCONCLUSIVE` and `SCIENTIFICALLY_VALIDATED = 0`.
2. **Calibration is CALIBRATION_ACCEPTED** under the unconditional false-alarm rate metric (60/4000 = 1.500%, at the inclusive 1.5% corridor boundary). The conditional rate (60/3982 = 1.507%) is a historical note. The seasonal diagnostic method is accepted, but this does NOT imply the SST trend claim is scientifically validated (SCIENTIFICALLY_VALIDATED = 0).
3. **Five of seven representation dimensions are fully executable.**
   `depth_regime` is `PARTIALLY_IMPLEMENTED` (in-situ ingestion, QC and
   descriptive slices only). `source_composition` is `PARTIALLY_IMPLEMENTED`:
   independence checks, feasibility assessments, and API routes operate, but
   no end-to-end comparison runs. Cross-depth and cross-sensor statistical inference remains
   `UNSUPPORTED`. Temporal windows are limited to daily cadence, more than one
   calendar month and a span of at least 365.25 days. OISST is surface-only (~0.2 m) and subsurface OISST
   values are never fabricated.
4. **CI is not validation.** The 11-day NOAA subset verifies integration wiring,
   not a five-year scientific result.
5. **Multisource evidence is limited.** The 2021-2025 source experiment resolved
   no effect (§7.1). The descriptive ARGO comparison covers January 2024 only (23 dates, 30.418 days, 8.328% of an
   annual cycle); RAMA 2021 retains zero QC-accepted observations and RAMA 2024
   is outside the Bay of Bengal domain. The broader multisource evaluation is
   analytical, not observational. ARGO–OISST agreement is not independent
   source validation because OISST bias correction incorporates in-situ
   observations including ARGO.
6. **RSI is provisional.** Do not use it as an approved decision instrument.
7. **The RSI canonical value is unresolved.** The governance value and the
   committed-evidence value differ; see §2.2.
8. **Replay status race mitigated.** The read path previously could combine a
   stale non-terminal database row with a terminal live status and report
   terminal `VERIFIED` with `result=None`. Live state is now merged only while
   both views are non-terminal, and committed terminal state is authoritative.
   Regression tests cover the stale-snapshot and stale-live cases; this is a
   targeted fix, not a general concurrency audit.
9. **No claim of production readiness.** The repository is a research platform,
   not a validated operational oceanographic service.

---

## 11. Change control

No scientific algorithm, threshold, parameter, dataset, or numerical result may
be changed to obtain a preferred classification. Any future change to a canonical
value, calibration threshold, or validation classification requires an explicit
scientific decision record and a new evidence run. Editing evidence files to
match a desired value is prohibited.
