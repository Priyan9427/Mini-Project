# T2-PHASE7.4-DECISION-REGEN — Phase 7.4 inference decision regeneration

- **Validation status:** `PASSED`
- **Tier:** `tier_2_scientific_regression`
- **Data kind:** `hybrid`
- **Reproducibility class:** `REGENERATED_COMPONENT`
- **Seed:** `None`
- **Duration:** 0.004 s (budget 240.0 s)
- **Fingerprint:** `3394a1208e6f1f7d20001c7c8aacba8ff374e4bbcb5269548210981f9280a1be`

**Hypothesis.** Committed Phase 7.4 decisions are exactly reproducible from stored effect sizes.

**Expected behavior.** Zero status mismatches; synthetic provenance is surfaced, not hidden.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `all_stress_tests_recomputed` | PASS | `exact` | actual=10 expected=10 (exact) |
| `zero_status_mismatch` | PASS | `exact` | actual=0 expected=0 (exact) |
| `ci_deviation_bounded` | PASS | `absolute` | actual=0.0 expected=0.0 \|deviation\|=0 <= abs_tol=1e-09 |
| `p_deviation_bounded` | PASS | `absolute` | actual=0.0 expected=0.0 \|deviation\|=0 <= abs_tol=1e-09 |

