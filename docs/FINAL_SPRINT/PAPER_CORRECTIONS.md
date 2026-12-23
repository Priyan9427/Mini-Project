# Paper Corrections

Written 2026-12-18. The original files were not changed. Each entry gives the old text, the new text and the reason.

Updated later on 2026-12-18 after decisions SDR-010 to SDR-014 (`SCIENTIFIC_DECISIONS.md`): the main trend now includes
the semiannual cycle and is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags); the tolerance is exploratory; the RSI is 0.5996.
Attribution claims stay withdrawn: no cause, and no percentage shares.
Evidence for each point is in `CLAIM_TO_EVIDENCE_MATRIX.md`.

**Documents covered**
1. Review 1 report (.docx), the main paper
2. Review 1 slides
3. Concept note, `OceanX(1).pdf`
4. Planning memos: Executive Summary and Prior Work

**Reasons, by code**

| Code | Reason |
|---|---|
| AI | The system has no AI, language model or machine-learning component. It runs fixed statistical rules |
| CAUSE | Changing one dimension and seeing a different result shows association. It does not show cause |
| LABELS | The system reports stable, unstable, directional reversal, inconclusive or unsupported. "Inconclusive" is missing from the paper and is the most common real outcome |
| SOURCE | The main result uses OISST alone. Two ARGO-OISST comparisons exist: a descriptive one (January 2024), and a trend comparison run outside the application (2021-2025) that resolved no effect |
| SPLIT | Removing a source changes the evidence itself. It is not another representation of the same evidence |
| NAME | The built dimension is "spatial subdomain", not "observation subsets" |
| PRIOR | Close earlier work exists, so "first" and "no prior work" are unsafe |

## 1. Review 1 report

### Abstract

**1.1** (AI, SOURCE)
- Old: "addresses this issue by adding an AI-assisted representation-stability testing stage after the initial ocean investigation."
- New: "addresses this issue by adding an automated, rule-based stability-testing stage after the initial ocean investigation."

**1.2** (SOURCE)
- Old: "gathers the relevant observations from different sources, and performs an initial analysis to obtain an evidence-based finding."
- New: "gathers the relevant observations, and performs an initial analysis to obtain an evidence-based finding. The framework is designed for several sources; the main demonstration uses one satellite-based product, NOAA OISST v2.1. A separate experiment compares it with ARGO float data."

**1.3** (NAME, SPLIT)
- Old: "The testing covers several representation dimensions, including spatial scale, temporal scale, temporal window, depth, sampling density, observation subsets, and inclusion or removal of data sources."
- New: "The framework defines seven evidence dimensions: spatial resolution, temporal resolution, temporal window, spatial subdomain, sampling density, depth, and source composition. The first five can be run on satellite data. Depth is limited to description, and source composition is defined but not run."

### Section 1, Introduction

**1.4** (CAUSE)
- Old: "If a new one is found, the dimension of the representation at which that change was caused is identified automatically by the system."
- New: "If the finding differs, the system reports which dimension is associated with the difference."

**1.5** (CAUSE)
- Old: "they shall be determining whether the particular findings have been confirmed or contradicted depending upon the various representations of the input data."
- New: "researchers can assess whether a finding is consistent across the tested representations of the input data."
- Extra reason: agreement across representations of the same data does not confirm a finding.

### Section 2, Literature review

**1.6** (CAUSE)
- Old: "it is able to pinpoint which representation factors are responsible for the change in conclusion."
- New: "it reports which dimensions are associated with differences in the conclusion."

**1.7** Section 2.1 (PRIOR)
- Old: "This is the main research gap that the proposed system addresses."
- New: "The proposed system addresses this gap for a single ocean finding. Close earlier work exists: Boyer et al. (2016) compared how ocean heat content trends change with mapping method, bias correction and baseline climatology."

**1.8** Section 2.4 (CAUSE)
- Old: "identification of the representation dimensions that contribute to such instability"
- New: "identification of the dimensions associated with such instability"

**1.9** Section 2.5 (AI)
- Old: "Instead, AI is used to support specific parts of the investigation, such as understanding the research question, organizing relevant evidence, coordinating the investigation, summarizing results, and explaining the findings in a way that researchers can understand."
- New: "OceanX does not use AI methods. The researcher writes the question and selects the configuration. The system then runs a fixed sequence: quality control, regression, uncertainty estimation, equivalence testing and reporting."

