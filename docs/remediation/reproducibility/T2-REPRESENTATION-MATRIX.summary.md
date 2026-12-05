# T2-REPRESENTATION-MATRIX — Representation generation and regional/HAC pipeline

- **Validation status:** `PASSED`
- **Tier:** `tier_2_scientific_regression`
- **Data kind:** `synthetic`
- **Reproducibility class:** `REGENERATED_END_TO_END`
- **Seed:** `20260101`
- **Duration:** 1.555 s (budget 240.0 s)
- **Fingerprint:** `7aca8b682a8887bdf54a3668702429fdc0790a90775d336f9b0658f612e5298f`

**Hypothesis.** Representations preserve the regional trend within PROT where the estimand is unchanged.

**Expected behavior.** Baseline immutable; trends finite; coarsening/sampling within PROT.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `input_immutable` | PASS | `exact` | actual=True expected=True (exact) |
| `coarsened_trend_within_prot` | PASS | `statistical_acceptance_interval` | actual=0.000108979100076; acceptance interval [-0.01, 0.01] |
| `sampling_trend_within_prot` | PASS | `statistical_acceptance_interval` | actual=0.000553891498303; acceptance interval [-0.01, 0.01] |
| `coarsened_dims` | PASS | `exact` | actual=20 expected=20 (exact) |
| `sampling_retention` | PASS | `absolute` | actual=0.4996695307336418 expected=0.5 \|deviation\|=0.000330469266358 <= abs_tol=0.02 |
| `weekly_finite` | PASS | `present` | actual=0.07941303057811729 is present and finite |
| `weekly_se_positive` | PASS | `statistical_acceptance_interval` | actual=0.000700811327903; acceptance interval [1e-12, +inf] |
| `jjas_finite` | PASS | `present` | actual=0.07955547267821995 is present and finite |
| `subdomain_dims` | PASS | `exact` | actual=24 expected=24 (exact) |

