# T1-TOST-BOUNDARY-MATRIX — Schuirmann TOST corridor boundary behavior

- **Validation status:** `PASSED`
- **Tier:** `tier_1_fast_regression`
- **Data kind:** `synthetic`
- **Reproducibility class:** `REGENERATED_COMPONENT`
- **Seed:** `None`
- **Duration:** 0.002 s (budget 30.0 s)
- **Fingerprint:** `b31ce826fd3b3a2c23c40193e316f7ba409a32a318976ebc4eb5060939e6ecab`

**Hypothesis.** TOST declares equivalence exactly when the 90% interval lies inside [-PROT, +PROT].

**Expected behavior.** Inside case equivalent; boundary and outside cases not equivalent.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `inside_is_equivalent` | PASS | `exact` | actual=True expected=True (exact) |
| `inside_ci_inside_corridor_upper` | PASS | `statistical_acceptance_interval` | actual=0.0032897072539; acceptance interval [-inf, 0.01] |
| `inside_ci_inside_corridor_lower` | PASS | `statistical_acceptance_interval` | actual=-0.0032897072539; acceptance interval [-0.01, +inf] |
| `near_positive_not_equivalent` | PASS | `exact` | actual=False expected=False (exact) |
| `near_positive_ci_breaches_upper` | PASS | `statistical_acceptance_interval` | actual=0.0155794145078; acceptance interval [0.01, +inf] |
| `near_negative_not_equivalent` | PASS | `exact` | actual=False expected=False (exact) |
| `near_negative_ci_breaches_lower` | PASS | `statistical_acceptance_interval` | actual=-0.0155794145078; acceptance interval [-inf, -0.01] |
| `outside_positive_not_equivalent` | PASS | `exact` | actual=False expected=False (exact) |
| `outside_positive_ci_outside` | PASS | `statistical_acceptance_interval` | actual=0.0167102927461; acceptance interval [0.01, +inf] |
| `outside_negative_not_equivalent` | PASS | `exact` | actual=False expected=False (exact) |
| `outside_negative_ci_outside` | PASS | `statistical_acceptance_interval` | actual=-0.0167102927461; acceptance interval [-inf, -0.01] |
| `tost_ci_duality_consistent` | PASS | `exact` | actual=True expected=True (exact) |

