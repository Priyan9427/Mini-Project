# T1-STABILITY-PRECEDENCE — Finding stability four-tier precedence and INVALID handling

- **Validation status:** `PASSED`
- **Tier:** `tier_1_fast_regression`
- **Data kind:** `synthetic`
- **Reproducibility class:** `REGENERATED_COMPONENT`
- **Seed:** `None`
- **Duration:** 0.001 s (budget 30.0 s)
- **Fingerprint:** `5a2c64b0bd12faab0f532b51d520ef346c5160da6abf6e3439f53f13479ae7be`

**Hypothesis.** The classifier returns the correct tier for controlled effect sizes and SEs.

**Expected behavior.** One case per status, plus INVALID for a non-finite SE.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `stable_case` | PASS | `exact` | actual='STABLE' expected='STABLE' (exact) |
| `unstable_case` | PASS | `exact` | actual='UNSTABLE' expected='UNSTABLE' (exact) |
| `inconclusive_case` | PASS | `exact` | actual='INCONCLUSIVE' expected='INCONCLUSIVE' (exact) |
| `inconclusive_ci_breaches_corridor` | PASS | `statistical_acceptance_interval` | actual=-0.0132242681348; acceptance interval [-inf, -0.01] |
| `reversal_case` | PASS | `exact` | actual='DIRECTIONAL_REVERSAL' expected='DIRECTIONAL_REVERSAL' (exact) |
| `invalid_non_finite` | PASS | `exact` | actual='INVALID' expected='INVALID' (exact) |

