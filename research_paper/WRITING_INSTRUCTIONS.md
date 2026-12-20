# OceanX Research Paper — Complete Writing Instructions

**What this document is:** A complete, evidence-grounded set of instructions for writing the final OceanX manuscript as genuine academic work. Every numerical value is verified from primary evidence. Every writing principle comes from the academic integrity guide.

**What this document is not:** A draft for copy-pasting. These are instructions. The paper must be written from understanding, not from this document.

---

## PART 1 — FOUNDATIONAL WRITING PRINCIPLES

These rules apply to every sentence you write.

### 1.1 Write from understanding, not from this document

The correct process:
1. Read the evidence JSON for the section you are writing.
2. Close the JSON. Write in your own words what it shows.
3. Check your draft against the evidence. Fix any factual error.
4. Use AI only to fix grammar — never to generate technical content.

If you cannot explain what a result means without looking at this instruction document, you do not yet understand it. Understand it first. Then write.

### 1.2 Technical terms are not plagiarism

"HAC standard error," "TOST equivalence testing," "Newey-West bandwidth," "NOAA OISST v2.1" — these are technical vocabulary. Use them precisely. Do not substitute vague paraphrases like "statistical method" for "HAC" or "temperature increase" for "SST trend." Precision is not plagiarism.

### 1.3 Your synthesis is your contribution

No single paper says what your paper says. OceanX's specific finding — that representation choices cause most SST trend experiments to be inconclusive, that calibration failed, that RSI sits near its structural ceiling — is the original contribution. State it directly. Do not bury it in hedges.

### 1.4 Vary your sentence structure naturally

Avoid uniform sentence length. Avoid opening consecutive sentences with "The." Avoid "it is worth noting," "furthermore," "it should be noted." These are AI-writing markers. Write like a scientist explaining results to a colleague.

### 1.5 Show reasoning, not just conclusions

Do not write: "The results are inconclusive."  
Write: "At the default 8-lag bandwidth the p-value is 0.0015, but this rises to 0.064 at 30 lags — a sensitivity that reflects the lag-1 autocorrelation of 0.993 in the daily SST residuals. The warming trend is not robustly established."

### 1.6 Acknowledge limitations directly — this is a strength

This paper's credibility comes from what it does NOT claim. Every limitation stated clearly is a point in favour of publication. Hedging that obscures limitations is a weakness. State the calibration failure plainly. State that INCONCLUSIVE is not STABLE plainly.

---

## PART 2 — LANGUAGE YOU MUST NOT USE

These phrases are prohibited. Any sentence containing them must be rewritten.

| Prohibited phrase | Why | Replacement direction |
|---|---|---|
| "demonstrates that the warming trend is stable" | INCONCLUSIVE ≠ STABLE | "is inconclusive regarding equivalence" |
| "validates the warming signal" | SCIENTIFICALLY_VALIDATED = 0 | "is consistent with a positive trend at the default bandwidth, though not robustly established" |
| "RSI of 0.5996 indicates moderate stability" | RSI is near its structural ceiling, not a calibrated measure | "RSI of 0.5996 is near the ceiling imposed by the cadence comparisons and should not be interpreted as evidence of moderate stability" |
| "long-term climate warming" | 5-year window; insufficient for attribution | "five-year SST trend" |
| "ARGO independently validates" | ARGO data is incorporated in OISST bias correction | "ARGO comparison is descriptive only; independence cannot be claimed" |
| "calibration was successful" | The gate failed | "the calibration gate was not accepted" |
| "100% attribution accuracy" (without qualification) | True only for single-factor cases | "100% single-factor attribution accuracy" |
| "RSI is a confidence score" | RSI is a provisional descriptive index | "provisional Representation Stability Index" |
| "depth and source composition were tested" | These are schema-only or feasibility-API | "depth and source composition lack executable end-to-end comparison paths" |
| "five-year climate study" | 5 years is not climate attribution | "five-year SST study" |
| "normal distribution" for p-values | Code uses Student-t df=1822 | "Student-t distribution (df = N − K = 1822)" |
| "SE combination formula uses HAC standard errors" for cross-cadence | The SEs are PMBB bootstrap-derived | "PMBB bootstrap-derived standard errors" |
| "0.5° and 1.0° coarsening yield STABLE" | Also 2.0° is STABLE | "0.5°, 1.0°, and 2.0° coarsening yield STABLE" |
| "(sample of 25 pairs)" in ARGO table | Error — all stats are n=294 | "n = 294" |
| "mean Δ ≈ −0.00 °C" in ARGO table | Error — mean is +0.070 °C | "+0.070 °C" |
| "3/(652)" as false-stable denominator | Should be 3/(655) | "FN/(TP + FN) = 3/655" |

