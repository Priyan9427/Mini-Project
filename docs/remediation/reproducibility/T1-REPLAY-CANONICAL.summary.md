# T1-REPLAY-CANONICAL — Canonical replay determinism and non-finite rejection

- **Validation status:** `PASSED`
- **Tier:** `tier_1_fast_regression`
- **Data kind:** `synthetic`
- **Reproducibility class:** `REGENERATED_COMPONENT`
- **Seed:** `None`
- **Duration:** 0.000 s (budget 30.0 s)
- **Fingerprint:** `6347a74142afba2b3ed76534d3ca0cc1d6bc3637f206ad1db940f411f7e85304`

**Hypothesis.** RFC 8785 canonicalization is key-order invariant and rejects NaN.

**Expected behavior.** Equal hashes for reordered keys; -0.0 normalized; NaN rejected.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `key_order_invariant` | PASS | `exact` | actual=True expected=True (exact) |
| `negative_zero_normalized` | PASS | `exact` | actual=True expected=True (exact) |
| `nan_rejected` | PASS | `exact` | actual=True expected=True (exact) |

