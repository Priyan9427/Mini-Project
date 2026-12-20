# Synthetic Benchmark Design
**Source:** docs/evidence/benchmark_results.json (Phase 7.2)
**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE

## Configuration

| Parameter | Value |
|---|---|
| Total scenarios | 14 |
| Replications per scenario | 100 |
| Total evaluations | 1400 |
| PROT threshold | ±0.010 °C/yr |
| Primary HAC bandwidth | 8 lags (default) |
| Bootstrap B for benchmark | 200 MBB (from fig5_benchmark.py script title: "B=200 MBB") |

**Bootstrap B distinction:**
- Benchmark: B=200 (stated in script title)
- Calibration holdout: B=4999 (stated in calibration_holdout_results.json frozen_method_config)
- API/function default: requires checking source code
- These must NOT be merged into a single reported number.

## Scenarios (14 total)

**CANONICAL scenarios (10): 100 replications each**

| ID | Ground Truth | Description |
|---|---|---|
| SCEN_01 | STABLE | True Δ=0.001 °C/yr, homogeneous |
| SCEN_02 | UNSTABLE | Δ=-0.025 °C/yr, spatial coarsening |
| SCEN_03 | UNSTABLE | Δ=+0.025 °C/yr, temporal aggregation |
| SCEN_04 | REVERSAL | Δ=-0.050 °C/yr, direction flip |
| SCEN_05 | UNSTABLE | Δ=-0.018 °C/yr, sampling density |
| SCEN_06 | UNSTABLE | Δ=+0.022 °C/yr, observation subset |
| SCEN_07 | UNSTABLE | Δ=+0.020 °C/yr, source calibration drift |
| SCEN_08 | INCONCLUSIVE | Δ=0.003 °C/yr, masked by noise |
| SCEN_09 | STABLE | Δ=0.002 °C/yr, 30% cloud dropout |
| SCEN_10 | STABLE | Δ=0.001 °C/yr, 1.0° spatial coarsening |

**EDGE_CASE scenarios (4): 100 replications each**

| ID | Ground Truth | Description |
|---|---|---|
| EDGE_01 | BOUNDARY_STABLE | Δ=+0.009 °C/yr (just inside PROT) |
| EDGE_02 | BOUNDARY_UNSTABLE | Δ=+0.010 °C/yr (exactly on PROT boundary) |
| EDGE_03 | STABLE | Student-t(4) heavy-tailed noise |
| EDGE_04 | STABLE | Near-zero baseline, anti-reversal protection |

## Key Results

- Decided accuracy: 97.34% (1172/1204)
- False-stable rate: 0.458% (3/655, correct denominator)
- Inconclusive rate: 14.0% (196/1400)
- Naive t-test detected 0 unstable scenarios (naive_diff_significant_rate=0.0 across all canonical scenarios)

## Attribution Result

- 1400/1400 correct (100%) — but this includes joint-effect scenarios where attribution fails
- In Scenario with joint effects (Case C): attribution assigns 100% responsibility to ONE dimension when TWO contributed — OceanX cannot decompose joint effects
