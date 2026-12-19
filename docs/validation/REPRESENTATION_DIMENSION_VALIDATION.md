# Representation Dimension Validation

- **Document ID:** `DOC-REPRESENTATION-DIMENSION-VALIDATION`
- **Date:** 2026-12-17
- **Branch:** `reconcile/local-improvements`
- **Scope:** What each of the seven canonical representation dimensions can and
  cannot execute in this revision, and the genuine-observational evidence for
  that status.
- **Governing status:** 5 of 7 dimensions are fully executable
  (`IMPLEMENTED_AND_EXECUTABLE`); `depth_regime` is `PARTIALLY_IMPLEMENTED`
  because ingestion, QC and descriptive slices run; `source_composition` is
  `SCHEMA_ONLY` because configurations are validated but never run.
  Cross-depth/cross-sensor statistical inference remains unsupported. This is a capability statement, not a scientific
  validation claim.

---

## 1. Canonical dimensions and verified capability

The canonical capability map is defined once in
`oceanx/oceanx_engine/representation/dimensions.py` (`DIMENSION_CAPABILITIES`)
and serialized verbatim by the API (`capability_report()`; see O11). The table
below presents that map; the code is authoritative.

| Canonical dimension | Capability | Execution path | What it means |
|---|---|---|---|
| `spatial_resolution` | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation + registered runner | Grid re-binning at 0.50° and 1.00° executes end to end on genuine OISST data and is compared with TOST |
| `temporal_resolution` | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation + registered runner | Weekly (W-MON) and monthly (MS) aggregation execute end to end on genuine OISST data |
| `sampling_density` | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation + registered runner | Deterministic sampling-density variants (e.g. 0.50) execute end to end and carry a sampling sub-index in RSI Option A |
| `temporal_window` | `IMPLEMENTED_AND_EXECUTABLE` | Controlled investigation + registered runner + experiment | Registered `temporal_windows` / `seasonal_selections` materialize and execute paired trend inference and stability classification (e.g. JJAS). Limits: daily cadence only, more than one calendar month, and a span of at least 365.25 days. Other windows are refused |
| `spatial_subdomain` | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation + registered runner | Explicit one-factor nested subdomains execute; comparisons are eligible only with `dimension_role="spatial_subdomain"` and are qualified as a different geographic estimand (O3) |
| `depth_regime` | `PARTIALLY_IMPLEMENTED` | Genuine in-situ ingestion/QC/descriptive slicing only | ARGO/RAMA ingestion, QC accounting, pressure→depth conversion, explicit vertical bin summaries and descriptive depth slices execute; cross-depth trend/TOST/stability inference against surface-only OISST is `UNSUPPORTED`; OISST subsurface values are never fabricated |
| `source_composition` | `SCHEMA_ONLY` | None; configurations are validated only | Individual/combined/leave-one-source-out configurations are described and validated with duplicate-source guards, but no path runs a composition change. ARGO–OISST colocation is a separate descriptive comparison; cross-sensor statistical fusion/trend/TOST/stability/RSI inference is `UNSUPPORTED` |

**Count:** 5 fully executable, 1 partial, 0 unsupported, 1 schema-only. Legacy
API keys `in_situ_argo`, `depth_representation`, and `multi_sensor_satellite`
remain `UNSUPPORTED` for client compatibility; none is a canonical dimension.

The count was upgraded in this revision only after genuine-data execution and
targeted tests:

- `temporal_window` was promoted from `PARTIALLY_IMPLEMENTED` to
  `IMPLEMENTED_AND_EXECUTABLE` after `ExperimentRunner` gained registered
  window/season support and `OrchestrationService` stopped failing closed.
- `depth_regime` was promoted from `UNSUPPORTED` to `PARTIALLY_IMPLEMENTED` for
  descriptive slices only. Its statistical inference remains blocked.
- `source_composition` stays `SCHEMA_ONLY`. An earlier version of this document, and
  the evidence package, called it `PARTIALLY_IMPLEMENTED`; that was corrected because
  no path runs a composition change.

## 2. Per-dimension validation evidence

### 2.1 `spatial_resolution` — executable

- Generator: `representation/generators/spatial.py`; area-weighted re-binning
  with explicit area accounting (`attach_baseline_area_accounting`).
- Validation: `tests/analysis/test_stability_and_attribution.py`,
  `tests/orchestration/test_phase3_multidim_pipeline.py`,
  `tests/representation/test_seven_dimension_evidence_package.py`.
