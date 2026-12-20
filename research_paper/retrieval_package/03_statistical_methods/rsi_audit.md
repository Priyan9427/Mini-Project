# RSI Formula and Bounds — Source Audit

**Source file:** `oceanx/oceanx_engine/analysis/rsi.py`  
**Audit date:** 2026-12-19

---

## Individual representation score S_k (from code, lines 31-87)

### Case 1: DIRECTIONAL_REVERSAL
```
S_k = 0.0
```

### Case 2: STABLE
```
r_k = |Δ_k| / PROT
S_k = clip(1.0 − 0.40 × min(r_k, 1.0), 0.60, 1.00)
```
Range: [0.60, 1.00]. As r_k → 0, S_k → 1.00. As r_k → 1−, S_k → 0.60.

### Case 3: UNSTABLE
```
r_k = |Δ_k| / PROT
S_k = clip(0.20 / max(r_k, 1.0), 0.001, 0.20)
```
Range: [0.001, 0.20]. At r_k = 1.0, S_k = 0.20. As r_k → ∞, S_k → 0.

**Note on discontinuity:** The jump from lim(r_k→1−) S_k = 0.60 (STABLE) to S_k(r_k=1.0) = 0.20 (UNSTABLE) is intentional and documented in code comments.

### Case 4: INCONCLUSIVE
```python
ci_90 = stability_result.paired_ci_90
w_90 = max(|ci_90[0]|, |ci_90[1]|)   # half-width of wider bound
ratio = PROT / w_90   if w_90 > 0 else 0.40
score = 0.50 × max(0.40, min(1.0, ratio))
S_k = clip(score, 0.20, 0.50)
```

**Code quote (lines 77-85):**
```python
if status == StabilityStatus.INCONCLUSIVE:
    ci_90 = stability_result.paired_ci_90
    if ci_90 is not None and np.isfinite(ci_90[0]) and np.isfinite(ci_90[1]):
        w_90 = max(abs(float(ci_90[0])), abs(float(ci_90[1])))
        ratio = prot / w_90 if w_90 > 0 else 0.40
        score = 0.50 * max(0.40, min(1.0, ratio))
    else:
        score = 0.35  # Midpoint default for missing/non-finite CI bounds
    return float(np.clip(score, 0.20, 0.50))
```

---

## REVIEWER ISSUE: Can INCONCLUSIVE S_k exceed 0.50 or 1.0?

**Analysis:**

The inner expression before clipping:
```
score = 0.50 × max(0.40, min(1.0, ratio))
```

- `min(1.0, ratio)` is capped at 1.0.
- Therefore `score = 0.50 × max(0.40, 1.0) = 0.50 × 1.0 = 0.50` at maximum.
- Final: `clip(score, 0.20, 0.50)` → maximum = **0.50**.

**The reviewer's concern is INCORRECT for the INCONCLUSIVE branch as implemented.**

The formula `0.50 × max(0.40, ratio)` CAN exceed 0.50 if `ratio > 1`, BUT the code wraps `ratio` in `min(1.0, ratio)` BEFORE the outer max. So the effective formula is:
```
score = 0.50 × max(0.40, min(1.0, PROT/w_90))
```
Maximum value = 0.50 × 1.0 = 0.50. The clip to [0.20, 0.50] is then redundant-but-safe.

**The reviewer read the formula without the `min(1.0, ratio)` guard. The code is correct.**

However: the paper's written equation (Equation 3) must reproduce this clamping explicitly. If the paper writes `S_k = 0.5 × max(0.4, PROT/W)` without the `min(1.0, ...)` guard, the written formula is ambiguous and can exceed 0.50 for small W. The code is safe; the manuscript equation is potentially misleading.

**Verdict:** Code is correct and bounded. Paper's written formula needs the `min(1.0, ...)` term made explicit.

---

## Aggregation

