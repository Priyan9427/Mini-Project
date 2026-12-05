# 05 — EXPERIMENTAL RESULTS PACKAGE

**OceanX V2 — Representation-Aware Stability Analysis of Multisource Ocean Evidence**
**Document ID:** `SUB-05-RESULTS`
**Version:** 1.0.0
**Date:** 2026-12-02
**Scope:** Every experimental result available for the submission, with units, sample sizes, provenance and status.

---

## 0. Rules for this document

1. Every table is labelled **[REAL]**, **[SYNTHETIC]** or **[REPORTED-ONLY]**.
2. Every value carries the evidence tier from `08_CLAIMS_TO_EVIDENCE_MATRIX.md`.
3. Failed, inconclusive and unsupported results are included, not omitted.
4. Derived quantities are marked *derived* with the arithmetic shown.
5. No result has been re-executed for this package. All values are transcribed from project artifacts.

| Label | Meaning |
|---|---|
| **[REAL]** | Produced from NOAA OISST / ARGO / RAMA observations |
| **[SYNTHETIC]** | Produced from a generator with constructed ground truth |
| **[REPORTED-ONLY]** | A measurement reported by a project document but with no retained artifact inspected here |
| *derived* | Arithmetic from reported components, shown in a footnote |

---

## 1. Dataset inventory

### 1.1 Primary **[REAL]**

| Attribute | Value | Unit | Evidence |
|---|---|---:|---|
| Product | NOAA OISST v2.1 AVHRR-only | — | `REPORTED` |
| Variable | Bulk sea surface temperature at ~0.2 m | °C | `REPORTED` |
| Native grid | 0.25 × 0.25 | degrees | `REPORTED` |
| Study domain | 5.0–15.0 N, 80.0–90.0 E | degrees | `REPORTED` |
| Grid shape | 40 × 40 = 1,600 | cells | `REPORTED` |
| Ocean cells | 1,517 (94.8125%) | cells | `REPORTED` |
| Land cells | 83 (5.1875%) | cells | `REPORTED` |
| Effective ocean area | 1,152,651.66 | km² | `REPORTED` |
| Earth radius used | 6,371.007181 | km | `REPORTED` |
| Period | 2021-01-01 → 2025-12-31 | date | `REPORTED` |
| Days | 1,826 | days | `REPORTED` |
| Files | 1,826 / 1,826 (100%) | files | `REPORTED` |
| Archive size | 104.45 | MB | `REPORTED` |
| Manifest | `cache_manifest.json`, 1,257,234 bytes | bytes | `REPORTED` |
| Checksum mismatches | 0 | count | `REPORTED` |

### 1.2 In-situ **[REAL]**

| Attribute | ARGO | RAMA/BOBOA (in-domain) | RAMA (out-of-domain) |
|---|---|---|---|
| Source ID | `argo_b12b502e0dbd` | `rama_d8316ed2aa34` | `rama_492a38ce44cd` |
| Files on disk | 3 | 1 | 1 |
| Period | Jan 2024 | Jan–Apr 2021 | Jan 2024 |
| Spatial extent | 5–15 N, 80–90 E | Bay of Bengal | 8.0 S, 65.0 E |
| Platforms | 18 floats, 57 profiles | moored buoy | moored buoy |
| Raw values | 8,159 | 735 records | 1,141 records |
| Accepted values | 8,152 | **1** | not used |
| Depth coverage | 0–5 m and 50–200 m slices | mixed | 16 depths |
| Usability | Descriptive only | **Unusable** | **Not comparable** |

### 1.3 Synthetic **[SYNTHETIC]**

| Attribute | Value |
|---|---|
| Scenarios | 14 (10 canonical + 4 boundary) |
| Replications per scenario | 100 |
| Total runs | 1,400 |
| Ground truth | Constructed (`Δβ` set by generator) |
| Seeds | `20260101`, `20261125` (harness-dependent) |
| `PROT` levels evaluated | 0.005, 0.010, 0.015 °C/yr |

---

## 2. Representation coverage **[REAL]**

| Representation | Cadence | Spatial grid | Ocean cells | N | Coverage of baseline N | Status |
|---|---|---|---:|---:|---:|---|
| `REP_0` | daily | 0.25° | 1,517 | 1,826 | 100% | baseline |
| `REP_1` | weekly (`W-MON`) | 0.25° | 1,517 | 262 | 14.35% | executed |
| `REP_2` | monthly (`MS`) | 0.25° | 1,517 | 60 | 3.29% | executed |
| `REP_3` | daily | 0.50° | 383 | 1,826 | 100% | executed |
| `REP_4` | daily | 1.00° | 96 | 1,826 | 100% | executed |

