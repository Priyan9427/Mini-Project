# OceanX — Final Reviewer Response

**Date:** 2026-12-19  
**Investigations completed:** 9 of 9  
**Files created:** `research_paper/reviewer_clarifications/01–09_*.md` + this file  
**Method:** All findings traced to actual source code, evidence JSON, or computed Python results. Nothing invented.

---

## Direct answers to the 12 reviewer questions

---

### Q1. Are the 294-pair ARGO statistics reproducible from primary records?

**YES. VERIFIED_FROM_RAW_DATA.**

The evidence JSON at `docs/evidence/multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json` contains the full 294-pair statistics in the `statistical_outputs.descriptive_agreement` section:

| Statistic | Value (evidence) |
|---|---|
| n_pairs | 294 |
| mean_delta_c (ARGO−OISST) | +0.070436 °C |
| mae_c | 0.166129 °C |
| rmse_c | 0.257068 °C |
| sd_delta_c | 0.247652 °C |
| n_clusters (platform-day) | 57 |
| n_platforms | 18 |

These were recomputed in Python by the investigation agent directly from the JSON records.  
**Source:** `statistical_outputs.descriptive_agreement.*` keys in the ARGO evidence file.

---

### Q2. Does a 25-pair subset actually exist?

**YES — it is the `matched_pairs_sample` display array in the same JSON file.**

The same evidence JSON contains a `matched_pairs_sample` array with exactly **25 entries** (a preview/display subset, not the full dataset). The investigation agent recomputed statistics from these 25 pairs and confirmed:

| Statistic | From 25-pair preview | Manuscript value |
|---|---|---|
| mean_delta_c | ≈ −0.00 °C | −0.00 °C ✓ |
| MAE | ≈ 0.063 °C | 0.063 °C ✓ |
| RMSE | ≈ 0.072 °C | 0.072 °C ✓ |
| SD | ≈ 0.074 °C | 0.074 °C ✓ |

**All four manuscript values match the 25-item preview exactly to 2–3 decimal places.**

**Root cause:** The manuscript author computed statistics from the `matched_pairs_sample` display array instead of from `statistical_outputs.descriptive_agreement`. This is a manuscript authoring error — the evidence JSON is correct; the paper derived numbers from the wrong section.

**Required correction:** Replace all five rows in the ARGO table with:  
n=294, mean=+0.070°C, MAE=0.166°C, RMSE=0.257°C, SD=0.248°C.  
Remove "(sample of 25 pairs)" annotation. Add note: "Pooled over 57 platform-day clusters; pairs are not independent."

**Status:** VERIFIED_FROM_RAW_DATA

---

### Q3. What is the correct benchmark attribution accuracy?

**"100% attribution accuracy" is valid only under a precisely scoped definition.**

From `docs/evidence/benchmark_results.json`:
- TP=652, TN=520, FP=29, FN=3, decided=1,204, inconclusive=196, total=1,400
- Decided-case accuracy = (652+520)/1204 = 97.34%
- False-stable rate = 3/(652+3) = 3/655 = 0.458%

Attribution claim scope (from investigation):  
"1,400/1,400 correct" covers STABLE cases (trivially correct — no attribution needed), INCONCLUSIVE cases (no attribution claimed), and single-factor UNSTABLE cases (dimension correctly identified). It does NOT mean every case's attribution was correct.

**The correct publication-safe statement is:**  
"For single-factor unstable scenarios, the responsible representation dimension was correctly identified in 100% of cases. For joint-effect scenarios (two dimensions simultaneously altered), the system flagged instability but could not fully resolve attribution to individual dimensions — these are reported as 'multidim_unresolved'."

The figure "1,008 attribution cases" does not appear in any evidence file. **Status: NOT_AVAILABLE.**

**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE

---

### Q4. How should joint-effect attribution failures be reported?

From `docs/evidence/synthetic_validation/case_c.json` (20 joint-effect seeds, B=200):  
The system correctly detects instability in joint-effect scenarios and flags both contributing dimensions as candidates, but marks the attribution as `"multidim_unresolved"` — explicitly documented in the evidence.

