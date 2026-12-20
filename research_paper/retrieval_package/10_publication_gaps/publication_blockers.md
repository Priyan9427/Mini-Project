# OceanX — Publication Gaps and Blockers

All gaps verified against actual evidence files and LaTeX source. No invented issues.

---

## BLOCKER 1: Abstract STABLE count description is wrong

**Severity:** Blocker (factual error visible in abstract)

**Finding:** Abstract line 57–58 reads: "3 experiments (spatial coarsening to 0.5° and 1.0°) yielded STABLE classifications". This says 3 experiments but names only 2 coarsenings, omitting 2.0°.

**Evidence:** docs/evidence/sensitivity_results.json — EXP_S01 (0.5°, STABLE), EXP_S02 (1.0°, STABLE), EXP_S03 (2.0°, STABLE). summary_counts.stable_count = 3.

**Required fix:** Change to "3 experiments (spatial resolution coarsenings to 0.5°, 1.0°, and 2.0°) yielded STABLE classifications".

---

## BLOCKER 2: ARGO statistics computed from 25-pair sample, not full 294 pairs

**Severity:** Blocker (incorrect statistics in a named table)

**Finding:** Table in Section 12 (ARGO) reports:
- Mean Δ: "−0.00°C (sample of 25 pairs)"
- MAE: 0.063°C
- RMSE: 0.072°C
- SD: 0.074°C

These values were computed from the `matched_pairs_sample` field in the evidence JSON, which contains only 25 of the 294 pairs (a display sample, not the full dataset).

**Correct values from full 294-pair statistical_outputs.descriptive_agreement:**
- n_pairs: 294
- mean_delta_c: +0.070436°C (ARGO warmer than OISST on average, not −0.00)
- mae_c: 0.166129°C
- rmse_c: 0.257068°C
- sd_delta_c: 0.247652°C
- n_platforms: 18
- n_days: 23

**Evidence:** docs/evidence/multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json, key statistical_outputs.descriptive_agreement.

**Required fix:** Replace all ARGO table statistics with full 294-pair values. Remove "(sample of 25 pairs)" label.

---

## BLOCKER 3: Benchmark false-stable rate uses wrong denominator

**Severity:** Blocker (incorrect formula in Table 5)

**Finding:** Paper line 623: "False-stable rate: 0.46%, 3/(652) ≈ 0.5%". Denominator 652 = TP. Correct denominator is TP+FN = 652+3 = 655.

**Correct calculation:** FN/(TP+FN) = 3/655 = 0.00458 = 0.458%.

**Evidence:** docs/evidence/benchmark_results.json — critical_false_stable_rate: 0.004580152671755725 (= 3/655, stored correctly in evidence). The error is only in the paper's displayed formula.

**Required fix:** Change "3/(652)" to "3/(652+3) = 3/655" and "≈ 0.5%" to "= 0.458%".

---

## BLOCKER 4: Figure numbering mismatch — script titles conflict with LaTeX order

**Severity:** Blocker (figures display wrong number in rendered PDF)

**Finding (from LaTeX grep, lines 251–655):**

| LaTeX figure order | File included | LaTeX assigns | Script hardcodes |
|---|---|---|---|
| 1st figure | fig1_architecture_flow.png | Figure 1 | "Figure 1" ✓ |
| 2nd figure | fig3_hac_bandwidth.png | Figure 2 | "Figure 3" ✗ |
| 3rd figure | fig2_sensitivity_forest.png | Figure 3 | "Figure 2" ✗ |
| 4th figure | fig5_benchmark.png | Figure 4 | "Figure 5" ✗ |
| 5th figure | fig4_calibration.png | Figure 5 | "Figure 4" ✗ |

Figures 2–5 all display the wrong number inside the graphic. The reviewer confirmed this by inspecting the rendered PDF.

**Required fix:** Remove hardcoded "Figure N:" from suptitle/set_title calls in scripts fig2, fig3, fig4, fig5. Let LaTeX number all figures. Regenerate the PNG files.

---

## BLOCKER 5: RSI paper equation omits the min(1.0, …) clamp

**Severity:** Blocker (equation in paper is mathematically incorrect as stated)

**Finding:** Paper equation (eq:sk, line 216):
```
S_k = 0.5 * max(0.4, PROT/W_90k)  for INCONCLUSIVE
```
As written, if W_90k < PROT (possible for tight CIs), PROT/W_90k > 1.0, making S_k > 0.5. This contradicts the stated bound S_k ∈ [0,1] and the claim that INCONCLUSIVE scores cap at 0.50.