*derived:* coverage percentages = N / 1,826.

### 2.1 Dimension coverage of the whole study

| Canonical dimension | Experiments executed | Executable in product pipeline | Coverage statement |
|---|---|---|---|
| Spatial Resolution | `REP_3`, `REP_4` | Yes | **Fully covered** (2 levels) |
| Temporal Resolution | `REP_1`, `REP_2` | Yes | **Fully covered** (2 levels) |
| Sampling Density | sampling + missingness runs | Yes | Covered (Phase 7.3) |
| Temporal Window | 3 windows | Partial | Covered by bespoke harness |
| Spatial Subdomain | shelf, deep basin | **Yes** (API e2e test present) | Headline study used a bespoke harness; product path has an end-to-end API test |
| Depth Regime | 1 attempt | **No** (unsupported) | **Not covered** — refused |
| Source Composition | 1 attempt | **No** (schema-only) | **Not covered** — descriptive only |

**Coverage verdict (headline study): 3 of 7 dimensions are covered end-to-end; 2 are covered only by a non-product harness; 2 are not covered at all.** The product pipeline additionally supports `spatial_subdomain` through an end-to-end API test (`tests/orchestration/test_spatial_subdomain_e2e.py`); the test was not re-run in this audit.

---

## 3. Real-data results

### 3.1 Baseline **[REAL]**

| Quantity | Symbol | Value | Unit | 95% CI |
|---|---|---:|---|---|
| Linear trend | β̂₁ | **+0.080738** | °C/yr | [+0.030929, +0.130548] |
| HAC standard error | SE | 0.025396 | °C/yr | — |
| t statistic | t | 3.1791 | — | — |
| p value | p | 0.001502 | — | — |
| Annual amplitude | A | 0.720764 | °C | — |
| Annual phase | θ | 2.8356 | rad | — |
| Peak day of year | — | 166 | day | — |
| Coefficient of determination | R² | 0.4406 | — | — |
| Residual RMSE | — | 0.5832 | °C | — |
| Sample size | N | 1,826 | days | — |
| Cumulative change | — | ≈ +0.404 | °C / 5 yr | — |

*derived:* `0.080738 × 5 = 0.40369 °C`.

**Status:** `EMPIRICALLY_DEMONSTRATED`, conditional on the pre-fix caveat (§11.2).

### 3.2 Representation estimates **[REAL]**

| Representation | Trend (°C/yr) | HAC SE | p vs 0 | Δ vs `REP_0` | Δ as % of baseline |
|---|---:|---:|---:|---:|---:|
| `REP_0` | +0.080738 | 0.025396 | 0.001502 | — | — |
| `REP_1` | +0.079442 | 0.045229 | 0.080200 | −0.001296 | −1.61% |
| `REP_2` | +0.081818 | 0.052714 | 0.126271 | +0.001080 | +1.34% |
| `REP_3` | +0.080704 | 0.025391 | 0.001505 | −0.000034 | −0.04% |
| `REP_4` | +0.080748 | 0.025404 | 0.001505 | +0.000010 | +0.01% |

**Range of estimates:** 0.079442 → 0.081818, width **0.002376 °C/yr**, i.e. **23.8% of `PROT`**.

> **Statistical note.** `REP_1` and `REP_2` are individually **non-significant against zero** (p = 0.080, 0.126). This is not a contradiction with the baseline: temporal averaging reduces N and changes the serial-correlation structure, so the trend's own standard error grows. It reinforces the paper's central point that significance and stability are different questions.

### 3.3 TOST comparisons **[REAL]**

| Comparison | Dimension | Estimator | SE (°C/yr) | 90% CI (°C/yr) | max p | Disposition |
|---|---|---|---:|---|---:|---|
| `REP_0` vs `REP_1` | Temporal Resolution | independent | 0.079257 | [−0.131662, +0.129069] | 0.4563 | **`INCONCLUSIVE`** |
| `REP_0` vs `REP_2` | Temporal Resolution | independent | 0.083395 | [−0.136093, +0.138252] | 0.4574 | **`INCONCLUSIVE`** |
| `REP_0` vs `REP_3` | Spatial Resolution | paired MBB | 0.000051 | [−0.000119, +0.000050] | 0.0 | **`STABLE`** |
| `REP_0` vs `REP_4` | Spatial Resolution | paired MBB | 0.000093 | [−0.000143, +0.000163] | 0.0 | **`STABLE`** |