---

## PART 3 — VERIFIED NUMBERS (use exactly as shown)

These values are VERIFIED_FROM_SOURCE_AND_EVIDENCE. Do not round further or alter.

### Dataset
| Quantity | Value | Evidence source |
|---|---|---|
| Daily OISST files | 1,826 | sensitivity_results.json |
| Grid dimensions | 40 × 40 = 1,600 cells | .tex Table 1 (verified) |
| Ocean cells | 1,517 | .tex Table 1 |
| Region | 5–15°N, 80–90°E (Bay of Bengal) | ARGO evidence JSON |
| Period | 2021-01-01 to 2025-12-31 | OISST source catalogue |

### Baseline results (Model A — annual harmonic)
| Quantity | Value | Evidence source |
|---|---|---|
| Trend | +0.08074 °C/yr | sensitivity_results.json |
| HAC SE (8-lag) | 0.02540 °C/yr | sensitivity_results.json |
| p-value (8-lag) | 0.0015 | trend_robustness/results.json |
| p-value (30-lag) | 0.0637 | trend_robustness/results.json |
| p-value (60-lag) | 0.1212 | trend_robustness/results.json |
| p-value (90-lag) | 0.1134 | trend_robustness/results.json |
| Lag-1 residual ACF | 0.993 | trend_robustness/results.json |
| R² | 0.441 | sensitivity_results.json |
| N | 1,826 | sensitivity_results.json |
| Degrees of freedom | 1,822 (N − K = 1826 − 4) | computed |
| Test distribution | Student-t, df = 1,822 | confirmed from p-value match |

### Model B (annual + semiannual harmonic)
| Quantity | Value | Evidence source |
|---|---|---|
| Trend | +0.05747 °C/yr | seasonal_model_evaluation/results.json |
| Difference A − B | +0.02327 °C/yr | computed |
| Explanation | Semiannual leakage into Model A trend | seasonal_model_evaluation |

### HAC configuration
| Parameter | Value | Code source |
|---|---|---|
| Kernel | Bartlett (Newey-West) | oceanx/ source |
| Bandwidth formula | m = round(4 × (N/100)^(2/9)), floor=7 | oceanx/ source |
| Bandwidth at N=1826 | m = 8 lags (formula-derived, not post-hoc) | computed |
| Finite-sample correction | q = N/(N−K) | oceanx/ source |

### Sensitivity experiments
| Category | Count | Experiment IDs |
|---|---|---|
| Total experiments | 22 | (EXP_DEP01 is included in the 22) |
| STABLE | 3 | EXP_S01 (0.5°), EXP_S02 (1.0°), EXP_S03 (2.0°) |
| INCONCLUSIVE | 18 | EXP_T01–T03, EXP_W01–W03, EXP_D01–D03, EXP_M01–M02, EXP_SUB01–SUB04, EXP_INT01–INT03 |
| Physically unsupported | 1 | EXP_DEP01 |

**Critical:** EXP_S03 (2.0° coarsening) is STABLE. The abstract must say "spatial coarsening to 0.5°, 1.0°, and 2.0°" — not "0.5° and 1.0°."

