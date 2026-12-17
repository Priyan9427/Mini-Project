# Synthetic Validation Report

Owner: Agent 6 (scientific methodology). Cases A, B and C have **not been run**.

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