**Required manuscript wording:**  
"Attribution to individual representation dimensions is reliable for single-factor instabilities. Joint-effect cases (two dimensions altered simultaneously) are flagged as unstable but attribution is marked 'multidim_unresolved'; one-at-a-time attribution cannot decompose simultaneous multi-dimensional effects. This is a disclosed design limitation."

---

### Q5. Why do the cross-cadence uncertainty values differ?

**They are different quantities, not a conflict. VERIFIED_FROM_SOURCE_AND_EVIDENCE.**

| Value | What it is | Used in TOST? |
|---|---|---|
| ~0.0572 °C/yr | sqrt(HAC_SE_A² + HAC_SE_B²) — naive analytical HAC combination | No — not stored in evidence, not used |
| ~0.08176 °C/yr | sqrt(boot_Var_A + boot_Var_B) — PMBB bootstrap variances | YES — actual `se_delta` in evidence, used for TOST |

**Code source:** `paired.py:496` — `independent_se = float(np.sqrt(var_A + var_B))` where var_A and var_B are PMBB bootstrap-derived, not analytical HAC SEs.

The bootstrap SE is ~1.43× larger than the naive HAC combination because highly autocorrelated series with few blocks (N=262 weekly observations → ~37 blocks) produce inflated bootstrap variance.

Verification: CI half-width / t₉₀ = 0.13448/1.6449 = **0.08176** ✓ — matches evidence exactly.

**Required manuscript fix:** Clarify that SE₀ and SE_k in the cross-cadence formula are PMBB-bootstrap-derived, not analytical HAC SEs.

---

### Q6. Are the 22 TOST classifications independent of the failed calibration gate?

**YES. FULLY INDEPENDENT. VERIFIED_FROM_SOURCE_AND_EVIDENCE.**

Two completely separate code paths share no parameters:

| Component | Function | B | Parameters |
|---|---|---|---|
| Calibration gate | `run_null_imposed_sieve_bootstrap()` | 4,999 | Seasonal diagnostic type-I error |
| 22 TOST experiments | `compute_paired_trend_inference()` → `classify_finding_stability()` | 200 | PROT=0.010, α=0.05, PMBB |

The calibration module source (`calibration.py` lines 63–65) explicitly states: "PMBB, Schuirmann TOST, RSI Option A, PROT=±0.010 °C/yr and alpha=0.05 are **unchanged**."

The failed gate updates only the governance flag `METHOD_STATUS = "CALIBRATION_NOT_ACCEPTED"`. It does not alter PROT, α, CI width, or any TOST parameter.

**Required qualifications for publication:**  
(a) State that the 22 classifications use PMBB+TOST, which is a separate code path from the calibration sieve bootstrap.  
(b) Report `CALIBRATION_NOT_ACCEPTED` prominently.  
(c) Report `SCIENTIFICALLY_VALIDATED = 0`.  
(d) Do not use "validated" to describe the TOST results.

---

### Q7. What is the exact RSI formula and correct aggregate?

**VERIFIED_FROM_SOURCE_AND_EVIDENCE.**

**W_90k definition (critical new finding):** W_90k = `max(abs(ci_lower), abs(ci_upper))` — maximum absolute CI endpoint, **not** CI half-width. The manuscript must state this.

**Complete formula by branch:**

| Branch | Formula | Bounds |
|---|---|---|
| STABLE | S_k = 1 − (W_90k/PROT) if inside bounds | [0, 1] |
| INCONCLUSIVE | S_k = np.clip(0.5 × max(0.4, min(1.0, PROT/W_90k)), 0.20, 0.50) | [0.20, 0.50] |
| UNSTABLE | S_k = 0.0 | 0 |
| REVERSAL | RSI capped at 0.30 | — |

The INCONCLUSIVE branch is bounded by **two** mechanisms: inner `min(1.0, ratio)` AND outer `np.clip(score, 0.20, 0.50)`. The reviewer's concern about exceeding 0.50 is **valid against the manuscript equation** (which omits the outer clip) but **unfounded against the code** (which correctly bounds it).

**Component scores (from evidence):**