**1.10** Section 2.5 (AI)
- Old: "In OceanX, AI is therefore used as a supporting component inside a controlled analytical workflow that acts as a scientific decision-maker instead of an autonomous one. It can aid in interpreting the research objective, organizing evidence, coordinating the investigation, and presenting the results."
- New: "OceanX is therefore a controlled analytical workflow. Its labels follow from predefined statistical rules, and the researcher makes the scientific judgement."

**1.11** Section 2.5 (AI)
- Old: "By combining the AI-assisted investigation support and predefined representation testing,"
- New: "By combining a controlled workflow with predefined configuration testing,"

If section 2.5 is kept as background on AI in science, say plainly that OceanX does not use it. Otherwise remove it, with
reference [5].

### Section 4, Objectives and scope

**1.12** (AI, SOURCE)
- Old: "The project aims to design an implementation of an AI-assisted system that conducts representation-stability testing after an initial investigation utilizing the data from multiple ocean sources."
- New: "The project aims to design and implement an automated, rule-based framework that tests the stability of an ocean finding after an initial investigation. It is designed for multiple ocean sources; its main demonstration uses one."

**1.13** (LABELS)
- Old: "A finding may remain stable, become weaker, disappear, reverse direction, or change to a different explanation."
- New: "Each comparison is reported as stable, unstable, a directional reversal, inconclusive or unsupported. Inconclusive means the data are not precise enough to decide; it does not mean stable."

**1.14** (SPLIT)
- Old: "Besides, source-removal testing can also be used to investigate whether a finding is significantly dependent on a specific observation source."
- New: "Source composition is treated separately from representation. Source-removal testing is designed to show whether a finding depends on one observation source, but the system does not yet run it. It needs separate source records, because OISST already combines satellite, ship, buoy and Argo data."

Keep this sentence. It is correct and is the model for the rest: "without postulating that the altered representation
prompted the scientific phenomenon."

### Section 5, Methodology

**1.15** (LABELS)
- Old: "classifying it as stable, weakened, disappeared, reversed, or changed to support an alternative explanation."
- New: "classifying it as stable, unstable, directional reversal, inconclusive or unsupported."

**1.16** (CAUSE, NAME)
- Old: "the system performs the instability attribution procedure to identify which representation dimension is responsible for the change, such as spatial scale, temporal scale, depth, sampling, observation subsets, or source dependencies."
- New: "the system reports each dimension's share of the observed differences. The shares come from changes made one at a time and cover temporal resolution, spatial resolution and sampling. They do not identify a cause, do not cover combined changes, and are not meaningful when the differences are below the tolerance of 0.010 °C per year."
- Note: the application still shows percentages when the differences are below the tolerance. Do not quote them in the paper.

**1.17** Workflow figure (LABELS)
- Old: the figure ends in "Stable / Unstable".
- New: add "Inconclusive" and "Unsupported" as end points.

### Section 6.1, Functional requirements

**1.18**
- Old: "Accuracy – Ensure that stability and instability classifications are derived from the underlying analytical results and predefined comparison criteria."
- New: "Rule-based classification – Ensure that stability classifications are derived from the underlying analytical results and predefined comparison criteria."
- Reason: the requirement describes traceable rules. No accuracy has been shown on real data.

**1.19** (LABELS)
- Old: "Detect whether the finding remains stable, becomes weaker, disappears, reverses direction, or changes to a different explanation."
- New: "Classify each comparison as stable, unstable, directional reversal, inconclusive or unsupported."

### References

**1.20** Reference [8]
- Old: "J. T. Williams et al., "Data Interoperability Between Elements of the Global Ocean Observing System," Frontiers in Marine Science, vol. 6, Article 442, 2019."
- New: "D. Snowden et al., "Data Interoperability Between Elements of the Global Ocean Observing System," Frontiers in Marine Science, vol. 6, Article 442, 2019, doi: 10.3389/fmars.2019.00442."
- Reason: no author named Williams is on that paper.