### RSI
| Quantity | Value | Evidence source |
|---|---|---|
| REP_1 score (weekly) | 0.2000000000000000 | sensitivity_results.json |
| REP_2 score (monthly) | 0.2000000000000000 | sensitivity_results.json |
| REP_3 score (0.5°) | 0.9986302550693418 | sensitivity_results.json |
| REP_4 score (1.0°) | 0.9996024506467712 | sensitivity_results.json |
| RSI (Option A) | 0.5995581764290283 | sensitivity_results.json (mean of 4 scores) |
| Design ceiling | ≈ 0.60 | computed: (0.20+0.20+1.00+1.00)/4 |
| Nature | Provisional descriptive index — NOT a probability | CLAUDE.md |

**Formula for RSI equation in paper (corrected):**

INCONCLUSIVE branch:
```
S_k = clip( 0.5 × max(0.4, min(1.0, PROT/W_{90,k})) , 0.20, 0.50 )
where W_{90,k} = max(|ℓ_{90,k}|, |u_{90,k}|)
```
Both the outer clip AND the W_90k definition must appear in the manuscript equation.

### Calibration
| Quantity | Value | Evidence source |
|---|---|---|
| MA(1) θ tested | +0.40 | calibration_holdout_results.json |
| Trials | 3,982 | calibration_holdout_results.json |
| False positives | 60 | calibration_holdout_results.json |
| Type-I error rate | 1.507% (60/3982) | calibration_holdout_results.json |
| Wilson 95% CI | [1.17%, 1.93%] | calibration_holdout_results.json |
| Acceptance ceiling | 1.5% | calibration_holdout_results.json |
| Status | CALIBRATION_NOT_ACCEPTED | governance |

### Synthetic benchmark
| Quantity | Value | Evidence source |
|---|---|---|
| TP | 652 | benchmark_results.json |
| TN | 520 | benchmark_results.json |
| FP | 29 | benchmark_results.json |
| FN | 3 | benchmark_results.json |
| Decided | 1,204 | 652+520+29+3 |
| Inconclusive | 196 | 1,400−1,204 |
| Total evaluations | 1,400 | 14 scenarios × 100 seeds |
| Decided-case accuracy | 97.34% | (652+520)/1,204 |
| False-stable rate | 0.458% | FN/(TP+FN) = 3/655 |
| Single-factor attribution | 100% | 600/600 single-factor UNSTABLE cases |
| Bootstrap B (benchmark) | 150 | synthetic_benchmarks.py hardcoded |

### ARGO comparison (CORRECTED — all values from n=294)
| Quantity | Value | Evidence source |
|---|---|---|
| Matched pairs | 294 | ARGO evidence JSON |
| Unique dates | 23 | ARGO evidence JSON |
| Platforms | 18 | ARGO evidence JSON |
| Platform-day clusters | 57 | ARGO evidence JSON |
| Mean Δ (ARGO−OISST) | +0.0704 °C | ARGO evidence JSON |
| MAE | 0.166 °C | ARGO evidence JSON |
| RMSE | 0.257 °C | ARGO evidence JSON |
| SD | 0.248 °C | ARGO evidence JSON |
| Spatial tolerance | ≤ 25 km | ARGO evidence JSON |
| Depth filter | 0–5 m | ARGO evidence JSON |
| Statistical inference | NOT SUPPORTED | ARGO evidence JSON |
| Independence | NOT INDEPENDENT (ARGO in OISST bias correction) | OISST documentation |

### Bootstrap configurations
| B | Procedure | Source |
|---|---|---|
| 200 | 22 published experiments (PMBB) | API default schemas.py:156 |
| 4,999 | Calibration sieve bootstrap | schemas.py:171 |
| 150 | Synthetic benchmark | synthetic_benchmarks.py |

