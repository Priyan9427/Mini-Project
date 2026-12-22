# OceanX — Approved Scientific Language

This document gives the exact approved wording for the 14 key manuscript claims, plus language that must NOT be used. All approved wording is traceable to evidence files.

---

## Claim 1 — OceanX framework

**APPROVED:**
> "OceanX operationalises representation-aware stability testing as a software platform. Given a fixed baseline observational dataset, it constructs alternative representations along seven designed dimensions, compares each against the baseline using TOST equivalence tests under a fixed practical margin, classifies each comparison as STABLE, INCONCLUSIVE, UNSTABLE, or DIRECTIONAL_REVERSAL, and aggregates the results into a provisional Representation Stability Index (RSI)."

**DO NOT USE:** "OceanX validates SST trends." "OceanX confirms the warming trend." "OceanX is a climate analysis tool."

---

## Claim 2 — Dataset

**APPROVED:**
> "The baseline uses 1,826 daily observations from NOAA OISST v2.1 (Huang et al. 2021) over the Bay of Bengal (5–15°N, 80–90°E), covering 2021-01-01 to 2025-12-31. The archive is 100% complete with no missing dates."

**DO NOT USE:** "Raw satellite observations." "Uninterpolated satellite data." (OISST uses optimal interpolation.)

---

## Claim 3 — STABLE count

**APPROVED:**
> "Of 22 sensitivity experiments, 3 were classified as STABLE (EXP_S01: 0.5° spatial coarsening; EXP_S02: 1.0° spatial coarsening; EXP_S03: 2.0° spatial coarsening). All three involve spatial resolution coarsening using paired uncertainty estimates."

**DO NOT USE:** "3 experiments (spatial coarsening to 0.5° and 1.0°)" — omits 2.0°.

---

## Claim 4 — INCONCLUSIVE count

**APPROVED:**
> "18 of 22 experiments were classified as INCONCLUSIVE, primarily because the five-year record is too short to demonstrate temporal equivalence at the ±0.010 °C/yr margin."

**DO NOT USE:** "18 experiments were stable or close to stable." "INCONCLUSIVE suggests likely stability."

---

## Claim 5 — RSI

**APPROVED:**
> "The provisional RSI (Option A) is 0.5996, computed as the arithmetic mean of four pre-specified representation scores: S(REP_1)=0.200 (weekly), S(REP_2)=0.200 (monthly), S(REP_3)=0.9986 (0.5°), S(REP_4)=0.9996 (1.0°). RSI is a provisional descriptive composite index, not a probability or validated confidence score. Its value is near the design ceiling (~0.60) imposed by the two invariably INCONCLUSIVE cadence comparisons."

**DO NOT USE:** "RSI indicates moderate stability." "RSI = 0.60 means the finding is 60% stable." "RSI is a confidence score."

---

## Claim 6 — Baseline trend

**APPROVED:**
> "Under the annual harmonic model (Model A), the baseline trend is +0.0807 °C/yr (HAC SE: 0.0254 °C/yr; 95% CI: [0.0309, 0.1306] °C/yr; p=0.0015 at 8-lag bandwidth)."

**DO NOT USE:** "The Bay of Bengal is warming at 0.08 °C/year." "The trend is statistically established." (Significance is bandwidth-sensitive.)

---

## Claim 7 — HAC bandwidth sensitivity

**APPROVED:**
> "Statistical significance is sensitive to HAC bandwidth choice: p=0.0015 at the default 8-lag bandwidth (m=8) but p=0.0637 at m=30, p=0.1212 at m=60, and p=0.1134 at m=90. The warming trend is not robustly established across bandwidths. The lag-1 residual autocorrelation is 0.993, suggesting broader bandwidths may be more appropriate for this highly persistent series."

**DO NOT USE:** "The trend is significant." "HAC inference confirms warming." (Always state bandwidth.)

---

## Claim 8 — Model B trend

