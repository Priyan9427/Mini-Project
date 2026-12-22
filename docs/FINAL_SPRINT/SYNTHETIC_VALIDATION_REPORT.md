# Synthetic Validation Report

Owner: Agent 6 (scientific methodology). Part 1 was written before any case was run and is unchanged. The results follow it.

## Part 1. Pre-registration of Cases A, B and C

**Registered:** 2026-12-17, about 23:00 local time, before any case was generated or run.
Expectations come from reading the production code and from hand calculation. Before writing
them I had seen the committed evidence files, the real OISST series and its autocorrelation.
I had not seen output from any of these cases. Synthetic results are not real-world validation.

### 1.1 Settings shared by all cases

| Item | Value |
|---|---|
| Period | 2021-01-01 to 2025-12-31, daily, 1,826 days |
| Grid (A, C) | 40 x 40 cells at 0.25 deg, 5-15N, 80-90E, every cell marked ocean, `is_synthetic=1` |
| Annual cycle | 0.72 C amplitude, phase 2.8356 rad |
| Basin-wide noise | AR(1), phi 0.97, standard deviation 0.5 C, from `power.simulate_harmonic_series` |
| Cell noise (A, C) | independent AR(1) per cell, phi 0.9, standard deviation 0.1 C |
| Static gradient (A, C) | -0.05 C per degree latitude |
| Base configuration | `benchmarks.scenarios._base_evidence_config`, end date moved to 2025-12-31 |
| Seeds | s = 20261217 + i, i = 0..19. Basin noise 10s+1, cell or source noise 10s+2. Sampling seed 99 |
| Bootstrap | 200 replications, seed `derive_deterministic_seed(s, comparison_id)` |
| Production settings | unchanged: margin 0.010 C/yr, alpha 0.05, `se_choice="auto"` |

Twenty seeds per case. If time runs out, the first k seeds in order are kept and k is reported.
"Expected always" passes at 18 of 20 or better. Rates carry Wilson 95% intervals. No
parameter, seed or criterion changes after the first run; any deviation is logged here.

### 1.2 Case A: a known stable finding

**Truth.** Every cell warms at +0.080 C/yr. No representation changes the true trend.

| Alternative | Truth | Expected production label |
|---|---|---|
| 0.50 deg, 1.00 deg | stable | `STABLE` always |
| 50% stratified sampling | stable | `STABLE` always |
| Subdomain 6-14N, 82-88E | stable | `STABLE` always |
| Weekly, monthly | stable | `INCONCLUSIVE` always: a **predicted method failure** |

No run should be `UNSTABLE` or `DIRECTIONAL_REVERSAL`. Expected RSI is about 0.60 for the four
canonical alternatives, although the truth is perfect stability.

**Production path.** `materialize_gridded_configuration` -> `compute_regional_sst_series` ->
`compute_paired_trend_inference` -> `classify_finding_stability` -> `compute_rsi`. Seed 0 also
goes through `ControlledInvestigationEngine`, or its executor and runner classes if the engine
needs a database that cannot be isolated.

### 1.3 Case B: a finding that depends on one source

**Truth.** Three synthetic sources observe one ocean with **zero** trend. Source S1 carries a
false drift of +0.24 C/yr. Their equal-weight mean shows +0.08 C/yr, which is entirely S1.
Each source has its own AR(1) noise (phi 0.9, 0.05 C). Two noise levels: *realistic* (section
1.1) and *quiet* (basin noise phi 0.9, 0.05 C).

| Removed | Remaining trend | True change | Expected status |
|---|---:|---:|---|
| S1 | 0.00 | -0.08 | `UNSTABLE` (a few `DIRECTIONAL_REVERSAL` possible) |
| S2 | +0.12 | +0.04 | `UNSTABLE` |
| S3 | +0.12 | +0.04 | `UNSTABLE` |

- All three removals should be flagged, so the status alone does **not** identify S1.
- Only removing S1 should give `DISAPPEARED`: in 60-85% of quiet runs and under 50% of
  realistic runs. The shortfall is predicted because the daily HAC error is too small.
- The attribution engine should name "source dependency" and never name S1.
- **Control:** all sources warm at +0.08 C/yr with no drift. All removals `STABLE`, always.

**How much is the real pipeline?** Only configuration handling. `SourceCompositionGenerator.
generate_leave_one_source_out` builds the configurations, and `materialize_gridded_configuration`
is expected to **refuse** them. The test harness, not OceanX, must merge the sources. The merged
series then use the production paired inference, classifier, comparator and attribution functions.
Case B can show that those components expose a dependency. It **cannot** show that OceanX does so
end to end, and must not be reported that way.

### 1.4 Case C: instability only when two changes occur together

