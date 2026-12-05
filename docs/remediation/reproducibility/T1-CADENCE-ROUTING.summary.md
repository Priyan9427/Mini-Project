# T1-CADENCE-ROUTING — se_choice='auto' uncertainty routing

- **Validation status:** `PASSED`
- **Tier:** `tier_1_fast_regression`
- **Data kind:** `synthetic`
- **Reproducibility class:** `REGENERATED_COMPONENT`
- **Seed:** `None`
- **Duration:** 0.000 s (budget 30.0 s)
- **Fingerprint:** `8a8c314e76b51014ae72b32be3d37dd6bcb65d4779319e9ddf4311cdbd2814e2`

**Hypothesis.** Multi-scale comparisons use independent_se_diff; same-cadence use paired SE.

**Expected behavior.** Cross-cadence -> independent; same-cadence -> paired.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `cross_cadence_independent` | PASS | `exact` | actual='independent' expected='independent' (exact) |
| `same_cadence_paired` | PASS | `exact` | actual='paired' expected='paired' (exact) |
| `documented_phase72_gap` | PASS | `exact` | actual='paired' expected='paired' (exact) |

