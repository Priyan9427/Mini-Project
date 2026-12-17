# Real In-Situ Data: What Works and What Can Be Run

- **Author:** Agent 2 (Ocean Observation Data), 2026-12-17
- **Scope:** Read-only audit. No source, test, data or git change was made. This file replaces the planned `AGENT_2_ARGO_RAMA.md`.
- **Governance (unchanged):** `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, RSI provisional. Nothing here is a stability result.

## Task

Answer three questions first: does ARGO ingestion work today, is the BOBOA rejection correct, and what is the smallest real download that makes a multi-depth or longer-record experiment possible through the existing ingestors.

## Initial findings

### Answers

1. **ARGO ingestion works today.** A live request for June 2023 (0-200 m, study box) returned in 3.1 s and accepted 2,160 of 2,305 levels from 34 profiles and 10 floats.
2. **The BOBOA rejection is correct.** The product has no QC variable. More importantly, 734 of the 735 rows contain no temperature. One row is finite (28.01 C). The file cannot support any analysis under any QC policy.
3. **A usable multi-depth record exists and already parses.** It is a 621 KB file of daily means from the RAMA mooring at 8S 67E, 2016-2020. Seven depths have all 1,827 days. **It is in the southwest Indian Ocean, not the Bay of Bengal.**

### Recommended record: RAMA 8S 67E, daily means, 2016-2020

```text
https://data.pmel.noaa.gov/pmel/erddap/tabledap/rama_hourly_temp.ncCF?site_code,wmo_platform_code,profile_id,latitude,longitude,depth,time,TEMP,TEMP_QC,TEMP_DM&site_code=%228s67e%22&time%3E=2016-01-01T00:00:00Z&time%3C=2020-12-31T23:59:59Z&TEMP_QC%3E=1&TEMP_QC%3C=2&orderByMean(%22site_code,depth,time/1day%22)
```

| Property | Measured value |
|---|---|
| Size, download time | 621,444 bytes, 4.8 s |
| SHA-256 | `1f487296f8304a74af5cecb30d0a8a885436ed39fbae20d5c73008b7d49e1bf6` |
| Ingestor result | `RamaIngestor.ingest_netcdf_files`, unmodified: 21,046 of 21,046 accepted, 0 duplicates |
| QC flags | All 1 (good), OceanSITES Reference Table 2 |
| Data mode | All `R` (real time) |
| Position | 8.0S, 67.0E, WMO 14040 |

Coverage by depth, out of 1,827 days:

| Depth (m) | Days | Missing |
|---|---|---|
| 20, 40, 60, 80, 120, 140, 500 | 1,827 | 0.0% |
| 10 | 1,597 | 12.6% |
| 100 | 1,584 | 13.3% |
| 5 | 1,507 | 17.5% |
| 300 | 1,275 | 30.2% |
| 180 | 1,265 | 30.8% |
| 1 | 1,029 | 43.7% |

The averages were checked against daily means computed independently from the hourly file: all 21,046 agree within 0.0001 C. 206 day-depth values rest on fewer than 12 hourly samples.

**Longer version.** The full hourly record runs 2015-10-29 to 2022-12-04: 668,915 rows, 17 depths, 19.4 MB. At 60 m it has one gap over 7 days, from 2021-04-08 to 2021-12-28 (263 days). Stopping at 2021-04-08 gives 5.4 years with 0.1% to 0.7% missing at the seven core depths.

**Use daily means, not one reading per day.** Midnight readings differ from the daily mean with a standard deviation of 1.15 C at 60 m and 0.99 C at 40 m.

### In-box alternative: ARGO 2021-2025

This is the only in-box record found that overlaps OISST for the whole study period.

```text
https://erddap.ifremer.fr/erddap/tabledap/ArgoFloats.ncCF?platform_number,cycle_number,time,latitude,longitude,position_qc,data_mode,pres,temp,temp_qc,pres_qc,pres_adjusted,temp_adjusted,temp_adjusted_qc,psal_adjusted,psal_adjusted_qc&latitude%3E=5.0000&latitude%3C=15.0000&longitude%3E=80.0000&longitude%3C=90.0000&time%3E=2021-01-01T00:00:00Z&time%3C=2025-12-31T23:59:59Z&pres%3C=215.00
```

It is 4,032,132 bytes and took 8.8 s to download. The unmodified ingestor parsed it in 21 s and accepted 151,941 of 162,539 levels (0-200 m, 3,088 profiles, 58 floats).

| Year | Profiles | Floats | Delayed mode |
|---|---|---|---|
| 2021 | 492 | 23 | 98.8% |
| 2022 | 449 | 17 | 81.5% |
| 2023 | 513 | 29 | 82.8% |
| 2024 | 691 | 28 | 93.5% |
| 2025 | 973 | 37 | 49.0% |

- Total: 3,118 profiles from 60 floats, all depths. Every one of the 60 months has data (minimum 26 profiles, median 49.5, maximum 90).
- Each of the bins 5-20, 20-50, 50-100 and 100-200 m has at least 26 profiles in every month. The 0-5 m bin has at least 18.
- Sampling is uneven. All four 5-degree quadrants are sampled in 55 of 60 months, and profile numbers double between 2021 and 2025.

### RAMA inside the Bay of Bengal: exists, but not retrievable here

The daily product `pmelTaoDyT` covers 15N, 12N, 8N and 4N at 90E. The PMEL availability charts show (read by eye, about one year of uncertainty):

| Site | Subsurface temperature |
|---|---|
| 15N 90E | About 2007 to 2019, about a dozen levels, then nothing until about 2024, resuming to about 2025-26 |
| 12N 90E | About 2007 to 2020 with one break near 2018, then only fragments around 2024 |
| 8N 90E | About 2006 to 2019, several long breaks |
| 4N 90E (outside the box) | About 2006 to 2016 with breaks, then a fragment around 2018 |

None of these sites has subsurface data for 2021-2023, so **in-box RAMA cannot be paired with the full OISST study period**. The charts are at `https://www.pmel.noaa.gov/tao/drupal/disdel/sampling/t_15n90e_dy_samp.gif` (same pattern for other sites).

