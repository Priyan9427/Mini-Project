# TOST Equivalence Testing — Source Audit

**Source file:** `oceanx/oceanx_engine/analysis/stability.py`  
**Audit date:** 2026-12-19

---

## Null and alternative hypotheses

TOST (Schuirmann two one-sided tests):

Lower test:
- H₀₁: Δ ≤ −PROT  vs  Hₐ₁: Δ > −PROT
- t₁ = (Δ + PROT) / SE

Upper test:
- H₀₂: Δ ≥ +PROT  vs  Hₐ₂: Δ < +PROT
- t₂ = (PROT − Δ) / SE

Combined:
- p_TOST = max(p₁, p₂)
- Equivalent at α=0.05 ↔ 90% CI ⊂ [−PROT, +PROT]

**Code quote (stability.py lines 54-66):**
```python
t1 = (delta_val + prot) / se_val
t2 = (prot - delta_val) / se_val
...
tost_p = max(p1, p2)
is_equiv = bool(tost_p < alpha)
```

---

## Parameters

| Parameter | Value | Source |
|---|---|---|
| α | 0.05 | stability.py line 46 |
| PROT | 0.010 °C/year | stability.py line 35 / rsi.py line 27 |
| Confidence interval | 90% (= 1 − 2α) | Schuirmann equivalence |
| Reference distribution | Student-t with df = N−K, falls back to N(0,1) if df not provided | stability.py lines 99-108 |

---

## Classification logic (four-tier, mutually exclusive)

Precedence order (checked in this order):
1. DIRECTIONAL_REVERSAL
2. STABLE
3. UNSTABLE  
4. INCONCLUSIVE

**Code quote (stability.py docstring lines 7-10):**
```
1. DIRECTIONAL_REVERSAL: opposing signs + both trends statistically distinguishable from zero
2. STABLE: 90% CI lies strictly within [−PROT, +PROT] (TOST p < 0.05)
3. UNSTABLE: statistically significant trend discrepancy |Δ| ≥ PROT with 95% CI excluding zero
4. INCONCLUSIVE: insufficient power or precision
```

**Exact classification condition for STABLE:**  
`tost_p < 0.05` ↔ `90% CI ⊂ (−0.010, +0.010) °C/yr`

---

## Standard error selection (D7 cross-cadence)

For same-cadence comparisons (REP_3, REP_4 — spatial coarsening):  
→ **Paired MBB SE** (synchronized paired moving block bootstrap)

For cross-cadence comparisons (REP_1 weekly, REP_2 monthly):  
→ **Independent SE**: `SE(Δ) = sqrt(SE(β₀)² + SE(βₖ)²)`  
→ Assumes Cov(β₀, βₖ) = 0  
→ Conditionally conservative when Cov ≥ 0 (documented limitation)

**Code quote (stability.py lines 150-212):**
```python
elif se_choice == "independent" or (se_choice == "auto" and is_cross_cadence):
    se = float(paired_result.independent_se_diff)
    method = "independent"
    lim = (
        "Cross-cadence comparison lacks contemporaneous 1-to-1 temporal support; "
        "utilizing independent standard error sqrt(Var_A + Var_B). "
        "Conditionally conservative under the assumption of non-negative estimator covariance..."
    )
```

This is confirmed in the evidence JSON: all temporal experiments show `"uncertainty_method": "independent"`.

---

## Edge cases

| Case | Handling |
|---|---|
| se ≤ 0 or non-finite | Returns TOSTResult with is_equivalent=False, all stats NaN |
| PROT ≤ 0 | Returns TOSTResult with is_equivalent=False |
| Very small SE (spatial coarsening) | Correctly classifies STABLE; CI is very narrow |
| NaN delta | Returns NaN result |
| df not provided | Falls back to normal (Z) distribution |

---

## Verification against evidence

EXP_S01 (0.5° coarsening, STABLE):
- Δ = −3.424e-05 °C/yr
- SE = 5.359e-05 (paired MBB)
- 90% CI: [−1.224e-04, 5.391e-05] °C/yr
- Both bounds < |0.010| → STABLE ✓
- tost_p = 0.0 (p_TOST numerically zero) ✓

EXP_T01 (weekly, INCONCLUSIVE):
- Δ = −0.001528 °C/yr
- SE = 0.08176 (independent)
- 90% CI: [−0.136, 0.133] far outside ±0.010 → INCONCLUSIVE ✓

**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE
