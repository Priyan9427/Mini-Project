# Scientific Validation Status

- **Document ID:** `DOC-SCIENTIFIC-VALIDATION`
- **Status:** Current governance record
- **Scope:** What the committed code, data, and evidence do and do not establish.

This document is the authoritative statement of validation status for the public
repository. It replaces the internal phase reports and audit notes that were
removed during repository cleanup. It does not change any scientific algorithm,
threshold, parameter, dataset, or result.

---

## 1. Status at a glance

| Item | Status |
|---|---|
| Overall classification | **`INCONCLUSIVE`** |
| Seasonal calibration gate | **`CALIBRATION_NOT_ACCEPTED`** |
| Count of fully validated scientific claims | **`SCIENTIFICALLY_VALIDATED = 0`** |
| Core statistical machinery | Implemented and covered by tests |
| Representation dimensions fully executable | **4 of 7** |
| Full NOAA archive in CI | **No** — CI uses an 11-day subset |
| CI success treated as scientific validation | **No** |

`INCONCLUSIVE` is a governance classification, not a numerical result. It means
the committed evidence is sufficient to verify the implementation of the core
machinery but not sufficient to declare the platform scientifically validated
end to end. The calibration gate is **NOT APPROVED**, and no claim of complete
scientific validation may be made.

The Representation Stability Index (RSI) is reported as **provisional descriptive
guidance**. It is not an approved decision instrument.

---

## 2. Canonical values and evidence reconciliation

The project governance record requires the following canonical values. They are
preserved exactly here.

| Quantity | Canonical governance value |
|---|---|
| Baseline regional trend | **`0.08073837867954062 °C/year`** |
| RSI Option A | **`0.5959143907173985`** |
| Overall classification | **`INCONCLUSIVE`** |
| Calibration status | **`CALIBRATION_NOT_ACCEPTED`** |
| Fully validated claims | **`SCIENTIFICALLY_VALIDATED = 0`** |

### 2.1 Baseline trend

The committed benchmark evidence records
`0.08073837867954167 °C/year`. The canonical value is
`0.08073837867954062 °C/year`. The difference is `1.05e-15 °C/year`, consistent
with floating-point summation order across platforms. Both values round to
`+0.080738 °C/year`, and every scientific statement in this repository uses that
rounded value.

### 2.2 RSI Option A

The committed sensitivity evidence records four representation scores
`0.2`, `0.2`, `0.9986302550693418`, and `0.9996024506467712`, whose arithmetic
mean is `0.5995581764290283`. The canonical governance value is
`0.5959143907173985`. The difference is `0.0036437857116298`.

This discrepancy is **unresolved**. The canonical value is not reproducible from
the four committed scores at this revision, and no earlier repository state
contains it. It is retained as the required governance value and is **not**
presented as a value computed by the current committed evidence. Any future
change to either value requires an explicit scientific decision record; the
committed evidence file must not be edited to force agreement.

### 2.3 Historical path metadata

Some historical evidence files still contain pre-cleanup path strings such as
`docs/remediation/...` or `docs/research/...` inside their metadata. The files
themselves were renamed during cleanup. The mapping is:

| Historical path | Current path |
|---|---|
| `docs/remediation/PHASE_7_2_BENCHMARK_RESULTS.json` | `docs/evidence/benchmark_results.json` |
| `docs/remediation/PHASE_7_3_EXPERIMENT_RESULTS.json` | `docs/evidence/sensitivity_results.json` |
| `docs/remediation/PHASE_7_4_MULTISOURCE_RESULTS.json` | `docs/evidence/multisource_results.json` |
| `docs/remediation/SEASONAL_FINAL_CALIBRATION_DEV_RESULTS.json` | `docs/evidence/calibration_dev_results.json` |
| `docs/remediation/SEASONAL_FINAL_CALIBRATION_HOLDOUT_RESULTS.json` | `docs/evidence/calibration_holdout_results.json` |
| `docs/remediation/SEASONAL_FINAL_CALIBRATION_HOLDOUT_RAW_RECORDS.json` | `docs/evidence/calibration_holdout_raw_records.json` |
| `docs/remediation/evidence/` | `docs/evidence/figures/` |
| `docs/remediation/multisource_real_evidence/` | `docs/evidence/multisource_evidence/` |
| `docs/research/OCEANX_TASK07_FINAL_SCIENTIFIC_VALIDATION.md` | `docs/SCIENTIFIC_VALIDATION.md` |

The historical metadata was intentionally left byte-identical so that evidence
hashes and provenance records are not silently rewritten. Readers should apply
the mapping above.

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