**Truth.** The base trend is +0.080 C/yr. The small subdomain D is 9-11N, 84-86E (64 cells).

- Four 0.5 deg blocks in D have one observed cell each; their other 12 cells are always missing.
  The observed cells have an extra trend of +0.48 C/yr.
- Four other, fully observed blocks in D (16 cells) have an extra trend of -0.12 C/yr.
- The extras cancel. Coarsening to 0.5 deg drops the first group (25% valid, below the 50% rule).

| Alternative | Hand-calculated change | Expected status |
|---|---:|---|
| 0.50 deg only | -0.0012 | `STABLE` always |
| Subdomain D only | 0.0000 | `STABLE` always |
| Both | -0.0400 | `UNSTABLE` always |
| Sum of single changes | -0.0012 | interaction of about -0.039 |

Cell areas vary slightly with latitude, so the calculated values are approximate.

| Check | Expected |
|---|---|
| `InstabilityAttributionEngine`, joint run included | `interaction_dominated`, emergent |
| Same engine, single changes only | `none_observed`, with no warning that combinations were untested |
| `compute_multidimensional_attribution` | **Predicted failure:** 100% "spatial coarsening" |
| RSI, single changes only | above 0.80, "Robustly Stable", while a joint instability exists |

**Pass rule.** One-factor analysis must not claim a complete explanation. A 100% share from either
engine fails Case C. Silence about untested combinations is recorded as a gap, not a pass.
**Control:** the same three alternatives on the Case A field give no instability or interaction.

**Production path.** As Case A, then `FindingComparisonEngine`, `InstabilityAttributionEngine`
and `compute_multidimensional_attribution`. The joint configuration is materialized by production.

## Part 2. Method audit

Nothing in production was changed. Paths are under `oceanx/oceanx_engine/` unless stated.

### 2.1 Categories as coded

Checked in this order (`analysis/stability.py`):

| Order | Category | Rule | Lines |
|---|---|---|---|
| 0 | `INVALID` | error or difference not usable | 395 |
| 1 | `DIRECTIONAL_REVERSAL` | opposite signs; both trends at least max(0.002, 1.96 SE); difference at least 0.005; 95% interval excludes zero | 218-301, 426 |
| 2 | `STABLE` | 90% interval inside +/-0.010 (TOST p < 0.05) | 438 |
| 3 | `UNSTABLE` | observed difference at least 0.010 and 95% interval excludes **zero** | 447 |
| 4 | `INCONCLUSIVE` | everything else | 457 |

The methodology document matches, with one exception. It says the reversal floor is 0.002 *or*
1.96 SE "when supplied". The code takes the larger and refuses a reversal if an SE is missing.
`docs/validation/SCIENTIFIC_METHOD_AUDIT.md` cites `analysis/tost.py`, `analysis/inference.py` and
`analysis/harmonic.py`, which do not exist.

