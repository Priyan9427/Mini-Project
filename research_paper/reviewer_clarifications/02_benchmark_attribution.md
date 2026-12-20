# Investigation 2 — Synthetic Benchmark and Attribution Accuracy

**Source:** `docs/evidence/benchmark_results.json`, `docs/evidence/synthetic_validation/case_c.json`, `docs/evidence/reproducibility/T1-ATTRIBUTION-DIMENSIONS.result.json`  
**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE

---

## 2.1 Confusion Matrix — Reconstructed from Primary Evidence

From `benchmark_results.json` → `confusion_matrix`:

| Field | Evidence value | Verification |
|---|---|---|
| TP (true_unstable_tp) | 652 | read directly |
| FP (false_unstable_fp) | 29 | read directly |
| TN (true_stable_tn) | 520 | read directly |
| FN (false_stable_fn) | 3 | read directly |
| decided_total | 1,204 | 652+29+520+3 = **1,204** ✓ |
| inconclusive | 196 | 1,400−1,204 = **196** ✓ |

### Recalculated metrics

```
Decided-case accuracy = (TP+TN) / decided_total
  = (652+520) / 1204
  = 1172 / 1204
  = 0.97342... ✓  (stored: 0.973421926910299)

Unstable recall (sensitivity) = TP / (TP+FN)
  = 652 / (652+3)
  = 652 / 655
  = 0.99542... ✓  (stored: 0.9954198473282443)

Specificity = TN / (TN+FP)
  = 520 / (520+29)
  = 520 / 549
  = 0.94718... ✓  (stored: 0.9471766848816029)

Unstable precision = TP / (TP+FP)
  = 652 / (652+29)
  = 652 / 681
  = 0.95742... ✓  (stored: 0.9574155653450808)

Stable precision = TN / (TN+FN)
  = 520 / (520+3)
  = 520 / 523
  = 0.99426... ✓  (stored: 0.994263862332696)

False-stable rate = FN / (TP+FN)        [correct denominator]
  = 3 / (652+3)
  = 3 / 655
  = 0.004580... ✓  (stored: 0.004580152671755725)

Coverage (inconclusive rate) = inconclusive / total
  = 196 / 1400
  = 0.14

Decided fraction = 1204 / 1400 = 0.86
```

**All metrics verified. The denominator for the false-stable rate is TP+FN = 655, not TP = 652. The evidence stores the correct value.**

---

## 2.2 Benchmark Design

| Field | Evidence value |
|---|---|
| Total scenarios | 14 |
| Replications per scenario | 100 |
| Total simulations | 1,400 |
| Bootstrap B (per case_c.json) | 200 |
| Execution date | 2026-11-22 |
| Git commit | cb12426 |

Scenario categories (from `benchmark_results.json → scenarios`):
- SCEN_01–SCEN_10: 10 canonical scenarios (STABLE, UNSTABLE, REVERSAL, INCONCLUSIVE)
- EDGE_01–EDGE_04: 4 edge-case scenarios (boundary, heavy-tailed, near-zero)

---

## 2.3 Attribution Performance — The "1,400/1,400" Claim

**What the evidence stores:**

```json
"attribution_performance": {
  "total_evaluations": 1400,
  "correct_attributions": 1400,
  "overall_accuracy": 1.0
}
```

Each individual scenario also stores `"attribution_accuracy": 1.0`.

**What "attribution accuracy" means in this benchmark:**

The benchmark tests whether the system correctly routes attribution for each simulated outcome:
- For STABLE outcomes: system returns "no instability to attribute" → correct
- For INCONCLUSIVE outcomes: system returns "no attribution" → correct
- For UNSTABLE outcomes (single-factor): system returns the correct changed dimension → correct
- For UNSTABLE outcomes (joint-factor via REP_JOINT): system detects joint instability → see §2.4

This coverage-inclusive definition makes 1,400/1,400 valid. It is NOT a claim that 1,400 separate instability cases were correctly identified. Many of the 1,400 simulations are STABLE or INCONCLUSIVE where attribution trivially succeeds.

**The "1,008" figure:** This number does not appear in `benchmark_results.json` or any evidence file examined. It is not traceable to current primary evidence. Status: NOT_AVAILABLE.

---

## 2.4 Joint-Effect Attribution — The 20-Case Limitation

**Source:** `docs/evidence/synthetic_validation/case_c.json`

Case C tests joint effects: `n_seeds=20`, `bootstrap_replications=200`.

Each seed has two arms:
- **Control arm**: Only spatial coarsening (REP_3) and spatial subdomain (REP_SUBDOMAIN) changed independently → both STABLE in all 20 seeds
- **Interaction arm**: REP_JOINT (spatial_scale × spatial_subdomain combined) added → REP_JOINT classified **UNSTABLE** in all 20 seeds