At exactly 90.0E, the 8N, 12N and 15N sites sit on the closed edge of the box, so `<=` tests include them.

| Route tried | Response |
|---|---|
| PMEL, OSMC and upwell ERDDAP `pmelTaoDyT` | HTTP 302 to `coastwatch.pfeg.noaa.gov` |
| `coastwatch.pfeg.noaa.gov`, ports 80 and 443 | TCP connection timed out on every attempt (15 to 22 s) |
| PMEL ERDDAP `files/pmelTaoDyT/` | HTTP 404 |
| PMEL FTP | `530` access denied; the site says to contact staff |
| PMEL delivery page | Requires name, email and institution. Not attempted |
| OceanSITES archives (Ifremer, NDBC) | Reachable; no RAMA site directories listed |
| Web archive | Directory page only, no data files |

Someone on a network that can reach coastwatch could retrieve 15N 90E. Its size and gap fraction are `NOT_ASSESSED`.

### What the ingestors do

| Topic | ARGO | RAMA |
|---|---|---|
| Source | Ifremer ERDDAP `ArgoFloats` | PMEL `rama_hourly_temp` and the BOBOA CO2 mooring |
| Depth | Pressure to depth (Saunders and Fofonoff), both stored | Nominal sensor depth from the file |
| QC | Accepts 1 and 2, rejects 3 and 4. Missing or unknown flags are never accepted | Same |
| Values | Adjusted if flagged good, otherwise raw | As supplied |
| Duplicates | Float, cycle, pressure to 0.01 dbar | Site, time, depth |
| Provenance | URL, SHA-256, data mode, parser version | Same |

### Defects

Paths are under `oceanx/oceanx_engine/ingestion/` unless noted.