```python
rsi_raw = mean(valid_scores)                      # arithmetic mean
coverage_ratio = k_valid / total_expected_reps    # capped at 1.0
rsi_adjusted = rsi_raw × coverage_ratio
rsi_final = rsi_adjusted   (or REVERSAL_MAX_CAP=0.30 if reversal detected and rsi_adjusted > 0.30)
rsi_final = clip(rsi_final, 0.0, 1.0)
```

total_expected_reps = 4 (REP_1, REP_2, REP_3, REP_4).

---

## Component scores from docs/evidence/sensitivity_results.json

| Experiment | Label in paper | Status | S_k (from JSON) |
|---|---|---|---|
| EXP_T01 (weekly, REP_1) | S_T1 | INCONCLUSIVE | 0.2000000000000000 |
| EXP_T02 (monthly, REP_2) | S_T2 | INCONCLUSIVE | 0.2000000000000000 |
| EXP_S01 (0.5°, REP_3) | S_S1 | STABLE | 0.9986302550693418 |
| EXP_S02 (1.0°, REP_4) | S_S2 | STABLE | 0.9996024506467712 |

---

## RSI recomputation

```
RSI_raw = (S_T1 + S_T2 + S_S1 + S_S2) / 4
        = (0.2000 + 0.2000 + 0.9986302550693418 + 0.9996024506467712) / 4
        = 2.3982327057161130 / 4
        = 0.5995581764290283
```

Coverage: k_valid=4, total_expected=4 → coverage_ratio = 1.0.

```
RSI_final = 0.5995581764290283 × 1.0 = 0.5995581764290283
```

No reversal → no cap.

**The paper reports RSI = 0.5996 (rounded to 4 decimal places). The unrounded value is 0.5995581764290283.**
**Status: VERIFIED_FROM_SOURCE_AND_EVIDENCE**

---

## Design ceiling analysis

The two temporal comparisons (weekly, monthly) have SE(Δ) ≈ 0.08 °C/yr >> PROT = 0.010 °C/yr.  
Their CI half-widths are ~0.13 °C/yr. So:

```
ratio = 0.010 / 0.133 ≈ 0.075
score = 0.50 × max(0.40, min(1.0, 0.075)) = 0.50 × 0.40 = 0.20
```

For five-year daily data, temporal cross-cadence comparisons are always INCONCLUSIVE → S_k = 0.20.  
Maximum achievable RSI from these 4 representations if both temporal were STABLE (hypothetically):

```
max_RSI = (1.0 + 1.0 + 1.0 + 1.0)/4 = 1.0
```

But under real five-year data the ceiling imposed by INCONCLUSIVE temporal comparisons:

```
ceiling = (0.50 + 0.50 + 1.0 + 1.0)/4 = 0.75   (if temporal S_k = 0.50)
actual ceiling with S_k=0.20 = (0.20 + 0.20 + 1.0 + 1.0)/4 = 0.60
```

The observed RSI of 0.5996 ≈ 0.60 is essentially at the ceiling imposed by the near-zero ratio PROT/w_90 for the temporal comparisons. This is what the paper means by "near the design ceiling."

---

## Discrepancy note (earlier reported value)

A previous session reported RSI = 0.5959143907173985. This is NOT the value in `sensitivity_results.json`. The correct value from the evidence JSON is 0.5995581764290283. The earlier value may have come from a different experimental run or a different set of 4 representations. The paper uses 0.5996 (correctly rounded from 0.5995581764290283).

**Status: CONFLICTING_EVIDENCE** — the 0.5959 value source is not traceable to any current evidence file.

---

## RSI interpretation

The code's `categorize_rsi` function maps 0.5996 to "Representation-Sensitive" (0.40 ≤ RSI < 0.60) — not "Moderately Stable."

The paper must NOT describe RSI = 0.5996 as "moderate stability." It is near the design ceiling for this 4-representation design under 5-year data, not evidence of moderate stability.

RSI is explicitly a **provisional descriptive composite index**, not a probability or calibrated confidence score.