Directional reversals: **0 / 4** (noise floor 0.002 °C/yr).

### 3.4 Temporal windowing **[REAL]**

| Window | Years | Trend (°C/yr) | Ratio to full period | Disposition |
|---|---|---:|---:|---|
| Full | 2021–2025 | +0.080738 | 1.00 | baseline |
| Early | 2021–2023 | +0.036615 | 0.45 | `UNSTABLE` |
| Middle | 2021–2024 | +0.153248 | 1.90 | `UNSTABLE` |
| Late | 2023–2025 | +0.125943 | 1.56 | `UNSTABLE` |

Early vs late: `Δβ = +0.0893 °C/yr`, independent SE `0.0827`, `t = 1.08`, `p = 0.28` → **not significant**.

### 3.5 Spatial subdomains **[REAL, descriptive]**

| Subdomain | Trend (°C/yr) | Difference vs full domain |
|---|---:|---:|
| Full domain | +0.080738 | — |
| Continental shelf | +0.095845 | +0.015107 |
| Deep basin | +0.068220 | −0.012518 |

Shelf − deep = **+0.027627 °C/yr** (*derived*). No significance test for this contrast is reported; the difference is a descriptive observation.

### 3.6 Missingness and data quality **[REAL]**

| Source | Missing / rejected | Rate | Note |
|---|---|---:|---|
| OISST archive | 0 of 1,826 days | 0% | complete |
| Land cells | 83 of 1,600 | 5.19% | masked by design |
| ARGO values | 7 of 8,159 | 0.09% | QC rejection |
| RAMA BOBOA | 734 of 735 records | 99.86% | **unusable** |
| `replay_verifications` | 1,826-day study | **100% absent** | 0 rows |

---

## 4. Power and detectability analysis

### 4.1 The arithmetic of undecidability

For `STABLE`, the 90% CI half-width must satisfy `1.645 × SE ≤ 0.010`, i.e. **`SE ≤ 0.006079 °C/yr`**.

| Comparison | SE (°C/yr) | 90% half-width | Ratio to `PROT` | Attainable? |
|---|---:|---:|---:|---|
| `REP_0`–`REP_3` (paired) | 0.000051 | 0.000084 | 0.008 | **Yes**, by a factor of 119 |
| `REP_0`–`REP_4` (paired) | 0.000093 | 0.000153 | 0.015 | **Yes**, by a factor of 65 |
| `REP_0`–`REP_1` (independent) | 0.079257 | 0.130378 | **13.0** | **No** under this routing |
| `REP_0`–`REP_2` (independent) | 0.083395 | 0.137185 | **13.7** | **No** under this routing |

*derived:* half-width = 1.645 × SE; ratio = half-width / 0.010.

### 4.2 Interpretation

The two `INCONCLUSIVE` verdicts are **structurally determined**, not data-driven. The point estimates agree to within 13% of the margin; it is the *routing* that makes equivalence unestablishable.

Under an optimistic `SE ∝ 1/√N` scaling, closing a factor of 13.7 requires roughly **188× the record** — about 940 years of monthly data. This is an *INFERRED* extrapolation, but its order of magnitude is decisive: **cross-cadence equivalence will not be obtained by extending the record while the independent-SE routing is in force.** It requires either (a) a validated paired covariance model for cross-cadence pairs (Method B, currently fail-closed), or (b) a redesign of the estimand so that cadence-invariant quantities are compared.

This is, in the author's assessment, the most important quantitative insight the pilot produced — and it is a *negative* insight about the method, not a positive one about the ocean.

### 4.3 Minimum detectable difference at the achieved precision

| Comparison | Detectable `|Δβ|` at 90% CI half-width | Detectable at 80% power |
|---|---:|---:|
| Paired spatial | ≈ 0.00017 °C/yr | ≈ 0.00014 °C/yr |
| Cross-cadence | ≈ 0.13 °C/yr | ≈ 0.11 °C/yr |

*derived* using `1.645 × SE` (CI) and `2.8 × SE` (80% power, two-sided normal approximation). The cross-cadence row means the design can only detect a discrepancy an order of magnitude larger than the margin it is testing — which is why it returns `INCONCLUSIVE`.

