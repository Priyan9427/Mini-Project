# OceanX IEEE Paper — Strict Reviewer Assessment
*Written as an independent IEEE reviewer. This assessment is critical, not promotional.*

**Overall recommendation:** MAJOR REVISION

**Summary score:** 5/10 (Borderline — framework is well-engineered and results are honestly reported, but the empirical scope is limited and several methodological choices require additional justification or reformulation.)

---

## 1. Novelty and Contribution

**Strengths:**
- The application of multiverse analysis and specification curve concepts to satellite SST trend analysis is a meaningful contribution. While the statistical machinery (TOST, HAC, MBB) is not new, the systematic integration into a reproducible framework for oceanographic representation sensitivity is novel in this domain.
- The honest reporting of INCONCLUSIVE results, a failed calibration gate, and RSI design limitations is scientifically commendable and uncommon.

**Weaknesses:**
- The novelty claim needs clearer positioning. The paper must explain how OceanX differs from generic sensitivity analysis or Bayesian model averaging approaches already used in climate science.
- "Representation sensitivity" overlaps substantially with "structural uncertainty" in climate attribution — this connection is not discussed.

**Verdict:** Modest but defensible novelty. The honest reporting elevates the contribution.

---

## 2. Statistical Validity

**Strengths:**
- HAC inference with bandwidth selection, MBB with Politis-White block length, and TOST are all state-of-the-art methods applied correctly.
- The paper correctly notes that cross-cadence comparisons use independent SE (zero-covariance), acknowledging this assumption without hiding it.
- The RSI design ceiling is correctly identified and explained.

**Critical weakness — HAC bandwidth floor:**
The floor of 7 lags for daily data is not from Newey and West (1987). This is a custom addition. The paper says it is "implementation-specific" but does not justify why 7 is the right floor. The sensitivity table shows the result changes substantially between m=8 and m=30. The choice of default bandwidth (m=8) produces the smallest p-value among all tested bandwidths. While the paper does disclose this, a reviewer would expect either a theoretical justification for the floor or a recommendation to use automatic bandwidth selection without a fixed floor.

**Critical weakness — independent SE assumption:**
The claim that zero-covariance is "conservative for STABLE labels" is correct but not demonstrated. If two representations constructed from the same daily time series have positive covariance (which is likely for small representation changes), the independent SE will overestimate uncertainty, making STABLE harder to achieve. The magnitude of this conservatism is unknown. The paper should either demonstrate it empirically or note it as a limitation.

**Minor issue — PROT margin:**
The paper acknowledges the exploratory margin but does not explain what margin would be justified from a physical standpoint (e.g., measurement uncertainty, interannual variability). The margin sensitivity table helps but does not resolve the question.

---

## 3. Experimental Reproducibility

**Strengths:**
- All 1,826 OISST files are present and fingerprinted.
- Random seeds are deterministic and documented.
- The calibration holdout uses a fresh independent seed.
- All evidence files are committed to the repository.

**Weaknesses:**
- The synthetic benchmark (1,400 evaluations) is not in CI. Any change to the generation code would go undetected until a manual re-run.
- The 5-year sensitivity evaluation is not in CI either. The paper claims reproducibility but does not demonstrate it via automated regression.
- The B=200 MBB for sensitivity experiments differs from the B=500 function default; the rationale for this choice is not explained (it appears to be an API default, not a principled decision).

---

## 4. Dataset Suitability

**Strengths:**
- Five years of complete, checksummed OISST data is appropriate for a framework demonstration.

**Critical weakness:**
- Five years is **too short for climate trend attribution**. The paper mentions this but does not quantify the impact. At the observed residual autocorrelation lag-1 of 0.99, the effective sample size for daily data is much smaller than 1,826. The paper should include an effective-$N$ calculation.
- The Bay of Bengal is not an ideal test case for this framework. Bay of Bengal SST is known to be strongly influenced by the Indian Ocean Dipole, ENSO teleconnections, and freshwater forcing — all of which could cause genuine non-stationarity that the framework would detect as "instability" if longer records were available. The paper does not discuss this.

---

## 5. Baseline Selection

**Issue:** The paper does not compare OceanX results to any established method for quantifying trend uncertainty. The claim that a naive $t$-test detects 0% of synthetic instabilities is compelling, but no comparison to other multivariate sensitivity methods (e.g., ensemble spread, model weighting) is provided.