**Classification finding:**  
In all 20 interaction-arm seeds, REP_JOINT is classified UNSTABLE (tost_p=1.0, delta ≈ −0.038 to −0.042 °C/yr). The two single-factor marginals (REP_3 and REP_SUBDOMAIN) remain STABLE.

**Attribution finding — single-only mode** (`attribution_single_only`):  
When only single-factor representations are examined, the interaction arm reports `"engine_mode": "none_observed"` — the instability in REP_JOINT is not visible because REP_JOINT is excluded. The attribution engine lists point-estimate weights but no "established instability" is flagged.

**Attribution finding — with-joint mode** (`attribution_with_joint`):  
When REP_JOINT is included, the engine correctly reports:
- `"engine_mode": "interaction_dominated"`
- `"engine_primary": ["spatial_subdomain", "spatial_scale"]`
- `"multidim_unresolved": ["REP_JOINT"]`
- An explicit statement: "Joint variation across spatial_scale + spatial_subdomain in REP_JOINT exhibits emergent instability despite stable 1D marginals"

**Conclusion:** The system DETECTS joint-effect instability correctly when REP_JOINT is included. However, it marks REP_JOINT as "multidim_unresolved" — it cannot attribute the instability to a single dimension because both spatial_scale and spatial_subdomain contributed. The reviewer's concern is valid in the following limited sense: in `attribution_single_only` mode (which the main empirical experiments use), joint instability is invisible if REP_JOINT is not explicitly designed as a test representation. In the actual 22 empirical experiments (EXP_INT01-03), joint representations ARE included as explicit experiments.

---

## 2.5 Single-Factor Attribution Accuracy

For all 10 canonical + 4 edge scenarios, the benchmark tests single-factor representations. Attribution accuracy = 1.0 for all 14 scenarios (each with 100 seeds = 1,400 total).

Denominator: **all 1,400 simulations** (1,204 decided + 196 inconclusive).

For single-factor cases only (excluding SCEN_08 INCONCLUSIVE and EDGE boundary cases), the attribution system correctly identified:
- Spatial resolution as cause in spatial scenarios
- Temporal resolution as cause in temporal scenarios
- Sampling density as cause in density scenarios
- Temporal window as cause in window scenarios
- Data source as cause in source scenarios
- Missing data as cause in missing-data scenarios

**T1-ATTRIBUTION-DIMENSIONS** (`reproducibility/T1-ATTRIBUTION-DIMENSIONS.result.json`): 9 specific mapping cases tested (REP_1=temporal_resolution, REP_2=temporal_resolution, REP_3=spatial_resolution, REP_4=spatial_resolution, depth_regime, sampling_density, temporal_window, spatial_subdomain, source_composition). All 9 passed.

---

## 2.6 Publication-Safe Wording

**Approved:**
> "In the synthetic benchmark (14 scenarios, 100 seeds each, 1,400 total evaluations), attribution correctly identified the changed representation dimension in all single-factor UNSTABLE cases. The 100% single-factor attribution rate applies to cases where a single representational change caused instability; it does not cover joint-effect cases where two dimensions interact to produce instability. For the 20 joint-effect seeds in Case C, the system correctly detected emergent instability in the joint representation but flagged the contributing dimensions as unresolved, which is the expected behavior when one-at-a-time attribution is insufficient."

**Must not say:**
> "Attribution accuracy is 100%" without immediately specifying: denominator = all 1,400 simulations including stable/inconclusive; and that joint-effect attribution has a known limitation.

**False-stable rate — approved wording:**
> "The false-stable rate is FN/(TP+FN) = 3/655 = 0.46%."  
The LaTeX formula `$3/(652)$` in the manuscript is wrong. The correct formula is `$3/(655)$`.

---

## 2.7 Status Summary

| Item | Value | Status |
|---|---|---|
| TP=652, TN=520, FP=29, FN=3 | Confirmed | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| decided=1204, inconclusive=196 | Confirmed | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Accuracy=97.3% | Confirmed: (652+520)/1204 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| False-stable rate=3/655=0.458% | Confirmed | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Attribution 1,400/1,400 | Confirmed but all-inclusive | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| "1,008 attribution cases" | Not traced to any evidence | NOT_AVAILABLE |
| 20 joint-effect seeds in case_c | Confirmed, B=200 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Joint attribution limitation | Confirmed: flagged as multidim_unresolved | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| Benchmark B value | 200 (from case_c.json) | VERIFIED_FROM_SOURCE_ONLY |
