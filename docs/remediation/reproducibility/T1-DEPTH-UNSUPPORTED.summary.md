# T1-DEPTH-UNSUPPORTED — Explicit refusal of depth synthesis from surface-only OISST

- **Validation status:** `PASSED`
- **Tier:** `tier_1_fast_regression`
- **Data kind:** `real`
- **Reproducibility class:** `REGENERATED_COMPONENT`
- **Seed:** `None`
- **Duration:** 0.000 s (budget 30.0 s)
- **Fingerprint:** `53db8daf847f272fb5d286ba16ca53424c3d598cae1d45bd069972c7996720b5`

**Hypothesis.** DepthRepresentationGenerator refuses to manufacture depth from satellite skin SST.

**Expected behavior.** ValueError with a clear scientific refusal message.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `refused` | PASS | `exact` | actual=True expected=True (exact) |
| `message_names_fabrication` | PASS | `contains` | actual="Cannot manufacture depth-resolved observations from surface-only satellite dataset 'noaa_oisst_v21_bob' (~0.2 m OISST SST)." must contain 'Cannot manufacture depth-resolved observations' |

