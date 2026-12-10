# Representation Dimension Validation

- **Document ID:** `DOC-REPRESENTATION-DIMENSION-VALIDATION`
- **Date:** 2026-12-10
- **Branch:** `reconcile/local-improvements`
- **Scope:** What each of the seven canonical representation dimensions can and
  cannot execute in this MVP, and the evidence for that status.
- **Governing status:** 4 of 7 dimensions are fully executable. This is a
  capability statement, not a scientific validation claim.

---

## 1. Canonical dimensions and verified capability

The canonical capability map is defined once in
`oceanx/oceanx_engine/representation/dimensions.py` (`DIMENSION_CAPABILITIES`)
and serialized verbatim by the API (`capability_report()`; see O11). The table
below is a presentation of that map; the code is authoritative.

| Canonical dimension | Capability | Execution path | What it means |
|---|---|---|---|
| `spatial_resolution` | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation | Grid re-binning at 0.50° and 1.00° executes end to end and is compared with TOST |
| `temporal_resolution` | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation | Weekly (W-MON), monthly (MS), and annual aggregation execute end to end |
| `sampling_density` | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation | Deterministic sampling-density variants execute and carry a sampling sub-index in RSI Option A |
| `temporal_window` | `PARTIALLY_IMPLEMENTED` | Controlled investigation only | Seasonal/window subsets execute inside controlled investigations; registered-experiment runs fail closed with a pointer |
| `spatial_subdomain` | `IMPLEMENTED_AND_EXECUTABLE` | Experiment + controlled investigation | Explicit one-factor nested subdomains execute; comparisons are eligible only with `dimension_role="spatial_subdomain"` and are qualified as a different geographic estimand (O3) |
| `depth_regime` | `UNSUPPORTED` | Source inspection only | Depth slices are inspectable, but cross-depth TOST inference against surface-only OISST is unsupported |
| `source_composition` | `SCHEMA_ONLY` | None | Identity/schema exists; no production path materializes composition changes; changes are `NOT_COMPARABLE` |

**Count:** 4 fully executable, 1 partial, 1 unsupported for inference, 1
schema-only. The count has not been upgraded by the O1/O2/O3/O5/O6/O10/O11/O12
work.

## 2. Per-dimension validation evidence

### 2.1 `spatial_resolution` — executable

- Generator: `representation/generators/spatial.py`; area-weighted re-binning
  with explicit area accounting (`attach_baseline_area_accounting`).
- Validation: `tests/analysis/test_stability_and_attribution.py`,
  `tests/orchestration/test_phase3_multidim_pipeline.py`.
- Evidence: 5-year pilot REP_3 (0.50°) and REP_4 (1.00°) are compared against
  REP_0 with paired-Trend SEs and classified `STABLE` within PROT ±0.010 °C/yr.

### 2.2 `temporal_resolution` — executable

- Generator: `representation/preprocessing/temporal.py`; weekly/monthly/annual
  aggregation with cadence-specific HAC bandwidth rules.
- Validation: `tests/analysis/test_stability_and_attribution.py`,
  `tests/analysis/test_sdr009_se_persistence_and_profile.py`.
- Evidence: REP_1 (weekly) and REP_2 (monthly) are `INCONCLUSIVE` under the
  conservative cross-cadence independent SE, not `STABLE`. This is an honest
  limitation of the operational fallback, not evidence of instability.

### 2.3 `sampling_density` — executable

- Generator: deterministic subsampling variants; provenance records the sampling
  strategy and density.
- Validation: `tests/orchestration/test_phase3_multidim_pipeline.py`,
  `tests/analysis/test_stability_attribution_engine.py`.
- RSI: sampling is one of the three defined RSI sub-indices.

### 2.4 `temporal_window` — partially implemented

- Controlled investigations accept seasonal/window subsets; registered
  experiments reject them with an explicit pointer.
- Validation: `tests/orchestration/test_controlled_investigation_engine.py`,
  `tests/manual/` scenario fixtures.
- The capability remains `PARTIALLY_IMPLEMENTED`; no evidence in this work
  upgrades it.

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
- Evidence: `tests/analysis/test_spatial_support_and_unsupported.py`; the
  comparison record stores both bboxes, areas, nesting, area fraction,
  changed-support status, and the human-readable qualification.
- **Claim boundary:** a nested result answers "does the finding persist over a
  smaller region?" It is geographic sensitivity, never same-estimand stability.

### 2.6 `depth_regime` — unsupported for inference

- The NOAA OISST v2.1 product is surface-only (~0.2 m). Depth slices are
  inspectable via `/api/v1/sources`, but cross-depth TOST is unsupported.
- Any depth-resolved alternative is `UNSUPPORTED_ANALYSIS` (O6), not
  `INCONCLUSIVE`, and does not count as stability/instability evidence.
- Evidence: `tests/benchmarks/test_phase3_benchmarks.py::T1-DEPTH-UNSUPPORTED`,
  `tests/analysis/test_spatial_support_and_unsupported.py`, and
  `frontend/src/test/unsupported_status_rendering.test.tsx`.

### 2.7 `source_composition` — schema only

- The schema and validation identity exist; no production path materializes a
  composition change. Composition changes are `NOT_COMPARABLE` and must not be
  advertised as executable.
- Evidence: `tests/representation/test_capability_map_contract.py`,
  `tests/api/test_phase4b_multisource.py`.

## 3. Cross-cutting rules

1. **The capability map is canonical.** API, documentation, and tests consume
   `DIMENSION_CAPABILITIES`; no consumer hardcodes a capability.
2. **No upgrade without an end-to-end test.** The comment in `dimensions.py`
   states this rule. This work did not change any capability value.
3. **`UNSUPPORTED` is not `INCONCLUSIVE`.** Per O6, unsupported dimensions and
   runs are excluded from valid-comparison, stability, instability, and RSI
   counts.
4. **Nested subdomains are not replicates.** Per O3, they carry an explicit
   different-estimand qualification in the comparison record, profile warning,
   and report.

## 4. What this document does not claim

- It does not claim that any representation dimension is scientifically
  validated.
- It does not claim that the four executable dimensions are exhaustive of the
  oceanographic question; they are the dimensions the current surface-only
  product can legitimately execute.
- It does not claim depth stability, cross-sensor equivalence, or source
  composition effects.
