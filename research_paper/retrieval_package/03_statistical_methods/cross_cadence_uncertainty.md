# Cross-Cadence Uncertainty — Source Audit

**Source file:** `oceanx/oceanx_engine/analysis/stability.py` (lines 140-215), `oceanx/oceanx_engine/analysis/paired.py`  
**Audit date:** 2026-12-19

---

## Formula implemented

For cross-cadence comparisons (daily baseline vs weekly or monthly alternative):

```
SE(Δ) = sqrt(SE(β₀)² + SE(βₖ)²)
```

This assumes `Cov(β₀, βₖ) = 0`.

**Code quote (stability.py lines 201-212):**
```python
elif se_choice == "independent" or (se_choice == "auto" and is_cross_cadence):
    se = float(paired_result.independent_se_diff)
    method = "independent"
    lim = (
        "Cross-cadence comparison lacks contemporaneous 1-to-1 temporal support; "
        "utilizing independent standard error sqrt(Var_A + Var_B). "
        "Conditionally conservative under the assumption of non-negative estimator covariance Cov(beta_A, beta_B) >= 0; "
        "in scenarios with negative covariance, independent standard error would be anti-conservative."
    )
```

The code explicitly documents the limitation: **conditionally conservative, not unconditionally conservative.**

---

## Why covariance is ignored

The code comment explains (stability.py lines 143-158):

> "Cross-cadence comparisons (REP_1, REP_2 vs REP_0): use independent_se_diff because contemporaneous bivariate pairing is physically unavailable across cadences."

A weekly series of 262 observations cannot be matched 1-to-1 with a daily series of 1826 observations on the same calendar days. The standard deviation of the difference estimator therefore cannot directly incorporate cross-series covariance through bootstrapping.

An alternative is available (Method B — Common-Calendar MBB) but requires a strict 7-clause applicability contract. For cross-cadence (daily vs weekly) this contract is not met, so Method B is not permitted and Method A (independent SE) is used.

---

## Implications for INCONCLUSIVE results

For weekly comparisons (EXP_T01):
- SE(β₀) = 0.02540 °C/yr  
- SE(βₖ) = 0.05121 °C/yr (weekly)  
- SE(Δ) = sqrt(0.02540² + 0.05121²) = sqrt(0.000645 + 0.002622) = sqrt(0.003267) ≈ 0.0572 °C/yr

(Evidence JSON reports se_delta = 0.08176 — this is higher because it uses HAC SE from the weekly series which has a different bandwidth, not raw OLS SE.)

The key point: SE(Δ) ≈ 0.08 °C/yr >> PROT = 0.010 °C/yr. The 90% CI half-width is ~0.13 °C/yr, which is 13× wider than PROT. No reasonable amount of data at 5 years can close this gap for weekly comparisons.

If covariance were non-zero and positive:
- True SE(Δ) = sqrt(SE₀² + SEₖ² − 2·Cov) < independent SE
- The independent SE overestimates the true SE → conservative
- INCONCLUSIVE result is conservative (might have been STABLE with smaller SE)

If covariance were negative:
- True SE(Δ) > independent SE → independent SE underestimates
- Could be anti-conservative
- Direction is unknown; documented as an acknowledged limitation

---

## Reviewer recommendation

The paper should state explicitly:
1. Cross-cadence uncertainty uses SE(Δ) = sqrt(SE₀² + SEₖ²) assuming Cov=0.
2. This is conditionally conservative when Cov(β₀, βₖ) ≥ 0.
3. The direction of the resulting bias is unknown without covariance estimation.
4. All 6 temporal/window/sampling INCONCLUSIVE results depend on this assumption.

**Status: VERIFIED_FROM_SOURCE_ONLY** (formula confirmed in code; actual covariance not measurable without joint bootstrap)
