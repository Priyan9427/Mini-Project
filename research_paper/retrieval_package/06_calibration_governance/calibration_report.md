# Calibration Report
**Source:** docs/evidence/calibration_holdout_results.json
**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE

## What was tested

The seasonal diagnostic uses a null-imposed sieve bootstrap (B=4999) to test for significant seasonal amplitude differences between representations. Before use in production, the method must pass a pre-registered calibration gate: the conditional type-I error rate under each supported null process must remain within [0.5%, 1.5%] at 95% Wilson confidence.

## The failing scenario

**MA(1) θ = +0.40**

| Item | Value |
|---|---|
| n_replications scheduled | 4000 |
| n_evaluated | 3982 |
| n_inconclusive (not evaluated) | 18 |
| n_false_positives | 60 |
| Conditional type-I error | 60/3982 = 0.01507 ≈ **1.507%** |
| Wilson 95% CI | **[1.17%, 1.93%]** |
| Acceptance ceiling | 1.5% |
| Verdict | **CALIBRATION_NOT_ACCEPTED** |

**Why it fails:** Both the point estimate (1.507%) and the upper confidence bound (1.93%) exceed the ceiling of 1.5%. The lower bound (1.17%) is below 1.5%, but the pre-registration requires the FULL interval to be within the range.

## Scenarios that pass (14 of 15 supported)

All 14 other SUPPORTED scenarios pass: White Noise (Gaussian + t4), AR(1) φ=0.20/0.50/0.70, AR(2) variants, MA(1) θ=-0.40, ARMA(1,1) variants, heteroskedasticity, missing observations, 5-year duration. See calibration_results.json.

## What the failure affects

**Directly affected:** The seasonal diagnostic component of OceanX — specifically the sieve-bootstrap-based test for seasonal amplitude differences.

**Not directly affected by this failure:** HAC-based inference for the linear trend (a different statistical method). TOST equivalence test for trend differences (uses HAC or MBB, not the sieve bootstrap). The 22 sensitivity experiment TOST classifications.

**HOWEVER:** The separation between the seasonal diagnostic and the TOST classifications must be demonstrated from implementation evidence, not simply asserted. If any experiment relies on the seasonal diagnostic for its classification, those results inherit the calibration failure.

## Numerical verification

60/3982 = 0.015067... The evidence stores 0.0151 (rounded to 4 decimal places). The paper states 1.507% — this is consistent with the full precision value. ✓

Wilson CI computation: for 60 successes in 3982 trials at 95% confidence:
Using Wilson method: [1.17%, 1.93%] as stored in evidence. ✓
