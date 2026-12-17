# Seven-Dimension Representation Evidence Package

Deterministic genuine-observational evidence package for OceanX's seven canonical representation dimensions.

## Scope and Data

- Baseline: genuine NOAA OISST v2.1 daily SST, Bay of Bengal (5-15N, 80-90E), 2021-01-01..2025-12-31 (1,826 days), surface-only (~0.2 m).
- In-situ: genuine ARGO profile observations (Jan 2024, 8,152 QC-accepted observations) and genuine RAMA/BOBOA files.
- Important source dependency: NOAA OISST v2.1 bias correction incorporates in-situ observations including ARGO; ARGO-OISST agreement is not independent source validation.
- No synthetic observations, no OISST-derived subsurface temperatures, no silent interpolation/zero-fill, and no relaxed thresholds.

## Seven-Dimension Status Matrix

| Dimension | Capability | Scope | Implementation | Execution | Genuine evidence | Reproducibility | Statistical inference blocked |
|---|---|---|---|---|---|---|---|
| `spatial_resolution` | IMPLEMENTED_AND_EXECUTABLE | end_to_end_statistical_inference_and_descriptive_execution | YES | YES | YES | YES | NO |
| `temporal_resolution` | IMPLEMENTED_AND_EXECUTABLE | end_to_end_statistical_inference_and_descriptive_execution | YES | YES | YES | YES | NO |
| `sampling_density` | IMPLEMENTED_AND_EXECUTABLE | end_to_end_statistical_inference_and_descriptive_execution | YES | YES | YES | YES | NO |
| `temporal_window` | IMPLEMENTED_AND_EXECUTABLE | end_to_end_statistical_inference_and_descriptive_execution | YES | YES | YES | YES | NO |
| `spatial_subdomain` | IMPLEMENTED_AND_EXECUTABLE | end_to_end_statistical_inference_and_descriptive_execution | YES | YES | YES | YES | NO |
| `depth_regime` | PARTIALLY_IMPLEMENTED | descriptive_ingestion_qc_validation_and_blocked_statistical_inference | YES | YES | YES | YES | YES |
| `source_composition` | SCHEMA_ONLY | descriptive_ingestion_qc_validation_and_blocked_statistical_inference | NO | NO | YES | YES | YES |

## Key Verified Results

- Baseline config: `evcfg_89d9be73e9ffeba4` (config hash `89d9be73e9ffeba4752504923fb901589b91e79ee8e4df14e0901d6f0eb79744`).
- Baseline HAC trend: 0.080738 °C/year (HAC SE 0.025396, p=0.00150206 at the default bandwidth only; p rises to 0.064 at 30 days and a semiannual cycle lowers the trend, see docs/evidence/trend_robustness); PROT = ±0.010 °C/year preserved.
- Capability counts: 5 IMPLEMENTED_AND_EXECUTABLE, 1 PARTIALLY_IMPLEMENTED, 1 SCHEMA_ONLY, 0 UNSUPPORTED.
- Calibration gate preserved: `CALIBRATION_NOT_ACCEPTED`; operational governance remains `INCONCLUSIVE`; scientifically validated count remains 0.
- ARGO Jan 2024 observed span: 30.418 days (23 unique dates, 8.328% of annual cycle) — statistical trend/stability inference blocked.
- Explicit seven-bin ARGO accounting: 8,141 binned accepted observations; 11 accepted observations deeper than 2000 m disclosed outside explicit bins.
- Descriptive multisource deterministic payload SHA-256: `0196203173e3e5a4e189137a1ebfc1c1d5ee13439f4cea3423b7e743617a5d2c`. It differs from the committed payload (`c70948b5dedba71aee49ab377597e56807d52c9d1b10b372aa440a5027e09fb3`) only by an added ARGO pressure-QC note.

## Files

- `implementation_matrix.json` — seven-dimension implementation/execution/evidence/reproducibility/blocker matrix.
- `experiment_manifest.json` — configs, analysis parameters, seeds, input data, software environment.
- `results.json` — baseline, accepted representations, paired comparisons, attribution, RSI, depth and source-composition evidence.
- `reproducibility_report.json` — deterministic serialization rules, exclusions, seeds, input digests, replay method.
- `failure_exclusion_report.json` — rejected probes, guard exceptions, exclusions, stale-text disclosures, blocked experiments.
- `integrity_checksums.json` — per-file SHA-256 and deterministic input digests with bundle digest.

## Replay

```
.venv/Scripts/python.exe scripts/execute_seven_dimension_representation_evidence.py --output-dir docs/evidence/seven_dimension_representation_evidence
```

All JSON is deterministic (UTF-8, LF, sorted keys, no wall-clock/random fields; genuine observation timestamps preserved).
