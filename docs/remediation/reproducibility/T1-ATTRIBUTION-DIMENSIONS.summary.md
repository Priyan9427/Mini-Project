# T1-ATTRIBUTION-DIMENSIONS — Representation dimension attribution mapping

- **Validation status:** `PASSED`
- **Tier:** `tier_1_fast_regression`
- **Data kind:** `synthetic`
- **Reproducibility class:** `REGENERATED_COMPONENT`
- **Seed:** `None`
- **Duration:** 0.000 s (budget 30.0 s)
- **Fingerprint:** `7e9af9b17516f02b0c1b0eaf01e4b183b82b714462d45a7dcc327a0b92a2bfae`

**Hypothesis.** Attribution maps each representation to its true changed dimension.

**Expected behavior.** No dimension is silently reclassified as sampling density.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `repl1_temporal` | PASS | `exact` | actual='temporal_resolution' expected='temporal_resolution' (exact) |
| `repl2_temporal` | PASS | `exact` | actual='temporal_resolution' expected='temporal_resolution' (exact) |
| `repl3_spatial` | PASS | `exact` | actual='spatial_resolution' expected='spatial_resolution' (exact) |
| `repl4_spatial` | PASS | `exact` | actual='spatial_resolution' expected='spatial_resolution' (exact) |
| `depth_regime` | PASS | `exact` | actual='depth_regime' expected='depth_regime' (exact) |
| `sampling_density` | PASS | `exact` | actual='sampling_density' expected='sampling_density' (exact) |
| `temporal_window` | PASS | `exact` | actual='temporal_window' expected='temporal_window' (exact) |
| `spatial_subdomain` | PASS | `exact` | actual='spatial_subdomain' expected='spatial_subdomain' (exact) |
| `source_composition` | PASS | `exact` | actual='source_composition' expected='source_composition' (exact) |