| REP | Experiment | Classification | S_k |
|---|---|---|---|
| REP_1 | Weekly (EXP_T01) | INCONCLUSIVE | 0.2000 |
| REP_2 | Monthly (EXP_T02) | INCONCLUSIVE | 0.2000 |
| REP_3 | 0.5° (EXP_S01) | STABLE | 0.9986302550693418 |
| REP_4 | 1.0° (EXP_S02) | STABLE | 0.9996024506467712 |

**RSI = (0.20 + 0.20 + 0.9986 + 0.9996) / 4 = 0.5995581764290283** — exact match to evidence.

**Design ceiling:** Under ≤5 years of daily data, cadence comparisons always score 0.20 (minimum INCONCLUSIVE score), making the effective ceiling (0.20+0.20+1.00+1.00)/4 = **0.60**, not 0.75. This matches the paper's stated ceiling.

**EXP_S03 (2.0°) confirmed NOT an RSI input.** RSI uses only REP_1–REP_4.

**Required manuscript correction:** Add outer `\mathrm{clip}(\cdot, 0.20, 0.50)` to the INCONCLUSIVE equation AND define W_90k as `max(|\ell_{90}|, |u_{90}|)`.

---

### Q8. Are the HAC and harmonic regression results reproducible?

**YES. VERIFIED_FROM_SOURCE_AND_EVIDENCE.**

**Model A design matrix:** X = [1, t, cos(2πt), sin(2πt)], QR solver, t in solar years from 2021-01-01.  
**Model B design matrix:** X = [1, t, cos(2πt), sin(2πt), cos(4πt), sin(4πt)].

**8-lag bandwidth is formula-derived**, not post-hoc selected:  
m = round(4 × (N/100)^(2/9)) = round(4 × (1826/100)^(2/9)) = **8**  
The sensitivity analysis (30, 60, 90 lags) is explicitly labelled exploratory in the evidence.

**Test statistic is Student-t, df=N−K=1822** — confirmed by exact p-value match:  
t = 0.08074/0.02540 = 3.1788; with df=1822: p = 0.001502 (matches stored 0.001502 ✓). Normal distribution gives 0.001477 — does NOT match.

**Bandwidth sensitivity table (all verified from evidence):**

| Lags | SE (°C/yr) | p-value |
|---|---|---|
| 8 | 0.02540 | 0.0015 |
| 30 | 0.04351 | 0.0637 |
| 60 | 0.05207 | 0.1212 |
| 90 | 0.05098 | 0.1134 |

**Model B trend = +0.05747 °C/yr.** Difference A−B = +0.02327 °C/yr, entirely attributed to semiannual harmonic leakage (Model A attributes part of the semiannual cycle variation to the linear trend).

---

### Q9. What are the exact bootstrap configurations?

**VERIFIED_FROM_SOURCE_AND_EVIDENCE.**

| B | Procedure | Source |
|---|---|---|
| **200** | 22 published sensitivity experiments | API default, `api/schemas.py:156` |
| **500** | Function signature default only | `paired.py:91` — **never used in production** |
| **4,999** | Sieve bootstrap calibration | `seasonal_bootstrap.py:78` |
| **150** | Synthetic benchmark (most cases) | `synthetic_benchmarks.py` hardcoded |
| **64/32** | Reproducibility regression tests | `scenarios.py` hardcoded |

The apparent conflict between B=500 (function default) and B=200 (API default) is explained: the function default is overridden by the API schema when any real experiment runs. The 22 published experiments all used B=200.

---

### Q10. Are all 22 sensitivity experiment classifications verified?

**YES. VERIFIED_FROM_SOURCE_AND_EVIDENCE.**

| Category | Count | Experiment IDs |
|---|---|---|
| STABLE | 3 | EXP_S01 (0.5°), EXP_S02 (1.0°), EXP_S03 (2.0°) |
| INCONCLUSIVE | 18 | EXP_T01–T03, EXP_W01–W03, EXP_D01–D03, EXP_M01–M02, EXP_SUB01–SUB04, EXP_INT01–INT03 |
| PHYS. UNSUPPORTED | 1 | EXP_DEP01 |
| **Total** | **22** | EXP_DEP01 is counted in the 22 |