### Governance flags
```
OVERALL: INCONCLUSIVE
CALIBRATION: CALIBRATION_NOT_ACCEPTED
SCIENTIFICALLY_VALIDATED: 0
RSI_STATUS: PROVISIONAL
```

---

## PART 4 — SECTION-BY-SECTION WRITING INSTRUCTIONS

### Abstract

**What to include:**
- Research question: Does the SST trend survive alternative representation choices?
- Method: TOST equivalence testing across 22 sensitivity experiments
- Results: 3 STABLE (0.5°, 1.0°, **2.0°** coarsening), 18 INCONCLUSIVE, RSI = 0.5996
- Calibration: gate not accepted
- Significance: p=0.0015 at 8 lags but p=0.064 at 30 lags — bandwidth-sensitive
- Governance: INCONCLUSIVE, CALIBRATION_NOT_ACCEPTED, SCIENTIFICALLY_VALIDATED = 0

**What NOT to do:**
- Do not say "0.5° and 1.0°" — must include 2.0°
- Do not describe the RSI as indicating moderate stability
- Do not describe the finding as a validated warming trend

**Writing approach:** Write the abstract last. Summarise what the results actually show, not what you hoped they would show. The honest conclusion is the publishable one.

---

### Introduction

**What to establish:**
1. SST trend claims are analytically sensitive — the finding may change with legitimate representation choices
2. This sensitivity is rarely examined systematically
3. OceanX addresses this via representation-aware stability testing
4. Five-year Bay of Bengal case study — the purpose is framework demonstration, not climate attribution

**Novelty statement — use this framing:**
OceanX's contribution is not multiverse analysis (Steegen et al., 2016), specification curves (Simonsohn et al., 2020), or TOST (Wellek, 2010) — all prior work. The contribution is: a reproducible framework that (1) formalises representation dimensions for gridded SST analysis, (2) applies equivalence-based classification rather than significance testing, and (3) aggregates results into a provisional stability index with explicit governance tracking.

**What NOT to do:**
- Do not claim OceanX invented multiverse analysis or TOST
- Do not describe the 5-year study as climate attribution
- Do not omit that two of seven dimensions are not fully executable

---

### Related Work

**Synthesis approach (not sequential summary):**

Group the literature thematically:
1. *Sensitivity and multiverse analysis:* Steegen et al. (2016), Simonsohn et al. (2020) — OceanX adapts this framework to SST representation choices, not model/decision choices
2. *Equivalence testing:* Wellek (2010) — TOST is established; OceanX applies it to trend differences between representations
3. *HAC inference:* Newey-West (1987), Andrews (1991) — standard methodology adopted; OceanX adds multi-bandwidth sensitivity as a governance diagnostic
4. *NOAA OISST:* Huang et al. (2021) — the actual dataset; cite for product description, not for GCOS thresholds
5. *ARGO:* Riser et al. (2016) — for ARGO program description; explicitly note that ARGO is incorporated in OISST bias correction

**Missing references to add (verify DOIs before citing):**
- Newey, W. K., & West, K. D. (1987). A simple, positive semi-definite, heteroskedasticity and autocorrelation consistent covariance matrix. *Econometrica*, 55(3), 703–708.
- Andrews, D. W. K. (1991). Heteroskedasticity and autocorrelation consistent covariance matrix estimation. *Econometrica*, 59(3), 817–858.
- Künsch, H. R. (1989). The jackknife and the bootstrap for general stationary observations. *Annals of Statistics*, 17(3), 1217–1241.
- Liu, R. Y., & Singh, K. (1992). Moving blocks jackknife and bootstrap capture weak dependence. In R. LePage & L. Billard (Eds.), *Exploring the Limits of Bootstrap* (pp. 225–248). Wiley. [fix BibTeX: @incollection, not @article]

**Citation verification rule:** Every citation must be verified — open the paper, confirm it says what you claim.

---

### Statistical Methodology

