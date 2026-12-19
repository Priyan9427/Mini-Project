# Agent 3: Vertical Representation Analysis

- **Date:** 2026-12-17, read-only audit, shortened to fit the six-hour sprint
- **Tree:** `reconcile/local-improvements` at `a7328db` plus the uncommitted work
- **Governance (unchanged):** `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`

## Task

Establish how depth is represented, what can be computed across depth today, what blocks depth inference, which depth experiments are feasible on one month of ARGO, and the smallest change that would compare depth levels within one mooring record.

## Initial findings

### What works now

- ARGO and RAMA files are read with pressure, derived depth, depth method, QC flag, data mode, float and cycle kept on every observation (`PointProfileObservation`, `ingestion/sources_contracts.py:141`).
- The seven default bins have no gaps and no double counting when summarised together. Bins are half-open and the last bin is closed at 2000 m.
- The January 2024 bin table in `results.json` reproduces exactly from the cached file.
- OISST depth requests are refused. The new guards in `representation/generators/protocol.py:142-162` reject composition changes, depth changes and non-surface baselines, and their tests pass.

### Pressure to depth

`pressure_dbar_to_depth_m` (`representation/depth.py:47`) matches the UNESCO 1983 check value: 9712.6531 m against 9712.653 m at 10000 dbar, 30 degrees latitude. An independent integration of dp/(rho g), using an EOS-80 density routine written for this audit (it reproduces the published 1062.53817 kg/m3 check value), agrees within 0.003 m down to 2000 dbar for the standard ocean (S=35, T=0).

The formula omits the geopotential anomaly term, so it is slightly shallow in warm water. On 50 real profiles with adjusted salinity:

| Pressure | Code minus integrated depth (mean) | Range |
|---|---|---|
| 100 dbar | -0.61 m | -0.70 to -0.52 |
| 200 dbar | -0.88 m | -1.03 to -0.74 |
| 1000 dbar | -1.85 m | -2.94 to -1.66 |
| 1900 dbar | -2.50 m | -4.52 to -2.25 |

Only 9 of 5,093 levels would change bin. This is a documentation point, not a correction to make now.

### Per-bin results, January 2024 ARGO

57 profiles, 18 floats, 8,152 accepted levels of 8,159 raw, 23 dates. Every bin contains all 57 profiles and all 18 floats. Means are in degrees C.

| Bin (m) | Levels | Existing mean (raw level) | SD | Profile-weighted | Float-weighted | Largest float share | Top 3 floats | Effective floats |
|---|---|---|---|---|---|---|---|---|
| 0-5 | 294 | 28.2238 | 0.5225 | 28.2326 | 28.2126 | 7.8% | 20.4% | 17.5 |
| 5-20 | 372 | 28.2202 | 0.4602 | 28.2172 | 28.1994 | 10.8% | 26.1% | 16.6 |
| 20-50 | 254 | 28.1472 | 0.5106 | 28.0821 | 28.0842 | 23.6% | 46.1% | 9.2 |
| 50-100 | 425 | 24.3239 | 2.5019 | 24.3174 | 24.4098 | 23.5% | 45.9% | 9.2 |
| 100-200 | 854 | 16.7128 | 2.3958 | 16.6335 | 16.6762 | 23.9% | 46.1% | 9.1 |
| 200-500 | 1329 | 11.3985 | 1.0974 | 11.2972 | 11.2837 | 34.1% | 58.5% | 5.8 |
| 500-2000 | 4613 | 6.1207 | 2.0804 | 5.9528 | 5.9340 | 28.5% | 39.8% | 8.9 |

Aggregation weights by **raw level** (`representation/depth.py:177`). Two floats, 1902594 (4 profiles, all real-time data) and 2902394 (3 profiles), sample every 2 m in the top 200 m against about 10 m for the other 16. They supply 3,057 of 8,152 levels (37.5%) from 7 of 57 profiles. They hold a large share below 20 m, but the shift in the mean is at most 0.19 C. Treating levels as independent is the larger problem: the naive standard error is about 0.3 to 0.5 times the float-clustered one in the three bins tested (50-100, 200-500 and 500-2000 m).