---

## 5. Stability classification results **[REAL]**

| Disposition | Count | Representations |
|---|---:|---|
| `STABLE` | 2 | `REP_3`, `REP_4` |
| `UNSTABLE` | 0 (within the canonical five) | — |
| `INCONCLUSIVE` | 2 | `REP_1`, `REP_2` |
| `DIRECTIONAL_REVERSAL` | 0 | — |
| `INVALID` | 0 | — |
| **Total** | **4** | |

Within the 22-experiment matrix, `UNSTABLE` appears for the three windows and the two subdomains; `UNSUPPORTED` for depth; `INCONCLUSIVE` for all non-spatial dimensions (`S_k = 0.2000`).

> **Reporting rule.** With n = 4 canonical comparisons, the correct statement is "2 of 4 comparisons were decided stable, 2 undecided", **not** "50% of representations are stable". No rate is estimated.

---

## 6. RSI results **[REAL]**

| Quantity | Value |
|---|---|
| Per-representation scores | `S_1 = 0.2000`, `S_2 = 0.2000`, `S_3 = 0.998630`, `S_4 = 0.999602` |
| Mean of scores | 0.599558 (*derived*) |
| Coverage ratio | 4 / 4 = 1.00 |
| Reversal cap applied? | No |
| **RSI** | **0.599558** |
| Category | **Representation-Sensitive** (0.40 ≤ RSI < 0.60) |
| Distance to "Moderately Stable" | **0.000442** |

*derived:* `(0.2000 + 0.2000 + 0.998630 + 0.999602) / 4 = 2.398232 / 4 = 0.599558`.

**Two required caveats.**
1. The value sits 0.000442 below the 0.60 boundary. Rounding it to "0.60 / Moderately Stable" would change the reported category. This report keeps 0.599558 and states the proximity.
2. RSI sums disagreement and ignorance. Both `S_1` and `S_2` are at the `INCONCLUSIVE` floor because `PROT/W₉₀ < 0.40`. The index therefore reflects **missing power**, not observed instability.

### 6.1 Sensitivity of the index to the disposition mix *(derived illustration)*

| Hypothetical change | Effect on RSI |
|---|---|
| If `REP_1`, `REP_2` were decided `STABLE` at `r ≈ 0.13` → `S ≈ 0.948` | RSI ≈ 0.986 ("Robustly Stable") |
| If `REP_1`, `REP_2` were `UNSTABLE` (impossible given the estimates) | RSI would fall below 0.30 |
| If one comparison reversed | RSI capped at 0.30 |

This illustrates how much of the index's value is carried by undecided cells. It is the reason the index must always be read with the disposition table.

---

## 7. Attribution results **[REAL, descriptive]**

| Dimension | Impact `I_d` | Share | Contribution class |
|---|---:|---:|---|
| Temporal (window + cadence) | 0.001188 | **98.17%** | dominant |
| Spatial (coarsening) | 0.00002209 | **1.83%** | minor |
| Total | 0.00121009 | 100% | — |

*derived:* `0.001188 / 0.00121009 = 0.98175`; `0.00002209 / 0.00121009 = 0.01825`.

**Interpretation constraints.**
- This is the share of **declared perturbation impact**, not a causal decomposition.
- The decomposition is conditional on the chosen transform magnitudes.
- It cannot support statements such as "temporal aggregation causes the Bay of Bengal trend to vary".

**What it does support:** within this experiment set, an analyst who can only afford to test one dimension should test the temporal one.

---

## 8. Synthetic validation results **[SYNTHETIC]**

### 8.1 Scenario outcomes

See `01_FINAL_PROJECT_REPORT.md` Table 7 for the full 14-scenario table. Summary:

| Group | Scenarios | Correct disposition rate |
|---|---|---:|
| Canonical stable (01, 09, 10) | 3 | 100% each |
| Canonical unstable (02, 03, 05, 06, 07) | 5 | 100% each |
| Canonical reversal (04) | 1 | 100% `UNSTABLE`/`REVERSAL` band |
| Canonical undecidable (08) | 1 | 93% `INCONCLUSIVE` |
| Boundary (01, 02) | 2 | 20% / 3% stable — by design near/at the margin |
| Edge robustness (03, 04) | 2 | 100% each |

### 8.2 Confusion matrix