**HAC section — required statements:**
- State the kernel (Bartlett / Newey-West)
- State the bandwidth formula: m = round(4 × (N/100)^(2/9)), floor = 7, giving m = 8 at N = 1,826
- State explicitly: "The 8-lag bandwidth is the formula-derived default, not a post-hoc selection. The bandwidth sensitivity analysis (30, 60, 90 lags) is an exploratory diagnostic."
- State the test statistic: Student-t, df = N − K = 1,822 (not normal distribution)
- State the finite-sample correction: q = N/(N−K)

**TOST section — required statements:**
- Two one-sided tests at α = 0.05, equivalence bounds ±PROT = ±0.010 °C/yr
- 90% CI ⊂ [−PROT, +PROT] → STABLE
- Classification precedence: DIRECTIONAL_REVERSAL > UNSTABLE > INCONCLUSIVE > STABLE
- PROT = ±0.010 °C/yr is an exploratory margin; it lacks a formal derivation (SDR-011 is an internal decision record). Do not present it as empirically validated.

**RSI section — required statements and equation:**
- Define W_90k = max(|ℓ_{90,k}|, |u_{90,k}|) where ℓ and u are the 90% CI endpoints
- Write the INCONCLUSIVE branch with both inner min() AND outer clip():
  S_k = clip(0.5 × max(0.4, min(1.0, PROT/W_{90,k})), 0.20, 0.50)
- State: "The INCONCLUSIVE branch is bounded to [0.20, 0.50] by construction."
- State: "RSI is a provisional descriptive index; it is not a probability, a calibrated confidence score, or a validated measure of trend stability."

**Cross-cadence uncertainty — required statement:**
"For cross-cadence comparisons (daily vs. weekly vs. monthly), standard errors are PMBB-bootstrap-derived and combined as SE(Δ̂) = √(var_A + var_B), assuming zero covariance. This assumption is expected to be conservative given that the baseline and alternative series share the same underlying OISST grid, implying positive covariance; independent SE propagation therefore likely overestimates the uncertainty."

---

### Empirical Results

**Baseline trend section:**
- State: "+0.08074 °C/yr under Model A (annual harmonic), HAC SE = 0.02540 °C/yr, t = 3.179, p = 0.0015 (Student-t, df = 1,822, 8-lag Newey-West bandwidth)"
- Immediately follow with: "This significance is bandwidth-sensitive: at 30 lags, p = 0.064; at 60 lags, p = 0.121; at 90 lags, p = 0.113. The lag-1 residual autocorrelation of 0.993 suggests that broader bandwidths are arguably more appropriate for this series."
- Include Model B: "+0.0575 °C/yr under Model B (annual + semiannual). The +0.023 °C/yr difference from Model A arises because Model A attributes part of the semiannual cycle variation to the linear trend."

**Sensitivity experiment table (Table 4) — precision fix:**
- EXP_S01, EXP_S02, EXP_S03 have delta values on the order of 10⁻⁵–10⁻⁶ °C/yr.
- Use scientific notation: e.g., 1.2 × 10⁻⁵ °C/yr — NOT "0.000"
- This is required to demonstrate that the CI is inside ±0.010.

**RSI section:**
- State: "RSI = (0.200 + 0.200 + 0.9986 + 0.9996)/4 = 0.5996"
- State: "REP_3 (0.5° coarsening) and REP_4 (1.0° coarsening) are the RSI inputs — not EXP_S03 (2.0°), which is an additional experiment outside the pre-specified RSI representations."
- State the design ceiling argument: "Since weekly and monthly comparisons cannot exceed S_k = 0.50 under the current data record length, the maximum possible RSI from these four representations is (0.50 + 0.50 + 1.00 + 1.00)/4 = 0.75 in the best case — but under five years of daily data, the ceiling imposed by the cadence alternatives is approximately 0.60."

---

### Synthetic Benchmark