**1.21** Add
- "T. Boyer et al., "Sensitivity of Global Upper-Ocean Heat Content Estimates to Mapping Methods, XBT Bias Corrections, and Baseline Climatologies," Journal of Climate, vol. 29, no. 13, pp. 4817-4842, 2016."
- Reason: closest earlier work found in this audit.

**1.22** Citations in the text
- None of the eight references is cited in the text. Add each number where it is used, or remove the reference.
- The methods also need Huang et al. 2021 (OISST v2.1), Newey and West 1987, Kunsch 1989 and Schuirmann 1987.

**1.23** Abbreviations
- Remove CV, LLM and ML. The text does not use them.

## 2. Review 1 slides

| No. | Slide | Old | New | Reason |
|---|---|---|---|---|
| 2.1 | 5 | "Build an AI-assisted workflow that evaluates whether an ocean finding remains consistent across predefined, scientifically defensible representations." | "Build an automated, rule-based workflow that evaluates whether an ocean finding remains consistent across predefined, defensible configurations of its evidence." | AI |
| 2.2 | 5 | "Detect stable, weakened, disappeared, reversed, or differently explained conclusions." | "Classify each comparison as stable, unstable, directional reversal, inconclusive or unsupported." | LABELS |
| 2.3 | 6 | "CAUSE OF INSTABILITY: Attribute the exact dimension responsible for the change." | "ASSOCIATED DIMENSION: Report each dimension's share of the observed differences." | CAUSE |
| 2.4 | 6 | "STABILITY / INSTABILITY DETECTION: Identify if the conclusion flips, weakens, or disappears." | "STABILITY CLASSIFICATION: Stable, unstable, directional reversal, inconclusive or unsupported." | LABELS |
| 2.5 | 7 | "The system can distinguish stable findings from findings that weaken, disappear, reverse, or change explanation." | "The system separates stable findings from unstable ones and says when the data cannot decide." | LABELS |
| 2.6 | 18 | "Detect stable, weaker, disappeared, reversed, or differently explained findings." | Same as 2.2 | LABELS |
| 2.7 | 21 | "Develops an AI-assisted infrastructure for analysing heterogeneous ocean data." | "Develops a reproducible, rule-based framework for testing ocean findings." | AI |
| 2.8 | 21 | "Integrates ARGO, satellite, marine sensor and historical datasets." | "Reads satellite, ARGO and RAMA data. The main result uses satellite-based data only." | SOURCE |

## 3. Concept note

| No. | Section | Old | New | Reason |
|---|---|---|---|---|
| 3.1 | 1 | "identify exactly which representation choices cause the conclusion to change?" | "report which choices are associated with a change in the conclusion?" | CAUSE |
| 3.2 | 2 | "We propose an AI-assisted end-to-end system that performs Representation-Stability Testing after an initial ocean investigation." | "We propose an automated, rule-based framework that tests the stability of a finding after an initial ocean investigation." | AI |
| 3.3 | 2 | "Which representation dimension caused the change." | "Which dimension is associated with the change." | CAUSE |
| 3.4 | 3.3 | "It identifies the cause:" | "It reports the associated dimension:" | CAUSE |
| 3.5 | Table | "Identifying which representation dimension caused instability" | "Reporting each dimension's share of observed differences" | CAUSE |
| 3.6 | 6 | "CAUSE OF INSTABILITY" | "ASSOCIATED DIMENSION" | CAUSE |
| 3.7 | 6 | "explicitly identifies when and why that finding becomes unstable." | "reports when a finding differs and which dimension is associated with the difference." | CAUSE |
| 3.8 | 3.4, 3.5 | Finding A/B example and the HIGH / LOW profile | Add the label "Hypothetical example, not a result" | No such result exists |

## 4. Planning memos