| # | Severity | Location | Defect | Evidence |
|---|---|---|---|---|
| 1 | High, latent | `argo.py:374-380`, `525-530` | An adjusted value flagged bad is replaced by the raw value if the raw flag is good | Synthetic file: adjusted flag 4 accepted as raw. **0 affected levels** in the real 2021-2025 file |
| 2 | Medium, latent | `argo.py:124-128`, `396-407` | `pres_qc` is downloaded but never checked; `pres_adjusted_qc` is never requested. A bad pressure gives a wrong depth | Synthetic: level with `pres_qc=4` accepted. Real file: 1,919 levels have bad raw pressure, all already rejected on temperature |
| 3 | Medium | `argo.py:209`, `776`; `rama.py:199`, `676` | `accepted_qc_flags` has no effect on temperature, yet provenance reports it as applied | Requested `{1}`, flag 2 still accepted, record says `['1']` |
| 4 | Medium | `rama.py:461-467` | The PMEL daily parser crashes on ERDDAP `.ncCF`, the format the module documents. It works on flat `.nc` | `IndexError` on a synthetic file with that layout |
| 5 | Low | `rama.py:473-483` | PMEL daily flags are judged by the wrong table. In PMEL's scheme 3 means adjusted and usable; here it is rejected. The error is conservative | PMEL quality page; ERDDAP metadata recommends 1 to 3 |
| 6 | Low | `rama.py:404` | BOBOA depth is hard-coded as 1.0 m; the file says 0.5 m | `SST:sensor_depth` |
| 7 | Low | `argo.py:420` | Profile direction is not requested, so up and down casts of one cycle share a duplicate key | 6 such float-cycles in 2021-2025; 22 levels dropped in total |
| 8 | Low | `rama.py:318-334` | Slow row loop: 7.1 s for 28,588 rows. The 668,915-row hourly file would take roughly 3 minutes | Timed on the smaller file; larger figure extrapolated |
| 9 | Low | `rama.py:593` | Profile summaries are cut at 250 without a warning | Code reading |
| 10 | Low | `api/services/multisource_service.py`, RAMA catalogue entry | Coverage note is out of date | The server now serves only 8S 67E; the November cache holds 8S 65E |

Item 10 matters for reproducibility: **PMEL changes which mooring this dataset serves.** Keep the file and its hash; do not rely on the URL alone.

Several documents show BOBOA as "1/735" (for example `MVP_DEMONSTRATION_RUNBOOK.md:187` and `frontend/src/components/demonstrationStages.ts:100`). The correct statement is 1 finite value, 0 accepted.

## What can be defended

**Mooring, across its own depths: yes, within limits.** One platform, one sensor type, one location and identical days remove most of the problems of mixing sources. The same fitted model can be applied at each depth and the differences compared as paired series.

**Expect wide intervals.** Trend standard errors were estimated as a feasibility check only (harmonic fit, Newey-West with 90-day lag, 2016-2020). This is not the project's approved method, and no trend is reported.

| Depth (m) | 20 | 40 | 60 | 80 | 120 | 140 | 500 |
|---|---|---|---|---|---|---|---|
| Standard error (C/yr) | 0.073 | 0.220 | 0.341 | 0.372 | 0.274 | 0.205 | 0.024 |

The project's equivalence margin is 0.010 C/yr. Every standard error exceeds it, so **equivalence cannot be shown at any depth**. `INCONCLUSIVE` is the expected outcome for that test.

| Issue | Consequence |
|---|---|
| Different depths are different quantities | Depth differences are physical. They are not evidence that a finding is unstable |
| Five years | Year-to-year variability dominates. Describe the period; do not call it climate change |
| Real-time data, every flag 1 | Flags add little discrimination. Sensor swaps between deployments could cause steps; deployment dates were not checked |
| Location | No Bay of Bengal claim. No OISST comparison without new OISST data at 8S 67E |
| Argo floats move | A monthly box mean mixes ocean change with changing positions and float numbers. Report that as a limitation, or control for position |
| OISST against Argo or moorings | OISST is bias-corrected with in-situ data, and v2.1 includes near-surface Argo (from the published description, not checked here). Agreement is a consistency check, not independent validation |
| Surface depth | OISST represents about 0.2 m; in-situ near-surface is up to 5 m |

## Proposed data contract

`PointProfileObservation` already holds these fields. No new schema is needed.