|  | Predicted `STABLE` | Predicted `UNSTABLE`/`REVERSAL` | Predicted `INCONCLUSIVE` | Total |
|---|---:|---:|---:|---:|
| Actual `STABLE` | 520 | 29 | 151 | 700 |
| Actual `UNSTABLE`/`REVERSAL` | 3 | 652 | 45 | 700 |
| **Total** | 523 | 681 | 196 | **1,400** |

*derived:* unconditional accuracy `(520+652)/1400 = 0.8371`; abstention rate `196/1400 = 14.0%`.

### 8.3 Metric table with intervals

| Metric | Value | 95% Wilson CI | Gate | Verdict |
|---|---|---:|---|---|
| Decided accuracy | 97.34% (1,172/1,204) | [96.27, 98.11] | ≥95 | PASS |
| Unconditional accuracy | 83.71% (1,172/1,400) | — | — | *reported* |
| Sensitivity | 99.54% (652/655) | [98.66, 99.84] | ≥95 | PASS |
| Specificity | 94.72% (520/549) | [92.52, 96.30] | ≥90 | PASS |
| Precision (unstable) | 95.74% (652/681) | — | ≥90 | PASS |
| Precision (stable) | 99.43% (520/523) | — | ≥95 | PASS |
| Critical false-stable | 0.46% (3/655) | [0.16, 1.34] | ≤5 | PASS |
| False unstable | 5.28% (29/549) | [3.70, 7.48] | — | reported |
| Attribution consistency | 100% (1,400/1,400) | [99.73, 100] | ≥95 | PASS |
| Power gating | 93.00% (93/100) | [86.30, 96.63] | ≥80 | PASS |
| Reversal detection | **withdrawn** | — | ≥95 | **inconsistent** |
| Runtime | 98.87 s | — | — | ≈70.6 ms/run |

### 8.4 The three false-stable cases

All three occur in **EDGE_02** (`Δβ = 0.010`, exactly the margin). For the **555 interior unstable cases** the false-stable count is **zero**. The 0.46% headline therefore should be read as "0/555 interior, 3/100 at the exact boundary".

### 8.5 Withdrawn metric: reversal detection

Two project reports give different values for what appears to be the same quantity:

| Source | Value | Definition implied |
|---|---:|---|
| `PHASE_7_5` §4 | 100% (100/100) | "conclusion reversal detection" |
| `PHASE_7_2` §3 | 54.0% (SCEN_04 reversal rate) | explicit `DIRECTIONAL_REVERSAL` labelling |

These cannot both describe the same 1,400 runs. **The metric is withdrawn from this package.** Reporting 100% would be indefensible; reporting 54% may understate detection if the metric is really "reversal-or-instability correctly flagged". One definition must be chosen and recomputed.

---

## 9. Calibration status **[SYNTHETIC]**

| Item | Value |
|---|---|
| Diagnostic | Seasonal bootstrap type-I error |
| Case | Holdout `MA(1)` θ = +0.40 |
| Configuration | `v2.1.0-issue1.3-final`, B = 4,999, seed 42, burn-in 200, AR(p ≤ 6) sieve |
| Events | **60** of **3,982** |
| Observed rate | **1.5067805%** |
| 95% Wilson CI | ≈ [1.17%, 1.93%] |
| Pre-declared ceiling | **1.5%** |
| Gate decision | **`NOT ACCEPTED — REMAINING STATISTICAL DEFECTS`** |
| Second occurrence | Dev `ARMA(1,1) t(4)` at 1.51% |
| Reproduction harness | `T2-CALIBRATION-GATE-REPRODUCTION`: **PASSED** (reproduces the FAIL exactly: 60, 3982, 0.0150678051…) |
| Suspected cause | Finite-order `AR(p ≤ 6)` sieve truncation on invertible MA tails — **hypothesis, not confirmed** |

> **Do not misread the harness result.** The harness "PASSED" means *the reproduction is faithful*; the gate itself **FAILS**. Any summary that reports "calibration passed" is wrong.

**Scope.** The seasonal bootstrap is a diagnostic path, not the headline trend estimator. Whether the failure contaminates the trend results is `UNKNOWN` from the documents; the trend inference uses HAC and PMMB, not the seasonal sieve. The failure must still be disclosed.

---

## 10. Multisource results **[REAL, descriptive]**

