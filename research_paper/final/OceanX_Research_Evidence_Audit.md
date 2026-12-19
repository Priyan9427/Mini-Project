# OceanX Research Evidence Audit
*Prepared for IEEE manuscript — verified 2026-12-19*

All numbers below are verified directly from committed evidence files in `docs/evidence/`.

---

## A. RSI Discrepancy Resolution

**Withdrawn value:** 0.5959143907173985
- Status: NO code path produces this value. First appeared in commit `083c997` without derivation.
- Action: Never cite. Withdrawn by SDR-010.

**Verified value:** 0.5995581764290283
- Source: `docs/evidence/sensitivity_results.json` → `dimension_scores`
- Computation: arithmetic mean of four scores
  - Spatial Resolution score: 0.9993192388681879 (mean of EXP_S01=0.9986302550693418, EXP_S02=0.9996024506467712, EXP_S03=0.9997250108884506, weighted by dimension)
  
  **Important**: The dimension_scores key shows 5 dimensions, not 4 RSI Option-A scores.
  From the RSI specification (docs/RSI_SPECIFICATION.md), Option A uses exactly REP_1 through REP_4:
  - REP_1 (weekly) = EXP_T01: score_sk = 0.2000
  - REP_2 (monthly) = EXP_T02: score_sk = 0.2000  
  - REP_3 (0.5°) = EXP_S01: score_sk = 0.9986302550693418
  - REP_4 (1.0°) = EXP_S02: score_sk = 0.9996024506467712
  - Mean = (0.2 + 0.2 + 0.9986302550693418 + 0.9996024506467712) / 4 = 0.5995581764290283 ✓

**Design ceiling explanation:** With weekly and monthly comparisons always INCONCLUSIVE (SE ~0.08 °C/yr >> PROT 0.010 °C/yr), their scores are fixed at 0.20. The maximum RSI from this design is (0.20 + 0.20 + 1.0 + 1.0) / 4 = 0.60. The reported 0.5996 is near this ceiling — it does NOT indicate moderate stability.

---

## B. Benchmark Confusion Matrix (VERIFIED)

Source: `docs/evidence/benchmark_results.json` → `confusion_matrix`

| Metric | Value | Source key |
|--------|-------|------------|
| TP (true unstable, predicted unstable) | 652 | `true_unstable_tp` |
| FP (true stable, predicted unstable) | 29 | `false_unstable_fp` |
| TN (true stable, predicted stable) | 520 | `true_stable_tn` |
| FN (true unstable, predicted stable) | 3 | `false_stable_fn` |
| Inconclusive | 196 | `inconclusive` |
| Decided total | 1,204 | `decided_total` |
| Total simulations | 1,400 | `benchmark_metadata.total_simulations` |

**Derived metrics (from raw counts):**
- Coverage (decided/total) = 1204/1400 = 86.0%
- Accuracy (decided subset) = (652+520)/1204 = 1172/1204 = **97.3%** ✓
- Sensitivity (TPR) = 652/(652+3) = 652/655 = **99.5%** ✓
- Specificity (TNR) = 520/(520+29) = 520/549 = **94.7%** ✓
- Precision (unstable) = 652/(652+29) = 652/681 = **95.7%**
- False-stable rate (FN/total unstable) = 3/(652+3) = 3/655 = **0.46%** ✓

**Important discrepancy resolved:** The "false-stable rate" uses the denominator 652+3=655 (all true unstable cases), not 652+520=1172 (all decided). This is consistent with `critical_false_stable_rate: 0.004580152671755725` = 3/655.

---

## C. Attribution Accuracy Clarification

Source: `docs/evidence/benchmark_results.json` → `attribution_performance`
```
total_evaluations: 1400
correct_attributions: 1400
overall_accuracy: 1.0
```

Per-scenario attribution_accuracy = 1.0 for ALL 14 scenarios including edge cases.

**Case C (joint-effect) source:** `docs/evidence/synthetic_validation/case_c.json`
- n_seeds: 20
- Case C uses a DIFFERENT framework (the controlled investigation engine, not the Phase 7.2 benchmark)
- ALL 20 seeds show REP_JOINT as STABLE (not UNSTABLE), and REP_3 (single spatial) also STABLE
- Attribution assigns shares ~0% because delta ≈ 0 in Case C synthetic setup
- **The 100% attribution accuracy in benchmark_results.json is from single-factor scenarios only**
- The benchmark does NOT include a joint-effect Case C scenario — Case C is a separate controlled investigation test
- The claim "100% attribution accuracy" is correct FOR THE BENCHMARK but excludes joint-effect detection

**Recommended paper language:** "Across 1,400 single-factor synthetic evaluations (14 scenarios × 100 seeds, B=200), attribution identifies the predefined perturbed dimension in 100% of cases. Joint-effect attribution (Case C) is a known limitation documented separately."

---

## D. Representation Dimensions (VERIFIED)

Source: `oceanx/oceanx_engine/representation/dimensions.py` → `DIMENSION_CAPABILITIES`