---

## 6. Claims vs. Evidence

**Well-calibrated claims:**
- 3 STABLE, 18 INCONCLUSIVE, 1 UNSUPPORTED: Fully verified.
- RSI = 0.5996 near design ceiling: Fully verified and honestly explained.
- 97.3% benchmark accuracy on decided cases: Fully verified.
- 100% attribution accuracy FOR SINGLE-FACTOR CASES: Correctly qualified.
- Calibration not accepted: Honestly reported, not changed post-hoc.

**Overclaims to fix:**
1. The paper should not use "confirms" or "demonstrates" for the warming trend. Use "indicates" or "is consistent with."
2. The abstract says "demonstrates implementation correctness" — this is accurate but should not be confused with scientific validation.
3. The 100% attribution accuracy in Table IV needs the footnote to appear in the text as well (not just below the table).

---

## 7. Reference Quality

**Verified and appropriate:**
- Newey and West (1987, 1994), Andrews (1991), Kunsch (1989), Politis and White (2004), Patton et al. (2009), Huang et al. (2021), Reynolds et al. (2007), Steegen et al. (2016), Simonsohn et al. (2020), Westlake (1981), Lakens (2017).

**Missing references:**
- The paper uses `compute_frequency_aware_bandwidth` with an ocean-specific floor but does not cite any empirical justification for m=7 as a floor. If this is based on typical Bay of Bengal residual autocorrelation, a citation to decorrelation time studies is needed.
- The paper does not cite any existing SST trend uncertainty quantification literature (e.g., work on effective sample sizes in gridded SST datasets).
- The ARGO program description should cite Riser et al. (2016) or Roemmich et al. (2009) — these are in references.bib but not explicitly cited in the colocation section.

---

## 8. Figure and Table Readability

**Satisfactory:** Figures are clearly labeled. The sensitivity result figure (Fig. 3/fig2) effectively shows the INCONCLUSIVE dominance.

**Issues:**
- Table III (22 experiments) is very dense; consider splitting into separate tables by dimension group.
- The RSI score sub-table inside the results section (Section VII.B) would benefit from a formal Table number.
- Figure 4 (calibration): the labeling of the failing scenario should use bold or red font.

---

## 9. Limitations and Threats to Validity

The Section IX is commendably comprehensive. The acknowledgment of:
- Short record length
- Exploratory margin
- Failed calibration gate
- Synthetic-only benchmark
- HAC bandwidth floor disclosure

...represents the minimum expected from a rigorous paper. However, the paper should additionally address:
- **Effective sample size** given high lag-1 autocorrelation (0.993).
- **Assumption of stationarity** over 2021–2025 (the Bay of Bengal experienced unusual heat anomalies in 2024 that could violate this).
- **Why the TOST threshold is α=0.05** when this is a one-sided equivalence test; some practitioners use α=0.025 for a more conservative test.

---

## 10. Required Revisions Before Acceptance

**Critical (must address):**
1. Add effective-$N$ calculation to show the impact of high autocorrelation on inference.
2. Add physical justification or additional bandwidth sensitivity for the floor of 7 lags.
3. Add a discussion of non-stationarity risk in the Bay of Bengal 2021–2025 period.
4. Clarify bootstrap B=200 choice rationale (why not B=500 function default?).
5. Add citations for ARGO in the colocation section.

**Major (should address):**
6. Split Table III by dimension group for readability.
7. Add comparison to at least one alternative uncertainty method.
8. Explain zero-covariance assumption magnitude for the specific representations used.
9. Add effective sample size in Table II.

**Minor:**
10. Ensure RSI sub-table gets a formal Table number.
11. Add "not established as different from zero" language consistently when reporting the trend.
12. Confirm all references are cited in text (Riser, Roemmich, Trenberth not explicitly cited).

---

## Final Assessment

The paper presents a well-engineered, reproducible framework with an unusually honest treatment of its limitations. The core statistical machinery is sound. The five-year pilot study is too short for scientific conclusions but appropriate for framework demonstration. The failed calibration gate is reported transparently.

The paper will be publishable after addressing the effective-$N$ issue, the HAC bandwidth floor justification, and the non-stationarity risk discussion. The honest INCONCLUSIVE classification and RSI design ceiling explanation are strengths that distinguish this work from typical SST trend papers.

**Accept after major revision.**