**Confusion matrix — write with correct denominator:**
- Accuracy: (652 + 520)/1,204 = 97.34% of decided cases
- False-stable rate: FN/(TP + FN) = 3/655 = 0.46% ← NOT 3/652

**Attribution section — write with explicit scope:**
- "For single-factor instability scenarios (n = 600), the responsible representation dimension was correctly identified in 100% of evaluated cases."
- "For joint-effect scenarios (two dimensions simultaneously altered, n = 20 seeds), the system correctly detected instability but could not fully decompose attribution to individual dimensions, reporting 'multidim_unresolved'. One-at-a-time attribution is a disclosed design limitation for multi-dimensional effects."
- Never write "100% attribution accuracy" without the single-factor qualification.

**Limitation paragraph — mandatory:**
"This benchmark uses stylised synthetic data-generating processes. Its scenarios do not reproduce the spatial correlation structure, non-stationary variance, or seasonal heteroskedasticity of real Bay of Bengal SST. Benchmark accuracy does not bound performance on real oceanographic data."

---

### Calibration Evaluation

**Write these facts in this order:**
1. The calibration procedure tests whether the seasonal sieve bootstrap maintains type-I error ≤ 1.5%.
2. Result: 60 false positives in 3,982 trials = 1.507%.
3. Wilson 95% CI: [1.17%, 1.93%]. Both the point estimate and upper bound exceed 1.5%.
4. Status: CALIBRATION_NOT_ACCEPTED.
5. Relationship to TOST: "The calibration gate tests the seasonal diagnostic sieve bootstrap, which is a separate code path from the 22 sensitivity experiment TOST classifications. The TOST classifications use the PMBB procedure with PROT = ±0.010 °C/yr and α = 0.05 — none of these parameters are derived from the calibration module. The failed gate does not alter the 22 TOST results; it updates the governance status to CALIBRATION_NOT_ACCEPTED."

---

### ARGO Comparison

**Use these exact values in the table (replace current manuscript values):**

| Statistic | Correct value |
|---|---|
| n (matched pairs) | 294 |
| Platform-day clusters | 57 (independent) |
| Mean Δ (ARGO − OISST) | +0.0704 °C |
| MAE | 0.166 °C |
| RMSE | 0.257 °C |
| SD | 0.248 °C |
| Unique dates | 23 |
| Platforms | 18 |

**Required note (put in table footnote or caption):**
"Pooled over 57 independent platform-day clusters; pairs within the same cluster are not independent. This comparison is descriptive only. ARGO observations are incorporated in OISST's bias correction; this comparison cannot be treated as independent validation."

**Remove** "(sample of 25 pairs)" — this was an error caused by computing from the JSON display preview (25 items) rather than the full results section (294 pairs).

---

### Discussion

**What to emphasise:**
1. The inconclusive result is informative, not null — it tells us the data record is currently too short to demonstrate equivalence at the ±0.010 °C/yr margin for temporal comparisons.
2. The bandwidth sensitivity is important: significance depends on a methodological choice that has no universal correct answer for this series.
3. The RSI near its structural ceiling does not mean moderate stability — it means the two inconclusive cadence comparisons constrain the index.
4. The framework is the contribution, not the five-year result.

**Opening sentence approach:** Instead of "The results show X," try entering from the question: "Why does most of the sensitivity analysis come back inconclusive? The dominant reason is insufficient statistical power..."

---

### Limitations

**Must include each of these — be specific:**

1. PROT = ±0.010 °C/yr has no formal derivation; classifications may differ at other margins.
2. Five years is insufficient to demonstrate temporal equivalence — not a data quality issue, but a fundamental constraint of the record length.
3. Cross-cadence SE combination assumes zero covariance.
4. Depth regime and source composition have no executable end-to-end comparison paths.
5. Spatial subdomain experiments change the geographic estimand and are not same-estimand stability tests.
6. Synthetic benchmark uses stylised noise models.
7. ARGO comparison is not independent validation.
8. Calibration gate failed for the seasonal diagnostic.

