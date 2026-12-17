# Depth Sensitivity at One Mooring: RAMA 8S 67E, 2016-2020

- **Author:** Agent 3 (Vertical Representation), 2026-12-17
- **Location:** southwest Indian Ocean, **outside the Bay of Bengal study box** (5-15N, 80-90E). It supports no claim about the study region.
- **Type:** depth sensitivity, not representation stability. Different depths are different quantities. No STABLE or UNSTABLE label, no RSI, no attribution share.
- **Governance (unchanged):** `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, RSI provisional.

## Pre-specified plan

Written 2026-12-17, finished 23:31 IST, before any trend, time-mean temperature or depth difference was computed for this experiment.

**Question.** At one fixed mooring, how does the fitted 2016-2020 linear temperature change depend on the depth measured?

### Data and path

| Item | Choice |
|---|---|
| File | `data/sources/real_data_experiment/rama_8s67e_dailymean_2016_2020.nc`, SHA-256 `1f487296f8304a74af5cecb30d0a8a885436ed39fbae20d5c73008b7d49e1bf6`. The script stops if the hash differs |
| Path | `RamaIngestor`, then `DepthRepresentationGenerator`, then the production trend and paired functions |
| Depth slice | Nominal sensor depth plus or minus 0.5 m, so each slice holds one sensor depth. No interpolation, no layer averaging |
| Complete record | Each depth must have 1,827 distinct days. The script stops otherwise. Nothing is filled |
| Series analysed | Calendar-month means of the daily means (60 months), dated the 15th |

Monthly means are used so that the error methods below are the same ones, with the same settings, as in the source experiment. Daily values are used in a check.

### Depths

20, 40, 60, 80, 120, 140 and 500 m: the seven depths with all 1,827 days. The other six (1, 5, 10, 100, 180 and 300 m) miss 12.6% to 43.7% of days and are excluded. **20 m is therefore the shallowest level, and nothing here describes the surface.**

### Depth pairs

Three pairs, all against 20 m. Difference means deeper minus 20 m.

| Pair | Reason |
|---|---|
| 80 m minus 20 m | Near-surface water against the depth expected to be in the main temperature gradient (thermocline) |
| 140 m minus 20 m | Near-surface water against the deepest sensor of the upper group, expected to be below the steepest gradient |
| 500 m minus 20 m | Near-surface water against the deep sensor, where seasonal and year-to-year changes should be small |

- One shared reference keeps the number of comparisons small and the question simple.
- Neighbouring pairs such as 40 minus 20 m are left out. They would add comparisons without a separate question.
- The "expected" positions come from general knowledge of this region's shallow thermocline. They were not checked against this file. The pairs stay fixed even if the data show otherwise.
- The three pairs share the 20 m series, so they are not independent.
- All three will be reported. No other pair will be added after results are seen.

### Model

Production Model A, trend plus annual cycle (`fit_harmonic_regression_with_hac`), fitted separately at each depth. The trend is the linear coefficient in C/yr.

### Uncertainty

The same five methods and the same headline rule as the source experiment (`REAL_DATA_EXPERIMENT_REPORT.md`, commit 3b3e60c):

| # | Method |
|---|---|
| 1 | HAC (Newey-West), default bandwidth (2 months) |
| 2 | HAC, 6 months |
| 3 | HAC, 12 months |
| 4 | Moving-block bootstrap, automatic block length |
| 5 | Moving-block bootstrap, 12-month blocks |

- Bootstrap: 5,000 replications, seed 42. `run_moving_block_bootstrap` for single depths, `compute_paired_trend_inference` for pairs.
- HAC errors for a pair come from fitting Model A to the difference series.
- **Headline interval:** the widest 95% interval of the five. All five are reported. A trend or difference is called **resolved** only if the headline interval excludes zero.
- No equivalence test (TOST) is run. The 0.010 C/yr margin was set for two representations of one surface quantity, and two depths are not that.

**Known weaknesses of this rule**

- The automatic block length for a pair is chosen from the 20 m series only, which may be less persistent than the deeper one. Methods 3 and 5 are the safeguard.
- "95%" is nominal. In my earlier synthetic trials, intervals for strongly persistent series were too narrow. Check 5 measures this.
- With three pairs, the chance that at least one is wrongly called resolved can approach 15% even if each interval were exact. The seven single-depth trends add more. No adjustment is made; the number of comparisons is stated beside the results.

### Sensitivity checks (all will be reported)

None of these can narrow or replace the headline interval.

| # | Check | Details |
|---|---|---|
| 1 | Twice-yearly cycle | Model B design matrix (`HarmonicRegression.construct_design_matrix`, annual plus semiannual), with HAC at 2, 6 and 12 months |
| 2 | Longer HAC bandwidths | Model A at 18 and 24 months. With 60 months these can be too small as well as too large, so they are a check only |
| 3 | Leave one year out | Remove each calendar year in turn and refit: five refits per depth and pair. Only the trend values are reported, because removing a middle year leaves a gap that the error methods do not handle |
| 4 | Daily values | Model A on the 1,827 daily values, HAC at the production default (8 days) and at 90, 180 and 365 days |
| 5 | Does the headline rule cover? | Synthetic only: 60 months of noise with no trend and month-to-month persistence of 0.5, 0.7 and 0.9; 200 series each, 500 bootstrap replications, seed 42. Reports how often the headline interval contains zero. The persistence measured in each real residual series is reported beside it |

### What each outcome would mean

| Outcome | Reading |
|---|---|
| Trend at one depth resolved | Temperature at that depth and site rose or fell over 2016-2020 beyond what these error methods attribute to variability. It describes the period only |
| Pair resolved | The fitted change over 2016-2020 differed between those two depths at this site. This is a physical difference. It does not make either depth's result unstable or wrong |
| Pair not resolved | The data cannot separate the two depths' trends. The interval states how large the difference could still be. It does **not** show that the trends are the same |
| Both depths unresolved but the pair resolved, or the reverse | Possible, because shared variability cancels in a paired difference. Each is reported as found |
| Resolved, and every check agrees | "Resolved, and not sensitive to the choices tested" |
| Resolved, but a check disagrees | "Resolved, but depends on" the named choice |
| Check 5 coverage below 90% at a persistence at or below the measured one | The word "resolved" carries the warning that the interval is too narrow for a series this persistent |

A check **agrees** when the sign is unchanged in every variant and, for checks 1, 2 and 4, every 95% interval also excludes zero. For check 3 only the sign counts.

**Expected result.** Most trends and pairs unresolved, with the widest intervals at 60 to 80 m. Five years contain few independent year-to-year swings, including the strong Indian Ocean Dipole event of late 2019 (general knowledge, not checked here). A single event near the end of the record can set the sign of a five-year trend, which is why check 3 matters.

### What had already been seen

- The feasibility standard errors in `REAL_DATA_EXPERIMENT_REPORT.md` (harmonic fit, 90-day lag): 0.073, 0.220, 0.341, 0.372, 0.274, 0.205 and 0.024 C/yr at 20, 40, 60, 80, 120, 140 and 500 m. They were known when the pairs were chosen. The 500 m pair should have the narrowest interval and the 80 m pair the widest.
- From the same report: the spread between midnight readings and daily means at 40 and 60 m.
- Day counts, depths, dates, positions, quality flags and data mode. The production path was run once to confirm 1,827 days per slice; it printed no temperature.
- That feasibility check fitted trends internally. The report gives none, and I have not opened its scripts or output.
- Not seen: any trend, time-mean temperature or depth difference from this file, or any result of the source experiment.

### Limits known in advance

- One site and five years. No climate-trend wording, no regional claim.
- Data are real-time mode with every flag equal to 1. Sensor replacements between deployments could cause steps that look like trends. Deployment dates were not checked.
- Depths are nominal. The mooring line can tilt in currents, and where temperature changes quickly with depth a small vertical movement looks like a temperature change.
- The server computed the daily means. 206 day-depth values in the file rest on fewer than 12 hourly samples.
- Production blocks trend inference on in-situ sources (`evidence/validator.py`, rule `SRC_IN_SITU_TOST_UNSUPPORTED`). The generator marks each slice `UNSUPPORTED` for that reason and the gate stays in place. This is a script-level research calculation, and the JSON records that outcome.

### Outputs

- `scripts/run_depth_sensitivity_experiment.py`
- `docs/evidence/depth_sensitivity_rama_8s67e/results.json`, produced twice with the hashes compared
- `tests/` case on synthetic profiles with known trends
- Any departure from this plan is listed in the results section with its reason

## Results

**No trend and no depth difference is resolved.** At this mooring, five years of data cannot show that temperature rose or fell at any of the seven depths, or that the three deeper levels changed differently from 20 m. This does not show that the depths changed alike: the intervals are wide.

This describes one site in the southwest Indian Ocean over 2016-2020. It says nothing about the Bay of Bengal or about climate trends.

All numbers are in `docs/evidence/depth_sensitivity_rama_8s67e/results.json`. All 21,046 values in the file were accepted, and every depth has all 1,827 days.

### Trend at each depth

| Depth (m) | Mean (C) | Trend (C/yr) | Headline 95% interval | Set by | Reading |
|---|---|---|---|---|---|
| 20 | 28.43 | +0.129 | -0.051 to +0.310 | Bootstrap, 12-month blocks | not resolved |
| 40 | 27.09 | +0.470 | -0.058 to +0.999 | HAC, 12 months | not resolved |
| 60 | 23.90 | +0.695 | -0.173 to +1.562 | HAC, 6 months | not resolved |
| 80 | 20.78 | +0.761 | -0.245 to +1.767 | HAC, 6 months | not resolved |
| 120 | 16.83 | +0.305 | -0.433 to +1.042 | HAC, 6 months | not resolved |
| 140 | 15.53 | +0.142 | -0.414 to +0.697 | HAC, 6 months | not resolved |
| 500 | 8.98 | +0.018 | -0.044 to +0.080 | HAC, 12 months | not resolved |

### Difference between depths

| Pair | Difference (C/yr) | Headline 95% interval | Set by | Reading |
|---|---|---|---|---|
| 80 m minus 20 m | +0.632 | -0.229 to +1.493 | HAC, 6 months | not resolved |
| 140 m minus 20 m | +0.013 | -0.387 to +0.412 | HAC, 6 months | not resolved |
| 500 m minus 20 m | -0.111 | -0.315 to +0.090 | Bootstrap, 12-month blocks | not resolved |

Ten comparisons were made: seven depths and three pairs. The fitted values are largest at 60 and 80 m, where the intervals are also widest, so their size is not evidence of faster change there.

### Sensitivity checks

| # | Check | Result |
|---|---|---|
| 1 | Twice-yearly cycle added | Estimates move by at most 0.037 C/yr. At 6 and 12 months every interval still includes zero. At the 2-month default the 40 m interval just excludes zero (+0.002 to +0.934), as it does in the main model (+0.003 to +0.938) |
| 2 | HAC at 18 and 24 months | Narrower than the headline in every case. At 24 months the intervals for 40, 60 and 80 m and for 80 minus 20 m exclude zero, and at 18 months the one for 40 m does. The plan ruled out using these to replace the headline, because with 60 months such long bandwidths can be too small |
| 3 | Leave one year out | The sign changes at 140 m, at 500 m and for 140 minus 20 m. At 80 m the fitted value ranges from +0.44 (without 2017) to +1.51 (without 2016) |
| 4 | Daily values | Estimates agree with the monthly ones within 0.004 C/yr. The choice of bandwidth decides the answer (see below) |
| 5 | Does the headline rule cover? | **No.** It contains the true value 87%, 84% and 69% of the time at persistence 0.5, 0.7 and 0.9, not 95% |

**The production daily default would have given the opposite message.** With the default 8-day bandwidth, seven of the ten intervals exclude zero: 20, 40, 60, 80 and 120 m, and the pairs 80 minus 20 m and 500 minus 20 m. At 90 days only 40 m does. At 180 and 365 days none do. An 8-day bandwidth treats anomalies that last for months as independent evidence.

**One or two years carry most of the signal.** The yearly means at 80 m are 20.7, 17.8, 20.2, 23.2 and 22.0 C for 2016 to 2020. A cold 2017 and a warm 2019 produce the upward slope. This breakdown was added after the results were seen, to explain check 3.

### The headline intervals are too narrow

Check 5 used synthetic series with no trend, so a correct 95% interval should contain zero in 95% of them.

| Month-to-month persistence | Headline rule | Best single method | Production default (HAC, 2 months) |
|---|---|---|---|
| 0.5 | 86.5% | 81.5% | 80.5% |
| 0.7 | 84.0% | 82.5% | 76.0% |
| 0.9 | 68.5% | 66.0% | 53.0% |

With 200 series each, these shares are uncertain by about 2 to 3 percentage points (one standard error).

| Series | Measured persistence (1 month) |
|---|---|
| 20, 40, 60, 80, 120, 140, 500 m | 0.63, 0.75, 0.71, 0.84, 0.85, 0.83, 0.47 |
| 80, 140, 500 m, each minus 20 m | 0.80, 0.69, 0.65 |

- By the plan's rule, nine of the ten results carry the "too narrow" warning. The exception is 500 m, whose persistence is just below the lowest value tested. Coverage at 0.5 was already below 90%, so 500 m should not be treated as safe.
- **Honest intervals would be wider than those in the tables above.** That strengthens "not resolved". It would have weakened any "resolved" result.
- Persistence measured from 60 months tends to be underestimated, so the true shortfall may be larger.
- The test assumes one simple form of persistence (first-order autoregressive). The real series are not exactly of that form.
- The source experiment uses the same rule on 60 months, so this warning is relevant there too.

### Departures from the plan and additions

| Item | Reason |
|---|---|
| The plan says "finished 23:31 IST" but its commit, 1bdacb6, is stamped 23:30:49 | The time in the text was rounded up. **The commit time is the one to use** |
| Time-mean temperature per depth, and residual persistence at 3, 6 and 12 months, are also reported | Description only. They do not affect any reading |
| Yearly means at 80 m | Added after the results were seen, as stated above |
| An early run with 2 synthetic series in check 5 was read before the full runs finished | To start writing. All other settings were the same, and the script was not changed afterwards |
| Check 5 tests single series, not pairs | The plan did not say. The intervals for pairs may behave differently |

No depth, pair, method or rule was changed.

### Verification

- **Repeat run:** two full runs gave byte-identical files, SHA-256 `18a8448a01f0069fb958c243ccbab6023d14ec3e9a61737849915d8dc67afdf3`. A third run, after the shared helper script was edited by its owner at 23:51, gave the same file.
- **Independent check:** monthly means, trends and 6-month HAC errors were recomputed directly from the NetCDF file with separate code. All ten estimates and errors agree within 0.000002 C/yr.
- **Tests:** `tests/multisource/test_depth_sensitivity_experiment.py`, 12 passed. Synthetic profiles with trends of +0.05 and -0.30 C/yr are recovered through the real depth generator, and a nearby sensor with a very different trend is not picked up.
- **Production gate:** all seven depth slices are marked `UNSUPPORTED` for trend inference, as the plan expected. The gate was not changed.

```text
python scripts/run_depth_sensitivity_experiment.py --output docs/evidence/depth_sensitivity_rama_8s67e/results.json
```

The script reuses the error methods in `scripts/run_source_composition_experiment.py`, so both files must be kept together.

### What this can and cannot support

| Can be said | Cannot be said |
|---|---|
| At this site the fitted 2016-2020 change and its uncertainty both depend strongly on depth | That the trend differs between depths |
| At 500 m the fitted change is small and its interval is the narrowest of the seven | That 500 m did not change |
| The answer depends on how persistence is handled, more than on the seasonal model | That any depth warmed |
| | Anything about the Bay of Bengal, climate trends, or representation stability |