| No. | Memo | Old | New | Reason |
|---|---|---|---|---|
| 4.1 | Executive Summary | "if varying spatial resolution causes a flip, we say “spatial scale” is the cause." | "if the label changes when spatial resolution varies, we report spatial scale as the associated dimension." | CAUSE |
| 4.2 | Executive Summary | "pinpoint which config dimension(s) caused it" | "report which configuration dimensions are associated with it" | CAUSE |
| 4.3 | Executive Summary | "first unified stability profiling," | "a unified stability profile for one ocean finding," | PRIOR |
| 4.4 | Prior Work | "any change in the finding is due purely to the evidence variation." | "any change in the finding is associated with the evidence variation, within sampling uncertainty." | CAUSE |
| 4.5 | Prior Work | "Summarize which dimensions caused changes." | "Summarize which dimensions are associated with changes." | CAUSE |
| 4.6 | Prior Work | "no work explicitly analyzes finding stability under comprehensive evidence representation changes in oceanography." | "we found no general framework for this in oceanography. Boyer et al. (2016) is a close example for ocean heat content." | PRIOR |
| 4.7 | Prior Work | "No prior system specifically targets" | "We did not find a system that specifically targets" | PRIOR |

Both memos also contain unresolved citation markers and several references that are wrong or could not be found. They are
listed in section 5 of the matrix. Do not copy references from the memos into the paper.

## 5. Text to add to the paper

The quoted passages (lines starting with `>`) and the two tables are ready to paste. Terms are defined once, in 5.2 and 5.3.
"Source" lines are for checking and are not part of the paper.

### 5.1 Contribution

> OceanX is a methodological framework for testing whether an ocean finding holds when its evidence is configured
> differently. It applies ideas from multiverse and specification-curve analysis, and from observing system experiments, to a
> single ocean finding. It records how evidence is represented separately from which sources compose it. It uses established
> statistics and introduces no new statistical method or AI algorithm.

### 5.2 Definitions (owner to confirm)

> **Representation** is how the same observations are transformed, for example to a coarser grid or weekly means. **Evidence
> selection** is which part of one source is used: time window, subdomain, sampling density or depth range. **Composition** is
> which sources contribute.

### 5.3 Methods

> **Data.** Daily sea surface temperature came from NOAA OISST v2.1 on a 0.25° grid over 5-15°N, 80-90°E, from 1 January 2021
> to 31 December 2025 (1,826 days, 1,517 ocean cells). Each day was reduced to one area-weighted regional mean.
>
> **Trend model.** We fitted a linear trend, an annual cycle and a semiannual cycle by least squares. Standard errors used
> the Newey-West (HAC) method, which allows for correlation between nearby days up to a chosen lag, the bandwidth. We
> report bandwidths of 8 (the software default), 30, 60, 90 and 180 days, and a moving-block bootstrap with blocks of 30,
> 79 and 180 days. The software's default model has the annual cycle only. A planned comparison decided whether to add
> the semiannual cycle. Its rule, written before the comparison was computed but after both trends had been seen, required
> the cycle to recur in every year, to improve the prediction of each held-out year, to remove a bias in simulated series
> with a known trend, and to cost little accuracy when absent. All four conditions held. We also checked, in simulation,
> how often nominal 95% intervals contain the true trend.
>
> **Comparing configurations.** Each alternative was analysed with the same procedure, and its trend was compared with the
> baseline trend. Most alternatives change one aspect of the evidence; three change two. Uncertainty came from a
> moving-block bootstrap with 200 replications, which resamples blocks of consecutive residuals. Where two series share the
> same days, the same blocks were used for both.
>
> **Labels.** The tolerance is ±0.010 °C per year. It was declared without a derivation, so we treat it as exploratory
> and report how the labels change with it. A comparison is *stable* if the 90% interval of the
> trend difference lies inside the tolerance. It is *unstable* if the difference is at least 0.010 and its 95% interval
> excludes zero. It is a *directional reversal* if the trends have opposite signs and both the trends and their difference
> are clear of zero. Otherwise it is *inconclusive*. It is *unsupported* if the data cannot answer the question.
>
> **Source experiment.** We compared three monthly series for 2021-2025: OISST over the whole box, OISST at the dates and
> positions of ARGO profiles, and ARGO temperature near 5 m (3,003 profiles, 57 floats). The second minus the first is the
> sampling effect. The third minus the second is the source effect. We computed five 95% intervals for each effect: three
> HAC bandwidths and two bootstrap block lengths. An effect is *resolved* only if the widest interval excludes zero. This
> experiment ran as a separate script, outside the OceanX application.
>
> **Depth experiment.** We applied the same interval rule to monthly temperatures at seven depths from 20 to 500 m at the
> RAMA mooring at 8°S, 67°E, for 2016-2020. The site is in the southwest Indian Ocean, outside the study region. Different
> depths are different quantities, so no stability label was assigned.
>
> **Synthetic cases.** We built data with known answers: a stable finding (Case A), a finding that depends on one source
> (Case B), an instability that appears only when two changes are combined (Case C), and three further scenarios. Each used
> 20 random seeds.
>
> **Planning.** The plans for the source and depth experiments and for Cases A to C were written before their results were
> computed. The three further scenarios were planned after the Case A results were known.

