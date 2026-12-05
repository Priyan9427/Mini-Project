# T1-PMBB-SEED-DETERMINISM — Paired moving block bootstrap seed determinism

- **Validation status:** `PASSED`
- **Tier:** `tier_1_fast_regression`
- **Data kind:** `synthetic`
- **Reproducibility class:** `REGENERATED_END_TO_END`
- **Seed:** `42`
- **Duration:** 0.133 s (budget 30.0 s)
- **Fingerprint:** `42fa8438410083e641f11b58d67277dad898791f35e68d9986d0d4bcf1e1a053`

**Hypothesis.** With a fixed seed and block length, PMBB output is bit-reproducible.

**Expected behavior.** Same seed -> identical delta and SE; different seed -> different draws.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `delta_exact_repeat` | PASS | `exact` | actual=True expected=True (exact) |
| `se_exact_repeat` | PASS | `exact` | actual=True expected=True (exact) |
| `method_identity` | PASS | `exact` | actual=True expected=True (exact) |
| `seed_changes_draws` | PASS | `exact` | actual=True expected=True (exact) |
| `se_positive` | PASS | `exact` | actual=True expected=True (exact) |

