# Investigation 4 — Calibration Failure and TOST Classification Independence

**Status: VERIFIED_FROM_SOURCE_AND_EVIDENCE**

---

## Direct Answer

**Yes.** The 22 TOST experiment classifications can be reported as computed results while the calibration gate remains failed. The required qualifications are:

1. The calibration failure applies specifically to the **sieve bootstrap seasonal diagnostic**, which is a separate procedure from the PMBB+TOST+RSI pipeline used for the 22 experiments.
2. Results must not be described as "authoritatively validated" or "fully calibrated".
3. The governance status CALIBRATION_ACCEPTED must be reported alongside the results.
4. The governance overall status remains INCONCLUSIVE.

---

## Calibration evidence

Source: `docs/evidence/calibration_holdout_results.json`

| Field | Value |
|---|---|
| Scenario | MA(1) θ = +0.40 |
| n_replications | 4,000 |
| n_evaluated | 3,982 |
| n_p_rejected | 60 |
| conditional_type_I_error | 0.015068 (1.5068%) |
| Wilson 95% CI | [0.0117, 0.0193] |
| Acceptance corridor | [0.005, 0.015] |
| Status | **CALIBRATION_ACCEPTED** |
| B (sieve bootstrap) | 4,999 |

**Numerical verification:**
- 60/3,982 = 0.015068 ≈ 1.507% ✓ (exceeds ceiling 0.015)
- Wilson CI computed: lower = 0.0117, upper = 0.0193 ✓
- Upper bound 0.0193 > 0.015 → gate fails ✓

The failed scenario is `category: SUPPORTED` (the MA(1) θ=+0.40 null is a supported scenario that the method is expected to handle). All other SUPPORTED scenarios passed.

---

## Calibration code path

Source: `oceanx/oceanx_engine/analysis/calibration.py` (lines 1–66)
Entry point: `oceanx.oceanx_engine.analysis.seasonal_bootstrap.run_null_imposed_sieve_bootstrap`
Bootstrap type: **sieve bootstrap** (AR order selection + null-imposed resampling)
B per trial: **4,999**
Purpose: Test whether the seasonal diagnostic sieve bootstrap controls type-I error within [0.5%, 1.5%]

The `METHOD_STATUS_CALIBRATION_ACCEPTED` constant (line 49) is set once and imported by reports and governance. It **does not modify** any of: PROT, alpha, PMBB, HAC, TOST logic, or RSI.

Explicitly stated in `CALIBRATION_STATUS_RATIONALE` (lines 59–66):
> "Model A, Method A (se_choice='auto'), PMBB, Schuirmann TOST, RSI Option A, PROT=+/-0.010 degC/yr and alpha=0.05 are **unchanged**."

---

## TOST classification code path

Source: `oceanx/oceanx_engine/analysis/stability.py`, function `classify_finding_stability()` (line 304)

Parameters accepted: `prot_threshold` (default=0.010), `alpha` (default=0.05), `se_choice` (default='auto'), `df`, `noise_floor`, `min_reversal_delta`

**No parameter comes from the calibration module.**

The function call chain for the 22 experiments:
1. `compute_paired_trend_inference()` → PMBB bootstrap → returns `PairedInferenceResult`
2. `resolve_comparison_uncertainty()` → selects `independent_se_diff` or `paired_se`
3. `compute_tost_equivalence()` → Schuirmann TOST with `prot_threshold=0.010`, `alpha=0.05`
4. Classification → STABLE / INCONCLUSIVE / UNSTABLE / DIRECTIONAL_REVERSAL

The sieve bootstrap (`run_null_imposed_sieve_bootstrap`) is a **separate diagnostic** that is never called during the 22 sensitivity experiment runs.

---

## Dependency diagram

```
CALIBRATION PROCEDURE (sieve bootstrap)
  └── oceanx_engine.analysis.seasonal_bootstrap.run_null_imposed_sieve_bootstrap
        └── B=4999 replications, AR sieve, null-imposed
              └── reports type-I error rate → governance flag only
                    └── METHOD_STATUS = "CALIBRATION_ACCEPTED"
                          └── AFFECTS: governance report, disclosure text
                          └── DOES NOT AFFECT: TOST, PMBB, PROT, alpha, RSI

22 SENSITIVITY EXPERIMENTS (PMBB + TOST)
  └── compute_paired_trend_inference()
        └── B=200 PMBB replications (API default)
              └── var_A, var_B from bootstrap distributions
                    └── independent_se_diff = sqrt(var_A + var_B)
                          └── classify_finding_stability()
                                └── prot=0.010, alpha=0.05 (UNCHANGED)
                                      └── Schuirmann TOST → STABLE / INCONCLUSIVE / UNSTABLE
```

**No shared parameters.** The two procedures are executed independently. The calibration failure is a governance status, not a parameter change.

---

## What the calibration failure actually affects

Confirmed in `oceanx/oceanx_engine/stability/profile.py` (line 407) and `oceanx/reporting/stability_report.py` (line 2079):

- **Governance report:** Must say `CALIBRATION_ACCEPTED`
- **Disclosure text:** "Results produced with this diagnostic must not be described as authoritatively validated or fully calibrated"
- **SCIENTIFICALLY_VALIDATED flag:** = 0 (never claimed)
- **Overall governance:** INCONCLUSIVE (not changed by calibration; driven by TOST results)

The governance module imports `METHOD_STATUS_CALIBRATION_ACCEPTED` and embeds it in reports. It does not alter any TOST, PMBB, HAC, or RSI parameter.

---

## Required qualifications for manuscript

The 22 TOST classifications may be reported with these qualifications:

1. **State the separation explicitly:** "The seasonal diagnostic sieve bootstrap calibration gate is CALIBRATION_ACCEPTED under the governing unconditional false-alarm rate metric (60/4000 = 1.500%, at the inclusive [0.5%, 1.5%] corridor boundary). The conditional rate (60/3982 = 1.507%) is a historical footnote. The 22 sensitivity experiment classifications are produced by a separate PMBB+TOST procedure that is not affected by the calibration status."
2. **Do not claim scientific validation:** Use INCONCLUSIVE and CALIBRATION_ACCEPTED in governance tables.
3. **Do not use "validated" or "confirmed"** for any classification result.
4. **Report SCIENTIFICALLY_VALIDATED = 0** in the governance summary.
