# Investigation 7 — Experiment Inventory and Classification

**Source:** `docs/evidence/sensitivity_results.json`  
**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE

---

## 7.1 Count Reconciliation

From `sensitivity_results.json → summary_counts`:

```json
{
  "total_experiments": 22,
  "stable_count": 3,
  "unstable_count": 0,
  "inconclusive_count": 18,
  "reversal_count": 0,
  "physically_unsupported_count": 1
}
```

Check: 3 + 0 + 18 + 0 + 1 = **22** ✓

**EXP_DEP01 IS included in the total of 22.** It contributes to `physically_unsupported_count=1`.

---

## 7.2 Complete Experiment Table

All values read directly from `sensitivity_results.json`.

| ID | Dimension | Transformation | N_alt | Δ (°C/yr) | CI₉₀ lower | CI₉₀ upper | Status | SE method |
|---|---|---|---|---|---|---|---|---|
| EXP_T01 | temporal_resolution | Weekly (REP_1) | 262 | −0.001528 | −0.13601 | +0.13295 | INCONCLUSIVE | independent |
| EXP_T02 | temporal_resolution | Monthly (REP_2) | 60 | +0.001080 | −0.12812 | +0.13028 | INCONCLUSIVE | independent |
| EXP_T03 | temporal_resolution | 14-day | 132 | −0.003696 | −0.13490 | +0.12751 | INCONCLUSIVE | independent |
| EXP_S01 | spatial_resolution | 0.50° (REP_3) | 1826 | −3.42×10⁻⁵ | −1.22×10⁻⁴ | +5.39×10⁻⁵ | **STABLE** | paired |
| EXP_S02 | spatial_resolution | 1.00° (REP_4) | 1826 | +9.94×10⁻⁶ | −1.43×10⁻⁴ | +1.63×10⁻⁴ | **STABLE** | paired |
| EXP_S03 | spatial_resolution | 2.00° | 1826 | −6.87×10⁻⁶ | −3.92×10⁻⁴ | +3.78×10⁻⁴ | **STABLE** | paired |
| EXP_W01 | temporal_window | Early 3-yr (2021–2023) | 1095 | −0.044124 | −0.26772 | +0.17947 | INCONCLUSIVE | independent |
| EXP_W02 | temporal_window | Late 3-yr (2023–2025) | 1096 | +0.045205 | −0.16353 | +0.25394 | INCONCLUSIVE | independent |
| EXP_W03 | temporal_window | First 4-yr (2021–2024) | 1461 | +0.072509 | −0.08966 | +0.23467 | INCONCLUSIVE | independent |
| EXP_D01 | sampling_density | Every 3 days | 609 | +2.30×10⁻⁵ | −0.13529 | +0.13533 | INCONCLUSIVE | independent |
| EXP_D02 | sampling_density | Every 5 days | 366 | −0.001024 | −0.13411 | +0.13206 | INCONCLUSIVE | independent |
| EXP_D03 | sampling_density | Every 10 days | 183 | −0.008119 | −0.14306 | +0.12682 | INCONCLUSIVE | independent |
| EXP_M01 | missing_data | 15% dropout | 1733 | +0.000977 | −0.13390 | +0.13585 | INCONCLUSIVE | independent |
| EXP_M02 | missing_data | 30% dropout | 1639 | −0.001164 | −0.13718 | +0.13485 | INCONCLUSIVE | independent |
| EXP_SUB01 | observation_subset | SW monsoon (Jun–Sep) | 610 | −0.039975 | −0.14387 | +0.06392 | INCONCLUSIVE | independent |
| EXP_SUB02 | observation_subset | NE monsoon (Nov–Feb) | 601 | −0.007295 | −0.12117 | +0.10658 | INCONCLUSIVE | independent |
| EXP_SUB03 | observation_subset | Coastal (80°–84°E) | 1826 | +0.015107 | −0.00231 | +0.03252 | INCONCLUSIVE | paired |
| EXP_SUB04 | observation_subset | Open ocean (85°–90°E) | 1826 | −0.012519 | −0.02468 | −0.00035 | INCONCLUSIVE | paired |
| EXP_DEP01 | depth_representation | Subsurface profile | 0 | NaN | NaN | NaN | PHYSICALLY_UNSUPPORTED | none |
| EXP_INT01 | interaction_spatial_temporal | 1.00° × monthly | 60 | +0.001086 | −0.12811 | +0.13028 | INCONCLUSIVE | independent |
| EXP_INT02 | interaction_window_sampling | 2021–2023 × 5-day | 219 | −0.043770 | −0.26155 | +0.17401 | INCONCLUSIVE | independent |
| EXP_INT03 | interaction_spatial_subset | 1.00° × open ocean | 1826 | −0.012519 | −0.02468 | −0.00035 | INCONCLUSIVE | paired |