| Field | Rule |
|---|---|
| `platform_or_station_id`, `wmo_platform_code` | `8s67e`, `14040` |
| `timestamp_utc` | Start of the UTC day. Record "daily mean, computed by the ERDDAP server" in the provenance notes, because the file does not show it |
| `latitude`, `longitude` | -8.0, 67.0 |
| `depth_m` | Nominal depth. Core set: 20, 40, 60, 80, 120, 140, 500 |
| `value`, `units` | Daily mean, `degree_Celsius` |
| `qc_flag` | 1 or 2, filtered before averaging |
| `data_mode` | `R`, and shown to the user |

No gap filling or vertical interpolation. Exclude depths with more than 10% missing days from trend comparison. For ARGO, use monthly resolution with fixed depth bins and adjusted values, and report profile and float counts every month.

## Pre-specified plan: source experiment (OISST and ARGO, 2021-2025)

Written 2026-12-17 23:20 IST, before any ARGO temperature average, OISST-ARGO difference or trend was computed for this experiment.

**Question.** How does the 2021-2025 near-surface temperature trend in the study box (5-15N, 80-90E) change when the evidence moves from OISST to ARGO, and how much of that is sampling rather than source?

### Series

| Series | Evidence | Monthly value |
|---|---|---|
| S1 | OISST, whole box | Mean of the daily area-weighted means (`compute_regional_sst_series`) |
| S2 | OISST at the ARGO dates and positions | Same UTC day, nearest 0.25 degree cell, then averaged exactly as S3 |
| S3 | ARGO, near 5 m | One value per profile, averaged by the rule below |

- **S2 minus S1 is the sampling effect** (evidence selection).
- **S3 minus S2 is the source effect** (evidence composition).
- Trends are linear in the data and all three use the same months, so the two effects add exactly to S3 minus S1.

### Fixed choices

| Item | Choice | Reason |
|---|---|---|
| Depth | The accepted level nearest 5 m, within 3 to 7 m. Ties take the shallower | 98.5% of near-surface profiles have one; at least 26 profiles in every month; the yearly mean depth stays between 4.87 and 5.08 m. Taking the shallowest level would drift from 2.5 m (2021) to 0.75 m (2024). 5 m also avoids most daytime surface warming |
| QC | Existing `ArgoIngestor`: temperature flags 1 and 2, adjusted values preferred, real-time raw values allowed when no adjusted value has a QC decision | 2025 is about 45% real-time, so excluding it would thin the last year |
| Profile to month | Average profiles within each float and month, then average floats equally | Stops floats that profile often from dominating |
| Collocation | If the nearest OISST cell is missing or land, the profile is dropped from S2 and S3 together. No gap filling, no neighbouring day | Keeps S2 and S3 on identical evidence |
| Time stamp | The 15th of each month for all series | Uneven dates within a month are part of the sampling effect |
| Model | Production Model A: trend plus annual cycle (`fit_harmonic_regression_with_hac`) | Reuse |

### Uncertainty

- HAC (Newey-West) at the default bandwidth for 60 months (2 lags), and at 6 and 12 lags. The default is known to be short for this data.
- Moving-block bootstrap: 5,000 replications, seed 42, once with the automatic block length and once with 12-month blocks. `compute_paired_trend_inference` for differences, `run_moving_block_bootstrap` for single trends.
- The HAC errors for differences come from fitting the same model to the difference series.
- **Headline interval:** the widest 95% interval among these five. All five are reported. An effect is called resolved only if the widest interval excludes zero.
- A TOST p-value against 0.010 C/yr is reported as a number only. No STABLE or UNSTABLE label and no RSI. Production blocks in-situ trend inference (`evidence/validator.py:287-296`), and this experiment does not lift that gate.

### Sensitivity checks (all will be reported)

1. Equal weight per profile instead of per float.
2. Four 5-degree quadrants averaged equally, using the quadrants present each month.
3. Night profiles only (18:00 to 06:00 local solar time). Needed because the share of profiles at 18:00 to 24:00 rises from about 22% in 2021 to 67% in 2025, so daily warming could look like a trend.
4. Adjusted ARGO values only.
5. Depth 4 to 6 m.
6. Month-of-year effects instead of the single annual cycle, because the Bay of Bengal also has a twice-yearly cycle.
7. Leave one float out: the range of both effects.