Profiles do not always fill a bin. Five of 57 profiles cover less than half of 0-5 m, two cover less than half of 500-2000 m. The summary does not report this.

Eleven levels deeper than 2000 m fall outside the bins. The evidence package discloses them, but the generator's own summary does not.

### Defects

The table below describes the code at the time of the audit. Line numbers and behaviour have since changed.

**Status at 2026-12-17 23:40:**

| # | Status | What changed, or what remains |
|---|---|---|
| D1 | **Fixed**, e9f0eb3 | Both ARGO parsers reject a level whose pressure is flagged 3 or 4, using the flag of the pressure in use. An adjusted pressure without its own flag is judged by `pres_qc`. Missing pressure QC is counted and reported, not called good |
| D2 | **Fixed**, e9f0eb3 | An adjusted temperature flagged 3 or 4 is rejected with no raw fallback, including when the adjusted value is missing |
| D3 | **Fixed**, 4155619 | Slices carry the source's own position, period, cadence and product name |
| D4 | **Fixed for depth**, 4155619 | Depth provenance has the real `output_config_id`. The spatial generator still returns a config with no ID |
| D5 | **Fixed**, 4155619 | A window entirely outside the measured depths raises `ValueError`. A gap inside the range is still returned as an explicit empty bin |
| D6 | **Partly fixed**, 4155619 | The generator summary now names the pressure-to-depth method. The provenance record itself does not, and the dimension is still written as `depth` |
| D7 | Open | Closed last bin when bins are summarised one at a time |
| D8 | **Fixed**, 4155619 | `[0, 0]` stays `[0, 0]` |
| D9 | Open | A custom interval is still summarised with the default bins |
| D10 | Open | API depth windows are still closed at both ends |

January 2024 results did not change: 8,152 accepted, 11 rejected, 1,996 duplicates, with an identical digest of every accepted observation. The seven depth-slice config IDs did change, so the evidence package must be regenerated.

| # | Severity | Location | Defect | How confirmed |
|---|---|---|---|---|
| D1 | High, latent | `ingestion/argo.py:394-404`, `547-552` | `pres_qc` is downloaded (`argo.py:126`) but never checked. A level with documented bad pressure is accepted and given a depth. `pres_adjusted_qc` is not requested | Constructed file: level with `pres_qc=4` accepted. No affected levels in the January 2024 cache |
| D2 | High, latent | `ingestion/argo.py:374-380`, `525-530` | When the adjusted temperature is flagged bad (3 or 4) but the raw flag is good, the code falls back to the raw value and accepts it | Constructed file: `temp_adjusted_qc=4`, raw flag 1, accepted as `temp`. No affected levels in the cache |
| D3 | Medium | `representation/generators/depth.py:133-145` | ARGO slices inherit OISST metadata: `product_type=AVHRR-only`, `source_version=v02r01`, 0.25 degree grid, study period 2021-2025. The data cover January 2024 only. The uncommitted evidence package `results.json` carries the same metadata | Read from `results.json` and from a fresh run |
| D4 | Medium | `representation/generators/depth.py:145`, `195` | `model_copy` does not rerun the ID validator, so provenance is written with `output_config_id=""` | Fresh run. The spatial generator also returns a config with no ID. The package script works around it, and `test_seven_dimension_evidence_package.py:704-709` pins the empty value |
| D5 | Medium | `representation/generators/depth.py:154-158` | The generator always declares near-surface and subsurface as available, so a depth the source never measured passes the depth check and returns zero observations without an error | 100-200 m requested from the 0-5 m file (maximum 10.2 m): no exception, 0 retained |
| D6 | Medium | `representation/generators/depth.py:191-208` | The transformation provenance does not record the pressure-to-depth method. It survives on observations and in the source record only. The dimension is written as `depth`, not `depth_regime` | Searched the serialised provenance |
| D7 | Low | `representation/depth.py:155-160` | The last bin supplied is treated as closed, so summarising bins one at a time counts boundary levels twice. Slicing the 500-2000 m bin drops a level at exactly 2000 m that the summary keeps. Overlapping bins are accepted | Constructed levels on each edge. The cache has no levels on any internal edge or at 2000 m, so current tables are unaffected |
| D8 | Low | `representation/generators/depth.py:163-164` | A maximum depth of 0.0 m is replaced by 5.0 m because zero is treated as missing | `[0, 0]` request applied `[0, 5]` while the config recorded `[0, 0]` |
| D9 | Low | `representation/generators/depth.py:177-180` | A custom interval is summarised with the default bins. A 40-60 m slice is reported as "20-50" and "50-100" | Fresh run |
| D10 | Low | `api/services/multisource_service.py:392` | API depth windows are closed at both ends, unlike the bins, so adjacent windows share a boundary level | Constructed level at 5.0 m |