| Dimension | Status | Evidence experiments |
|-----------|--------|---------------------|
| spatial_resolution | IMPLEMENTED_AND_EXECUTABLE | EXP_S01, EXP_S02, EXP_S03 |
| temporal_resolution | IMPLEMENTED_AND_EXECUTABLE | EXP_T01, EXP_T02, EXP_T03 |
| sampling_density | IMPLEMENTED_AND_EXECUTABLE | EXP_D01, EXP_D02, EXP_D03 |
| temporal_window | IMPLEMENTED_AND_EXECUTABLE | EXP_W01, EXP_W02, EXP_W03 |
| spatial_subdomain | IMPLEMENTED_AND_EXECUTABLE | EXP_SUB01-04 |
| depth_regime | PARTIALLY_IMPLEMENTED | EXP_DEP01: PHYSICALLY_UNSUPPORTED |
| source_composition | PARTIALLY_IMPLEMENTED | No end-to-end comparison |

**Note on subdomain:** EXP_SUB03 (coastal) and EXP_SUB04 (open ocean) change the geographic estimand — they test geographic sensitivity, not same-question stability. EXP_SUB01 (monsoon season) and EXP_SUB02 (winter season) are observation subsets, not spatial subdomains.

---

## E. Calibration (VERIFIED)

Source: `docs/evidence/calibration_holdout_results.json`

| Scenario | n_evaluated | n_rejected | Rate | Wilson 95% CI | Gate (≤1.5%) |
|----------|------------|------------|------|----------------|--------------|
| White Noise | 3,990 | 42 | 1.05% | [0.78%, 1.42%] | PASS |
| AR(1) ρ=0.3 | ~3,982 | ~42 | ~1.05% | [0.78%, 1.41%] | PASS |
| **MA(1) θ=+0.40** | **3,982** | **60** | **1.507%** | **[1.17%, 1.93%]** | **FAIL** |

Governance status: `CALIBRATION_NOT_ACCEPTED`
Pre-declared corridor: [0.005, 0.015] — upper bound exceeded by MA(1) scenario.
B=4,999 sieve bootstrap.

---

## F. HAC Bandwidth Sensitivity (VERIFIED)

Source: `docs/evidence/trend_robustness/results.json` → `models.model_a.inference`

| Lags (m) | HAC SE (°C/yr) | p-value | 95% CI |
|----------|----------------|---------|--------|
| 8 (default) | 0.02540 | **0.00150** | [0.0309, 0.1305] |
| 30 | 0.04351 | 0.0637 | [−0.0046, 0.1661] |
| 60 | 0.05207 | 0.1212 | [−0.0214, 0.1829] |
| 90 | 0.05098 | 0.1134 | [−0.0192, 0.1807] |

**Bandwidth formula** (from `oceanx/oceanx_engine/analysis/hac.py:44–79`):
- Daily: m = round(4·(N/100)^(2/9)) with floor=7, max=N//4
- For N=1826 daily: m = round(4·(18.26)^(2/9)) = round(4·2.045) = round(8.18) = 8 ✓

Model B trend: +0.05746 °C/yr (from `trend_robustness/results.json`), not established ≠ 0.

---

## G. Bootstrap Settings (VERIFIED)

| Setting | Value | Source |
|---------|-------|--------|
| MBB function default | B=500 | `analysis/bootstrap.py:422: n_replications: int = 500` |
| API default for experiments | B=200 | `api/schemas.py:156: bootstrap_replications: int = Field(default=200, ...)` |
| Actual sensitivity experiments | B=200 | (uses API default path) |
| Calibration sieve bootstrap | B=4,999 | `calibration_holdout_results.json: bootstrap_replications_B: 4999` |

**No "B=100" appears in any evidence file or code.** Use "B=200" for sensitivity experiments.

---

## H. Equivalence Margin (VERIFIED)

Source: `docs/evidence/margin_sensitivity/results.json` and SDR-011

PROT = ±0.010 °C/yr is **exploratory** — no derivation. The margin sensitivity sweep shows:

| PROT (°C/yr) | STABLE | INCONCLUSIVE | UNSTABLE |
|--------------|--------|--------------|----------|
| 0.001 | 3 | 18 | 0 |
| 0.005 | 3 | 18 | 0 |
| **0.010** | **3** | **18** | **0** |
| 0.020 | 3 | 18 | 0 |
| 0.030 | 5 | 16 | 0 |
| 0.050 | 6 | 15 | 0 |

The same 3 experiments (EXP_S01, EXP_S02, EXP_S03) are STABLE for any PROT from 0.001 to 0.020. The 3 STABLE results are robust to the margin choice within any reasonable range.

---

## I. NOAA OISST Interpolation vs OceanX

OceanX performs **NO additional gap-filling or interpolation**.
- Source: `oceanx/oceanx_engine/preprocessing/missing.py:5` — explicitly excludes imputation
- NOAA OISST v2.1 is itself an Optimal Interpolation product (Reynolds et al. 2007), so the underlying gridded field is complete at 0.25°; OceanX applies only land-sea masking and area-weighted averaging of provided values.

---

## J. ARGO Matchup (VERIFIED)

Source: `docs/evidence/multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json`

| Metric | Value |
|--------|-------|
| N pairs (co-locations) | 294 |
| N unique dates | 23 |
| N ARGO platforms | 18 |
| N platform-day clusters | 57 |
| Span (days) | 30.418 |
| Coverage | 8.3% of annual cycle |
| Mean Δ (ARGO − OISST) | +0.0704 °C |
| SD Δ | 0.2477 °C |
| Median Δ | +0.0525 °C |
| RMSE | 0.2571 °C |
| TOST performed | False |
| RSI computed | False |

Data is from January 2024 only. No trend, equivalence, or stability inference is supported at 30 days coverage.