Source: `REAL_DATA_EXPERIMENT_REPORT.md`, `DEPTH_SENSITIVITY_EXPERIMENT.md`, `SYNTHETIC_VALIDATION_REPORT.md`, README section 4.

### 5.4 Results

> **Baseline trend.** With annual and semiannual cycles the trend is +0.058 °C per year (Table 1). The semiannual cycle
> has an amplitude of 0.6 to 0.8 °C in every year, with maxima around 1 May and 31 October. Leaving it out raises the
> five-year trend to +0.081, and in simulation that omission produced a bias of +0.020 to +0.024 °C per year. The p values
> with the semiannual cycle are small, but the intervals behind them are too narrow: in simulation, nominal 95% intervals
> contained the true trend in only 37% to 85% of series. The simulated standard error of the trend was 0.030 to
> 0.055 °C per year, so the trend is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags).

Table 1. Trend, and its p value at each bandwidth

| Seasonal model | Trend (°C per year) | 8 days | 30 days | 60 days | 90 days | 180 days |
|---|---|---|---|---|---|---|
| Annual and semiannual cycles (main model) | +0.0575 | <0.0001 | 0.005 | 0.015 | 0.025 | 0.059 |
| Annual cycle only | +0.0807 | 0.0015 | 0.0637 | 0.121 | 0.113 | 0.023 |

The p values are nominal. In simulation they are too small (see text).

> **Alternative configurations.** Of 22 experiments, 3 were stable, 18 were inconclusive and 1 was unsupported. None was
> unstable or reversed. The three stable results are coarser grids (0.5°, 1° and 2°), whose trends were within 0.0001 °C per
> year of the baseline. The labels are the same for any tolerance from 0.001 to 0.020 °C per year, and the same
> with or without the semiannual cycle. This is mainly a consistency check, because an area-weighted regional mean changes little when the
> grid is first averaged with the same weights. The standard errors of the 18 inconclusive results were too large for a
> stable label to be possible.
>
> **Weekly and monthly averaging.** Equivalence within the tolerance is not testable for weekly and monthly averaging with
> five years of data. We estimate that 16 to 40 years would be needed. These comparisons are evidence neither for nor
> against stability.
>
> **Smaller region.** For the subdomain 6-14°N, 82-88°E, the label depended on the bootstrap seed: stable for 38 of 60 seeds
> and inconclusive for 22.
>
> **Source and sampling.** Neither effect was resolved (Table 2). When only night profiles were used, a check planned in
> advance, both effects excluded zero with opposite signs. We therefore draw no fixed conclusion about source or sampling.
> Changing the seasonal model moved the OISST trend by -0.023 °C per year, more than either effect in the main analysis.

Table 2. Effects on the 2021-2025 trend (°C per year, widest 95% interval)

| Effect | All profiles | Night profiles only |
|---|---|---|
| Sampling | -0.010 (-0.032 to +0.012) | -0.030 (-0.053 to -0.007) |
| Source | +0.016 (-0.003 to +0.035) | +0.026 (+0.007 to +0.045) |

> **Depth.** At the RAMA mooring, no trend was resolved at any of the seven depths, and none of the three differences from
> 20 m was resolved. For example, 80 m minus 20 m was +0.632 °C per year (-0.229 to +1.493). This does not show that the
> depths changed alike.
>
> **Synthetic cases.** In Case A, changes of grid, sampling and subdomain were labelled stable in all 20 seeds. Weekly and
> monthly averaging were inconclusive in all 20, although the true finding was stable. In Case B, removing any source was
> flagged in all 20 seeds, but the label did not show which source was at fault. The test script combined the sources,
> because OceanX does not run source removal. In Case C, the combined change was detected in all 20 seeds when it was
> tested. However, the attribution step assigned 100% to spatial resolution in every seed. **Case C therefore failed its
> pass rule.** In the further scenarios, a true reversal at realistic noise was labelled unstable in all 20 seeds and never
> as a reversal. The results matched our predictions, but we made those predictions by studying the code. The match is not
> validation of the method.
>
> **Overall.** The overall result is inconclusive.