The trend is positive and statistically distinguishable from zero under the
declared HAC model. This is a statement about the baseline representation only;
it is not a claim that the finding is stable across representations.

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

Their arithmetic mean is `0.5995581764290283`; the canonical governance value is
`0.5959143907173985` (see §2.2). Dimension-level attribution is `98.17%`
temporal and `1.83%` spatial. The RSI is **provisional descriptive guidance** and
is not approved for decision use.

The seven declared representation dimensions have the following capability map:

| Dimension | Capability |
|---|---|
| `spatial_resolution` | Fully executable |
| `temporal_resolution` | Fully executable |
| `sampling_density` | Fully executable |
| `spatial_subdomain` | Fully executable |
| `temporal_window` | Partially implemented |
| `source_composition` | Schema-only in the production path |
| `depth_regime` | Unsupported (OISST is surface-only) |

Only four of the seven dimensions are fully executable end to end. This is a
capability limitation, not a numerical failure.

---

## 6. Seasonal calibration gate

The predeclared acceptance corridor for the conditional type-I error rate is
`0.005 <= rate <= 0.015`. The MA(1) `theta = +0.40` holdout scenario observed
60 rejections in 3,982 evaluable replications:

- rate: `60 / 3982 = 1.5068%`;
- Wilson 95% confidence interval: `1.17%` to `1.93%`;
- upper bound `1.93%` exceeds the `1.5%` ceiling.

The gate is therefore **`CALIBRATION_NOT_ACCEPTED`** and **NOT APPROVED**. The
numbers were not changed, and no threshold was relaxed. This is a scientific
acceptance failure of the seasonal diagnostic, not a software defect.

Evidence: [calibration_holdout_results.json](evidence/calibration_holdout_results.json),
[calibration_dev_results.json](evidence/calibration_dev_results.json), and
[calibration_holdout_raw_records.json](evidence/calibration_holdout_raw_records.json).

---

## 7. Multisource evidence

The only committed cross-source empirical comparison is a descriptive ARGO
surface (0–5 m) versus NOAA OISST comparison for January 2024:

| Quantity | Value |
|---|---|
| Matched same-day pairs | 294 |
| Unique OISST days | 23 |
| Mean temperature difference | `+0.070436 °C` |
| Cluster mean difference | `+0.073837 °C` |
| Mean absolute error | `0.166129 °C` |
| Maximum co-location distance | 25 km |

ARGO support spans 30.4 days across 23 unique dates, about 8.3% of one annual
cycle. The comparison is descriptive only: no TOST, no RSI, no stability
classification, and no attribution. ARGO 0–5 m temperature is not the same
physical quantity as OISST foundation SST.

The broader multisource stress evaluation (`multisource_results.json`) is an
**analytical parameterization**, not empirical in-situ ingestion. Its own
metadata records `empirical_in_situ_ingestion_status =
BLOCKED_PENDING_PHYSICAL_ARGO_AND_RAMA_CACHE`. It must not be presented as
observed ARGO, RAMA, or buoy evidence.

Evidence: [multisource_evidence/](evidence/multisource_evidence/) and
[multisource_results.json](evidence/multisource_results.json).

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
2. **Calibration is not accepted.** The holdout rate exceeds the predeclared
   ceiling; do not describe the seasonal diagnostic as calibrated or approved.
3. **Only four of seven representation dimensions are fully executable.**
   Depth is unsupported; composition is schema-only in the production path;
   temporal window is partial.
4. **CI is not validation.** The 11-day NOAA subset verifies integration wiring,
   not a five-year scientific result.
5. **Multisource evidence is descriptive and limited.** The empirical ARGO
   comparison covers one month; the broader multisource evaluation is
   analytical, not observational.
6. **RSI is provisional.** Do not use it as an approved decision instrument.
7. **The RSI canonical value is unresolved.** The governance value and the
   committed-evidence value differ; see §2.2.
8. **Replay status can race.** A completed run can report terminal `VERIFIED`
   with `result=None` under concurrent replay; this is a known pre-existing
   limitation and is not fixed by repository cleanup.
9. **No claim of production readiness.** The repository is a research platform,
   not a validated operational oceanographic service.

---

## 11. Change control

Repository cleanup renamed files and removed internal reports. It did not change
scientific algorithms, thresholds, parameters, datasets, or numerical results.
Any future change to a canonical value, calibration threshold, or validation
classification requires an explicit scientific decision record and a new
evidence run. Editing evidence files to match a desired value is prohibited.
