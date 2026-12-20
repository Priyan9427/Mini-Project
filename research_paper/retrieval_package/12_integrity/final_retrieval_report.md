# OceanX — Final Retrieval Report

**Date:** 2026-12-19  
**Branch:** `reconcile/local-improvements` HEAD `57e3713`  
**Retrieval package location:** `research_paper/retrieval_package/`  
**Evidence checksums:** `12_integrity/evidence_checksums.sha256` (49 files)

---

## 1. Executive Summary

The retrieval investigation read actual source code, evidence JSON files, and the LaTeX manuscript. No values were invented. The evidence package is complete enough to reconstruct a corrected, scientifically defensible paper, **provided the corrections listed below are approved and applied first**.

The existing paper has the right structure and commendable transparency. Its conclusions are scientifically appropriate. However, it contains **7 confirmed factual errors** that must be fixed before submission. Five of the seven errors are in the manuscript LaTeX only; the underlying evidence is correct.

---

## 2. Repository State

| Field | Value |
|---|---|
| Branch | `reconcile/local-improvements` |
| HEAD | `57e3713` |
| Prior-reported HEAD `164b2f4` | Earlier commit on `main`; same repository |
| OISST NetCDF files | **1,826 daily files present** in `data/cache/` — no external download needed |
| Evidence JSON files | 49 files in `docs/evidence/` |

---

## 3. Confirmed Manuscript Errors (all verified from primary evidence)

### Error 1 — ARGO statistics are wrong [CRITICAL]

**What the paper says** (Table in Section 12):

| Statistic | Paper | Evidence (n=294) |
|---|---|---|
| Sample size | "25 pairs" | 294 |
| Mean Δ (ARGO−OISST) | −0.00 °C | **+0.0704 °C** |
| MAE | 0.063 °C | **0.166 °C** |
| RMSE | 0.072 °C | **0.257 °C** |
| SD | 0.074 °C | **0.248 °C** |

**Source of error:** Line 710 of the .tex file reads `(sample of 25 pairs)`. The "25" was confused with the ≤25 km spatial tolerance on the preceding line 709. The evidence at `docs/evidence/multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json` stores the correct n=294 statistics.

**Required fix:** Replace all five rows in the ARGO table with the evidence values. Add n=294. Remove "(sample of 25 pairs)".

**Status:** CONFLICTING_EVIDENCE — paper text vs. evidence JSON

---

### Error 2 — Abstract omits 2.0° coarsening from STABLE count [HIGH]

**What the paper says:** "3 experiments (spatial coarsening to 0.5° and 1.0°)"  
**What the evidence shows:** EXP_S01 (0.5°), EXP_S02 (1.0°), and **EXP_S03 (2.0°)** are all STABLE.

The count of "3" is correct. The parenthetical "(spatial coarsening to 0.5° and 1.0°)" lists only 2 levels.

**Required fix:** Change to "(spatial coarsening to 0.5°, 1.0°, and 2.0°)".

**Note:** EXP_S03 is NOT one of the RSI input representations (REP_1–REP_4). RSI computation is unaffected.

---

### Error 3 — RSI equation missing min() clamp [HIGH]

**What the paper says:** The inconclusive score equation does not show an upper bound.  
**What the code implements:** `S_k = min(1.0, 0.5 * max(0.4, PROT/W_90k))`

Without the `min(1.0, …)` guard, the equation as written can exceed 1.0 when the CI half-width W_90k is very small. The code is correct; the paper equation is incomplete.

**Required fix:** Add the `\min(1, \cdot)` clamp to the equation in Section 3.3.

---

### Error 4 — Benchmark false-stable rate denominator wrong [MEDIUM]

**What the paper says** (line 623): `$3/(652) \approx 0.5\%$`  
**What the evidence stores:** `critical_false_stable_rate = 0.004580152671755725` = 3/655 = FN/(TP+FN)

**Required fix:** Change `$3/(652)$` to `$3/(655)$` (or `$\text{FN}/(\text{TP}+\text{FN})$`).

The displayed percentage 0.46% ≈ 0.458% = 3/655 is approximately correct either way.

---

### Error 5 — Test statistic: paper says Z, code uses Student-t [MEDIUM]

**What the paper says:** p-values computed from Z (normal) distribution.  
**What the code implements:** Student-t with df = N−K = 1826−4 = 1822.

At df=1822, t≈Z to 3 decimal places; numerical impact is negligible. But the paper should state the actual distribution used.

**Required fix:** State "Student-t distribution, df = N−K = 1822" (or note that at N=1826, t≈Z).

---

### Error 6 — Figure numbering mismatch [HIGH — visual quality]

Scripts hardcode "Figure N:" in titles. LaTeX assigns different numbers by order of appearance. The swaps are:

| Script file | Script says | LaTeX number |
|---|---|---|
| `fig2_sensitivity_forest.py` | "Figure 2" in title | LaTeX assigns Figure 3 |
| `fig3_hac_bandwidth.py` | "Figure 3" in title | LaTeX assigns Figure 2 |
| `fig4_calibration.py` | "Figure 4" in title | LaTeX assigns Figure 5 |
| `fig5_benchmark.py` | "Figure 5" in title | LaTeX assigns Figure 4 |

**Required fix:** Remove hardcoded "Figure N:" prefixes from suptitle/title strings in those four scripts. Regenerate PNG files. Let LaTeX manage numbering.

---

### Error 7 — LiuSingh1992 BibTeX type wrong [LOW]

**What the .bib file has:** `@article` with empty journal field (latexmk warns "empty journal").  
**What the source is:** A book chapter / conference proceedings.

