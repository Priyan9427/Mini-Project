# Should the twice-yearly cycle be in the primary trend model?

**Region and data:** NOAA OISST v2.1, 5-15°N, 80-90°E, daily regional mean, 2021-2025.
**Script:** `scripts/evaluate_seasonal_model.py`. **Output:** `docs/evidence/seasonal_model_evaluation/results.json`.

## Part 1. Plan

Committed before the script was written or run. It is not edited afterwards.

### 1.1 What had already been seen

This is not a blind test. These numbers were known when the plan was written:

- annual model: +0.0807 °C/yr, R² 0.44
- annual and semiannual model: +0.0575 °C/yr, R² 0.82, semiannual amplitude 0.68 °C
- adding the semiannual cycle makes the p values smaller at every bandwidth tested

Not yet computed: the fit year by year, held-out years, bias and coverage in simulation, and a third harmonic.

### 1.2 Why fit alone cannot decide

Extra terms always raise R². What matters is whether leaving the cycle out biases the trend, and whether putting it in costs
accuracy when it is not needed. Adding it also makes the trend look more significant, so that gain must not be used as an
argument for adding it.

### 1.3 Models

| Name | Terms besides intercept and trend |
|---|---|
| M1 | annual cycle (current production model, `model_a`) |
| M2 | annual and semiannual cycles (`model_b`) |
| M3 | annual, semiannual and four-month cycles (check only; not a candidate) |

### 1.4 Computations

1. **Leakage.** For least squares, the M1 trend equals the M2 trend plus the semiannual coefficients times a factor that
   depends only on the dates. Report the factor, and the largest possible trend error per 1 °C of semiannual amplitude, for
   records of 3, 5, 10, 20 and 40 years. This is algebra. It does not show that the cycle is real.
2. **Recurrence.** Fit each calendar year alone. Report the semiannual amplitude and the date of its first maximum.
3. **Held-out years.** Fit on four years and predict the fifth, removing that year's mean from both. Report the error for
   M1, M2 and M3.
4. **Real-series uncertainty.** Trend, standard error and 95% interval for each model at 8, 30, 60, 90 and 180 days, and a
   moving-block bootstrap at 30, 79 and 180 days (2,000 replications, seed 42).
5. **Simulation with a known trend.** 2,000 series per cell, 1,826 days, true trend 0.05 °C/yr, noise AR(1) with memory
   15, 30 and 60 days and the standard deviation of the real M2 residuals. Four seasonal truths: no semiannual cycle; the
   fitted cycle; the fitted amplitude with random phase; the fitted cycle with amplitude (30%) and timing (15 days) varying
   by year. Report bias, root-mean-square error, and coverage of 95% intervals at 8, 30, 60, 90 and 180 days.

### 1.5 Decision rule

M2 becomes the primary trend model only if all four hold:

- **R1.** The semiannual amplitude is at least 0.2 °C in every year, and its first maximum falls within 30 days of the
  five-year date in every year.
- **R2.** M2 predicts the held-out year better than M1 in at least four of five years.
- **R3.** With the fitted cycle present, the M1 bias exceeds three Monte Carlo standard errors at every noise memory, and the
  M2 bias is smaller than the M1 bias in every such cell.
- **R4.** With no semiannual cycle, the M2 root-mean-square error is at most 5% larger than that of M1 at every noise memory.

If any fails, M1 stays primary and M2 is reported as a sensitivity check.

**Intervals are judged separately.** The choice of model rests on bias and error. Coverage decides what may be said about
significance: a p value or interval may be presented as reliable only if the coverage is at least 93% at all three noise
memories. Otherwise the report must say that the trend is not established, whichever model is primary. I expect both models
to fall short at 8 days.

### 1.6 What this cannot settle

The test covers one region, one product and five years. It cannot separate a long-term trend from year-to-year variability.
It does not change `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED` or the number of scientifically validated findings (0).
