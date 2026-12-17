# Do the stability labels behave correctly under the semiannual model?

**Script:** `scripts/calibrate_labels_by_seasonal_model.py`. **Output:** `docs/evidence/label_calibration_model_b/results.json`.

SDR-012 kept `model_a` as the application default until the labels under `model_b` had been checked. This is that check.

## Part 1. Plan

Committed with the script, before it was run. It is not edited afterwards.

### 1.1 Question

When the true trend difference between two configurations is known, how often does the production labelling
(`compute_paired_trend_inference` and `classify_finding_stability`, margin ±0.010 °C/yr) give a wrong label, under each
seasonal model?

### 1.2 Synthetic data

Each baseline series has 1,826 daily values: trend 0.05 °C/yr, the fitted annual cycle, a semiannual cycle of 0.68 °C
peaking on day 122, and AR(1) noise with 20-day memory and a standard deviation of 0.33 °C (the real M2 residuals). The
alternative adds a known trend difference of 0, 0.005 or 0.020 °C/yr, in one of three forms:

| Form | Alternative | Uncertainty used, as in production |
|---|---|---|
| grid | baseline plus independent noise, sd 0.01 °C | paired (same days) |
| subdomain | baseline plus independent AR(1) noise, 20-day memory, sd 0.15 °C | paired (same days) |
| monthly | monthly means of the baseline | independent (`se_choice="independent"`) |

100 seeds per cell, 200 bootstrap replications, both models: 3 differences × 3 forms × 2 models × 100 = 1,800 runs.

### 1.3 What counts as wrong

- True difference 0 or 0.005 (inside the margin): `UNSTABLE` or `DIRECTIONAL_REVERSAL` is a false instability.
- True difference 0.020 (outside the margin): `STABLE` is a false equivalence.

`INCONCLUSIVE` is never counted as wrong. Its rate is reported, because a test that is always inconclusive is safe but useless.

### 1.4 Decision rule

`model_b` may become the application default only if, in every cell:

- **C1.** the false-instability rate is at most 5% (Monte Carlo error about 2.2 points at 100 seeds), and
- **C2.** the false-equivalence rate is at most 5%, and
- **C3.** neither error rate is more than 5 points higher than under `model_a`.

Otherwise the default stays `model_a`, and the result is recorded as a limitation of `model_b`.

### 1.5 Expectations, stated in advance

Under `model_a` the omitted cycle stays in the residuals, which widens intervals, so false instability should be rare. Under
`model_b` the paired intervals narrow. If they narrow more than the true uncertainty, false instability will rise in the
subdomain form. The seasonal evaluation found that nominal intervals under `model_b` cover too little, so C1 may fail.