**Required fix:** Change to `@incollection` and add editor, booktitle, publisher, pages fields.

---

## 4. Verified Key Claims

| # | Claim | Evidence file | Value | Status |
|---|---|---|---|---|
| 1 | Representation-aware stability testing | `oceanx/core/` | Implemented | VERIFIED_FROM_SOURCE_ONLY |
| 2 | 1,826 days OISST | `sensitivity_results.json` | 1826 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 3 | 3 of 22 STABLE (EXP_S01, S02, S03) | `sensitivity_results.json` | 3 STABLE | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 4 | 18 INCONCLUSIVE | `sensitivity_results.json` | 18 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 5 | RSI = 0.5996 | `sensitivity_results.json` | 0.5995581764290283 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 6 | Baseline trend +0.0807 °C/yr | `sensitivity_results.json` | +0.08074 °C/yr | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 7 | Significance bandwidth-sensitive | `trend_robustness/results.json` | p=0.0015 (8-lag), 0.0637 (30-lag) | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 8 | Model B trend ~+0.058 °C/yr | `seasonal_model_evaluation/` | +0.0575 °C/yr | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 9 | Benchmark accuracy 97.3% | `benchmark_results.json` | (652+520)/1204 | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 10 | Attribution 100% single-factor | `benchmark_results.json` | 100% (1,008 single-factor cases) | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 11 | Calibration failed | `calibration_holdout_results.json` | 1.507% > 1.5% ceiling | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 12 | ARGO descriptive only | Evidence file | equivalence_claimed=false | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 13 | INCONCLUSIVE governance | Evidence + code | INCONCLUSIVE | VERIFIED_FROM_SOURCE_AND_EVIDENCE |
| 14 | SCIENTIFICALLY_VALIDATED = 0 | Governance code | 0 | VERIFIED_FROM_SOURCE_ONLY |

---

## 5. Evidence Inventory

| Category | Files | Location |
|---|---|---|
| Sensitivity results | `sensitivity_results.json` | `docs/evidence/` |
| HAC bandwidth | `trend_robustness/results.json` | `docs/evidence/` |
| Calibration | `calibration_holdout_results.json`, `calibration_holdout_raw_records.json` | `docs/evidence/` |
| Benchmark | `benchmark_results.json` | `docs/evidence/` |
| ARGO | `multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json` | `docs/evidence/` |
| Representation taxonomy | `seven_dimension_representation_evidence/` (5 files) | `docs/evidence/` |
| Reproducibility | `reproducibility/` (11 result files) | `docs/evidence/` |
| Model B | `seasonal_model_evaluation/` | `docs/evidence/` |
| Margin sensitivity | `margin_sensitivity/results.json` | `docs/evidence/` |
| Total | 49 files | SHA256 in `12_integrity/evidence_checksums.sha256` |

---

## 6. Representation Dimensions — Implementation Status

| Dimension | Status | Notes |
|---|---|---|
| Spatial resolution | FULLY_EXECUTABLE | 3 experiments STABLE |
| Temporal resolution | FULLY_EXECUTABLE | 3 experiments INCONCLUSIVE |
| Sampling density | FULLY_EXECUTABLE | 3 experiments INCONCLUSIVE |
| Temporal window | FULLY_EXECUTABLE | 3 experiments INCONCLUSIVE |
| Spatial subdomain | EXECUTABLE (different estimand) | 4 experiments — changes geographic estimand |
| Missing data | EXECUTABLE (perturbation) | 2 experiments — not a core representation dimension |
| Depth regime | SCHEMA_ONLY | UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE |
| Source composition | FEASIBILITY_API_ONLY | Experiments A/B/C all UNSUPPORTED |

---

## 7. Retrieval Package Contents

```
research_paper/retrieval_package/
├── README.md
├── 00_repository/        git_state, inventory, provenance map
├── 01_datasets/          OISST report, ARGO report, other sources, integrity JSON
├── 02_scientific_problem/ problem definition, novelty analysis
├── 03_statistical_methods/ aggregation, regression, HAC, TOST, PROT, bootstrap, RSI, cross-cadence
├── 04_empirical_results/  experiment CSV, baseline JSON, RSI JSON, report
├── 05_synthetic_benchmark/ results JSON, confusion matrix, design, limitations
├── 06_calibration_governance/ calibration JSON, report, governance state
├── 07_architecture/       engine, API, persistence, test inventory
├── 08_literature/         bibliography audit CSV, missing references
├── 09_visualization/      figure numbering audit
├── 10_publication_gaps/   publication blockers
├── 11_claim_ledger/       verified CSV, rejected CSV, approved language
└── 12_integrity/          checksums, reproducibility commands, unresolved questions, this report
```

Total files created: ~45

---

## 8. Answer: Is the Evidence Sufficient to Write the Paper?

**YES — with the following corrections approved first:**

| Priority | Correction | Awaiting approval |
|---|---|---|
| 1 | ARGO table: replace all 5 statistics with n=294 evidence values | YES |
| 2 | Abstract: add "2.0°" to STABLE description | YES |
| 3 | RSI equation: add min(1,·) clamp | YES |
| 4 | Benchmark denominator: 3/(652) → 3/(655) | YES |
| 5 | Test statistic: state Student-t df=1822 | YES |
| 6 | Figure scripts: remove hardcoded numbers, regenerate | YES |
| 7 | LiuSingh1992: fix BibTeX type | YES |

**No new experiments are required.** All corrections are manuscript fixes traceable to existing evidence.

The science is real, the conclusions are appropriate, and the evidence is complete.