- Genuine evidence (`docs/evidence/seven_dimension_representation_evidence/`):
  baseline 40×40×1,826 grid trend `+0.080738 °C/yr`; 0.50° (20×20×1,826)
  trend `+0.080704 °C/yr`; 1.00° (10×10×1,826) trend `+0.080748 °C/yr`; both
  comparisons `STABLE` within PROT ±0.010 °C/yr (deltas `-3.424e-05` and
  `+9.939e-06`).

### 2.2 `temporal_resolution` — executable

- Generator: `representation/preprocessing/temporal.py`; weekly/monthly
  aggregation with cadence-specific HAC bandwidth rules.
- Validation: `tests/analysis/test_stability_and_attribution.py`,
  `tests/analysis/test_sdr009_se_persistence_and_profile.py`,
  `tests/representation/test_seven_dimension_evidence_package.py`.
- Genuine evidence: weekly (262 timestamps, 1,823 overlap days) trend
  `+0.079442 °C/yr`, p `0.0802`; monthly (60 timestamps, 1,795 overlap days)
  trend `+0.081818 °C/yr`, p `0.1263`. Both comparisons are `INCONCLUSIVE`:
  equivalence at the `±0.010 °C/yr` margin is not testable with five years of data
  under the cross-cadence independent SE. This is not evidence of instability or of
  a small effect.

### 2.3 `sampling_density` — executable

- Generator: deterministic subsampling variants; provenance records the sampling
  strategy and density.
- Validation: `tests/orchestration/test_phase3_multidim_pipeline.py`,
  `tests/analysis/test_stability_attribution_engine.py`,
  `tests/representation/test_seven_dimension_evidence_package.py`.
- Genuine evidence: deterministic 0.50 sampling (40×40×1,826) trend
  `+0.080480 °C/yr`; comparison `STABLE` (delta `-0.0002588`). Sampling
  alternatives are deterministic subsets, not independent evidence.
- RSI: sampling is one of the three defined RSI sub-indices.

### 2.4 `temporal_window` — executable

- Registered experiment runner now materializes `temporal_windows` and
  `seasonal_selections` for `temporal_window` configurations, sets the
  representation role and records lineage to `filter_seasonal_and_windows`.
- Validation: `tests/orchestration/test_registered_experiment_window_guard.py`
  (positive JJAS direct-runner and API cases, empty-window failure),
  `tests/orchestration/test_representation_generators.py`,
  `tests/representation/test_seven_dimension_evidence_package.py`.
- Genuine evidence: JJAS window (610 timestamps, 1,583 overlap days) trend
  `+0.040764 °C/yr`, p `0.00764`; 2022 calendar-year window (365 timestamps)
  trend `+0.632749 °C/yr`, p `0.1129`. Both comparisons are `INCONCLUSIVE`
  (deltas `-0.039975` and `+0.552011`), reflecting different estimands and
  shorter effective records.
- That 2022 result predates the current limit. A single-year window now spans less
  than 365.25 days and is refused.
- Fail-closed guard probes remain: a single-month season collapses to `INVALID`
  (`TEMP_SINGLE_MONTH_SEASON_COLLAPSE`) and a malformed season code is `INVALID`
  (`TEMP_INVALID_SEASON_CODE`).

### 2.5 `spatial_subdomain` — executable, different estimand

- O2 generation creates one-factor subdomain candidates labelled
  `dimension_role="spatial_subdomain"` with a distinct representation ID
  (`tests/orchestration/test_spatial_subdomain_generation.py`).
- O3 comparison semantics (`stability/normalizer.py::assess_spatial_support`):
  - `SAME_SUPPORT`: both bounding boxes equal, or neither declares one.
  - `NESTED_SUBDOMAIN`: candidate strictly inside and strictly smaller, with an
    explicit role; eligible, qualified as a restricted-support estimand.
  - `UNKNOWN_SUPPORT`: exactly one bbox present and no declared spatial change;
    eligible with an explicit "identical support unconfirmed" qualification.
  - `INCOMPATIBLE_SUPPORT`: partial overlap, disjoint, or declared subdomain
    without a verifiable bbox; `INELIGIBLE_DOMAIN`.
- Genuine evidence: 6–14°N, 82–88°E subdomain (32×24×1,826) trend
  `+0.084383 °C/yr`; comparison `STABLE` (delta `+0.0036446`, 1,826 overlap
  days) with the explicit different-estimand qualification.