Source: README section 8.1; `SEASONAL_MODEL_EVALUATION.md`; `docs/evidence/sensitivity_results.json`;
`docs/evidence/margin_sensitivity/results.json`; the three reports above. The January 2024 ARGO-OISST
comparison in the application (294 pairs on 23 days, mean difference +0.07 °C) is descriptive and can be left out.

### 5.5 Limitations

> 1. **Scope.** The main result covers one variable, one product, one region and five years. Five years cannot separate a
>    long-term trend from year-to-year variability.
> 2. **Seasonal model.** The semiannual cycle was added after the first trend had been seen, under a rule written before
>    the comparison was computed. The software still runs the annual model by default, and its built-in diagnostic for
>    the omission was inconclusive on these data.
> 3. **Short bandwidth.** Residuals are still strongly correlated after the default 8 days (0.87). In the depth experiment,
>    the default would have made seven of ten intervals exclude zero; with 180 and 365 days, none did.
> 4. **Narrow intervals.** In a synthetic check of the interval rule used for the source and depth experiments, nominal 95%
>    intervals contained the true value only 69% to 87% of the time. This calls for caution, including about the night-only
>    result.
> 5. **Tolerance.** The tolerance was declared, not derived from a published requirement. It equals the GCOS threshold for
>    the stability of a sea surface temperature record (0.1 K per decade), but that requirement concerns the drift of a data
>    record, not agreement between analyses. The unstable label tests the
>    difference against zero, not against the tolerance, so a true difference inside the tolerance can be called unstable.
> 6. **What can be tested.** Five of the seven dimensions can be run. Time windows need daily data, more than one calendar
>    month and a span of at least 365.25 days. Depth is limited to description, and source composition is defined but not run.
> 7. **Source independence.** OISST uses Argo data in its bias correction, so agreement would not be independent
>    confirmation. The source effect also mixes depth, instrument, time of day, and point against grid-cell measurement.
> 8. **Single changes.** Shares of observed differences come from changes made one at a time. They do not show a cause and
>    can miss combined effects, as Case C shows.
> 9. **Summary score.** The Representation Stability Index (RSI) averages the comparison scores. It is provisional. For the
>    main four alternatives it is 0.5996, and it cannot exceed about 0.60 with five years of data, even if the finding is
>    perfectly stable.
> 10. **Calibration.** Calibration of the seasonal diagnostic is CALIBRATION_ACCEPTED under the governing unconditional
>     false-alarm rate metric: 60/4,000 = 1.500% at the inclusive 1.5% corridor boundary. The conditional rate (60/3,982 = 1.507%)
>     is a historical finite-sample note retained as an audit trail. The stability labels themselves have not been calibrated.
> 11. **Synthetic data.** The synthetic cases have no coastlines, spatially correlated noise or semiannual cycle, so they are
>     easier than real data.

### 5.6 Conclusion

> OceanX shows how a finding depends on the way its evidence is configured. For the Bay of Bengal trend, the estimate
> depends on the seasonal model, the five-year trend is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags), and most configuration
> comparisons are too imprecise to decide. The result is inconclusive.

## 6. Reproducibility paragraph

> Each experiment stores its configuration, seeds and data hashes, and can be replayed. Replay recomputes the result and
> compares every reported value within 1e-12. In a browser test on synthetic data with known trends, the software
> recovered the true baseline trend (0.202 °C per year) within 0.005, labelled a planted regional difference unstable,
> and replayed the run with matching values. Repeat runs of the two real-data experiments gave byte-identical output.
> These checks show that the software is repeatable. They do not validate the scientific conclusions.

The title's "Multisource Ocean Evidence" is left unchanged, because it appears to be the registered project title. If it
stays, the abstract must say that the main demonstration uses one product (1.2).