| Quantity | Value | Unit |
|---|---|---|
| ARGO source | `argo_b12b502e0dbd` | — |
| Floats / profiles | 18 / 57 | count |
| Accepted values | 8,152 of 8,159 | count |
| Colocated pairs with OISST | 294 | pairs |
| Distinct dates | 23 | dates |
| Mean bias (ARGO − OISST) | **+0.0729** | °C |
| RMSE | **0.2595** | °C |
| Bias as fraction of one year's trend | ≈ 90% | *derived* |
| Formal cross-sensor TOST | **`UNSUPPORTED`** | — |
| In-domain RAMA | 1 valid / 735 records (734 missing) | — |
| Out-of-domain RAMA | 8.0 S 65.0 E — not comparable | — |

*derived:* `0.0729 / 0.080738 = 0.903`.

**Interpretation.** A warm offset of ~0.073 °C between in-situ and satellite skin/bulk temperature is physically plausible (diurnal warming, skin–bulk difference, depth mismatch). Its size — nearly one year's trend increment — is exactly why a cross-sensor trend comparison cannot be made naively, and why the TOST `UNSUPPORTED` verdict is the correct outcome rather than a failure of the software.

**Unresolved scientific question.** If the bias is *constant*, it cancels in a trend difference. If it *drifts*, it maps into a trend bias of order `bias / period`. Over five years, a drift of 0.073 °C would correspond to ≈ 0.0146 °C/yr, which **exceeds `PROT`**. Bias stationarity is not tested anywhere in the project.

---

## 11. Reproducibility results

### 11.1 Component-level **[REPORTED-ONLY]**

| Check | Result | Artifact |
|---|---|---|
| PMBB seed determinism | PASS | `T1-PMBB-SEED-DETERMINISM` |
| RFC 8785 canonicalisation (key-order invariant, NaN rejected) | PASS | `T1-REPLAY-CANONICAL` |
| Cadence routing | PASS | `T1-CADENCE-ROUTING` |
| RSI Option A definition | PASS | `T1-RSI-OPTION-A` |
| Attribution dimension mapping | PASS | `T1-ATTRIBUTION-DIMENSIONS` |
| Depth refusal | PASS | `T1-DEPTH-UNSUPPORTED` |
| Representation matrix (coarsened `0.000108979`, sampling `0.000553891`, both within ±0.010) | PASS | `T2-REPRESENTATION-MATRIX` |
| Calibration gate reproduction | PASS (reproduces FAIL) | `T2-CALIBRATION-GATE-REPRODUCTION` |

### 11.2 Experiment-level **[FAILED / ABSENT]**

| Check | Result | Evidence |
|---|---|---|
| Persisted replay verification for the pilot study | **ABSENT — 0 rows** | `replay_verifications` |
| Results regenerated after `temporal.py` end-date fix | **NO** | `09_PROJECT_STATUS_SUMMARY.md` |
| Provenance hash identical across identical runs | **NO** | `DEF-029A` |
| Bit-for-bit replay drift < 1e-12 | **NOT DEMONSTRABLE** | no replay exists |
| On-disk schema version matches code (`6`) | **UNVERIFIED** — reported as 3 | governance register |

**Identified drift** between the persisted representation results and what current code would produce: `−3.717272 × 10⁻⁵` (`REP_1`) and `+6.601417 × 10⁻⁵ °C/yr` (`REP_2`), i.e. **0.37%** and **0.66%** of `PROT`. Both are far too small to change a disposition, but their existence means the headline table is not the current pipeline's output.

**Reproducibility claim permitted:** *component-level determinism is tested; experiment-level replay is designed and routed but not demonstrated.*

---

## 12. Performance measurements **[REPORTED-ONLY]**

| Measurement | Value | Context |
|---|---|---|
| Synthetic benchmark wall clock | 98.87 s | 1,400 runs |
| Per-run time | ≈ 70.6 ms | *derived* |
| Regional regression per representation | < 0.5 s | single core, QR |
| API metadata response | < 50 ms | local |
| Experiment execution | background worker thread | non-blocking ingress |
| Pixel-wise grid | `ProcessPoolExecutor` | 1,600 independent regressions |

All performance figures are `REPORTED` from project documents. **No profiling was performed for this package**, and no claim is made about performance under concurrent load.

---

## 13. Negative-results register (complete)

