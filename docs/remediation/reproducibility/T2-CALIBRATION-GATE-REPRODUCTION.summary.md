# T2-CALIBRATION-GATE-REPRODUCTION — Type I calibration gate reproduction (MA(1) theta=+0.40)

- **Validation status:** `PASSED`
- **Tier:** `tier_2_scientific_regression`
- **Data kind:** `synthetic`
- **Reproducibility class:** `REGENERATED_COMPONENT`
- **Seed:** `20261125`
- **Duration:** 0.446 s (budget 60.0 s)
- **Fingerprint:** `f1ea0ef7b02e954f1cbe22d251eb346933497e0811f1110828f728645b4ce209`

**Hypothesis.** The documented 60/3982 = 1.5068% result reproduces and exceeds the 1.5% ceiling.

**Expected behavior.** Gate reproduces as FAIL; the harness must not accept it.

## Criteria

| Criterion | Result | Tolerance | Observed |
|---|---|---|---|
| `evaluated_count` | PASS | `exact` | actual=3982 expected=3982 (exact) |
| `rejected_count` | PASS | `exact` | actual=60 expected=60 (exact) |
| `observed_rate` | PASS | `absolute` | actual=0.015067805123053743 expected=0.015067805123053743 \|deviation\|=0 <= abs_tol=1e-12 |
| `wilson_ci_reproduced` | PASS | `monte_carlo_confidence_interval` | reference=0.0151; regenerated interval=[0.0117244485197, 0.019345893866] |
| `gate_decision_fail` | PASS | `exact` | actual='FAIL' expected='FAIL' (exact) |
| `ceiling_exceeded` | PASS | `exact` | actual=True expected=True (exact) |
| `frozen_master_seed` | PASS | `exact` | actual=20261125 expected=20261125 (exact) |
| `trial_seed_sequence_start` | PASS | `exact` | actual=21061125 expected=21061125 (exact) |