- **Claim boundary:** a nested result answers "does the finding persist over a
  smaller region?" It is geographic sensitivity, never same-estimand stability.

### 2.6 `depth_regime` — partially implemented; statistical inference blocked

- The NOAA OISST v2.1 product is surface-only (~0.2 m). Requesting a
  depth-resolved OISST representation fails closed with
  `Cannot manufacture depth-resolved observations from surface-only satellite dataset` and validation
  outcome `UNSUPPORTED` (`DEPTH_OISST_SUBSURFACE_UNSUPPORTED`).
- Genuine ARGO/RAMA ingestion executes: combined ARGO `argo_99b925edd63a`
  retains 8,152 QC-accepted observations over 23 dates (span 30.418 days,
  0.0–2014.696 m after pressure→depth conversion; 10159 raw, 11 rejected,
  1996 duplicate, 7184 adjusted + 968 raw fallback). RAMA 2021 (BOBOA) has 735
  rows, 1 finite value and 0 accepted (QC unavailable/missing), RAMA 2024 retains 1,141 observations at
  8.0°S, 65.0°E (outside the Bay of Bengal domain).
- Explicit vertical bins retain 8,141 observations across seven bins
  `[0,5)` 294, `[5,20)` 372, `[20,50)` 254, `[50,100)` 425, `[100,200)` 854,
  `[200,500)` 1329, `[500,2000]` 4613; 11 accepted observations deeper than
  2000 m are disclosed outside the explicit bins. All seven depth-slice
  validation outcomes are `UNSUPPORTED` with null output config IDs before
  reissue; per-bin provenance, QC and coverage are persisted.
- Trend-estimand feasibility is blocked: ARGO Jan 2024 span of 30.418 days
  (8.328% of the annual cycle, 23 unique dates) is
  `UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE`; RAMA 2021 is
  `UNSUPPORTED_INSUFFICIENT_OBSERVATIONS`; RAMA 2024 is
  `UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE`. Compatibility reports:
  ARGO `COMPATIBLE_WITH_LIMITATIONS` (inference unsupported); RAMA
  2021/2024 `NOT_COMPATIBLE`.
- Any depth-resolved stability alternative remains `UNSUPPORTED_ANALYSIS`, not
  `INCONCLUSIVE`, and does not count as stability/instability evidence.
- Evidence: `tests/benchmarks/test_phase3_benchmarks.py::T1-DEPTH-UNSUPPORTED`,
  `tests/analysis/test_spatial_support_and_unsupported.py`,
  `frontend/src/test/unsupported_status_rendering.test.tsx`, and the
  seven-dimension evidence package.

### 2.7 `source_composition` — schema only; statistical inference blocked

- No path runs a composition change. Source configurations are built and validated under duplicate-source
  guards (duplicate `source_dataset_id` raises `ValueError`): individual ARGO
  (`evcfg_06e7ac0e84b39f6c`), RAMA 2021 (`evcfg_d9a59ce5cba0d418`), RAMA 2024
  (`evcfg_1846cc704fe321ed`), OISST+ARGO descriptive
  (`evcfg_831d173ae30b1ee1`) and fusion (`evcfg_5b3eb7424a48ba09`), all-source
  descriptive (`evcfg_360dc024435ed6b7`), and three-source descriptive variants.
  Leave-one-source-out generation produces retained ARGO
  (`evcfg_d55f68d4dd78de1b`, `UNSUPPORTED`) when OISST is excluded and retained
  OISST (`evcfg_3331646260ba8015`, `VALID` executable) when ARGO is excluded.
- Standalone validation outcomes: ARGO individual `UNSUPPORTED`; RAMA 2021
  `INVALID`; RAMA 2024 `UNSUPPORTED`; OISST+ARGO descriptive `WARNING`
  (executable); fusion `UNSUPPORTED`; combined descriptive configurations
  `NOT_COMPARABLE`. Cross-sensor trend/TOST/stability/RSI statistics are never
  emitted.
- Bounded descriptive ARGO–OISST colocation (`run_real_evidence_experiment`)
  executes and persists deterministic payload SHA-256
  `c70948b5dedba71aee49ab377597e56807d52c9d1b10b372aa440a5027e09fb3`:
  294 matched pairs over 23 dates, 57 platform-day clusters, 18 platforms,
  mean delta `+0.070436 °C` (cluster mean `+0.073837 °C`, RMSE `0.257068 °C`,
  MAE `0.166129 °C`), depth 0–4.972 m, mean distance 9.8686 km (max 18.3126 km).
  No TOST/RSI/stability is reported.