---

## PART 5 — CITATION RULES

### Every citation must be verified before use
1. Find the paper by title on Google Scholar or Semantic Scholar
2. Verify the DOI at doi.org
3. Download and read the abstract or relevant section
4. Confirm it supports exactly the sentence where you cite it
5. If you cannot do steps 1–4, do not include the citation

### Do not cite Huang et al. (2021) for GCOS thresholds
Huang et al. (2021) describes the OISST v2.1 product. It does not establish GCOS stability requirements. Cite the actual GCOS source for any GCOS claims, or remove the claim.

### The Liu and Singh (1992) reference needs fixing
Current .bib entry is `@article` with empty journal field. It is a book chapter. Correct entry:
```bibtex
@incollection{LiuSingh1992,
  author    = {Liu, R. Y. and Singh, K.},
  title     = {Moving blocks jackknife and bootstrap capture weak dependence},
  booktitle = {Exploring the Limits of Bootstrap},
  editor    = {LePage, R. and Billard, L.},
  publisher = {Wiley},
  address   = {New York},
  year      = {1992},
  pages     = {225--248}
}
```

### AI use declaration (required)
Add to Acknowledgements or Appendix:
"Claude Code (Anthropic, 2026) was used to assist with evidence retrieval, numerical verification against primary JSON evidence files, and grammar correction. All technical claims, analysis, and conclusions are the authors' own. All numerical values were independently verified against primary evidence files. No AI-generated text appears in this manuscript without subsequent verification and rewriting by the authors."

---

## PART 6 — FIGURES

### Figure numbering — fix BEFORE regenerating
The figure scripts hardcode "Figure N:" in titles that do not match the LaTeX-assigned numbers. Remove these hardcoded titles from the scripts, regenerate all PNGs, then recompile.

**Files to edit:**
- `research_paper/content_complete/scripts/fig2_sensitivity_forest.py` — remove "Figure 2" from title
- `research_paper/content_complete/scripts/fig3_hac_bandwidth.py` — remove "Figure 3" from title
- `research_paper/content_complete/scripts/fig4_calibration.py` — remove "Figure 4" from title
- `research_paper/content_complete/scripts/fig5_benchmark.py` — remove "Figure 5" from title

After editing: `python scripts/figN.py` → new PNG → recompile LaTeX.

### Architecture diagram (Figure 1)
Text in the diagram is small. When regenerating, increase font sizes for the box labels. Use at least 9pt for the smallest text.

---

## PART 7 — BEFORE SUBMITTING

Work through this checklist:

**Numerical accuracy:**
- [ ] Abstract: says "0.5°, 1.0°, and 2.0°" for STABLE experiments
- [ ] ARGO table: five rows updated to n=294 values
- [ ] Benchmark table: false-stable rate = 3/655 = 0.46%
- [ ] Table 4: spatial CIs use scientific notation
- [ ] RSI equation: includes outer clip() and defines W_90k
- [ ] HAC section: states Student-t df=1822

**Language:**
- [ ] No use of "validates," "proves," "establishes climate trend"
- [ ] RSI described as provisional descriptive index, not confidence score
- [ ] Attribution 100% qualified as single-factor cases only
- [ ] ARGO described as descriptive only, not independent validation
- [ ] CALIBRATION_NOT_ACCEPTED and SCIENTIFICALLY_VALIDATED = 0 stated clearly

**Citations:**
- [ ] Every DOI verified at doi.org
- [ ] Liu & Singh 1992 changed to @incollection
- [ ] GCOS citation points to actual GCOS document
- [ ] All new references verified against originals

**Figures:**
- [ ] Scripts edited to remove hardcoded "Figure N:" titles
- [ ] All 5 PNG files regenerated
- [ ] Architecture diagram legible at print size

**Declaration:**
- [ ] AI use declaration present in Acknowledgements or Appendix
