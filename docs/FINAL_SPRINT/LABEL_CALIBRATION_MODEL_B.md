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

## Part 2. Results

Computed after the plan and script were committed (commit `480a947`). Before the full run, two single tasks were run
to check that the script worked; their labels were not looked at. Output: `docs/evidence/label_calibration_model_b/results.json`.

### 2.1 Labels, out of 100 seeds per cell

| Form | True difference | Model | Stable | Inconclusive | Unstable | Error |
|---|---|---|---|---|---|---|
| grid | 0 | a / b | 100 / 100 | 0 / 0 | 0 / 0 | 0% / 0% |
| grid | 0.005 | a / b | 100 / 100 | 0 / 0 | 0 / 0 | 0% / 0% |
| grid | 0.020 | a / b | 0 / 0 | 0 / 0 | 100 / 100 | 0% / 0% |
| subdomain | 0 | a / b | 0 / 0 | 85 / 87 | 15 / 13 | **15% / 13%** |
| subdomain | 0.005 | a / b | 0 / 0 | 86 / 82 | 14 / 18 | **14% / 18%** |
| subdomain | 0.020 | a / b | 0 / 0 | 59 / 55 | 41 / 45 | 0% / 0% |
| monthly | 0 | a / b | 0 / 0 | 100 / 100 | 0 / 0 | 0% / 0% |
| monthly | 0.005 | a / b | 0 / 0 | 100 / 100 | 0 / 0 | 0% / 0% |
| monthly | 0.020 | a / b | 0 / 0 | 100 / 100 | 0 / 0 | 0% / 0% |

No reversal occurred. The Monte Carlo error of a 15% rate at 100 seeds is about 3.6 points.

### 2.2 Decision rule

| Condition | Met |
|---|---|
| C1 false instability at most 5% everywhere | **No**: 13% and 18% for the subdomain form under `model_b` |
| C2 false equivalence at most 5% everywhere | Yes |
| C3 no worse than `model_a` by more than 5 points | Yes |

**The application default stays `model_a`.**

### 2.3 What this shows beyond the plan

1. **The failure is not caused by the seasonal model.** `model_a` gives 15% and 14% false instability in the same cells.
   When the alternative carries its own correlated noise, as a smaller region does, the paired bootstrap interval of the
   difference is too narrow. A true difference inside the margin is then labelled `UNSTABLE` about one time in seven. The
   `UNSTABLE` rule tests the difference against zero, not against the margin, which makes this easier.
2. **Grid coarsening is labelled correctly** in every case, under both models. The alternative shares almost all of
   its noise with the baseline, so the paired interval is accurate.
3. **Monthly averaging can decide nothing.** It was inconclusive in all 600 monthly runs, including a true difference of
   twice the margin.
4. **Consequence for the real results.** None of the 22 real comparisons was labelled `UNSTABLE`, so no committed label
   is affected. A future `UNSTABLE` label for a subdomain comparison would not be reliable evidence on its own.

### 2.4 Limits

AR(1) noise with one memory length; one noise level for the subdomain; 100 seeds per cell. The real subdomain residuals
may be more or less independent of the baseline than assumed here.