**Code (confirmed by prior stats-engine audit):** The implementation wraps the ratio with min(1.0, ratio), giving: `S_k = 0.5 * min(1.0, max(0.4, PROT/W_90k))`. This guarantees S_k ≤ 0.5.

**Required fix:** Add the clamp to the displayed equation:
```
S_k = 0.5 * min(1, max(0.4, PROT/W_90k))  for INCONCLUSIVE
```

---

## MAJOR 6: Paper uses Z-distribution but code uses Student-t

**Severity:** Major (methodology description is imprecise)

**Finding:** Paper equation (line 192): "p1 = P(Z > t1) and p2 = P(Z > t2) are one-sided p-values". Uses Z (standard normal).

**Code (confirmed by prior stats-engine audit):** Test statistic follows Student-t with df = N−K = 1826−4 = 1822. At df=1822, t≈Z to 3 decimal places — numerically negligible difference — but the description should be precise.

**Required fix:** Change "Z" to "t_{N-K}" and add "degrees of freedom N−K" to the methodology.

---

## MAJOR 7: LiuSingh1992 bibliography entry has wrong type

**Severity:** Major (would cause "missing journal" bibtex warning; already flagged by latexmk)

**Finding:** @article entry for Liu-Singh 1992 but content is a book chapter (has booktitle, editor, publisher, no journal). LaTeX generates warning: "Warning--empty journal in LiuSingh1992".

**Required fix:** Change @article to @incollection.

---

## MAJOR 8: GCOS citation uses wrong paper

**Severity:** Major (Huang2021 does not establish GCOS stability thresholds)

**Finding:** The paper references GCOS stability requirements via [SDR-011] which is an internal decision record — not citable. Huang2021 is cited alongside it but does not define GCOS requirements.

**Required fix:** Add citation to actual GCOS technical document (e.g., GCOS-154 or GCOS-200). Mark SDR-011 as internal documentation not suitable for academic citation.

---

## MAJOR 9: HAC bandwidth choice not fully justified

**Severity:** Major (methodology gap)

**Finding:** The lag-1 residual autocorrelation is 0.993. For such highly persistent series, broader bandwidths (30, 60, 90 lags) are arguably more appropriate than the default 8-lag formula. The paper acknowledges this but does not formally defend the 8-lag choice as the production default or explain why the other bandwidths were chosen as comparators.

**Required fix:** Add a paragraph in Section 7 (HAC) explaining the bandwidth-selection formula (m = round(4*(N/100)^(2/9)) with floor 7), why it may underestimate needed bandwidth for high-ACF series, and why the paper presents the 8-lag result as baseline.

---

## MINOR 10: EXP_S03 (2.0° coarsening) is STABLE in evidence but absent from RSI

**Severity:** Minor (clarification needed)

**Finding:** EXP_S03 (2.0° coarsening) is STABLE in sensitivity_results.json (score_sk = 0.9997) but is NOT one of the four pre-specified REP_1–REP_4 representations used for RSI computation. The paper should clarify this distinction explicitly: EXP_S03 is an additional exploratory experiment, not a pre-specified RSI input.

**Required fix:** Add a sentence clarifying that only REP_1 (weekly), REP_2 (monthly), REP_3 (0.5°), REP_4 (1.0°) enter the RSI; EXP_S03 (2.0°) is an additional stability check only.

---

## MINOR 11: Benchmark attribution accuracy denominator not stated

**Severity:** Minor

**Finding:** The benchmark evidence stores overall_accuracy = 1.0 for attribution with total_evaluations = 1400 and correct_attributions = 1400. The paper should state this denominator explicitly and clarify it covers all 1,400 evaluations (single-factor cases only, as joint-effect case C fails to identify both contributing dimensions).

---

## Summary

| Priority | Issue | Status |
|---|---|---|
| Blocker | Abstract STABLE description omits 2.0° | Fix abstract |
| Blocker | ARGO table uses 25-pair sample, not 294 pairs | Replace all ARGO statistics |
| Blocker | Benchmark denominator 3/652 wrong | Fix to 3/655 = 0.458% |
| Blocker | Figure numbers hardcoded wrong in scripts | Fix scripts, regenerate PNGs |
| Blocker | RSI equation missing min(1.0, …) clamp | Fix equation |
| Major | Paper uses Z; code uses t | Correct to t_{N-K} |
| Major | LiuSingh1992 wrong BibTeX entry type | Fix to @incollection |
| Major | GCOS citation wrong paper | Add actual GCOS document |
| Major | HAC bandwidth choice not justified | Add explanation |
| Minor | EXP_S03 not in RSI — needs explicit note | Add clarifying sentence |
| Minor | Attribution denominator not stated | State 1,400 total |