D1 and D2 change which observations are accepted. They are fixed (see the status table), with no effect on the January 2024 file.

The combined ARGO record also reports `valid_fraction` 0.8024 because three overlapping files are read and 1,996 repeats are counted as losses. The single full file gives 0.9991.

### What blocks depth inference today

All three causes apply.

**Data.** ARGO spans 30.4 days, 8.3% of an annual cycle. RAMA 2024 is three days at one site outside the domain (8S, 65E). BOBOA 2021 has no accepted observations, because the product has no QC variable. OISST is surface only and cannot supply depth.

**Code gates:**

| Gate | Location |
|---|---|
| In-situ source alone is `UNSUPPORTED` for trend comparison | `evidence/validator.py:287-296` |
| Subsurface request on OISST is `UNSUPPORTED` | `evidence/validator.py:782-800` |
| Span below 365 days is `INVALID` | `evidence/validator.py:644-665` |
| Different depth scope is `NOT_COMPARABLE` | `evidence/validator.py:1018-1028` |
| Investigation engine rejects any non-surface depth | `orchestration/investigation_engine.py:713-722` |
| Gridded materialiser rejects depth changes | `representation/generators/protocol.py:151-162` |
| Registered runner accepts surface OISST only | `evidence/schemas.py:412-426` |
| Compatibility policy allows inference for gridded OISST pairs only | `ingestion/compatibility.py:320-348` |
| API context offers surface depth only | `api/services/orchestration_service.py:3744` |
| Span and count feasibility check | `multisource/contract.py:129` |

**A missing gate.** `validator.py:1018` compares depth scope and the surface flag, not the interval. Two subsurface levels, such as 50 m and 100 m, would pass that check (read from the code, not run). The low-level functions have no span check either: `fit_harmonic_regression_with_hac` on 31 synthetic days returned -1013.83 C/yr with no error. Any new depth path must call the feasibility check itself.

## Evidence

### Prototype: vertical representation sensitivity, January 2024 ARGO

Each alternative is computed on the same 57 profiles and compared with the reference as a paired difference. Floats are equally weighted. Intervals are 95% t intervals on 18 float means (17 degrees of freedom). A float bootstrap and leave-one-float-out were also run and agree in sign for every row marked "shift".

**Mean temperature, 50-100 m.** Reference: depth-weighted mean using all levels, 24.397 C [23.596, 25.199].

| Change | Difference (C) | 95% interval | Reading |
|---|---|---|---|
| Plain mean of levels | +0.012 | -0.007 to +0.032 | no shift resolved |
| Thin to 10 m | -0.005 | -0.009 to -0.001 | shift, negligible |
| Thin to 20 m | -0.024 | -0.049 to +0.001 | borderline; the bootstrap interval just excludes zero |
| Thin to 30 m | -0.062 | -0.118 to -0.006 | shift |
| Width 25 m, same centre | +0.017 | -0.077 to +0.111 | no shift resolved |
| Width 100 m, same centre | -0.266 | -0.475 to -0.056 | shift |
| Interval 40-90 m | +1.220 | +1.085 to +1.355 | different quantity |
| Interval 60-110 m | -1.297 | -1.368 to -1.227 | different quantity |

**Isothermal layer depth** (first depth where temperature differs from the 10 m value by 0.2 C). Reference: 42.5 m [39.6, 45.5].

