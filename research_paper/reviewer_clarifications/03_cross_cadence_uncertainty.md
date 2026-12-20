# Investigation 3 — Cross-cadence Uncertainty Discrepancy

**Status: VERIFIED_FROM_SOURCE_AND_EVIDENCE**

---

## Conclusion

The two SE values (0.0572 and 0.08176) are **not in conflict** — they measure different quantities. The 0.0572 is a hypothetical value derived by combining analytical HAC SEs; the 0.08176 is the actual PMBB-bootstrap-derived SE used in TOST. Only 0.08176 appears in the evidence and is used for classification.

---

## Evidence values (EXP_T01, weekly aggregation)

Source: `docs/evidence/sensitivity_results.json`, experiment `EXP_T01`

| Field | Value |
|---|---|
| `hac_se_baseline` (daily, N=1826) | 0.025396 °C/yr |
| `hac_se_alternative` (weekly, N=262) | 0.051205 °C/yr |
| `se_delta` (stored, used in TOST) | **0.081759 °C/yr** |
| `ci_90_lower` | −0.136008 °C/yr |
| `ci_90_upper` | +0.132953 °C/yr |
| `uncertainty_method` | "independent" |
| `stability_status` | INCONCLUSIVE |

EXP_T02 (monthly): `se_delta = 0.078548 °C/yr`
EXP_T03 (14-day): `se_delta = 0.079768 °C/yr`

---

## Origin of the two values

### "0.0572" — naive analytical HAC combination (NOT used in TOST)

If one incorrectly combines the stored analytical HAC SEs:

```
sqrt(SE_baseline_HAC² + SE_alternative_HAC²)
= sqrt(0.025396² + 0.051205²)
= sqrt(0.000645 + 0.002622)
= sqrt(0.003267)
= 0.057157 °C/yr
```

**This value is not stored anywhere in the evidence.** It is not used in TOST.

### "0.08176" — PMBB bootstrap-derived SE (ACTUALLY used in TOST)

Source: `oceanx/oceanx_engine/analysis/paired.py`, lines 482–496

```python
var_A = float(np.var(arr_A, ddof=1))   # bootstrap variance of daily trend
var_B = float(np.var(arr_B, ddof=1))   # bootstrap variance of weekly trend
independent_se = float(np.sqrt(var_A + var_B))
```

Here `arr_A` and `arr_B` are arrays of bootstrap trend estimates from PMBB resampling, **not** the analytical HAC SEs. The bootstrap-derived variances differ from (and are larger than) analytical HAC variance because:

1. The PMBB captures block-resampling variability in highly autocorrelated series (lag-1 ACF ≈ 0.993).
2. The weekly series has N=262 — few blocks, inflating bootstrap variance.
3. The bootstrap distribution is an empirical quantity; HAC SE is an asymptotic analytical estimate.

**Verification:** EXP_T01 CI half-width = (0.132953 − (−0.136008))/2 = 0.134481 °C/yr. With t₉₀ ≈ 1.6449 at large df: SE = 0.134481/1.6449 = **0.081756 ≈ 0.081759** ✓

The ratio bootstrap_SE / HAC_comb = 0.081759 / 0.057157 = **1.430** — the bootstrap SE is 43% larger.

---

## SE routing decision

Source: `oceanx/oceanx_engine/analysis/stability.py`, lines 140–215, function `resolve_comparison_uncertainty()`

For cross-cadence comparisons (daily vs. weekly/monthly), `se_choice='auto'` routes to `independent_se_diff` because contemporaneous bivariate block pairing is physically unavailable across cadences (comment at paired.py lines 415–428):

```python
elif se_choice == "independent" or (se_choice == "auto" and is_cross_cadence):
    se = float(paired_result.independent_se_diff)
    method = "independent"
```

Covariance assumption: `independent_se_diff = sqrt(Var_A + Var_B)` assumes Cov(beta_A, beta_B) = 0. The code comments this is **conditionally conservative** when Cov ≥ 0 and anti-conservative when Cov < 0.

Reproducibility test (`T2-CROSS-CADENCE-INCONCLUSIVE.result.json`):
- Confirms `selected_uncertainty_method = "independent"` ✓
- `independent_se_diff = 0.013608` (synthetic data) — different from real experiment because synthetic has different autocorrelation and trend magnitude

---

## Explanation of discrepancy

| Value | Source | Used in TOST? |
|---|---|---|
| 0.0572 | Analytical: sqrt(HAC_SE_A² + HAC_SE_B²) | **No** — not in evidence |
| 0.08176 | PMBB bootstrap: sqrt(boot_Var_A + boot_Var_B) | **Yes** — se_delta in evidence |

**The discrepancy is not an error.** The 0.0572 was apparently derived by someone applying the formula to the analytical HAC SEs stored in the evidence. The actual se_delta from PMBB is 43% larger because the bootstrap captures additional autocorrelation-induced variability that the asymptotic HAC SE understates for short cross-cadence series.

---

## Manuscript implications

The manuscript correctly states SE(Δ) = sqrt(SE₀² + SE_k²) as the formula for independent SE, and correctly labels it as assuming zero covariance. However it does not clarify that SE₀ and SE_k in this formula are **bootstrap-derived SEs**, not the analytical HAC SEs. This should be clarified to avoid the exact confusion that generated the "0.0572" figure.

**Recommended addition:** "where SE₀ and SE_k are the standard deviations of the PMBB bootstrap trend distributions for the baseline and alternative series respectively, not the analytical Newey–West HAC standard errors."
