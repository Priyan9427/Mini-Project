# T2-PHASE7.3-DECISION-REGEN — Phase 7.3 inference decision regeneration

- **Validation status:** `PASSED`
- **Tier:** `tier_2_scientific_regression`
- **Data kind:** `real`
- **Reproducibility class:** `REGENERATED_COMPONENT`
- **Seed:** `None`
- **Duration:** 0.014 s (budget 240.0 s)
- **Fingerprint:** `9689f815342229f6d6bb0909876a3c2fe2f46933700e4417f6a3f2e5c7d8681a`

**Hypothesis.** Committed Phase 7.3 decisions are exactly reproducible from stored effect sizes.

**Expected behavior.** Zero status mismatches and negligible CI/p-value deviation.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `all_experiments_available` | PASS | `exact` | actual=22 expected=22 (exact) |
| `all_finite_experiments_recomputed` | PASS | `exact` | actual=21 expected=21 (exact) |
| `non_finite_excluded_honestly` | PASS | `exact` | actual=1 expected=1 (exact) |
| `zero_status_mismatch` | PASS | `exact` | actual=0 expected=0 (exact) |
| `ci_deviation_bounded` | PASS | `absolute` | actual=0.0 expected=0.0 \|deviation\|=0 <= abs_tol=1e-09 |
| `p_deviation_bounded` | PASS | `absolute` | actual=0.0 expected=0.0 \|deviation\|=0 <= abs_tol=1e-09 |