| Change | Difference (m) | 95% interval |
|---|---|---|
| Thin to 10 m | +0.03 | -0.56 to +0.62 |
| Thin to 20 m | -2.26 | -3.57 to -0.95 |
| Thin to 30 m | -5.45 | -7.52 to -3.37 |
| Threshold 0.5 C | +9.24 | +6.12 to +12.37 |
| Reference depth 5 m | -0.58 | -1.24 to +0.08 |

**Weighting.** Level minus float weighting is -0.086 C [-0.311, +0.189] at 50-100 m, +0.115 [-0.086, +0.430] at 200-500 m, and +0.187 [+0.001, +0.278] at 500-2000 m.

**It can support:** for these floats in this month, thinning to 20 m spacing changes the 50-100 m mean by about 0.02 C on average, but makes the isothermal layer about 2 m shallower. Moving the 50-100 m interval by 10 m changes its mean by more than 1 C, far more than any sampling or averaging choice.

**It cannot support:** any trend, any seasonal statement, a stability classification, a Bay of Bengal mean, or a test of 2 m against 10 m sampling. Only two floats sample at 2 m, so the 10 m thinning result mostly reflects floats already at 10 m. No tolerance for a depth difference has been agreed, so no result here is called equivalent. Several comparisons were run and the intervals are not adjusted for that.

The layer mean and layer depth interpolate linearly between measured levels. The project's existing rule is no vertical interpolation. Using these quantities in the product needs owner approval. The plain level mean does not interpolate.

The isothermal layer is temperature only, not a density mixed layer. In 16 of 57 profiles the water above 100 m is warmer than at 10 m by at least 0.2 C, so barrier layers are likely to matter here.

### Minimal design: depth levels within one mooring

**Reuse without change:**

1. `RamaIngestor._parse_oceansites_rama` or `_parse_pmel_tao_daily`, and `QCState`, for QC-accepted levels.
2. `assess_trend_estimand_feasibility` on the **common** support of each pair, and `HarmonicRegression.validate_scientific_identifiability`.
3. `fit_harmonic_regression_with_hac` for each level.
4. `compute_paired_trend_inference` for each pair.
5. `compute_tost_equivalence` for the interval, with an agreed tolerance.
6. `PairedInferenceResult` and `TransformationProvenanceRecord` for results and provenance.

**Add:** one function that turns observations at one site into a table of daily means, one column per exact sensor depth, on a complete daily calendar with missing days left as NaN. Add one runner that calls the functions above and writes its own result type. A script is enough for the sprint. Leave every gate listed above in place, because they protect the OISST path. Registering it in the product later would need an owner-approved exception for same-source, same-site, fixed-mooring records at `validator.py:287`, `validator.py:1018`, `compatibility.py:320` and `investigation_engine.py:714`.

**Dry run on synthetic data only.** The existing functions accept two depth series unmodified. It showed four things the runner must handle:

- **Keep the full calendar.** If missing days are dropped, `paired.py:144` sees different timestamps and silently switches to the approximate cross-cadence method. The standard error used changed from 0.1184 to 0.1541 on the same five-year data.
- **Do not use the stability labels.** `classify_finding_stability` labelled warming at 1 m and cooling at 100 m `DIRECTIONAL_REVERSAL`. Two depths behaving differently is physics, not a reversed finding.
- **Uncertainty is too small for persistent series.** With assumed AR(1) persistence of 0.93 and 0.98 and eight years of data, the paired standard error was 0.57 of the true spread and nominal 95% intervals covered 44 of 60. The block length comes from the first series only (`paired.py:200-205`). Using the longer of the two, or 180 days, raised the ratio only to about 0.65 (30 of 40 covered). The daily HAC rule uses about 8 lags, and gave 0.55 (shallow) and 0.23 (deep) of the true spread. This depends on the assumed persistence, which no real record has confirmed.
- **The current tolerance is out of reach.** Paired standard errors were 0.118 C/yr at 5 years and 0.029 at 15 years, against a tolerance of 0.010 C/yr. Expect an inconclusive equivalence result from any realistic record.

### Scientific decision for the project owner

Different depths are different quantities. A trend at 1 m and a trend at 100 m are not two representations of one finding.

