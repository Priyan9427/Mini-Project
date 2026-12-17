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

Not computed. This section is written after the plan is committed.