| # | Item | Class | Disposition |
|---|---|---|---|
| N1 | `REP_1` weekly equivalence | undecided | `INCONCLUSIVE`, power-limited |
| N2 | `REP_2` monthly equivalence | undecided | `INCONCLUSIVE`, power-limited |
| N3 | All non-spatial dimensions | undecided | `INCONCLUSIVE`, `S_k = 0.2000` |
| N4 | Depth regime | refused | `UNSUPPORTED` |
| N5 | Cross-sensor equivalence | refused | `UNSUPPORTED` |
| N6 | Seasonal calibration | **failed gate** | `NOT ACCEPTED`, 1.5067805% > 1.5% |
| N7 | Replay verification | absent | 0 persisted rows |
| N8 | Provenance identity | failed | `DEF-029A` |
| N9 | Reversal detection metric | contradictory | withdrawn |
| N10 | Acceleration | not significant | `p = 0.28` |
| N11 | Baseline B comparison | unfair | straw-man construction |
| N12 | In-domain RAMA | unusable | 1 valid / 735 records |
| N13 | On-disk schema | unverified | reported 3 vs code 6 |

**None of these is omitted from the presentation or the demonstration.**

---

## 14. Figure captions (publication form)

**Figure 1.** *Representation trend deviation from the baseline against the ±0.010 °C/yr equivalence corridor.* Points show `Δβ = β̂ₖ − β̂₀` for the four alternatives (`REP_1` weekly, `REP_2` monthly, `REP_3` 0.50°, `REP_4` 1.00°). Units: 10⁻³ °C/yr. The shaded band is the `PROT` corridor. All point estimates lie inside it, but two comparisons are `INCONCLUSIVE` because their 90% confidence intervals extend far beyond the axis (Table 5). The figure shows point estimates only and must not be used to infer dispositions.

**Figure 2.** *Regional SST trend estimate by temporal window, Bay of Bengal, NOAA OISST v2.1, 2021–2025.* Bars show the area-weighted linear trend in °C/yr for the full period and three sub-windows. The dashed line marks the full-period estimate (+0.080738 °C/yr). Windows overlap in 2023. The early-versus-late difference (+0.0893 °C/yr) is not statistically significant (`p = 0.28`); no acceleration is claimed.

**Figure 3.** *Synthetic validation metrics against pre-declared acceptance gates.* Bars are observed values; vertical ticks mark the gates declared before the experiment (`08_CLAIMS_TO_EVIDENCE_MATRIX.md` §2.6). Units: percent. `n = 1,204` decided cases out of 1,400 runs. "1 − critical false-stable" is the complement of the 0.46% false-stable rate and is shown on the same 0–100% axis for comparability. Synthetic only; these values say nothing about oceanographic truth.

---

## 15. Result-to-artifact traceability

| Result group | Artifact | Tier |
|---|---|---|
| Dataset metadata, completeness | `PHASE_4C_SCIENTIFIC_DEMONSTRATION_REPORT.md` §2–3 | `REPORTED` |
| Baseline and representation estimates | `PHASE_4C` §4–5 | `REPORTED` |
| TOST dispositions | `PHASE_4C` §6 | `REPORTED` |
| RSI assembly | `PHASE_4C` §8 | `REPORTED` + *derived* |
| Attribution | `PHASE_4C` §9 | `REPORTED` |
| 22-experiment matrix | `archive/remediation_reports/PHASE_7_3_REPRESENTATION_SENSITIVITY_REPORT.md` | `REPORTED` |
| Synthetic scenarios, confusion matrix | `archive/remediation_reports/PHASE_7_2_SYNTHETIC_BENCHMARK_REPORT.md` | `REPORTED` |
| Wilson intervals, evaluation board table | `archive/remediation_reports/PHASE_7_5_FINAL_SCIENTIFIC_EVALUATION.md` §4 | `REPORTED` |
| ARGO/RAMA identifiers and colocation | `PHASE_4C` §11 | `REPORTED` |
| Calibration failure and reproduction | `docs/remediation/reproducibility/T2-CALIBRATION-GATE-REPRODUCTION.summary.md` | `REPORTED` |
| Reproducibility component checks | `docs/remediation/reproducibility/T1-*.summary.md` | `REPORTED` |
| Defect status, 0 replay rows | `submission/09_PROJECT_STATUS_SUMMARY.md` | `REPORTED` |
| Dimension capabilities | `oceanx_engine/representation/dimensions.py` | **`VERIFIED IN CODE`** |
| RSI constants and categories | `oceanx_engine/analysis/rsi.py` | **`VERIFIED IN CODE`** |

---

**End of results package.**
