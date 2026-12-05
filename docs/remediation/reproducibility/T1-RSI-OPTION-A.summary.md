# T1-RSI-OPTION-A — RSI Option A arithmetic, coverage scaling, reversal cap, gaps

- **Validation status:** `PASSED`
- **Tier:** `tier_1_fast_regression`
- **Data kind:** `synthetic`
- **Reproducibility class:** `REGENERATED_COMPONENT`
- **Seed:** `None`
- **Duration:** 0.001 s (budget 30.0 s)
- **Fingerprint:** `225775783d6a6061ac0bdb0f089d2abb6b0cf573028edd121471e38c216be1d0`

**Hypothesis.** RSI = coverage-adjusted mean S_k, capped at 0.30 on directional reversal.

**Expected behavior.** Perfect stability 1.0; half coverage 0.5; reversal capped at 0.30; gaps unavailable.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `all_stable_final` | PASS | `absolute` | actual=1.0 expected=1.0 \|deviation\|=0 <= abs_tol=1e-12 |
| `all_stable_category` | PASS | `exact` | actual='Robustly Stable' expected='Robustly Stable' (exact) |
| `coverage_raw` | PASS | `absolute` | actual=1.0 expected=1.0 \|deviation\|=0 <= abs_tol=1e-12 |
| `coverage_ratio` | PASS | `absolute` | actual=0.5 expected=0.5 \|deviation\|=0 <= abs_tol=1e-12 |
| `coverage_final` | PASS | `absolute` | actual=0.5 expected=0.5 \|deviation\|=0 <= abs_tol=1e-12 |
| `reversal_cap_value` | PASS | `absolute` | actual=0.3 expected=0.3 \|deviation\|=0 <= abs_tol=1e-12 |
| `reversal_penalty_flag` | PASS | `exact` | actual=True expected=True (exact) |
| `empty_unavailable` | PASS | `exact` | actual='Unavailable' expected='Unavailable' (exact) |
| `single_score_arithmetic` | PASS | `absolute` | actual=0.8 expected=0.8 \|deviation\|=0 <= abs_tol=1e-12 |
| `dimension_temporal_present` | PASS | `present` | actual=1.0 is present and finite |
| `dimension_spatial_present` | PASS | `present` | actual=1.0 is present and finite |
| `dimension_sampling_present` | PASS | `present` | actual=1.0 is present and finite |

