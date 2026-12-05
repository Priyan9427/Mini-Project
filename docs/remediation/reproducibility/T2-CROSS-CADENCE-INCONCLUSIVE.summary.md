# T2-CROSS-CADENCE-INCONCLUSIVE — Cross-cadence inference stays INCONCLUSIVE

- **Validation status:** `PASSED`
- **Tier:** `tier_2_scientific_regression`
- **Data kind:** `synthetic`
- **Reproducibility class:** `REGENERATED_END_TO_END`
- **Seed:** `42`
- **Duration:** 0.111 s (budget 240.0 s)
- **Fingerprint:** `0d77201fa8b2f3312bec39176e743fe0a5f95b85d51541d6f5a50f79e6335ddc`

**Hypothesis.** Daily-vs-weekly comparisons route to the independent SE and remain INCONCLUSIVE.

**Expected behavior.** independent SE selected; INCONCLUSIVE status; 90% CI exceeds PROT.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `independent_se_selected` | PASS | `exact` | actual='independent' expected='independent' (exact) |
| `status_inconclusive` | PASS | `exact` | actual='INCONCLUSIVE' expected='INCONCLUSIVE' (exact) |
| `ci_breaches_upper` | PASS | `statistical_acceptance_interval` | actual=0.0224197978923; acceptance interval [0.01, +inf] |
| `ci_breaches_lower` | PASS | `statistical_acceptance_interval` | actual=-0.0223451261205; acceptance interval [-inf, -0.01] |
| `independent_se_positive` | PASS | `statistical_acceptance_interval` | actual=0.0136075706918; acceptance interval [1e-09, +inf] |