Months with no data in a check are left missing and counted.

### What had already been seen

- The published daily OISST trend for this box, about +0.081 C/yr.
- ARGO counts, positions, depths, flags, data modes and times of day. These shaped the choices above.
- The existing January 2024 ARGO-OISST comparison exists; its method was read, not its temperature differences.
- No ARGO trend and no 2021-2025 ARGO temperature average.

### What each outcome would mean

| Outcome | Reading |
|---|---|
| Sampling effect resolved | Where and when the floats sampled changes the trend for this period |
| Source effect resolved | Moving from OISST to ARGO at the same places and days changes the trend. It does not show which is right |
| Either not resolved | The data cannot distinguish that effect from zero. The interval states how large it could still be. This is not equivalence |
| Effects of opposite sign | They may cancel in the total, so both are reported rather than a percentage split |

Equivalence within 0.010 C/yr is not expected to be demonstrable with five years of data.

### Limits known in advance

- **Not independent.** NOAA states that Argo observations are used to correct satellite bias in OISST v2.1 ([NCEI](https://www.ncei.noaa.gov/products/optimum-interpolation-sst)). Agreement between S2 and S3 is therefore not validation, and the source effect may be understated.
- **Different temperatures.** Satellites sense the skin, OISST is adjusted to bulk temperature near 0.2 m, and ARGO here is near 5 m. They differ physically, so the source effect mixes depth, instrument, time of day and the difference between a point and a grid cell.
- Five years cannot separate a long-term trend from year-to-year variability.

## Recommended plan

1. With owner approval, copy the 621 KB file into the RAMA source folder and ingest it with `ingest_rama(feed="local")`. Ingestor code needs no change. The API path itself was not run.
2. Label it everywhere as southwest Indian Ocean, outside the study domain.
3. Show descriptive depth comparison first. Trend intervals per depth need owner approval, because `evidence/validator.py:287-296` blocks in-situ trend inference by design.
4. Fix defects 1 to 3 before storing any long ARGO record. They change which values are accepted.
5. Treat ARGO 2021-2025 as the next step, not part of this sprint.

## Changes

None to code, tests, data or git.

## Files affected

Created: `docs/FINAL_SPRINT/REAL_DATA_EXPERIMENT_REPORT.md`.

## Tests

```text
.venv/Scripts/python.exe -m pytest tests/ingestion/test_argo_adapter.py tests/ingestion/test_rama_adapter.py tests/ingestion/test_qc_states.py tests/ingestion/test_compatibility_and_depth.py tests/multisource/test_harmonization.py -q --basetemp=<scratch>/pt -p no:cacheprovider
```

Result: `69 passed in 77.91s`. These tests do not cover defects 1 to 4.

## Evidence

Scratch folder: `C:/Users/admin/AppData/Local/Temp/claude/s/846680100305/scratchpad/agent2/`. It is temporary; copy anything worth keeping.

| File | Content |
|---|---|
| `dl/rama8s67e/dailymean_2016_2020.nc` | Recommended record |
| `dl/rama8s67e/hourly.nc` | Full hourly record, SHA-256 `499b25c9...f30196` |
| `dl/argo5y/argo_2021_2025_0_200m.nc` | ARGO 2021-2025, SHA-256 `e71c8d05...b742e5a4` |
| `scripts/` | Coverage, defect and feasibility scripts |

Total downloaded: about 26 MB.

## Limitations

- `NOT_ASSESSED`: 15N 90E file size and gaps; sensor-change steps at 8S 67E; ARGO trend uncertainty; ARGO before 2021; INCOIS and Copernicus holdings beyond a quick search.
- Defects 1 to 4 were shown with synthetic files built for that purpose. They are not ocean data.
- RAMA chart dates in the Bay of Bengal are visual estimates.

## Dependencies

Agent 3 can use `dl/rama8s67e/dailymean_2016_2020.nc` now.

## Conflicts

Defect 1 was found independently by Agent 3 (listed there as D2). The finding agrees.

## Final status

`COMPLETE` for the three sprint questions. `PARTIALLY_COMPLETE` for the original brief, because no in-box RAMA sample could be retrieved.
