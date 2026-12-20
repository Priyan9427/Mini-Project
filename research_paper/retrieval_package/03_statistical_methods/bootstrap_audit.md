# Bootstrap Implementations — Source Audit

**Source files:** `oceanx/oceanx_engine/analysis/bootstrap.py`, `oceanx/oceanx_engine/analysis/paired.py`, `oceanx/oceanx_engine/analysis/seasonal_bootstrap.py`, `oceanx/oceanx_engine/regression/harmonic.py`, `oceanx/api/schemas.py`  
**Audit date:** 2026-12-19

---

## Bootstrap implementations

### 1. Paired Moving Block Bootstrap (PMBB) — same-cadence comparisons

**File:** `oceanx/oceanx_engine/analysis/paired.py`  
**Purpose:** Estimates SE(Δ) for same-cadence, same-spatial-domain comparisons (REP_3, REP_4 spatial coarsenings).  
**Type:** Circular Moving Block Bootstrap (MBB), synchronized across baseline and alternative series.  
**Block length:** Automated via Politis-White (2004) selection from `bootstrap.py:select_politis_white_block_length`.  
**CI:** Percentile method.

**B values by context:**

| Context | B value | Location |
|---|---|---|
| API default (`AnalysisSpecificationInput`) | **200** | `schemas.py` line 156: `Field(default=200)` |
| Function-level default | Not separately defined; uses caller's B | `paired.py` |
| Benchmark (synthetic_benchmarks.py) | **200** (uses API default) | REPORTED_BUT_NOT_REPRODUCED — not read |
| Calibration (sieve bootstrap) | **4999** | `harmonic.py` line 136: `diagnostic_bootstraps=4999` |

**Seed strategy:** Deterministic per-experiment seed derived from representation ID and configuration hash.

---

### 2. Null-Imposed Autoregressive Sieve Bootstrap — seasonal diagnostic

**File:** `oceanx/oceanx_engine/analysis/seasonal_bootstrap.py`  
**Function:** `run_null_imposed_sieve_bootstrap`  
**Purpose:** Tests whether semiannual harmonic is statistically required (seasonal misspecification test).  
**Type:** Sieve bootstrap (parametric AR residual resampling under H₀: no semiannual component).  
**Default B:** **4999** (`harmonic.py` line 136: `diagnostic_bootstraps=4999`)  
**Default seed:** **42** (`harmonic.py` line 137: `diagnostic_random_seed=42`)  
**Alpha:** 0.01 for seasonal diagnostic rejection.

This is the bootstrap whose calibration FAILED (see calibration_governance audit).

---

### 3. Standard MBB for uncertainty quantification

**File:** `oceanx/oceanx_engine/analysis/bootstrap.py`  
**Function:** `build_contiguous_mbb_block_pool`, `select_politis_white_block_length`  
**Purpose:** Building block machinery for PMBB and standalone confidence intervals.  
**Missing-data handling:** Never crosses NaN gaps; identifies contiguous segments first.

---

## Critical distinction: B values

| Use case | B | Notes |
|---|---|---|
| API experiment default | **200** | `schemas.py:156`, `AnalysisSpecificationInput.bootstrap_replications` |
| Seasonal diagnostic calibration | **4999** | `harmonic.py:136`, `diagnostic_bootstraps` parameter |
| Sieve bootstrap (seasonal test) | **4999** | Same as above |

**The paper must NOT conflate these.** B=200 is the PMBB for paired trend comparisons. B=4999 is the sieve bootstrap for the seasonal diagnostic. These are independent procedures.

---

## Politis-White block length selection

**Code (bootstrap.py lines 163-198):**
Automated selection from residual autocovariance structure. Max lag defaults to `min(120, max(5, L_max // 4))` where L_max is longest contiguous segment.

For the daily Bay of Bengal series with lag-1 ACF ≈ 0.993, Politis-White typically selects block lengths in the range 10–30 days (exact value depends on the residual series; not separately stored in evidence files).

---

## Status summary

| Item | Status |
|---|---|
| API default B=200 | VERIFIED_FROM_SOURCE_ONLY |
| Sieve bootstrap B=4999 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Block length rule | VERIFIED_FROM_SOURCE_ONLY |
| Actual block lengths used in experiments | REPORTED_BUT_NOT_REPRODUCED (not in evidence JSON) |
| Seed strategy | VERIFIED_FROM_SOURCE_ONLY |