- **Source-independence disclosure:** NOAA OISST v2.1 bias correction
  incorporates in-situ observations including ARGO. ARGO–OISST agreement is
  therefore **not independent source validation** and must never be presented
  as sensor equivalence or independent corroboration.
- The committed deterministic payload retains historical limitations text
  (31 days / 8.5%, RAMA at 8°S, 80.5°E) verbatim to preserve its deterministic
  hash; corrected observations (30.418 days, 8.328%, RAMA 2024 at 8.0°S,
  65.0°E) are recorded separately in the evidence package and this document.
  The legacy `multisource_results.json` synthetic/parameterised rows are
  disclosed as non-observational.
- Evidence: `tests/representation/test_capability_map_contract.py`,
  `tests/api/test_phase4b_multisource.py`,
  `tests/orchestration/test_representation_generators.py`, and the
  seven-dimension evidence package.

## 3. Genuine observational evidence package

`docs/evidence/seven_dimension_representation_evidence/` contains a
deterministic, replay-verified evidence package produced by
`scripts/execute_seven_dimension_representation_evidence.py`:

- `implementation_matrix.json` — per-dimension implementation/execution/
  genuine-evidence/reproducibility/blocker fields (`YES` only where proved) and
  explicit evidence scope; the four `YES` fields for depth and source composition
  refer strictly to their declared descriptive/validation scope.
- `experiment_manifest.json` — all executed, rejected, invalid, unsupported and
  blocked configuration probes and transformations.
- `results.json` — baseline, eight genuine OISST representation runs,
  comparisons/stability classifications, RSI, and depth/source composition
  evidence.
- `reproducibility_report.json` — commands, environment, input digests, byte
  stability policy and platform shim disclosure.
- `failure_exclusion_report.json` — rejected/unsupported/invalid probes,
  materializer guards, blocked experiments, stale-text disclosures and
  excluded non-observational evidence.
- `integrity_checksums.json` — SHA-256 of every other package file and
  deterministic input digests with `bundle_sha256`
  `9830d145a01770877f9bfd53a75d460994c457f6b012fb9ede0cc5feaa7ffcd5`.
- `README.md` — package index and replay instructions.

The package JSON is deterministic sorted LF UTF-8 without wall-clock/random
fields, uses repository-relative paths and sanitized non-finite floats
(`null`), and was verified byte-identical across two independent temporary
replays and the final committed copy.

## 4. Cross-cutting rules

1. **The capability map is canonical.** API, documentation, and tests consume
   `DIMENSION_CAPABILITIES`; no consumer hardcodes a capability.
2. **No upgrade without an end-to-end test.** `temporal_window` was upgraded to
   fully executable and `depth_regime` to partial only after genuine-data execution
   and targeted tests. `source_composition` stays `SCHEMA_ONLY`. Neither is
   advertised as fully supported.
3. **`UNSUPPORTED` is not `INCONCLUSIVE`.** Per O6, unsupported dimensions and
   runs are excluded from valid-comparison, stability, instability, and RSI
   counts.
4. **Nested subdomains are not replicates.** Per O3, they carry an explicit
   different-estimand qualification in the comparison record, profile warning,
   and report.
5. **Blocked inference is an outcome, not a missing result.** Every depth and
   source-composition statistical restriction is persisted with its exact
   reason rather than interpolated, relaxed or hidden.
6. **Source composition disclosure.** ARGO–OISST agreement is not independent
   validation because OISST bias correction assimilates in-situ observations
   including ARGO.

## 5. What this document does not claim

- It does not claim that any representation dimension is scientifically
  validated; governance remains `INCONCLUSIVE`, calibration remains
  `CALIBRATION_NOT_ACCEPTED`, and `SCIENTIFICALLY_VALIDATED = 0`.
- It does not claim that the five executable dimensions are exhaustive of the
  oceanographic question; they are the dimensions the current surface-only
  product can legitimately execute.
- It does not claim depth stability, cross-depth TOST, cross-sensor equivalence,
  sensor fusion, source-removal trend stability or source-composition effects.
- It does not claim that ARGO–OISST descriptive agreement validates either
  source independently.
