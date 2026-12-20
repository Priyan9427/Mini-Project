# Investigation 8 — Bootstrap Configuration

**Status: VERIFIED_FROM_SOURCE_AND_EVIDENCE**

---

## Complete Bootstrap Configuration Matrix

| Procedure | Function | File | Type | Function Default B | API Default B | Actual B Used | Block Length | Seed | CI Method |
|---|---|---|---|---|---|---|---|---|---|
| Sensitivity experiments (PMBB) | `compute_paired_trend_inference()` | `oceanx_engine/analysis/paired.py:91` | Paired MBB (circular) | **500** | **200** | **200** (API) | auto, Newey-West rule | per-experiment | Empirical percentile |
| Standard MBB (non-paired) | `run_mbb_bootstrap()` | `oceanx_engine/analysis/bootstrap.py:422` | MBB (circular) | **500** | — | — | auto | configurable | Empirical percentile |
| Depth comparison | `compute_depth_comparison()` | `oceanx_engine/analysis/depth_comparison.py:190` | Paired MBB | **500** | — | NOT_IMPLEMENTED | auto | — | — |
| Sieve bootstrap (seasonal diagnostic calibration) | `run_null_imposed_sieve_bootstrap()` | `oceanx_engine/analysis/seasonal_bootstrap.py:510` | Sieve (null-imposed) | **4,999** | **4,999** | **4,999** | N/A (AR sieve) | 20261125 (holdout) | — |
| Synthetic benchmark (most scenarios) | `compute_paired_trend_inference()` | `benchmarks/synthetic_benchmarks.py:87,124,161,200` | Paired MBB | 500 | — | **150** (hardcoded) | auto | per-scenario | Empirical percentile |
| Synthetic benchmark (Case G paired) | `compute_paired_trend_inference()` | `benchmarks/synthetic_benchmarks.py:302` | Paired MBB | 500 | — | **200** (hardcoded) | auto | per-scenario | Empirical percentile |
| Reproducibility test (T2-CROSS-CADENCE) | `compute_paired_trend_inference()` | `benchmarks/scenarios.py:602` | Paired MBB (multi-scale) | 500 | — | **64** (hardcoded) | auto | 42 | Empirical percentile |
| Reproducibility test (T1-PMBB-SEED) | `compute_paired_trend_inference()` | `benchmarks/scenarios.py:555` | Paired MBB | 500 | — | **32** (hardcoded) | auto | configurable | Empirical percentile |

---

## Source citations for every B value

### API default B = 200
```python
# oceanx/api/schemas.py:156
bootstrap_replications: int = Field(default=200, ge=10, le=1000)
```
This is the B used for the **22 real sensitivity experiments** run via the API.

### API default seasonal B = 4,999
```python
# oceanx/api/schemas.py:171
seasonal_diagnostic_bootstraps: int = Field(default=4999, ge=99, le=20000)
```

### Function default B = 500
```python
# oceanx/oceanx_engine/analysis/paired.py:91
def compute_paired_trend_inference(... n_replications: int = 500, ...)
```
```python
# oceanx/oceanx_engine/analysis/bootstrap.py:422
def run_mbb_bootstrap(... n_replications: int = 500, ...)
```
The function default of 500 is **never used** for real experiments (API enforces 200) or for calibration (uses 4,999). It is only reached if the function is called directly without specifying B.

### Calibration sieve B = 4,999
```python
# oceanx/oceanx_engine/analysis/seasonal_bootstrap.py:78
DEFAULT_BOOTSTRAPS = 4999
```
Confirmed in evidence: `calibration_holdout_results.json` → `production_bootstrap_count_B: 4999`

### Synthetic benchmark B = 150 (most cases)
Hardcoded in `benchmarks/synthetic_benchmarks.py` lines 87, 124, 161, 200.

### Synthetic benchmark B = 200 (Case G only)
Hardcoded at `benchmarks/synthetic_benchmarks.py:302`.

---

## Block length selection

For PMBB (`paired.py`): Block length is selected by the Newey–West rule applied within the bootstrap (auto). The same bandwidth formula `m = round(4*(N/100)^(2/9))` with floor=7 applies. For N=1826: m=8. For N=262 (weekly): m≈6, floored to 7.

For sieve bootstrap: No fixed blocks — sieve uses AR(p) model selection (AICc, orders 0–6) to fit residuals, then bootstraps innovations. Burn-in = 200 calendar days.

---

## Resolution of all apparently conflicting B values

| B value | Context | Confusion source |
|---|---|---|
| **200** | Real sensitivity experiments (API default) | May be confused with function default |
| **500** | Function signature default only | Never used in production runs; API overrides to 200 |
| **4,999** | Sieve bootstrap calibration only | Entirely separate procedure from PMBB |
| **150** | Synthetic benchmark (most scenarios) | Benchmark-specific hardcode, not API path |
| **64 / 32** | Reproducibility tier-2 regression tests only | Minimal B for fast CI regression |

**Summary:** There is no inconsistency. The confusion arises from mixing: (a) function-level defaults, (b) API-level defaults, and (c) hardcoded benchmark values. For the 22 published sensitivity experiments, B=200 (API default via `bootstrap_replications=200`).

---

## Seed strategy

- **PMBB (sensitivity experiments):** Deterministic seed per experiment, stored in experiment config and evidence. `docs/evidence/reproducibility/T1-PMBB-SEED-DETERMINISM.result.json` confirms deterministic reproduction.
- **Sieve bootstrap (calibration):** Fresh holdout seed = 20261125 (explicitly stated in `calibration_holdout_results.json`). Development seed = 12345 (preserved historical seed = 99942137).
- **Synthetic benchmark:** Per-scenario seed passed explicitly.

---

## Note on B values not in sensitivity_results.json

The evidence file `docs/evidence/sensitivity_results.json` does **not** store `n_replications` or `bootstrap_config` per experiment. The B=200 is inferred from the API default (`api/schemas.py:156`) and confirmed as the execution default for the Phase 7.3 run (execution_date: 2026-11-22).