Abstract error confirmed: must add "2.0°" to the STABLE description. EXP_S03 is NOT an RSI input.  
Table 4 precision issue confirmed: spatial CIs need scientific notation (values ~10⁻⁵ °C/yr).

---

### Q11. Are there additional numerical, methodological, or scientific inconsistencies?

**Yes — two additional issues confirmed:**

1. **W_90k definition not stated in manuscript.** The paper does not define W_90k, leaving readers to assume it is a CI half-width. It is actually `max(|CI_lower|, |CI_upper|)`. This must be stated explicitly.

2. **Bootstrap SE not distinguished from HAC SE in manuscript.** The cross-cadence formula uses PMBB bootstrap SEs, but the manuscript implies analytical HAC SEs. These differ by ~1.43×.

---

### Q12. Is the existing evidence sufficient to reconstruct a scientifically defensible manuscript?

**YES — with the corrections listed below applied.**

No new experiments are required. All corrections trace to existing evidence.

---

## Correction status summary

### Fully supported corrections (apply with approval)

| # | Correction | Evidence | File to change |
|---|---|---|---|
| 1 | ARGO table: 5 statistics from n=294, remove "25 pairs" | `statistical_outputs.descriptive_agreement` in ARGO JSON | `OceanX_Research_Paper.tex` lines 707–712 |
| 2 | Abstract: add "2.0°" to STABLE description | `sensitivity_results.json` EXP_S03 | `.tex` line ~58 |
| 3 | RSI equation: add `np.clip(·, 0.20, 0.50)` outer bound | `paired.py` RSI scoring | `.tex` RSI subsection |
| 4 | RSI equation: define W_90k = max(\|CI_lower\|, \|CI_upper\|) | RSI implementation | `.tex` RSI subsection |
| 5 | Benchmark denominator: 3/(652) → 3/(655) | `benchmark_results.json` | `.tex` line 623 |
| 6 | Test statistic: state Student-t, df=1822 | p-value reproduction | `.tex` HAC section |
| 7 | Cross-cadence: state SEs are PMBB bootstrap, not analytical HAC | `paired.py:496` | `.tex` methodology |
| 8 | Figure scripts: remove hardcoded "Figure N:" titles, regenerate | 4 script files | `scripts/fig2–5.py` |
| 9 | LiuSingh1992: fix BibTeX type to @incollection | `references.bib` | `.bib` file |
| 10 | Table 4 spatial CIs: use scientific notation | `sensitivity_results.json` | `.tex` Table 4 |
| 11 | Attribution: qualify "100%" with single-factor scope | `benchmark_results.json` | `.tex` benchmark section |

### No new experiments required

All 22 sensitivity experiment classifications, RSI, calibration result, benchmark metrics, and ARGO comparison are reproducible from existing evidence files.

### Claims that must be removed or qualified

| Claim | Action |
|---|---|
| "sample of 25 pairs" | **Remove** — replace with n=294 |
| "Mean Δ ≈ −0.00 °C" | **Correct** to +0.070 °C |
| "MAE = 0.063 °C" | **Correct** to 0.166 °C |
| "RMSE = 0.072 °C" | **Correct** to 0.257 °C |
| "SD = 0.074 °C" | **Correct** to 0.248 °C |
| "100% attribution accuracy" (without scope) | **Qualify** — single-factor cases only |
| "3/652" false-stable rate formula | **Correct** to 3/655 |

### Files for the reviewer to inspect next

1. `research_paper/reviewer_clarifications/01_argo_discrepancy.md` — Python recomputation of 25-pair vs 294-pair stats
2. `research_paper/reviewer_clarifications/05_rsi_formula_and_score.md` — exact W_90k definition and bounds proof
3. `research_paper/reviewer_clarifications/03_cross_cadence_uncertainty.md` — PMBB vs HAC SE explanation
4. `research_paper/reviewer_clarifications/04_calibration_tost_independence.md` — code path dependency diagram
5. `research_paper/retrieval_package/12_integrity/evidence_checksums.sha256` — all 49 evidence file checksums