Baseline: trend=+0.08073838 °C/yr, HAC SE=0.02540 °C/yr, p=0.0015, N=1826.

---

## 7.3 STABLE Experiments — Detailed Verification

All three STABLE experiments use the **paired MBB** SE method. Their CIs are entirely inside ±PROT=±0.010 °C/yr.

| ID | Δ (°C/yr) | CI₉₀ lower | CI₉₀ upper | score_sk | Inside ±0.010? |
|---|---|---|---|---|---|
| EXP_S01 (0.50°) | −3.42×10⁻⁵ | −1.22×10⁻⁴ | +5.39×10⁻⁵ | 0.9986 | ✓ yes |
| EXP_S02 (1.00°) | +9.94×10⁻⁶ | −1.43×10⁻⁴ | +1.63×10⁻⁴ | 0.9996 | ✓ yes |
| EXP_S03 (2.00°) | −6.87×10⁻⁶ | −3.92×10⁻⁴ | +3.78×10⁻⁴ | 0.9997 | ✓ yes |

**Note on CI precision:** Rounding to 3 decimal places (as the current Table 4 does) makes all three deltas display as "0.000". The CIs also round to "0.000" at 3 decimal places. The paper should use at minimum 4–5 decimal places or scientific notation for these experiments to show the actual equivalence margin. This is a **presentation error**, not a scientific error — the STABLE classification is correct.

**RSI inputs:** Only EXP_S01 (REP_3) and EXP_S02 (REP_4) are pre-specified RSI representations. EXP_S03 (2.00°) is an additional experiment; it does NOT enter the RSI calculation. RSI uses REP_1 (weekly), REP_2 (monthly), REP_3 (0.50°), REP_4 (1.00°) only.

---

## 7.4 Dimension Taxonomy

| Dimension | Experiment IDs | Dimension name in evidence | Same estimand? |
|---|---|---|---|
| Spatial resolution | S01–S03 | spatial_resolution | Yes |
| Temporal resolution | T01–T03 | temporal_resolution | Yes (different cadence, same domain) |
| Temporal window | W01–W03 | temporal_window | No — different time period changes estimand |
| Sampling density | D01–D03 | sampling_density | Yes |
| Missing data / dropout | M01–M02 | missing_data | Yes (perturbation) |
| Observation subset | SUB01–SUB04 | observation_subset | **No** — changes geographic or seasonal estimand |
| Depth regime | DEP01 | depth_representation | N/A — PHYSICALLY_UNSUPPORTED |
| Interaction | INT01–INT03 | interaction_* | Mixed |

**Important distinction for paper:**
- EXP_SUB01–SUB02 are **seasonal subsets** — they change the temporal estimand (summer vs winter)
- EXP_SUB03–SUB04 are **spatial subsets** — they change the geographic estimand (different longitude band)
- None of the SUB experiments are same-estimand stability tests in the strict sense

---

## 7.5 Abstract Discrepancy

The abstract states: "3 experiments (spatial coarsening to 0.5° and 1.0°) yielded STABLE classifications"

**Correct text:** "3 experiments (spatial coarsening to 0.5°, 1.0°, and 2.0°) yielded STABLE classifications"

The count "3" is correct. The description "(spatial coarsening to 0.5° and 1.0°)" is wrong — it omits EXP_S03 (2.0°). This is CONFIRMED as a manuscript error.

---

## 7.6 Status Summary

| Claim | Evidence | Status |
|---|---|---|
| 22 total experiments | summary_counts.total_experiments=22 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| EXP_DEP01 included in 22 | physically_unsupported_count=1, total=22 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 3 STABLE (EXP_S01, S02, S03) | stable_count=3; all three listed | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 18 INCONCLUSIVE | inconclusive_count=18 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 0 UNSTABLE | unstable_count=0 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Spatial CIs near zero | Δ ≈ 10⁻⁵–10⁻⁶; CI ≈ 10⁻⁴ | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| EXP_S03 NOT an RSI input | Not in REP_1–REP_4 set | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| SUB experiments change estimand | justification text confirms | VERIFIED_FROM_SOURCE_ONLY |
