# Empirical Results Report
**Source:** docs/evidence/sensitivity_results.json + docs/evidence/trend_robustness/results.json
**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE

---

## Baseline Finding

| Metric | Value | Source |
|---|---|---|
| Trend (Model A) | +0.08073837867954167 °C/yr | sensitivity_results.json baseline_finding |
| HAC SE (8 lags) | 0.025396492828889436 °C/yr | sensitivity_results.json |
| p-value (8 lags) | 0.0015020642962593701 | sensitivity_results.json |
| p-value (30 lags) | 0.06367684981654244 | trend_robustness/results.json |
| p-value (60 lags) | 0.12120603711754917 | trend_robustness/results.json |
| p-value (90 lags) | 0.11340399300758890 | trend_robustness/results.json |
| Lag-1 autocorrelation | 0.993 | trend_robustness/results.json |
| R² (Model A) | 0.4406 | sensitivity_results.json |
| Trend (Model B) | +0.05746710086692037 °C/yr | trend_robustness/results.json |
| R² (Model B) | 0.8178 | trend_robustness/results.json |
| N (observations) | 1826 | sensitivity_results.json metadata |

**Critical note:** p=0.0015 is at the DEFAULT 8-lag bandwidth only. At 30 lags p=0.064 (not significant at α=0.05). At 60 lags p=0.121. The result is BANDWIDTH-SENSITIVE.

---

## Experiment Classification Summary

| Classification | Count | Experiment IDs |
|---|---|---|
| STABLE | 3 | EXP_S01, EXP_S02, EXP_S03 |
| INCONCLUSIVE | 18 | EXP_T01-T03, EXP_W01-W03, EXP_D01-D03, EXP_M01-M02, EXP_SUB01-SUB04, EXP_INT01-INT03 |
| UNSTABLE | 0 | — |
| DIRECTIONAL_REVERSAL | 0 | — |
| PHYSICALLY_UNSUPPORTED | 1 | EXP_DEP01 |
| **Total** | **22** | |

**Note on accounting:** The summary_counts in sensitivity_results.json reports total_experiments=22, stable_count=3, inconclusive_count=18, physically_unsupported_count=1. Total=3+18+1=22. ✓

---

## STABLE Experiments (All Three)

| ID | Transformation | Δ (°C/yr) | 90% CI lower | 90% CI upper | Score |
|---|---|---|---|---|---|
| EXP_S01 | 0.50° coarsening | -0.0000342 | -0.000122 | +0.0000539 | 0.9987 |
| EXP_S02 | 1.00° coarsening | +0.0000099 | -0.000143 | +0.000163 | 0.9996 |
| EXP_S03 | 2.00° coarsening | -0.0000069 | -0.000392 | +0.000378 | 0.9997 |

All use "paired" uncertainty method (same daily time series, coarsened spatially).
CIs are extremely narrow because spatial coarsening in a uniform-SST region preserves the time series almost exactly.

**ABSTRACT ERROR:** The abstract states "3 experiments (spatial coarsening to 0.5° and 1.0°)". This is WRONG. All three coarsening levels (0.5°, 1.0°, AND 2.0°) are STABLE. The count of 3 is correct. The description must be corrected to include 2.0°.

---

## Dimension Classification

| # | Dimension | Implementation Status | Experiments | Notes |
|---|---|---|---|---|
| 1 | Spatial resolution | FULLY_EXECUTABLE | EXP_S01, S02, S03 | Same estimand, paired uncertainty |
| 2 | Temporal resolution | FULLY_EXECUTABLE | EXP_T01, T02, T03 | Cross-cadence; independent SE assumption |
| 3 | Sampling density | FULLY_EXECUTABLE | EXP_D01, D02, D03 | Systematic subsampling |
| 4 | Temporal window | FULLY_EXECUTABLE | EXP_W01, W02, W03 | Subsetting to shorter period |
| 5 | Spatial subdomain | EXECUTABLE_CHANGES_ESTIMAND | EXP_SUB01-SUB04 | Changes geographic estimand — NOT same-estimand stability |
| 6 | Depth regime | PHYSICALLY_UNSUPPORTED | EXP_DEP01 | OISST v2.1 is surface only; no subsurface data |
| 7 | Source composition | NOT_EXECUTED | — | No source-composition experiment in this run |
| — | Missing data / dropout | ADDITIONAL_PERTURBATION | EXP_M01, M02 | Not one of the 7 canonical dimensions; classified as "missing_data" in evidence |
| — | Interaction experiments | FULLY_EXECUTABLE | EXP_INT01-INT03 | Combined factors |

**Missing data note:** EXP_M01 and EXP_M02 have dimension="missing_data" in the evidence. This is NOT one of the 7 canonical representation dimensions. It is an additional perturbation experiment. The paper should clarify this taxonomy.

---

## RSI Result

RSI (Option A) = (0.200 + 0.200 + 0.9986 + 0.9996) / 4 = **0.5996** (VERIFIED_FROM_SOURCE_AND_EVIDENCE)

The four prespecified representations are REP_1 (weekly), REP_2 (monthly), REP_3 (0.5°), REP_4 (1.0°).
EXP_S03 (2.0°) is NOT included in the RSI aggregate despite being STABLE.

Design ceiling ≈ 0.60 (see rsi_results.json for derivation).
Governance: INCONCLUSIVE, CALIBRATION_NOT_ACCEPTED, SCIENTIFICALLY_VALIDATED=0.