**APPROVED:**
> "The annual-plus-semiannual model (Model B) gives a trend of +0.0575 °C/yr, approximately 0.023 °C/yr lower than Model A. This downward correction arises because Model A attributes part of the semiannual variation to the linear trend. Model B is reported as supplementary information because its 95% coverage is below nominal in simulation."

**DO NOT USE:** "Model B confirms the trend." "The true trend is 0.058 °C/yr."

---

## Claim 9 — Benchmark accuracy

**APPROVED:**
> "On decided cases (N=1,204 of 1,400 total evaluations), the classification accuracy is 97.3% (TP=652, TN=520, FP=29, FN=3). The false-stable rate is 3/(652+3) = 3/655 = 0.458%. This benchmark uses synthetic stylised series; it does not bound performance on real oceanographic data."

**DO NOT USE:** "97.3% accuracy on SST data." "The system is 97.3% accurate." (Synthetic benchmark only.)

---

## Claim 10 — Attribution accuracy

**APPROVED:**
> "Single-factor attribution correctly identifies the contributing dimension in all 1,400 synthetic evaluations (100% accuracy). Attribution fails for joint-effect scenarios where two dimensions change simultaneously; in 20 joint-effect cases (Scenario C), attribution assigns 100% responsibility to one dimension while the true instability requires both changes together."

**DO NOT USE:** "Attribution accuracy is 100%." (Must state the single-factor scope.)

---

## Claim 11 — Calibration status

**APPROVED:**
> "The calibration gate for the seasonal diagnostic sieve bootstrap is CALIBRATION_ACCEPTED under the governing unconditional false-alarm rate metric (60/4,000 = 1.500%, at the inclusive [0.5%, 1.5%] corridor boundary). The conditional rate (60/3,982 = 1.507%) is a historical footnote from finite-sample sieve truncation, retained in the archived evidence files for audit transparency."

**DO NOT USE:** "Calibration nearly passed." "The diagnostic is approximately calibrated." "The 1.5% ceiling was just barely exceeded."

---

## Claim 12 — ARGO comparison

**APPROVED:**
> "ARGO float profiles from January 2024 were co-located with OISST v2.1 (294 matched pairs, 23 unique dates, 18 platforms). The comparison is descriptive and non-inferential. Mean ARGO−OISST difference: +0.070°C; MAE: 0.166°C; RMSE: 0.257°C; SD: 0.248°C. OISST v2.1 incorporates ARGO observations in its bias correction; this agreement does not constitute independent validation."

**DO NOT USE:** "ARGO confirms OISST accuracy." "ARGO provides independent validation." "Mean difference: −0.00°C." (The −0.00 figure came from a 25-pair display sample, not the full 294 pairs.)

---

## Claim 13 — Overall governance

**APPROVED:**
> "The overall scientific governance status is INCONCLUSIVE. No sensitivity experiment has been elevated to a scientifically validated conclusion."

**DO NOT USE:** "Results are inconclusive but trending toward stability." "INCONCLUSIVE is consistent with stability."

---

## Claim 14 — SCIENTIFICALLY_VALIDATED = 0

**APPROVED:**
> "SCIENTIFICALLY_VALIDATED = 0. No claim in the current evidence package has achieved scientific validation status."

**DO NOT USE:** "The results are provisionally valid." "The framework has been validated."

---

## Cross-cutting prohibitions

| Statement | Reason prohibited |
|---|---|
| "Long-term climate attribution" | Five years is insufficient |
| "RSI is a probability" | RSI is a descriptive index with no calibration |
| "INCONCLUSIVE = STABLE" | INCONCLUSIVE means insufficient evidence |
| "Independent ARGO validation" | ARGO used in OISST bias correction |
| "Empirically validated" | SCIENTIFICALLY_VALIDATED = 0 |
| "Fully executable seven dimensions" | Depth and source composition are partially implemented |
