# Investigation 5 — RSI Formula and Score Verification

**Source file:** `oceanx/oceanx_engine/analysis/rsi.py`

---

## 1. Complete Formula for Every Branch

### DIRECTIONAL_REVERSAL (lines 59–60)
```python
if status == StabilityStatus.DIRECTIONAL_REVERSAL or stability_result.is_directional_reversal:
    return 0.0
```
S_k = 0.0

### STABLE (lines 63–65)
```python
if status == StabilityStatus.STABLE:
    score = 1.0 - 0.40 * min(r_k, 1.0)
    return float(np.clip(score, 0.60, 1.00))
```
Where `r_k = |delta_trend| / PROT`.
S_k = clip(1.0 − 0.40 × min(r_k, 1.0), 0.60, 1.00) ∈ [0.60, 1.00]

### UNSTABLE (lines 70–74)
```python
if status == StabilityStatus.UNSTABLE:
    if r_k <= 0:
        return 0.20
    score = 0.20 / max(r_k, 1.0)
    return float(np.clip(score, 0.001, 0.20))
```
S_k = clip(0.20 / max(r_k, 1.0), 0.001, 0.20) ∈ [0.001, 0.20]
Note the designed discontinuity at r_k=1: STABLE gives 0.60, UNSTABLE gives 0.20.

### INCONCLUSIVE (lines 77–85)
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
S_k = clip(0.50 × max(0.40, min(1.0, PROT/W_90k)), 0.20, 0.50) ∈ [0.20, 0.50]

---

## 2. Definition of W_90k

**W_90k is NOT full CI width and NOT half-width.**
It is the **maximum absolute endpoint**:

```python
w_90 = max(abs(float(ci_90[0])), abs(float(ci_90[1])))
```

For a symmetric CI centred near zero, W_90k ≈ half-width.
For an asymmetric CI, W_90k = max(|lower|, |upper|).

This definition is correct for the TOST context where the CI half-span around zero is the relevant quantity, but it differs from the common definition of "CI half-width = (upper−lower)/2".

The paper must specify: "W_{90,k} = max(|CI^{90}_{lower,k}|, |CI^{90}_{upper,k}|)".

---

## 3. Bounds Analysis — INCONCLUSIVE Branch

The outer `np.clip(score, 0.20, 0.50)` on line 85 is the definitive bound.
The inner `min(1.0, ratio)` limits the intermediate value before the 0.50× factor.

Proof of bounds:
- **Maximum (W_90k → 0):** ratio → ∞, min(1.0, ∞) = 1.0, score = 0.50 × max(0.40, 1.0) = 0.50 × 1.0 = 0.50, clip(0.50, 0.20, 0.50) = **0.50** ✓
- **Minimum (W_90k → ∞):** ratio → 0, max(0.40, 0) = 0.40, score = 0.50 × 0.40 = 0.20, clip(0.20, 0.20, 0.50) = **0.20** ✓

**INCONCLUSIVE branch is bounded in [0.20, 0.50] for all finite inputs.**

The reviewer's concern was valid regarding the manuscript equation (which omitted the outer clip), but the code is mathematically correct.

---

## 4. Component Scores from Evidence

**Source:** `docs/evidence/sensitivity_results.json`

| Rep ID | Experiment | Dimension | Status | score_sk (exact) |
|---|---|---|---|---|
| REP_1 | EXP_T01 — Weekly aggregation | temporal_resolution | INCONCLUSIVE | 0.20000000000000004 |
| REP_2 | EXP_T02 — Monthly aggregation | temporal_resolution | INCONCLUSIVE | 0.20000000000000004 |
| REP_3 | EXP_S01 — 0.50° coarsening | spatial_resolution | STABLE | 0.9986302550693418 |
| REP_4 | EXP_S02 — 1.00° coarsening | spatial_resolution | STABLE | 0.9996024506467712 |

**EXP_S03 (2.0° coarsening):** score_sk = 0.9997250108884506 — NOT an RSI input.
Confirmed: RSI is computed from REP_1 through REP_4 only (4 pre-specified representations). EXP_S03 is an additional sensitivity experiment.

---

## 5. RSI Recomputation

```
RSI = (S_REP1 + S_REP2 + S_REP3 + S_REP4) / 4
    = (0.20 + 0.20 + 0.9986302550693418 + 0.9996024506467712) / 4
    = 2.3982327057161132 / 4
    = 0.5995581764290283
```

Stored in evidence: 0.5995581764290283
Match: **EXACT (difference < 1e-16)**

Coverage ratio = 4/4 = 1.0 (full coverage, no discount applied).
No directional reversal detected → no 0.30 cap applied.
RSI_final = RSI_raw × 1.0 = **0.5995581764290283**

**Status: VERIFIED_FROM_SOURCE_AND_EVIDENCE**

---

## 6. Design Ceiling Analysis

The ~0.60 ceiling reported in the paper is explained as follows:

Under 5 years of daily data:
- Weekly and monthly cadence alternatives always produce INCONCLUSIVE (insufficient data span to demonstrate equivalence at PROT = ±0.010 °C/yr).
- The actual observed scores for REP_1 and REP_2 are both 0.20 (the INCONCLUSIVE minimum), because w_90 >> PROT.

**Theoretical maximum** (if T1 and T2 could reach INCONCLUSIVE max of 0.50):
(0.50 + 0.50 + 1.00 + 1.00) / 4 = 0.75

**Effective ceiling** (given cadence constraint forces T1=T2=0.20 in practice):
(0.20 + 0.20 + 1.00 + 1.00) / 4 = **0.60**

The paper's statement "RSI near its design ceiling of ~0.60" is **correct**.

---

## 7. EXP_S03 Confirmation

EXP_S03 (2.0° coarsening) has score_sk = 0.9997 (STABLE) but was NOT included as a pre-specified REP representation. The RSI computation uses exactly 4 inputs (REP_1–REP_4), corresponding to EXP_T01, EXP_T02, EXP_S01, EXP_S02.

The T1-RSI-OPTION-A reproducibility test (`docs/evidence/reproducibility/T1-RSI-OPTION-A.result.json`) confirms: "REP_1/REP_2 temporal, REP_3/REP_4 spatial" — no mention of EXP_S03.

**EXP_S03 is confirmed NOT an RSI input. Status: VERIFIED_FROM_SOURCE_AND_EVIDENCE**

---

## 8. Recommended Manuscript Equation

The current paper equation omits the outer clip and specifies W_90k ambiguously. Recommended corrected equation:

**Definition of W_90k:**
W_{90,k} = max(|CI^{90,lower}_k|, |CI^{90,upper}_k|)

**Scoring formula (INCONCLUSIVE branch):**
S_k = clip_{[0.20, 0.50]}\bigl( 0.50 \times \max(0.40,\ \min(1.0,\ \mathrm{PROT} / W_{90,k})) \bigr)

The outer clip is the binding bound guarantee. The inner min(1.0, ·) prevents the ratio from exceeding 1 before scaling, while the outer clip provides the [0.20, 0.50] guarantee.

---

## Summary Status

| Check | Conclusion | Status |
|---|---|---|
| INCONCLUSIVE formula bounded at [0.20, 0.50] | Yes — outer clip is binding | VERIFIED_FROM_SOURCE_ONLY |
| RSI = 0.5995581764290283 | Exact match from arithmetic | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| EXP_S03 not in RSI | Confirmed | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| W_90k = max absolute endpoint | Confirmed from code | VERIFIED_FROM_SOURCE_ONLY |
| Manuscript equation needs correction | Missing outer clip, W_90k ambiguous | CONFLICTING_EVIDENCE |