**Recommendation:** call this **depth sensitivity**, not stability. Report each level's trend, the paired difference and its interval. Do not give a STABLE or UNSTABLE label, and keep it out of the RSI. Hold fixed: site, instrument type, variable, QC rule, calendar period, common valid days, daily averaging, harmonic model, uncertainty method and seed. Choose the depth pairs and any tolerance before looking at the trends.

The word "stability" fits only when the depth quantity is fixed and its representation changes, for example one 50-100 m layer mean from all sensors against every second sensor. That would be a sound second experiment if the mooring has enough levels.

## Changes

None during the audit. The fixes listed in the status table were made afterwards, in `ingestion/argo.py`, `representation/generators/depth.py` and their tests.

## Files affected

- Created: `docs/agent-handover/AGENT_3_DEPTH_ANALYSIS.md`
- Scratch scripts, not part of the repository: temporary folder, not kept (`q1_pressure.py`, `q2_bins.py`, `q3_defects.py`, `q4_prototype.py`, `q5_mooring_sim.py`, `q5c_blocks.py`)

## Tests

Run from the worktree root with `OCEANX_DEV_MODE=1 OCEANX_ENFORCE_TEST_ISOLATION=1`:

```text
.venv/Scripts/python.exe -m pytest tests/ingestion/test_compatibility_and_depth.py
  tests/ingestion/test_argo_adapter.py tests/ingestion/test_rama_adapter.py
  tests/ingestion/test_qc_states.py tests/orchestration/test_representation_generators.py
  tests/representation/test_seven_dimension_evidence_package.py tests/multisource
  --basetemp=<scratch>/pt -p no:cacheprovider -q
```

Result: exit code 0, 116 tests passed (counted from the progress output), one unrelated deprecation warning.

Coverage gaps at the time of the audit (the first two are now tested): no test checks `pres_qc`, a bad adjusted flag with a good raw flag, levels on bin edges, or the pressure formula more tightly than 2 m (`test_compatibility_and_depth.py:77`).

Each scratch script runs as `.venv/Scripts/python.exe <scratch>/<name>.py`. Run `q2_bins.py` before `q3_defects.py` and `q4_prototype.py`.

## Limitations

- D1 and D2 were confirmed on constructed files only.
- The prototype has 18 floats, two of them high resolution, in one month.
- The mooring results are synthetic. Simulation counts are small (40 to 60), so the ratios are approximate.
- The pressure comparison has no `gsw` or `seawater` package to check against; neither is installed.
- `NOT_ASSESSED`: the frontend display of depth results, the multisource API end to end, GDAC-format ARGO files from a real download, and whether monthly averaging improves the uncertainty for persistent series.

## Dependencies

From Agent 2, for one mooring:

1. One site, at least two fixed depths, with a QC flag for each value. Depths near 1 m, 50 m and 100 m are the most useful.
2. At least 366 days of **common** valid data for a fit. Ten years or more is needed for a useful interval.
3. Daily data if available. Hourly data needs an agreed rule for how many hours make a valid day.
4. File path, checksum, variable names, QC flag table, and the dates of any sensor or depth change.
5. Site position. A site outside 5-15N, 80-90E is usable for a within-site comparison but must not be described as Bay of Bengal.

PMEL daily files may use QC codes that differ from Argo Reference Table 2. `rama.py:474` interprets them with the Argo table. Agent 2 should confirm the published meaning before any value is accepted, because the two code tables may differ. This was not checked here (no network use in this task).

From Agent 6: a view on the paired bootstrap and the 8-lag daily HAC rule for strongly persistent series.

## Conflicts

- Fixing D3 or D4 changes config hashes and breaks `test_seven_dimension_evidence_package.py` and the package checksums. The package must be regenerated in the same change.
- Agent 2 owns `docs/FINAL_SPRINT/REAL_DATA_EXPERIMENT_REPORT.md`. The prototype tables above are ready to merge into it.

## Final status

**PARTIALLY_COMPLETE.** The audit, the prototype and the mooring design are done. The real-data depth experiment is reported in `docs/FINAL_SPRINT/DEPTH_SENSITIVITY_EXPERIMENT.md`. D7, D9, D10 and part of D4 and D6 remain open.