**The margin is declared, not derived.** The original decision record (SDR-006, commit `cb12426`)
gives no source for 0.010 C/yr. It equals the GCOS minimum ("threshold") stability requirement for
SST, 0.1 K per decade; the GCOS goal is ten times stricter. That could support the margin, but the
project does not cite it, and it describes data quality, not trend agreement. The margin is 12% of
the baseline trend. ([GCOS SST page](https://gcos.wmo.int/en/node/355),
[WMO requirement 1023](https://space.oscar.wmo.int/requirements/view/1023))

### 2.2 Defects, ranked by effect on conclusions

1. **The baseline model omits a large semiannual cycle.** On the real series its amplitude is
   0.68 C, close to the annual 0.72 C. Adding it raises R2 from 0.44 to 0.82 and moves the trend
   from 0.0807 to **0.0575 C/yr**. That shift of 0.023 is over twice the margin and larger than any
   cadence, grid or sampling effect. The diagnostic meant to catch this returned
   `INCONCLUSIVE_HIGH_AUTOCORRELATION` on the real baseline, so it gave no warning.
2. **Weekly and monthly cannot be `STABLE` on a five-year record** (`stability.py:201-209`). See 2.3.
3. **The published baseline error is too small** (`analysis/hac.py:63-67`). Eight daily lags cannot
   cover residuals still correlated at 0.40 after 30 days. SE 0.0254 (p = 0.0015) becomes 0.044 to
   0.052 at 30-90 lags (p = 0.06 to 0.12). The project's own bootstrap gives 0.055 to 0.061. With the
   semiannual term the trend is about 2.3 to 2.8 SE from zero at 30-90 lags. Unequal lag spans also
   give weekly and monthly a false `SIGNIFICANCE_LOSS` flag (`stability/comparator.py:191`).
4. **`UNSTABLE` does not test the margin** (`stability.py:447`). It asks for an interval that excludes
   zero, not +/-0.010. A truly equivalent difference of 0.0099 is called `UNSTABLE` 42-49% of the time
   when the SE is 0.0005 to 0.005. `STABLE` is designed for a 5% error
   rate, although the pilot found about 11% (2.5). `UNSTABLE` has no such design limit at the margin.
5. **The subdomain result depends on the random seed.** Over 60 bootstrap seeds at 200 replications
   the same real data gave `STABLE` 38 times and `INCONCLUSIVE` 22 times.
6. **Reversal is unreachable for the current baseline.** It needs a baseline trend of at least 0.107 to
   0.119 C/yr; the trend is 0.081. No alternative, however negative, can trigger it.
7. **Attribution shares ignore uncertainty** (`analysis/attribution.py:308-321`). See 2.6.
8. **RSI has a built-in ceiling** (`analysis/rsi.py:77-85`). Weekly and monthly are fixed at 0.2, so the
   four-alternative RSI cannot exceed 0.60 even under perfect stability.

### 2.3 Intervals, pairing and cadence

P-values, interval overlap and equivalence are kept separate: overlap is recorded
(`comparator.py:578-582`) but never decides a label. TOST is computed correctly, although it uses the
normal distribution where a small number of blocks (about 23) would justify something wider.

Same-cadence pairing is valid: both series are resampled with identical blocks (`analysis/paired.py:246-260`).
On the real subdomain its SE (0.0038) matches an independent HAC estimate on the difference (0.0039).

`STABLE` needs an SE below 0.0061. The classifier uses bootstrap errors, not the 0.0254 HAC value:

| Weekly/monthly error | SE of difference | Can be `STABLE`? | Record needed, possible / 80% power |
|---|---:|---|---|
| Bootstrap, as used | about 0.078 | No | 27 / 40 years |
| HAC, best case | 0.036 | No | 16 / 24 years |

So `STABLE` is **ruled out by design**. Weekly and monthly can only be `INCONCLUSIVE`, unless the
difference is very large (about 0.15 or more). The years assume the SE shrinks
as length to the power 1.5. Any alternative with different timestamps takes the same route
(`paired.py:144-147`), including dropped days and season or year windows.

**Method B would not fix this.** A common-calendar paired error exists in the code but is off by default
until SDR-009 is ratified, and no production path requests it. Tried on the real series (200 and 500
replications), its error was about 0.019 for weekly and 0.041-0.044 for monthly. That is far better than
0.08 but still above 0.0061, so both stayed `INCONCLUSIVE`.

### 2.4 Power

Difference needed for 80% power to return `UNSTABLE`, and the chance of `STABLE` when the true
difference is zero. Normal approximation, using SEs from the seven-dimension evidence.

| Comparison | SE (C/yr) | Difference for 80% power | Chance of `STABLE` at zero |
|---|---:|---:|---:|
| 0.50 deg | 0.00005 | 0.0100 | 100% |
| 1.00 deg | 0.00009 | 0.0101 | 100% |
| 50% sampling | 0.00016 | 0.0101 | 100% |
| Subdomain | 0.0038 | 0.0132 | 66% |
| Season (JJAS) | 0.063 | 0.177 | 0% |
| Weekly | 0.078 | 0.218 | 0% |
| Monthly | 0.081 | 0.228 | 0% |
| 2022 only | 0.518 | 1.451 | 0% |

**The 2022 window.** `INCONCLUSIVE` is the right label under the rules: 0.552 is only 1.07 standard
errors. It shows that one year cannot test this question, not that the finding survived. It is also a
different quantity: a 2022 trend is not an estimate of the 2021-2025 trend.

### 2.5 Pilot error rates

This is separate from Cases A, B and C. It uses the production paired inference (100 bootstrap
replications) and classifier on synthetic series: 1,826 days, trend +0.08, AR(1) noise (phi 0.97, sd 0.5).
The daily alternative adds noise matched to the real subdomain difference. The weekly alternative is a
true weekly mean. Brackets are 95% Wilson intervals.

**Daily pairs, 400 seeds**

| True difference | Correct label | `STABLE` | `UNSTABLE` | `INCONCLUSIVE` |
|---:|---|---:|---:|---:|
| 0 | Stable | 61.5% [56.6, 66.1] | 1.8% [0.9, 3.6] | 36.8% |
| 0.009 | Stable | 17.5% [14.1, 21.5] | **40.8% [36.0, 45.6]** | 41.8% |
| 0.010 | At the margin | **10.8% [8.1, 14.2]** | 49.2% [44.4, 54.1] | 40.0% |
| 0.012 | Unstable | 4.5% [2.9, 7.0] | 65.8% [61.0, 70.2] | 29.8% |
| 0.015 | Unstable | 0.5% [0.1, 1.8] | 85.8% [82.0, 88.8] | 13.8% |

Only the zero row was simulated with 400 seeds. The others shift each estimate by the true difference,
which is exact for this linear model; the shift reproduced all 100 separately simulated 0.009 labels.

- **False stability is about twice the nominal 5%** at the margin. The bootstrap error is too small:
  mean 0.0036 against an actual spread of 0.0045. A nominal 95% interval covered the truth 88.5% of the
  time [85.0, 91.3]. The power table above assumes correct errors, so it is optimistic for the subdomain.
- **False instability reaches 41%** for a difference of 0.009, inside the margin.

**Larger changes and weekly pairs, 100 seeds**

| Pair | True change | Labels |
|---|---|---|
| Daily | -0.04 (weakened) | `UNSTABLE` 100 |
| Daily | -0.16 (sign reversed) | `UNSTABLE` 98, `DIRECTIONAL_REVERSAL` 2 |
| Weekly | none | `INCONCLUSIVE` 100 |
| Weekly | -0.04 (trend halved) | `INCONCLUSIVE` 100 |
| Weekly | -0.16 (sign reversed) | `UNSTABLE` 82, `INCONCLUSIVE` 15, `DIRECTIONAL_REVERSAL` 3 |

A true sign reversal was labelled as one in 2-3% of runs. For weekly, the estimated difference actually
varied by 0.0018 between seeds, while the classifier assumed 0.064, about 37 times more.

### 2.6 Attribution

It is one-at-a-time: the mean absolute difference per dimension, normalized to shares. No test is
applied, so noise gets a share. Differences of 1e-9 and 1e-12 produced "99.9% primarily driven by
temporal aggregation" when tried. The documented 98.17% rests on differences near 0.001 C/yr, below
the margin, from comparisons labelled `INCONCLUSIVE`. It also does not follow from
`sensitivity_results.json`, which gives 98.33%; 98.17% follows from the seven-dimension weekly value.

In the seven-dimension run the same engine names temporal aggregation dominant while its own
`dimension_impacts` list windows at 0.296 C/yr against 0.0012. Only three dimensions enter the shares.
Interactions are handled by a separate engine (`stability/attribution.py:311-354`), and only when a
joint run exists. "Share of observed differences" would be fair; "attribution" and "driven by" are not.

### 2.7 Calibration

The arithmetic is right: 60/3982 = 1.5068%, confirmed from the raw records. The limit is 59.73, so 59
rejections would have passed. The status must stay `CALIBRATION_ACCEPTED`.

- **What was calibrated:** only the semiannual diagnostic's false-alarm rate at alpha 0.01. The
  stability labels, TOST and paired bootstrap have never been calibrated.
- The diagnostic declines to judge the real baseline, so acceptance would not support the headline result.
- The development run also breached the limit, in a different scenario: ARMA(1,1) Student-t, 60/3980.
- Fifteen scenarios must all pass. If every true rate were 1.2%, all would pass only about 48% of the time.
- Documents cite both the point rate and the Wilson upper bound as the criterion. On the upper bound,
  6 of 15 holdout scenarios fail, not one.

**Legitimate route:** fix the method first (the MA(1) case), or keep it and state one criterion in
advance: point rate or upper bound, how 15 scenarios combine, and a larger sample. Then run one new
holdout with an unused seed and accept the answer. Re-running the current design until it passes is not
acceptable.

**Other limits.** Claiming "all stable" needs no multiplicity correction; claiming "something is
unstable" across eight comparisons does, and none is applied. Spatial correlation is absorbed by using
one regional mean, but the per-cell maps have no field-significance control. Five years is too short for
a climate trend: windows give 0.037 (2021-23), 0.126 (2023-25) and 0.153 (2021-24) C/yr.

### 2.8 The three RSI values

| Value | Origin |
|---|---|
| 0.59956 | Mean of four scores: 0.2, 0.2, 0.99863, 0.99960. Reproduced |
| 0.58026 | Mean of eight scores in the seven-dimension run. Reproduced |
| 0.59591 | **Origin not found.** In the docs since commit `083c997`; no code, evidence file or database derives it |

They differ because the menu of alternatives differs, not because stability does. Choosing one is the
owner's decision.

### 2.9 Existing coverage of the ten scenarios

This describes the repository before the runs in Part 5.

Existing Monte Carlo benchmarks add the chosen trend difference directly to a second daily series
(`scripts/run_phase7_2_comprehensive_benchmark.py:452`). They use the production statistics but never
the representation generators, and use one year of weakly correlated noise (phi 0.2). "Monthly",
"sampling" and "data source" are only labels there. The reported 1400/1400 attribution accuracy is a
lookup of that label, not a finding. `benchmark_results.json` also predates the current reversal rule.

| Scenario | Exists? | Through generators? |
|---|---|---|
| Stable | Yes | Trend shift only, no label |
| Weakened | Yes | No |
| Disappearing | No | No |
| Reversed | Yes | No |
| Inconclusive | Yes | No (weekly mean made by the benchmark) |
| Sampling-driven | Label only | No |
| Missing-data-driven | Same days removed from both series, so it cannot show the effect | No |
| Depth-driven | Refusal test only | Not possible: inference unsupported |
| Source-removal-driven | Label only, plus a unit test with typed-in numbers | No |
| Interaction | Unit test with typed-in numbers | No |

**Design for the full suite.** Register each scenario as a `BenchmarkSpec` in `oceanx/benchmarks/scenarios.py`.
Use one gridded generator built on `_synthetic_grid_dataset`, with `power.simulate_harmonic_series` for
the noise, and let the production generators create every alternative. Score false-stability,
false-instability and inconclusive rates with Wilson intervals. Cases A, B and C are the first three.

### 2.10 Decisions for the owner

> Update, 18 December 2026: items 1, 3 (justification) and 4 are settled by SDR-010 to SDR-012 in
> `SCIENTIFIC_DECISIONS.md`. The text below is kept as written.

1. Whether the baseline model should include a semiannual term. This changes the headline trend.
2. Whether to ratify Method B (smaller errors, but still no `STABLE`), or to report weekly and monthly as
   "not testable" instead of `INCONCLUSIVE`.
3. The justification for the margin, and whether `UNSTABLE` must clear it.
4. Which RSI value stands, and whether RSI should be shown while its ceiling is 0.60.
5. One written calibration criterion before any new holdout.
6. Whether to drop percentage attribution for differences below the margin.

**Handling in this sprint (set by the sprint coordinator; the questions stay open for the owner).** The
production method, margin and thresholds do not change. The semiannual term, error bandwidth and weekly/monthly
comparisons are reported as sensitivities and limitations, with weekly and monthly described as "not testable at
five years". RSI is not quoted as a headline, attribution percentages are not quoted for differences below the
margin, calibration is CALIBRATION_ACCEPTED (unconditional 60/4000=1.500%), and no new holdout is run.

### 2.11 Method of this audit, and limits

Real-series checks used a scratch copy of the OISST cache and production loaders. Focused tests
(`test_stability_classification.py`, `test_uncertainty_aware_reversal.py`, `test_power_analysis.py`) all
passed. They confirm the code does what it says, not that the rules are sound. The semiannual fit is an
audit calculation, not a production result. Part 1 was committed as `43e6a35` before any case was run and
is unchanged (SHA-256 of the text above Part 2: `c75f44cb2e8da0029d51336141e6cf34ba4bf11a9353d897b410dd90f66dd38d`). The pilot noise is AR(1), simpler than the real residuals.

**Audit status: COMPLETE.** The case results are in Part 5.

## Part 3. Runs of Cases A, B and C

Part 1 says the cases have not been run. That was true when it was registered and is left unedited.

### 3.1 Details fixed before the first run

**Written 2026-12-17, 23:17 local time, before the harness existed and before any case was run.**
Part 1 left these points open. None changes a parameter, seed, expectation or pass rule.

| # | Point left open | Choice |
|---|---|---|
| 1 | Which error decides whether a trend is "significant" in Case B, which drives `DISAPPEARED` | Part 1 explains its prediction by the daily HAC error. The production normalizer actually uses the bootstrap error. **Both are run.** The bootstrap route is what OceanX does; the HAC route is the mechanism I registered. The prediction is judged on each |
| 2 | Which blocks of D carry the extras in Case C | D has 4 x 4 blocks. Sparse blocks on the main diagonal, full blocks on the other diagonal. The observed cell is the south-west one |
| 3 | RSI coverage | The expected count is the number of alternatives supplied (4 in Case A, 2 in Case C) |
| 4 | `compute_multidimensional_attribution` in Case C | Judged on the two single changes; also reported with the joint run added |
| 5 | `UNSTABLE` when S1 is removed | `DIRECTIONAL_REVERSAL` counts as flagged, as Part 1 allows |
| 6 | Single-series errors | Production HAC and moving-block bootstrap, 200 replications, seed `derive_deterministic_seed(s, rep_id)`. The semiannual diagnostic is off; it does not affect the trend or its error |
| 7 | Noise start-up and storage | 200 burn-in days; gridded fields stored as 32-bit, as in the existing benchmark grid |
| 8 | Case B control | Run at both noise levels |
| 9 | Ranges | "60-85%" and "under 50%" are judged on the observed rate. The interval is reported beside it |

## Part 4. Pre-registration of three extra scenarios

**Registered:** 2026-12-17, 23:23 local time, before any of these was run with noise or with a registered
seed. I had seen the Case A results, but not those of Cases B or C. The sizes below come from noise-free
arithmetic through the production generators. Settings, seeds and the "always" rule are those of 1.1. Each
scenario uses the Case A grid, with basin noise at the realistic level and, where stated, the quiet level (1.3).

### 4.1 Weakened and reversed

The regional mean warms at +0.08 C/yr in both. The subdomain 6-14N, 82-88E behaves differently, and the
cells outside it compensate. The alternative is that subdomain, built by the production generator.

| Scenario | Inside | Outside | True change | Expected, quiet noise | Expected, realistic noise |
|---|---:|---:|---:|---|---|
| Weakened | +0.04 | +0.117 | -0.04 | `UNSTABLE` always; category `WEAKENED` always | `UNSTABLE` always; `WEAKENED` in 40-75% |
| Reversed | -0.08 | +0.228 | -0.16 | `DIRECTIONAL_REVERSAL` always | `UNSTABLE` always; `DIRECTIONAL_REVERSAL` under 10%: a **predicted method failure** |

### 4.2 Missing-data-driven

**Truth.** Every cell warms at +0.08 C/yr. The southern quarter (5-7.5N) is 0.5 C warmer. Its daily values go
missing at random, with a probability rising from 0 to 80% over the five years. The observed regional trend
is therefore only about +0.052 C/yr: an artefact of missing data. The missing pattern uses seed 10s+3.

| Alternative | Noise-free change | Expected |
|---|---:|---|
| Cells at least 95% observed (`min_temporal_availability=0.95`) | +0.028 | `UNSTABLE` always: exposes the problem |
| 50% sampling | -0.0001 | `STABLE` always |
| 0.50 deg | -0.003 | `STABLE` always |
| 1.00 deg | -0.013 | `UNSTABLE` always |

With the three standard alternatives only, `InstabilityAttributionEngine` should name spatial resolution and
never missing data: a **predicted misattribution**. The 95% check is a production option but not one of
OceanX's comparison dimensions, so the harness requests it directly. Realistic noise only.

## Part 5. Results

Synthetic data only, 20 registered seeds each, 200 bootstrap replications. Brackets are Wilson 95% intervals.
20/20 means [83.9%, 100%] and 0/20 means [0%, 16.1%], so "always" is shown only to that precision.
Raw output: `docs/evidence/synthetic_validation/case_*.json`.
Command: `python scripts/run_synthetic_validation_cases.py --case all --seeds 20 --workers 4`.

**Overall: every registered prediction about labels and rates was met, including each predicted method failure.
Case C fails its own pass rule, as predicted. The single engine run did not complete: it exposed a production
bug I had not predicted.** Meeting a prediction means I understood the code. It does not mean the method is right.

### 5.1 Case A: known stable finding

| Alternative | Result | Expected | Met |
|---|---|---|---|
| 0.50 deg, 1.00 deg | `STABLE` 20/20 each | `STABLE` | Yes |
| 50% sampling | `STABLE` 20/20 | `STABLE` | Yes |
| Subdomain | `STABLE` 20/20 | `STABLE` | Yes |
| Weekly, monthly | `INCONCLUSIVE` 20/20 each | `INCONCLUSIVE` (method failure) | Yes |
| Any `UNSTABLE` or reversal | 0/20 | none | Yes |
| RSI of the four canonical alternatives | 0.60 in every seed | about 0.60 (method failure) | Yes |

**Shows:** the method does not invent instability here. It also cannot recognize perfect stability at weekly or
monthly cadence. Those comparisons are **not testable at five years**: the estimates moved by about 0.002 and
0.001 between seeds, while the method assumed errors of about 0.065 and 0.060.

**Does not show:**

- The 0.50 and 1.00 deg results are true by construction. On a complete all-ocean grid, area-weighted coarsening
  gives exactly the same regional mean (differences near 1e-16). Real coasts and gaps are not tested here.
- The subdomain test is much easier than reality. Cell noise is independent in space, so its error was 0.00015,
  against 0.0038 for the real data, where the label changes with the bootstrap seed (2.2, item 5).

**Single engine run (seed 0, commit `117fed8`): expectation not met.** `ControlledInvestigationEngine` gave the expected label for
five of six alternatives, but the subdomain run **failed**, so the investigation ended `PARTIAL_FAILURE` with
overall stability `UNAVAILABLE`. Cause: `orchestration/investigation_engine.py:817` compares the full-domain trend
map with the smaller subdomain map without cutting them to shared cells. `runner.py:857-864` does cut them. The
result of the failing call is not used. The bug was already present at `43e6a35` and is not specific to synthetic data.

For the five that ran, the engine's trends and differences equal the component path's for the same seed to all
six recorded digits, so the component results stand for what the engine computes.

### 5.2 Case B: finding that depends on one source

| Check | Realistic noise | Quiet noise | Met |
|---|---|---|---|
| Removing S1, S2 or S3 is flagged | 20/20 each | 20/20 each | Yes |
| S1 removal `DISAPPEARED`, as OceanX computes it (bootstrap error) | 4/20 [8, 42]% | 17/20 = 85% [64, 95]% | Yes, at the edge |
| Same, with the HAC error I registered | 4/20 [8, 42]% | 12/20 = 60% [39, 78]% | Yes, at the edge |
| S2 or S3 removal `DISAPPEARED` | 0/20 | 0/20 | Yes |
| Engine names "source dependency" | 20/20 | 20/20 | Yes |
| Engine names S1 | 0/20 | 0/20 | Yes |
| Control: all removals `STABLE` | 20/20 each | 20/20 each | Yes |
| Production refuses to build the source removals | 6/6 attempts | | Yes |

The two quiet-noise rates fall exactly on the ends of the registered 60-85% range, and their intervals extend well
outside it. This is weak support for that range.

**Shows:** given merged series, the production statistics detect that the finding depends on the sources. The label
does not say which one: removing a *good* source is flagged just as often. At realistic noise, the label that would
single out S1 appears in only 4 of 20 runs. The size of the change was largest for S1 in all 20, so a reader of
the numbers could find it, but OceanX does not point it out.

**Does not show:** that OceanX can do this end to end. Production refused every source removal as `NOT_COMPARABLE`.
**The test harness merged the sources, not OceanX.** Only configuration handling and the statistics are production code.

### 5.3 Case C: instability only when two changes occur together

| Check | Result | Met |
|---|---|---|
| 0.50 deg alone: `STABLE` (mean change -0.0012) | 20/20 | Yes |
| Subdomain alone: `STABLE` (+0.0002) | 20/20 | Yes |
| Both: `UNSTABLE` (-0.0397) | 20/20 | Yes |
| Interaction engine, joint run included: `interaction_dominated`, emergent | 20/20 | Yes |
| Interaction engine, single changes only: `none_observed` | 20/20 | Yes |
| Same, with any warning that combinations were untested | 0/20 | Yes (gap) |
| `compute_multidimensional_attribution`: 100% "spatial coarsening" | 20/20 | Yes (method failure) |
| RSI from single changes: "Robustly Stable" (mean 0.96, lowest 0.92) | 20/20 | Yes (method failure) |
| Control: instability or interaction | 0/20 | Yes |

**Case C FAILS the registered pass rule.** `compute_multidimensional_attribution` claimed a complete, 100%
explanation in every seed, and still did when the joint run was supplied. The measured interaction averaged -0.039 C/yr.

**Shows:** OceanX can detect an interaction if someone runs the combination. If nobody does, every summary says
the finding is stable, and nothing warns that the combination was not tried.

**Does not show:** how common such interactions are. This field was built to contain one.

### 5.4 Extra scenarios (registered in Part 4)

| Scenario | Check | Result | Met |
|---|---|---|---|
| Weakened | Flagged `UNSTABLE`, both noise levels | 20/20 each | Yes |
| | Category `WEAKENED`, quiet | 20/20 | Yes |
| | Category `WEAKENED`, realistic (40-75%) | 12/20 = 60% [39, 78]% | Yes |
| Reversed | `DIRECTIONAL_REVERSAL`, quiet | 20/20 | Yes |
| | `UNSTABLE`, realistic | 20/20 | Yes |
| | `DIRECTIONAL_REVERSAL`, realistic (under 10%) | 0/20 [0, 16]% | Yes (method failure) |
| Missing data | 95%-observed cells `UNSTABLE` | 20/20 | Yes |
| | 50% sampling and 0.50 deg `STABLE`; 1.00 deg `UNSTABLE` | 20/20 each | Yes |
| | Engine names spatial resolution, never missing data | 20/20 | Yes (misattribution) |

- **Reversed:** at realistic noise the estimated trend changed sign in 17 of 20 seeds, and none was called a reversal.
- **Missing data:** growing gaps removed about a third of the true trend. The 50% sampling and 0.50 deg checks still
  said `STABLE`, and the 1.00 deg change was blamed on grid size. Agreement between representations does not show
  that the data are unbiased. The check that exposed it is not one of OceanX's comparison dimensions.

### 5.5 Findings I did not predict

1. **The engine cannot finish an investigation that includes a typical subdomain** (5.1).
2. **False "significance loss" on identical data.** In 2 of 20 Case A seeds the comparator reported
   `SIGNIFICANCE_LOSS` for a series identical to the baseline. The baseline is judged by its bootstrap percentile
   interval (`stability/normalizer.py:387`), alternatives by 1.96 times a separately seeded bootstrap error (`:455`).
   The `STABLE` label was unaffected.
3. **Subdomain errors look too small,** as in the pilot (2.5). The true spread was 1.4 to 1.6 times the assumed
   error, and nominal 95% intervals held the truth in 15 or 16 of 20 seeds. With 20 seeds this is suggestive only.
4. **The interaction engine also gives shares to noise.** In Case C with single changes only, it reported
   `none_observed` yet still gave "spatial resolution" 67% of the weight on average.

### 5.6 Deviations from the registration

| # | Deviation | Effect |
|---|---|---|
| 1 | Nine open details were fixed in 3.1 before the first run. The important one is running two significance rules in Case B | Both are reported |
| 2 | The harness was smoke-tested on seed 5000, which is not a registered seed, and the Case C layout was checked without noise | None: no registered seed was used |
| 3 | After the first runs of A, B and C, the harness gained the Part 4 scenarios and a record of which modules were loaded | Case code unchanged; everything was rerun |
| 4 | Other agents were editing `oceanx/` during the first runs, so all cases were run again | None: the numbers are identical (5.7) |
| 5 | Part 4 was registered after I had seen Case A, but before seeing B or C | Stated in Part 4 |

No parameter, seed, expectation or pass rule was changed.

### 5.7 Reproducibility and code version

The saved output comes from run 4: commit `117fed8`, exported to a separate folder so that other agents' edits
could not reach it. There were no uncommitted changes to `oceanx/`.

| Run | Code | Loaded modules changed during the run |
|---|---|---|
| 1 | Shared working tree | Some `oceanx/` files changed during Case C, weakened and missing. The names were not recorded |
| 2 | Shared working tree | B: `investigation_contracts.py`, `investigation_engine.py`, `runner.py`. C and weakened: `validator.py`. Missing: `dimensions.py`, `protocol.py`, `generators/temporal.py`. Engine: `generators/temporal.py`. A and reversed: none |
| 3 | Export of `4155619` | None. Three files recorded the wrong commit because `HEAD` moved, so the harness now reads it once at the start |
| 4 | Export of `117fed8` | None |

**The numbers did not change between runs.** All 12,552 recorded values for the six cases are identical in all four
runs. The 78 engine values are identical in runs 2, 3 and 4; run 1 did not include the engine.

A partial check on the working tree at 00:46 on 2026-12-18 (`f3aca6f` plus uncommitted engine edits) also matched:
the engine run, including its failure, and the first four seeds of Cases A and C.

These results describe the code **before** the planned fix to the subdomain failure and the planned change to the
attribution wording. The failed engine run stays here as the registered result. Any rerun belongs in a new section.

### 5.8 What remains untested

Depth has no statistical comparison to test. None of these scenarios uses coastlines, spatially correlated noise or
the omitted semiannual cycle (2.2, item 1), so all are easier than the real data. Nothing here calibrates the
method, and calibration is CALIBRATION_ACCEPTED (unconditional rate 60/4000=1.500%).

**Status: COMPLETE for the registered cases. Case C fails; the Case A engine run fails on a production bug.**

## Part 6. Rerun after the subdomain fix (2026-12-18, by the lead)

All seven case files were run again with the same seeds on commit `6a4568c`, with no uncommitted engine changes.

**The Case A engine run now completes and meets its expectation.** The results above stay as the registered record: the first run failed, and this one followed a bug fix.

| Alternative | Result on `6a4568c` | Expected |
|---|---|---|
| Weekly, monthly | `INCONCLUSIVE` | `INCONCLUSIVE` |
| 0.50 degree, 1.00 degree, 50% sampling | `STABLE` | `STABLE` |
| Subdomain (failed before) | `STABLE`, change -0.00036 C/yr | `STABLE` |
| Whole investigation | `COMPLETED`, overall `INCONCLUSIVE` | Completes |

- **The numbers in the other six files are unchanged.** Only the recorded code version and the corrected attribution wording differ.
- **Case C still fails its pass rule.** The wording now says that combined changes were not tested, but the shares are calculated as before.
- The new engine result is `docs/evidence/synthetic_validation/rerun_2026-12-18/case_engine.json`.
- After this rerun, one sentence of the attribution text was corrected again, because it called every dimension below the margin even when one left out of the shares was not. No calculation changed.
