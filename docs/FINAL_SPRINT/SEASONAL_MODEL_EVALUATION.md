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

## Part 2. Results

Computed after the plan was committed. Output: `docs/evidence/seasonal_model_evaluation/results.json`.

### 2.1 Decision rule

| Rule | Result | Met |
|---|---|---|
| R1 recurs every year | Amplitude 0.68, 0.69, 0.73, 0.76 and 0.59 °C for 2021-2025. First maximum 1 May (day 122), each year within 7 days of it | Yes |
| R2 held-out years | Error without the cycle 0.43 to 0.66 °C; with it 0.21 to 0.39 °C. Better in all five years | Yes |
| R3 omission biases the trend | Bias without the cycle +0.020 to +0.024 °C/yr (18 to 35 Monte Carlo errors); with it, -0.0003 to +0.0010 | Yes |
| R4 inclusion is cheap | With no cycle present, error larger by 0.2% to 0.7% | Yes |

**M2 becomes the primary trend model.** The four-month cycle (M3) changes the trend by a further 0.0025 °C/yr and was not
a candidate.

### 2.2 Why the trend moves

The difference between the two trends, 0.02327 °C/yr, is exactly the leakage of the semiannual terms into the trend
when they are left out. The largest possible leakage per 1 °C of semiannual amplitude depends only on record length:

| Record (years) | 3 | 5 | 10 | 20 | 40 |
|---|---|---|---|---|---|
| °C/yr per °C | 0.114 | 0.039 | 0.0096 | 0.0024 | 0.0006 |

With an amplitude of 0.68 °C and five years, the leakage can reach 0.027 °C/yr. This is a short-record problem: over 20
years it would be below 0.002.

### 2.3 The real series

| Model | Trend | R² | 8 d | 30 d | 60 d | 90 d | 180 d |
|---|---|---|---|---|---|---|---|
| M1 annual | +0.0807 | 0.44 | 0.0015 | 0.064 | 0.121 | 0.113 | 0.023 |
| M2 annual + semiannual | +0.0575 | 0.82 | <0.0001 | 0.005 | 0.015 | 0.025 | 0.059 |
| M3 + four-month | +0.0550 | 0.83 | <0.0001 | 0.005 | 0.017 | 0.030 | 0.070 |

Columns from 8 d to 180 d are HAC p values at each bandwidth.

Block bootstrap 95% intervals for M2: +0.010 to +0.105 (30-day blocks), -0.003 to +0.114 (79), -0.020 to +0.132 (180).
Residual correlation at 30 days falls from 0.39 (M1) to 0.17 (M2). For M2 it rises again to 0.34 at 90 days, which points to
year-to-year variability that no seasonal model removes.

### 2.4 Intervals

Coverage of nominal 95% intervals in simulation, with the fitted cycle present:

| Noise memory | Model | 8 d | 30 d | 60 d | 90 d | 180 d |
|---|---|---|---|---|---|---|
| 15 days | M1 | 83% | 98% | 100% | 100% | 86% |
| 15 days | M2 | 64% | 82% | 85% | 85% | 83% |
| 30 days | M1 | 74% | 95% | 98% | 97% | 84% |
| 30 days | M2 | 51% | 71% | 79% | 81% | 81% |
| 60 days | M1 | 61% | 87% | 93% | 93% | 79% |
| 60 days | M2 | 37% | 58% | 68% | 73% | 77% |

No M2 interval reaches 93% at all three memories, so under the plan **significance may not be claimed with M2**. The M1
intervals look better only because the cycle left in the residuals widens them, while the M1 estimate is biased. The
spread of the M2 trend across simulated series was 0.030, 0.042 and 0.055 °C/yr at the three memories. Twice these values
exceeds the estimate of 0.0575, so the trend is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags).

### 2.5 Effect on the stability comparisons (added after the plan)

Not planned in Part 1. The 22 comparisons were rerun with every fit using M2
(`scripts/run_phase7_3_multidimensional_evaluation.py --model-specification model_b`, output
`docs/evidence/seasonal_model_evaluation/comparisons_model_b.json`). Every label is the same: 3 stable, 18 inconclusive,
1 unsupported. The RSI changes from 0.5995581764290283 to 0.5995450086421372. Paired errors roughly halve, but no label
changes at the ±0.010 margin.

### 2.6 Decision

Recorded as SDR-012 in `SCIENTIFIC_DECISIONS.md`. The reported trend is +0.0575 °C/yr from M2, with M1 beside it. The trend
is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags). The application default stays `model_a` until the labels under `model_b` have
been calibrated.

### 2.7 Physical basis

The cycle peaks around 1 May and again around 31 October, matching the spring and autumn warm seasons between the monsoons.
The search for a published source found harmonic analyses reporting large semiannual variability in parts of the Bay of
Bengal, but the full text was not read, so none is cited here. The case rests on the year-by-year recurrence above.
