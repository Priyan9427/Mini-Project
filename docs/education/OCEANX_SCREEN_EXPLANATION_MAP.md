# OceanX V2 — Screen Explanation Map

**Document ID:** `DOC-EDU-SCREENMAP`
**Version:** 1.0.0
**Date:** 2026-12-14
**Status:** CONTRACT DOCUMENT (mirrors the rendered page explanations)
**Content sync:** 2026-12-17 — capability and multisource wording aligned with
`scientificGovernance.ts` and the seven-dimension evidence package.
**Content sync:** 2026-12-18 — RSI wording aligned with SDR-010 in
`../FINAL_SPRINT/SCIENTIFIC_DECISIONS.md`.
**Content sync:** 2026-12-19 — `source_composition` capability updated from
SCHEMA_ONLY to PARTIALLY_IMPLEMENTED to match `dimensions.py` and
`SEVEN_DIMENSION_STATUS.md` (composition_pipeline with API routes operational
since commit 47043e3).
**Companion documents:** `OCEANX_BEGINNER_GUIDE.md`,
`../validation/BEGINNER_FRIENDLY_EXPERIENCE_DELIVERY.md`

---

> Note (18 December 2026, SDR-010 to SDR-012 in
> `../FINAL_SPRINT/SCIENTIFIC_DECISIONS.md`): the reported provisional RSI is
> 0.5995581764290283; 0.5959143907173985 is withdrawn. The ±0.010 °C/yr margin
> shown on several screens is exploratory; no source justifies it. The trend,
> HAC SE and p value on steps 4-6 come from the app's default annual-only run
> (`model_a`). The primary trend estimate is +0.0575 °C/yr with the semiannual
> cycle, and the trend is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags). The p values
> are not evidence of warming.

## 1. Purpose and contract

Each screen in OceanX renders one page-level explanation panel ("About this
screen"). The wording lives in exactly one place,
`frontend/src/education/screenExplanations.ts`, and this map is its written
mirror. Every entry answers the same seven questions:

1. What am I looking at?
2. Why does this screen exist?
3. What should I do here?
4. What do the displayed values mean?
5. What should I understand before moving on?
6. What does this screen **not** establish?
7. What are the Research View details (method and evidence)?

The panel is rendered once by `App.tsx` for every tab, so a screen cannot omit
its explanation, and a shared tab explains its several workflow steps with one
consistent description plus a step chip. Simple View shows the plain-language
title and wording; Research View shows the formal title, formal term labels and
the method section expanded.

The explanation layer is presentation only. It never computes, reclassifies or
writes a scientific value, and `screenTerms()` resolves glossary ids at import
time so an unknown term fails the build/test rather than rendering silently.

## 2. Workflow order at a glance

| Step | Category | Section | Title | Key metric |
|---|---|---|---|---|
| 1 | Framing | Project Framing, Research Question & Study Domain | Project Framing & Research Question | NOAA OISST v2.1 • Bay of Bengal Pilot |
| 2 | Domain | Project Framing, Research Question & Study Domain | Study Definition & Domain Horizon | 1,517 Ocean Cells • 1,826 Days (Ref) |
| 3 | Ingestion | Physical Production NetCDF Archive & Coverage Inspection | Physical Production NetCDF Archive | 1,826 Cache NetCDF Files • 0 Missing |
| 4 | Baseline | Baseline, Controlled Alternatives & Re-estimation Matrix | Observational Finding Formulation | Ref Baseline: +0.08074 °C/yr (SE 0.02540) |
| 5 | Representations | Baseline, Controlled Alternatives & Re-estimation Matrix | Controlled Alternative Representations | 5 Representations (SDR-003) |
| 6 | Sensitivity | Baseline, Controlled Alternatives & Re-estimation Matrix | Re-estimation Matrix Across Representations | Max |Δtrend| = 0.00130 °C/yr (Ref) |
| 7 | Inference | TOST Equivalence Testing & Representation Stability Index | TOST Stability Analysis (Equivalence) | 2 STABLE • 2 INCONCLUSIVE • 0 REVERSALS |
| 8 | Metric | Representation Sensitivity Index & Share of Observed Differences | Representation Sensitivity Index (Option A) | Reported provisional RSI 0.5996 |
| 9 | Attribution | Representation Sensitivity Index & Share of Observed Differences | Share of Observed Differences by Dimension | Both differences below ±0.010 °C/yr (Ref) |
| 10 | Multisource | In-Situ Source Inventory & Descriptive ARGO-OISST Colocation (January 2024) | In-Situ Source Inventory (Descriptive) | 57 ARGO Profiles • 8,152 QC Levels |
| 11 | Diagnostic | In-Situ Source Inventory & Descriptive ARGO-OISST Colocation (January 2024) | Descriptive Colocation Diagnostic | ARGO − NOAA: +0.070436 °C (UNSUPPORTED TOST) |
| 12 | Synthesis | In-Depth Researcher Interpretation (Sections A-H) | In-Depth Researcher Interpretation | Sections A to H Synthesized |
| 13 | Reproducibility | Cryptographic Provenance Audit & Replay Verification | Provenance Audit & Replay Verification | Replay Ledger Audited (< 1e-12 Target) |

## 3. Step-by-step explanations (all 13 steps)

### Step 1 of 13 — Project Framing & Research Question

**Section:** Overview: the question and the study area
**Category:** Framing
**Stage summary:** Does an oceanographic warming trend remain stable when identical satellite evidence is represented across alternative spatial and temporal scales?
**Stage metric:** NOAA OISST v2.1 • Bay of Bengal Pilot
**Shared section:** this section covers steps 1, 2; the description below applies to all of them.

1. **What am I looking at?** This page states the question the whole project asks, and pins down exactly which patch of ocean and which time period the answer applies to.
2. **Why does this screen exist?** A stability claim only means something relative to a fixed question, area and period. This screen fixes all three before any number appears.
3. **What should I do here?** Read the question and the study box first. Then look at the workspace summary to see whether any experiment exists yet. If none does, nothing further on the page is a result.
4. **What do the displayed values mean?**

   - **Study domain:** The latitude/longitude box being studied: 5.0-15.0°N, 80.0-90.0°E, with 1,517 of 1,600 grid cells admitted as ocean after land masking.
   - **Reference period:** The documented 5-year pilot window (2021-01-01 to 2025-12-31, 1,826 days). Labelled as reference unless a live experiment supplies its own window.
   - **Representation Stability Index (RSI):** A 0-1 score for how well the finding survives regrouping. Only meaningful with its source label: reported provisional RSI, persisted investigation, recomputed profile, or recomputed from this experiment.
   - **Scientific status chips:** INCONCLUSIVE, CALIBRATION_NOT_ACCEPTED and SCIENTIFICALLY_VALIDATED = 0 describe the project as a whole, not this screen.

5. **What should I understand before moving on?** OceanX is testing whether a warming estimate depends on how the data are grouped. It is not trying to prove that the ocean is warming, and it has not validated its own method.
6. **What does this screen NOT establish?**

   - The research question is not a hypothesis test result; nothing on this page is evidence.
   - Reference-guide values describe the documented pilot, not the experiment you have selected.
   - An RSI of any value does not establish calibration acceptance or scientific validation.

7. **Research View details (method and evidence)**

   - Domain: 40 x 40 cells at 0.25°, 1,517 admitted ocean cells, effective ocean area 1,152,651.66 km² (docs/SCIENTIFIC_METHODOLOGY.md §1).
   - Reported provisional RSI 0.5995581764290283 is the mean of the four specified scores (SDR-010). The earlier value 0.5959143907173985 has no traceable origin and is withdrawn.
   - Calibration gate: CALIBRATION_NOT_ACCEPTED, pending a documented residual defect; SCIENTIFICALLY_VALIDATED = 0.

**Key terms:** `research_question`, `study_domain`, `rsi`, `rsi_source`, `reference_guide`, `live_result`, `calibration`, `inconclusive`

**Next step:** Check the data archive next

**Implementation source:** DashboardView; demonstrationStages.ts steps 1-2

### Step 2 of 13 — Study Definition & Domain Horizon

**Section:** Overview: the question and the study area
**Category:** Domain
**Stage summary:** Bay of Bengal domain (5.0°N–15.0°N, 80.0°E–90.0°E; 1,600 grid cells: 1,517 ocean / 83 land masked) over 2021-01-01 to 2025-12-31.
**Stage metric:** 1,517 Ocean Cells • 1,826 Days (Ref)
**Shared section:** this section covers steps 1, 2; the description below applies to all of them.

1. **What am I looking at?** This page states the question the whole project asks, and pins down exactly which patch of ocean and which time period the answer applies to.
2. **Why does this screen exist?** A stability claim only means something relative to a fixed question, area and period. This screen fixes all three before any number appears.
3. **What should I do here?** Read the question and the study box first. Then look at the workspace summary to see whether any experiment exists yet. If none does, nothing further on the page is a result.
4. **What do the displayed values mean?**

   - **Study domain:** The latitude/longitude box being studied: 5.0-15.0°N, 80.0-90.0°E, with 1,517 of 1,600 grid cells admitted as ocean after land masking.
   - **Reference period:** The documented 5-year pilot window (2021-01-01 to 2025-12-31, 1,826 days). Labelled as reference unless a live experiment supplies its own window.
   - **Representation Stability Index (RSI):** A 0-1 score for how well the finding survives regrouping. Only meaningful with its source label: reported provisional RSI, persisted investigation, recomputed profile, or recomputed from this experiment.
   - **Scientific status chips:** INCONCLUSIVE, CALIBRATION_NOT_ACCEPTED and SCIENTIFICALLY_VALIDATED = 0 describe the project as a whole, not this screen.

5. **What should I understand before moving on?** OceanX is testing whether a warming estimate depends on how the data are grouped. It is not trying to prove that the ocean is warming, and it has not validated its own method.
6. **What does this screen NOT establish?**

   - The research question is not a hypothesis test result; nothing on this page is evidence.
   - Reference-guide values describe the documented pilot, not the experiment you have selected.
   - An RSI of any value does not establish calibration acceptance or scientific validation.

7. **Research View details (method and evidence)**

   - Domain: 40 x 40 cells at 0.25°, 1,517 admitted ocean cells, effective ocean area 1,152,651.66 km² (docs/SCIENTIFIC_METHODOLOGY.md §1).
   - Reported provisional RSI 0.5995581764290283 is the mean of the four specified scores (SDR-010). The earlier value 0.5959143907173985 has no traceable origin and is withdrawn.
   - Calibration gate: CALIBRATION_NOT_ACCEPTED, pending a documented residual defect; SCIENTIFICALLY_VALIDATED = 0.

**Key terms:** `research_question`, `study_domain`, `rsi`, `rsi_source`, `reference_guide`, `live_result`, `calibration`, `inconclusive`

**Next step:** Check the data archive next

**Implementation source:** DashboardView; demonstrationStages.ts steps 1-2

### Step 3 of 13 — Physical Production NetCDF Archive

**Section:** Dataset Explorer: what data we have
**Category:** Ingestion
**Stage summary:** Inspect verified NetCDF daily files in data/cache/ against data/cache/cache_manifest.json SHA-256 checksums and geographic bounds.
**Stage metric:** 1,826 Cache NetCDF Files • 0 Missing


1. **What am I looking at?** A file-by-file view of the archived daily satellite files that feed the study, including checksum verification and the geographic area they cover.
2. **Why does this screen exist?** Before trusting any trend, the project must show that the files are the expected ones, unmodified, and that they actually cover the study area.
3. **What should I do here?** Confirm the file count and checksum status, then look at variable names and grid coverage. If the archive is empty or unverifiable, stop: later screens cannot supply real results.
4. **What do the displayed values mean?**

   - **Cache files / missing count:** How many daily NetCDF files are present versus expected. Zero missing means the documented reference archive is complete.
   - **SHA-256 checksum status:** A fingerprint match between each file and the cache manifest. It proves file identity, not scientific correctness.
   - **Grid coverage:** Which 0.25° cells have valid ocean values after the land-sea mask, and which are land or empty.
   - **Variables and units:** The physical quantity (bulk SST in °C) and coordinate variables in the NetCDF files.

5. **What should I understand before moving on?** Dataset verification is a prerequisite, not a result. A complete archive tells you the inputs are the expected ones; it says nothing about whether the analysis is scientifically valid.
6. **What does this screen NOT establish?**

   - A verified file is not a completed analysis, and file presence is not empirical ingestion into an experiment.
   - Checksums prove identity, not scientific accuracy of the underlying product.
   - Coverage maps describe availability, not the quality of any individual observation.

7. **Research View details (method and evidence)**

   - Cache integrity is verified against data/cache/cache_manifest.json by SHA-256 per file.
   - Grid: 40 x 40 cells at 0.25°, cell centres from 5.125°N/80.125°E; 1,517 ocean cells after the NOAA lsmask >= 0.50 rule.
   - Missing values stay NaN throughout; no zero filling is performed at ingest or aggregation.

**Key terms:** `historical_dataset`, `ocean_observation`, `spatial_coverage`, `temporal_coverage`, `dataset_catalog`, `ingested_records`, `sampling`

**Next step:** Define the baseline and alternative representations

**Implementation source:** DatasetExplorerView; demonstrationStages.ts step 3

### Step 4 of 13 — Observational Finding Formulation

**Section:** Representations: the same data, grouped five ways
**Category:** Baseline
**Stage summary:** Baseline representation (REP_0: 0.25° daily) in the 5-year Bay of Bengal pilot yields +0.08074 °C/year (HAC SE 0.02540). p = 0.0015 holds only at the default 8-day HAC bandwidth; it is 0.064 at 30 days. Adding a semiannual cycle gives +0.0575 °C/year.
**Stage metric:** Ref Baseline: +0.08074 °C/yr (SE 0.02540)
**Note (SDR-012):** this metric is the annual-only run. The primary estimate is +0.0575 °C/yr with the semiannual cycle; the trend is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags).
**Shared section:** this section covers steps 4, 5, 6; the description below applies to all of them.

1. **What am I looking at?** Five versions of the same satellite record, differing only in time step or map-square size, each with its own warming estimate.
2. **Why does this screen exist?** This is the comparison that makes the research question testable. Without alternative groupings there would be nothing for a stability claim to be stable across.
3. **What should I do here?** Start with the baseline row, then compare each alternative. Look at the trend and its uncertainty, not just the trend. Use the step banner to move between steps 4, 5 and 6 on this same screen.
4. **What do the displayed values mean?**

   - **Trend (°C/year):** The fitted linear warming rate from the annual-harmonic model. Positive means warming. Reference pilot baseline: +0.08074 °C/year with an annual cycle, +0.0575 °C/year with a semiannual cycle added.
   - **HAC standard error:** Uncertainty of the trend estimate after allowing for day-to-day carry-over. A smaller number means a more precise estimate, not a truer one.
   - **p value:** How unusual the estimated trend would be if there were no trend. It is not the probability that the finding is correct. The pilot value of 0.0015 holds only at the default 8-day HAC bandwidth; it is 0.064 at 30 days.
   - **N / sample count:** Number of valid time steps in that representation: about 1,826 daily, 262 weekly, 60 monthly for the reference period.
   - **Δtrend:** Difference between an alternative and the baseline, in °C/year. This is the quantity the stability test actually evaluates.
   - **Representation status:** Whether that representation was configured, executed and completed. A configured row is not evidence.

5. **What should I understand before moving on?** If all five estimates cluster within the ±0.010 °C/year tolerance, the finding is scale-robust for this design. The reference pilot spans +0.07944 to +0.08182 °C/year, a maximum difference of 0.00130 °C/year.
6. **What does this screen NOT establish?**

   - Five standard representations, eight configured defaults and the set actually executed are different counts and must not be mixed.
   - Agreement across representations does not establish that the trend is physically correct or that the method is calibrated.
   - A single representation cannot be stable on its own; stability is a relation between baseline and alternatives.

7. **Research View details (method and evidence)**

   - REP_0 daily 0.25°; REP_1 ISO weekly (>= 4 valid days); REP_2 calendar month (>= 15 valid days); REP_3 0.50° and REP_4 1.00° by area-weighted 2x2 and 4x4 block averaging with a 50% valid-area rule.
   - Model: y(t) = β0 + β1t + β2cos(ωt) + β3sin(ωt) + ε(t) via reduced QR; κ(X) > 1e12 or rank < 4 is rejected.
   - HAC covariance: Newey-West with Bartlett kernel; daily bandwidth m = 8 at N = 1,826.

**Key terms:** `baseline`, `representation`, `alternative_representation`, `spatial_resolution`, `temporal_resolution`, `harmonic_regression`, `hac_standard_error`, `configured_representation`, `executed_representation`, `reference_guide`

**Next step:** Test whether the differences are practically equivalent

**Implementation source:** RepresentationsView; demonstrationStages.ts steps 4-6

### Step 5 of 13 — Controlled Alternative Representations

**Section:** Representations: the same data, grouped five ways
**Category:** Representations
**Stage summary:** Four controlled OAT alternative representations per SDR-003: REP_1 (Weekly W-MON, N=262), REP_2 (Monthly MS, N=60), REP_3 (0.50°), REP_4 (1.00°).
**Stage metric:** 5 Representations (SDR-003)
**Shared section:** this section covers steps 4, 5, 6; the description below applies to all of them.

1. **What am I looking at?** Five versions of the same satellite record, differing only in time step or map-square size, each with its own warming estimate.
2. **Why does this screen exist?** This is the comparison that makes the research question testable. Without alternative groupings there would be nothing for a stability claim to be stable across.
3. **What should I do here?** Start with the baseline row, then compare each alternative. Look at the trend and its uncertainty, not just the trend. Use the step banner to move between steps 4, 5 and 6 on this same screen.
4. **What do the displayed values mean?**

   - **Trend (°C/year):** The fitted linear warming rate from the annual-harmonic model. Positive means warming. Reference pilot baseline: +0.08074 °C/year with an annual cycle, +0.0575 °C/year with a semiannual cycle added.
   - **HAC standard error:** Uncertainty of the trend estimate after allowing for day-to-day carry-over. A smaller number means a more precise estimate, not a truer one.
   - **p value:** How unusual the estimated trend would be if there were no trend. It is not the probability that the finding is correct. The pilot value of 0.0015 holds only at the default 8-day HAC bandwidth; it is 0.064 at 30 days.
   - **N / sample count:** Number of valid time steps in that representation: about 1,826 daily, 262 weekly, 60 monthly for the reference period.
   - **Δtrend:** Difference between an alternative and the baseline, in °C/year. This is the quantity the stability test actually evaluates.
   - **Representation status:** Whether that representation was configured, executed and completed. A configured row is not evidence.

5. **What should I understand before moving on?** If all five estimates cluster within the ±0.010 °C/year tolerance, the finding is scale-robust for this design. The reference pilot spans +0.07944 to +0.08182 °C/year, a maximum difference of 0.00130 °C/year.
6. **What does this screen NOT establish?**

   - Five standard representations, eight configured defaults and the set actually executed are different counts and must not be mixed.
   - Agreement across representations does not establish that the trend is physically correct or that the method is calibrated.
   - A single representation cannot be stable on its own; stability is a relation between baseline and alternatives.

7. **Research View details (method and evidence)**

   - REP_0 daily 0.25°; REP_1 ISO weekly (>= 4 valid days); REP_2 calendar month (>= 15 valid days); REP_3 0.50° and REP_4 1.00° by area-weighted 2x2 and 4x4 block averaging with a 50% valid-area rule.
   - Model: y(t) = β0 + β1t + β2cos(ωt) + β3sin(ωt) + ε(t) via reduced QR; κ(X) > 1e12 or rank < 4 is rejected.
   - HAC covariance: Newey-West with Bartlett kernel; daily bandwidth m = 8 at N = 1,826.

**Key terms:** `baseline`, `representation`, `alternative_representation`, `spatial_resolution`, `temporal_resolution`, `harmonic_regression`, `hac_standard_error`, `configured_representation`, `executed_representation`, `reference_guide`

**Next step:** Test whether the differences are practically equivalent

**Implementation source:** RepresentationsView; demonstrationStages.ts steps 4-6

### Step 6 of 13 — Re-estimation Matrix Across Representations

**Section:** Representations: the same data, grouped five ways
**Category:** Sensitivity
**Stage summary:** Reference 5-year trend estimates across all 5 representations span +0.07944 to +0.08182 °C/yr (max |Δtrend| = 0.00130 °C/yr).
**Stage metric:** Max |Δtrend| = 0.00130 °C/yr (Ref)
**Shared section:** this section covers steps 4, 5, 6; the description below applies to all of them.

1. **What am I looking at?** Five versions of the same satellite record, differing only in time step or map-square size, each with its own warming estimate.
2. **Why does this screen exist?** This is the comparison that makes the research question testable. Without alternative groupings there would be nothing for a stability claim to be stable across.
3. **What should I do here?** Start with the baseline row, then compare each alternative. Look at the trend and its uncertainty, not just the trend. Use the step banner to move between steps 4, 5 and 6 on this same screen.
4. **What do the displayed values mean?**

   - **Trend (°C/year):** The fitted linear warming rate from the annual-harmonic model. Positive means warming. Reference pilot baseline: +0.08074 °C/year with an annual cycle, +0.0575 °C/year with a semiannual cycle added.
   - **HAC standard error:** Uncertainty of the trend estimate after allowing for day-to-day carry-over. A smaller number means a more precise estimate, not a truer one.
   - **p value:** How unusual the estimated trend would be if there were no trend. It is not the probability that the finding is correct. The pilot value of 0.0015 holds only at the default 8-day HAC bandwidth; it is 0.064 at 30 days.
   - **N / sample count:** Number of valid time steps in that representation: about 1,826 daily, 262 weekly, 60 monthly for the reference period.
   - **Δtrend:** Difference between an alternative and the baseline, in °C/year. This is the quantity the stability test actually evaluates.
   - **Representation status:** Whether that representation was configured, executed and completed. A configured row is not evidence.

5. **What should I understand before moving on?** If all five estimates cluster within the ±0.010 °C/year tolerance, the finding is scale-robust for this design. The reference pilot spans +0.07944 to +0.08182 °C/year, a maximum difference of 0.00130 °C/year.
6. **What does this screen NOT establish?**

   - Five standard representations, eight configured defaults and the set actually executed are different counts and must not be mixed.
   - Agreement across representations does not establish that the trend is physically correct or that the method is calibrated.
   - A single representation cannot be stable on its own; stability is a relation between baseline and alternatives.

7. **Research View details (method and evidence)**

   - REP_0 daily 0.25°; REP_1 ISO weekly (>= 4 valid days); REP_2 calendar month (>= 15 valid days); REP_3 0.50° and REP_4 1.00° by area-weighted 2x2 and 4x4 block averaging with a 50% valid-area rule.
   - Model: y(t) = β0 + β1t + β2cos(ωt) + β3sin(ωt) + ε(t) via reduced QR; κ(X) > 1e12 or rank < 4 is rejected.
   - HAC covariance: Newey-West with Bartlett kernel; daily bandwidth m = 8 at N = 1,826.

**Key terms:** `baseline`, `representation`, `alternative_representation`, `spatial_resolution`, `temporal_resolution`, `harmonic_regression`, `hac_standard_error`, `configured_representation`, `executed_representation`, `reference_guide`

**Next step:** Test whether the differences are practically equivalent

**Implementation source:** RepresentationsView; demonstrationStages.ts steps 4-6

### Step 7 of 13 — TOST Stability Analysis (Equivalence)

**Section:** Stability Analysis: is each difference small enough?
**Category:** Inference
**Stage summary:** TOST against PROT = ±0.010 °C/yr: Spatial grids (paired SE) are STABLE; weekly and monthly aggregations (Method A independent SE) are INCONCLUSIVE because equivalence at this margin is not testable with five years of data. 0 reversals.
**Stage metric:** 2 STABLE • 2 INCONCLUSIVE • 0 REVERSALS


1. **What am I looking at?** For each alternative representation, a verdict on whether its trend is practically equivalent to the baseline, plus the overall RSI score.
2. **Why does this screen exist?** This is where the project answers its question. It is also where an honest "not enough evidence" must be allowed to stand.
3. **What should I do here?** Read the verdicts row by row, then the six-category accounting, then the RSI with its source label. Do not read INCONCLUSIVE as a pass or a failure.
4. **What do the displayed values mean?**

   - **Δβ and its standard error:** The trend difference and the uncertainty used to test it. Same-cadence comparisons use a paired standard error; cross-cadence comparisons use an independent one.
   - **90% confidence interval:** The plausible range for Δβ. For STABLE it must sit entirely inside ±0.010 °C/year.
   - **p_TOST:** The larger of the two one-sided p-values. Below 0.05 means both equivalence hypotheses were rejected.
   - **STABLE / UNSTABLE / INCONCLUSIVE / DIRECTIONAL_REVERSAL:** Mutually exclusive verdicts evaluated in that fixed precedence. INCONCLUSIVE means neither equivalence nor a significant breach was demonstrated.
   - **UNSUPPORTED / MISSING_OR_INELIGIBLE:** Categories kept separate from scientific findings. They are not counted as stable, unstable or inconclusive.
   - **RSI and source label:** The 0-1 summary score, always tagged with which RSI identity it is. The reported provisional value is 0.5995581764290283.

5. **What should I understand before moving on?** In the reference pilot the two spatial coarsenings are STABLE. The weekly and monthly comparisons are INCONCLUSIVE because equivalence at this margin is not testable with five years of data. There are zero directional reversals. Overall scientific status is still INCONCLUSIVE.
6. **What does this screen NOT establish?**

   - INCONCLUSIVE is not stability, not instability, not "no change", and not a failed execution.
   - A STABLE verdict is equivalence within ±0.010 °C/year for this design, not proof of physical truth.
   - Depth regime statistical inference is UNSUPPORTED: surface results never establish subsurface stability.
   - RSI is not a probability of correctness nor a measure of sensor accuracy.

7. **Research View details (method and evidence)**

   - Decision precedence: INVALID → DIRECTIONAL_REVERSAL → STABLE → UNSTABLE → INCONCLUSIVE (docs/SCIENTIFIC_METHODOLOGY.md §6.3).
   - TOST: H01 Δβ ≤ −PROT, H02 Δβ ≥ +PROT; equivalence when max(p1,p2) < 0.05, i.e. the 90% CI inside ±0.010 °C/yr.
   - S_k brackets: STABLE (0.60,1.00], INCONCLUSIVE [0.20,0.50], UNSTABLE (0.00,0.20], reversal 0.00; coverage C = K_valid/4; reversal cap min(0.30, RSI_adj).

**Key terms:** `tost`, `equivalence_margin`, `confidence_interval`, `statistical_significance`, `stability_classification`, `inconclusive`, `directional_reversal`, `unsupported_dimension`, `rsi`, `rsi_source`, `calibration`

**Next step:** See the share of observed differences by dimension

**Implementation source:** StabilityAnalysisView; demonstrationStages.ts step 7

### Step 8 of 13 — Representation Sensitivity Index (Option A)

**Section:** Attribution: share of observed differences
**Category:** Metric
**Stage summary:** The reported provisional RSI is 0.5995581764290283, the mean of the four specified scores (SDR-010; 5Y pilot: 1.00 coverage, 0 reversals). It is near the about 0.60 ceiling for these alternatives and does not establish calibration acceptance. The earlier value 0.5959143907173985 is withdrawn.
**Stage metric:** Reported provisional RSI 0.5996
**Shared section:** this section covers steps 8, 9; the description below applies to all of them.

1. **What am I looking at?** A comparison of how much the estimate differed when the time step changed and when the map-square size changed.
2. **Why does this screen exist?** It shows where the larger differences were observed. That is useful for reporting caveats and for deciding what to investigate next.
3. **What should I do here?** Read the two impact values and their shares. Note that the decomposition is descriptive and one factor at a time.
4. **What do the displayed values mean?**

   - **I_temporal / I_spatial:** Mean absolute trend difference observed for the temporal (REP_1, REP_2) and spatial (REP_3, REP_4) alternatives, in °C/year. Reference pilot: 0.001188 and 0.000022, both below the ±0.010 margin.
   - **W_d (relative share):** Each value divided by their sum: a share of observed differences. It is not meaningful when the differences are below the ±0.010 °C/year margin, as in the reference pilot.
   - **Per-representation score S_k:** The 0-1 score each alternative contributes to the RSI, determined by its classification and discrepancy ratio.
   - **RSI and source label:** The same index shown on Stability Analysis, with the same requirement to state which RSI identity it is.

5. **What should I understand before moving on?** In the reference pilot both differences are below the ±0.010 °C/year margin, so the split between them supports no conclusion about which choice matters more.
6. **What does this screen NOT establish?**

   - This is not causal attribution: it cannot show that temporal aggregation physically causes anything.
   - It is not a variance decomposition from a fitted model, and the shares are not probabilities.
   - It does not test whether the differences are larger than chance, and it does not say why they occur.

7. **Research View details (method and evidence)**

   - I_temporal = mean(|Δβ_REP_1|, |Δβ_REP_2|); I_spatial = mean(|Δβ_REP_3|, |Δβ_REP_4|); W_d = I_d / (I_temporal + I_spatial).
   - RSI Option A defines sub-indices only for temporal_resolution, spatial_resolution and sampling_density; other dimensions feed the overall mean without a sub-index.
   - Legacy ambiguous buckets "spatial" and "temporal" are never silently mapped onto a resolution axis.

**Key terms:** `attribution`, `representation_sensitivity`, `rsi`, `rsi_source`, `practical_significance`, `sampling_density`, `directional_reversal`

**Next step:** Bring in other instruments

**Implementation source:** AttributionView; demonstrationStages.ts steps 8-9

### Step 9 of 13 — Share of Observed Differences by Dimension

**Section:** Attribution: share of observed differences
**Category:** Attribution
**Stage summary:** Mean observed trend difference: 0.001188 °C/yr for weekly and monthly averaging, 0.000022 °C/yr for coarser grids. Both are below the ±0.010 °C/yr margin, so no percentage split is quoted.
**Stage metric:** Both differences below ±0.010 °C/yr (Ref)
**Shared section:** this section covers steps 8, 9; the description below applies to all of them.

1. **What am I looking at?** A comparison of how much the estimate differed when the time step changed and when the map-square size changed.
2. **Why does this screen exist?** It shows where the larger differences were observed. That is useful for reporting caveats and for deciding what to investigate next.
3. **What should I do here?** Read the two impact values and their shares. Note that the decomposition is descriptive and one factor at a time.
4. **What do the displayed values mean?**

   - **I_temporal / I_spatial:** Mean absolute trend difference observed for the temporal (REP_1, REP_2) and spatial (REP_3, REP_4) alternatives, in °C/year. Reference pilot: 0.001188 and 0.000022, both below the ±0.010 margin.
   - **W_d (relative share):** Each value divided by their sum: a share of observed differences. It is not meaningful when the differences are below the ±0.010 °C/year margin, as in the reference pilot.
   - **Per-representation score S_k:** The 0-1 score each alternative contributes to the RSI, determined by its classification and discrepancy ratio.
   - **RSI and source label:** The same index shown on Stability Analysis, with the same requirement to state which RSI identity it is.

5. **What should I understand before moving on?** In the reference pilot both differences are below the ±0.010 °C/year margin, so the split between them supports no conclusion about which choice matters more.
6. **What does this screen NOT establish?**

   - This is not causal attribution: it cannot show that temporal aggregation physically causes anything.
   - It is not a variance decomposition from a fitted model, and the shares are not probabilities.
   - It does not test whether the differences are larger than chance, and it does not say why they occur.

7. **Research View details (method and evidence)**

   - I_temporal = mean(|Δβ_REP_1|, |Δβ_REP_2|); I_spatial = mean(|Δβ_REP_3|, |Δβ_REP_4|); W_d = I_d / (I_temporal + I_spatial).
   - RSI Option A defines sub-indices only for temporal_resolution, spatial_resolution and sampling_density; other dimensions feed the overall mean without a sub-index.
   - Legacy ambiguous buckets "spatial" and "temporal" are never silently mapped onto a resolution axis.

**Key terms:** `attribution`, `representation_sensitivity`, `rsi`, `rsi_source`, `practical_significance`, `sampling_density`, `directional_reversal`

**Next step:** Bring in other instruments

**Implementation source:** AttributionView; demonstrationStages.ts steps 8-9

### Step 10 of 13 — In-Situ Source Inventory (Descriptive)

**Section:** Multisource: what other instruments say
**Category:** Multisource
**Stage summary:** ARGO floats (18 floats, 57 profiles, 8,141 in 7 bins [0,5)..[500,2000] + 11 >2000m = 8,152 accepted), BOBOA 2021 (735 rows, 1 finite value, 0 accepted), and RAMA 8s65e (1,141, 16 depths). No trend or stability result in this application uses these records.
**Stage metric:** 57 ARGO Profiles • 8,152 QC Levels
**Shared section:** this section covers steps 10, 11; the description below applies to all of them.

1. **What am I looking at?** The list of datasets available to this tenant, plus a descriptive comparison between satellite and in-situ measurements at matching places and dates.
2. **Why does this screen exist?** It shows what in-situ data exist and how ARGO and OISST differed in January 2024. That comparison is descriptive, and OISST already uses ARGO data, so it cannot confirm the trend.
3. **What should I do here?** Separate the two ideas: what the catalogue lists, and what was actually compared. Only the second can support a statement about agreement.
4. **What do the displayed values mean?**

   - **Catalogue entries:** Datasets the system knows about for this tenant, with metadata and access state. Availability is not ingestion.
   - **ARGO profiles / QC levels:** Counts of quality-accepted profiles and depth levels. Reference pilot: 57 profiles, 8,152 accepted levels.
   - **Mean bias (ARGO − NOAA):** Average difference between in-situ and satellite values at colocated points. Genuine re-execution: +0.070436 °C (RMSE 0.257068 °C) over 294 pairs on 23 dates; the older demo payload displayed +0.0729 °C / 0.2595 °C and is disclosed as historical.
   - **UNSUPPORTED markers:** Cross-sensor TOST and depth-stability inference are explicitly unsupported, not merely uncomputed.

5. **What should I understand before moving on?** The project can describe how satellite and float values differ in this pilot, and it must say plainly that no formal cross-sensor equivalence test and no depth integration have been completed.
6. **What does this screen NOT establish?**

   - Catalogue availability is not ingestion; a listed dataset may have no empirical records.
   - Geographic colocation is not sensor fusion; descriptive source validation is not cross-sensor equivalence or stability inference.
   - ARGO 0-5 m temperature is not identical to OISST foundation SST.
   - OISST bias correction incorporates in-situ observations including ARGO, so ARGO–OISST agreement is not independent source validation.
   - A descriptive bias is not a validated agreement, and depth stability statistical inference remains UNSUPPORTED.

7. **Research View details (method and evidence)**

   - Cross-source comparison shown in this application: descriptive ARGO surface (0-5 m) vs NOAA OISST for January 2024 (docs/SCIENTIFIC_VALIDATION.md §7, docs/SCIENTIFIC_METHODOLOGY.md §9).
   - Party-to-grid nearest-cell matching; no TOST, no RSI and no stability classification is reported from multisource data.
   - In the capability matrix `depth_regime` is PARTIALLY_IMPLEMENTED (genuine ingestion, QC and descriptive slices run) and `source_composition` is PARTIALLY_IMPLEMENTED (independence checks, feasibility assessments, and API routes operational; no comparison executes end-to-end). Cross-sensor and cross-depth statistical inference remains UNSUPPORTED.

**Key terms:** `multisource_evidence`, `argo_float`, `marine_sensor`, `dataset_catalog`, `ingested_records`, `source_composition`, `schema_only_capability`, `subsurface_temperature`

**Next step:** Read the synthesis of everything so far

**Implementation source:** MultisourceView; demonstrationStages.ts steps 10-11

### Step 11 of 13 — Descriptive Colocation Diagnostic

**Section:** Multisource: what other instruments say
**Category:** Diagnostic
**Stage summary:** Point-to-grid nearest cell matching shows ARGO − NOAA mean bias +0.070436 °C (294 pairs, 23 dates; RMSE 0.257068 °C). Cross-sensor TOST is strictly UNSUPPORTED.
**Stage metric:** ARGO − NOAA: +0.070436 °C (UNSUPPORTED TOST)
**Shared section:** this section covers steps 10, 11; the description below applies to all of them.

1. **What am I looking at?** The list of datasets available to this tenant, plus a descriptive comparison between satellite and in-situ measurements at matching places and dates.
2. **Why does this screen exist?** It shows what in-situ data exist and how ARGO and OISST differed in January 2024. That comparison is descriptive, and OISST already uses ARGO data, so it cannot confirm the trend.
3. **What should I do here?** Separate the two ideas: what the catalogue lists, and what was actually compared. Only the second can support a statement about agreement.
4. **What do the displayed values mean?**

   - **Catalogue entries:** Datasets the system knows about for this tenant, with metadata and access state. Availability is not ingestion.
   - **ARGO profiles / QC levels:** Counts of quality-accepted profiles and depth levels. Reference pilot: 57 profiles, 8,152 accepted levels.
   - **Mean bias (ARGO − NOAA):** Average difference between in-situ and satellite values at colocated points. Genuine re-execution: +0.070436 °C (RMSE 0.257068 °C) over 294 pairs on 23 dates; the older demo payload displayed +0.0729 °C / 0.2595 °C and is disclosed as historical.
   - **UNSUPPORTED markers:** Cross-sensor TOST and depth-stability inference are explicitly unsupported, not merely uncomputed.

5. **What should I understand before moving on?** The project can describe how satellite and float values differ in this pilot, and it must say plainly that no formal cross-sensor equivalence test and no depth integration have been completed.
6. **What does this screen NOT establish?**

   - Catalogue availability is not ingestion; a listed dataset may have no empirical records.
   - Geographic colocation is not sensor fusion; descriptive source validation is not cross-sensor equivalence or stability inference.
   - ARGO 0-5 m temperature is not identical to OISST foundation SST.
   - OISST bias correction incorporates in-situ observations including ARGO, so ARGO–OISST agreement is not independent source validation.
   - A descriptive bias is not a validated agreement, and depth stability statistical inference remains UNSUPPORTED.

7. **Research View details (method and evidence)**

   - Cross-source comparison shown in this application: descriptive ARGO surface (0-5 m) vs NOAA OISST for January 2024 (docs/SCIENTIFIC_VALIDATION.md §7, docs/SCIENTIFIC_METHODOLOGY.md §9).
   - Party-to-grid nearest-cell matching; no TOST, no RSI and no stability classification is reported from multisource data.
   - In the capability matrix `depth_regime` is PARTIALLY_IMPLEMENTED (genuine ingestion, QC and descriptive slices run) and `source_composition` is PARTIALLY_IMPLEMENTED (independence checks, feasibility assessments, and API routes operational; no comparison executes end-to-end). Cross-sensor and cross-depth statistical inference remains UNSUPPORTED.

**Key terms:** `multisource_evidence`, `argo_float`, `marine_sensor`, `dataset_catalog`, `ingested_records`, `source_composition`, `schema_only_capability`, `subsurface_temperature`

**Next step:** Read the synthesis of everything so far

**Implementation source:** MultisourceView; demonstrationStages.ts steps 10-11

### Step 12 of 13 — In-Depth Researcher Interpretation

**Section:** Interpretation: putting the evidence together
**Category:** Synthesis
**Stage summary:** Dynamic synthesis cards A through H bound to active experiment results, TOST intervals, attribution, multisource accounting, and replay ledger.
**Stage metric:** Sections A to H Synthesized


1. **What am I looking at?** A structured synthesis of the selected experiment: what the trend is, how stable it is, which of cadence, grid and sampling shows the largest observed difference, what is unsupported, and how it reproduces.
2. **Why does this screen exist?** Individual screens show pieces. This one states what may be concluded when the pieces are read together, and what may not.
3. **What should I do here?** Read the stability and RSI sections first, then the limitations, then provenance. Treat anything marked reference as background rather than a result.
4. **What do the displayed values mean?**

   - **Persisted trend and interval:** The baseline estimate and its uncertainty for the selected experiment, read from stored results.
   - **Stability verdicts:** The same four-way classification as Stability Analysis, including INCONCLUSIVE where equivalence was not demonstrated.
   - **RSI and source:** The overall score with its source identity: experiment-derived, investigation-persisted, recomputed profile, or the reported provisional RSI.
   - **Limitations and unsupported items:** Depth, cross-sensor inference and multisource composition are listed as unsupported rather than omitted.
   - **Replay status:** Whether the persisted records reproduce numerically within the stated tolerance.

5. **What should I understand before moving on?** The synthesis must sound exactly as strong as the evidence: a stable result within a tolerance, alongside an overall INCONCLUSIVE status and an unaccepted calibration.
6. **What does this screen NOT establish?**

   - Writing a synthesis does not upgrade evidence; a summarised INCONCLUSIVE stays INCONCLUSIVE.
   - Reference-guide text quoted here is background, not a result of the selected experiment.
   - Provenance and replay status establish reproducibility, not correctness or validation.

7. **Research View details (method and evidence)**

   - Sections A-H are bound to the active experiment results, TOST intervals, attribution output, multisource accounting and replay ledger.
   - Reference and live values are labelled separately; absence of a live value is reported as unavailable.
   - Governance values surface unchanged: INCONCLUSIVE, CALIBRATION_NOT_ACCEPTED, SCIENTIFICALLY_VALIDATED = 0.

**Key terms:** `scientific_finding`, `evidence`, `inconclusive`, `rsi`, `rsi_source`, `calibration`, `report`, `live_result`

**Next step:** Audit where the evidence came from

**Implementation source:** InterpretationView; demonstrationStages.ts step 12

### Step 13 of 13 — Provenance Audit & Replay Verification

**Section:** Provenance: proving the result can be repeated
**Category:** Reproducibility
**Stage summary:** Cryptographic provenance audit and independent replay verification (< 1e-12 numerical tolerance target); inspect live persisted ledger status.
**Stage metric:** Replay Ledger Audited (< 1e-12 Target)


1. **What am I looking at?** The recorded lineage of the selected experiment - inputs, configuration, artifacts and digests - plus a replay that re-runs it and compares the numbers.
2. **Why does this screen exist?** A result nobody can reproduce is not evidence. This screen closes that loop.
3. **What should I do here?** Check the manifest digest and artifact list, then run or inspect replay verification and read its status and tolerance.
4. **What do the displayed values mean?**

   - **Manifest hash / artifact digests:** Content fingerprints of the configuration and outputs. They show identity and integrity, not scientific meaning.
   - **Replay status and tolerance:** Whether re-execution reproduced the stored numbers, compared against the < 1e-12 target.
   - **Engine and method version:** The exact code path and method identifiers used, so a replay uses the same rules.
   - **Seeds:** Fixed random seeds (42 with PCG64) that make resampling reproducible.

5. **What should I understand before moving on?** Reproducibility is demonstrated when replay matches within tolerance. That is a software and integrity property, and it is deliberately not presented as scientific validation.
6. **What does this screen NOT establish?**

   - Replay verification is not scientific acceptance and not empirical validation.
   - A matching digest does not show that the method or the data are correct.
   - Provenance covers this experiment; it does not extend to results from other datasets.

7. **Research View details (method and evidence)**

   - Replay re-executes the persisted investigation and compares outputs numerically against stored results.
   - Artifacts are registered per result with SHA-256; the manifest inspector exposes the raw JSON.
   - Fixed configuration: PCG64, seed 42, sampling with replace = False.

**Key terms:** `provenance`, `investigation_replay`, `random_seed`, `pcg64`, `export`, `evidence`

**Next step:** Review or export the report

**Implementation source:** ProvenanceView; demonstrationStages.ts step 13

## 4. Supporting workspace tools

Workspace tools are not workflow steps. They keep their own routes, make no
scientific progress claim and offer an explicit route back into the workflow.
Each still carries the same seven-question panel.

### Experiments: every run you have made

**Section id:** `experiments`
**Research title:** Experiment History & Cross-Run Comparison

1. **What am I looking at?** A list of stored experiment runs with their lifecycle state, and a side-by-side comparison of selected runs.
2. **Why does this screen exist?** Scientific work needs an audit trail of what was run, when, with which configuration, and what came out.
3. **What should I do here?** Pick a completed run to inspect. Ignore failed runs as evidence, and open one only to diagnose why it stopped.
4. **What do the displayed values mean?**

   - **Lifecycle state:** Queued, running, completed or failed. This is operational status, not a scientific verdict.
   - **Persisted RSI:** The score stored with that run, labelled as a persisted or recomputed value rather than the canonical governance RSI.
   - **Comparison panel:** Differences between two runs, useful for checking whether a configuration change altered the result.

5. **What should I understand before moving on?** History is a lifecycle record. It lets you audit your own work and confirm which runs may be used as evidence.
6. **What does this screen NOT establish?**

   - A completed run is not a validated result; execution success is not scientific success.
   - A persisted RSI is not the canonical governance RSI and does not imply calibration acceptance.
   - Failed runs are excluded from evidence; they are not inconclusive findings.

7. **Research View details (method and evidence)**

   - Records are tenant-scoped; cross-tenant access returns 404 rather than an empty list.
   - Failed and ineligible executions are excluded from alternative counts and stability evidence.

**Key terms:** `experiment`, `completed_comparison`, `failed_execution`, `executed_representation`, `rsi_source`, `live_result`

**Next step:** Configure a new controlled experiment

**Implementation source:** ExperimentsHistoryView

### Configure Experiment: setting up a run

**Section id:** `configure`
**Research title:** Controlled Representation Experiment Specification

1. **What am I looking at?** The form where you choose the study area, time period and which representations to run, and where the engine states what it can actually execute.
2. **Why does this screen exist?** Every result inherits the configuration that produced it, so the choices must be explicit and reviewable.
3. **What should I do here?** Keep the defaults unless you have a reason to change them. Read the capability disclosure before assuming a visible control is executed.
4. **What do the displayed values mean?**

   - **Domain and period:** The latitude/longitude box and date range. Changing either changes the question, not just the settings.
   - **Equivalence margin (PROT):** The practical tolerance in °C/year that later decides STABLE versus UNSTABLE. It is fixed in advance. Its size is exploratory; no source justifies it (SDR-011).
   - **Bootstrap replications, seed, generator:** 200 replications, seed 42, PCG64, sampling without replacement - the reproducibility settings for resampling.
   - **Capability chips:** Canonical execution capability per dimension: fully executable, partial, unsupported or schema-only.

5. **What should I understand before moving on?** A configured experiment is a plan. Nothing on this screen is evidence until an execution completes and its comparison is evaluated.
6. **What does this screen NOT establish?**

   - Visible configuration controls do not establish execution capability.
   - Method B (paired moving block bootstrap) is permitted only when all seven applicability clauses hold; Method A remains the production default.
   - Saving a configuration does not create a scientific finding or register evidence.

7. **Research View details (method and evidence)**

   - Defaults: PROT ±0.010 °C/yr, 200 bootstrap replications, 4,999 sieve bootstraps, min 30 observations, diagnostic α = 0.01, seed 42, PCG64, replace = False.
   - Method B requires: identical source provenance, identical daily observations, deterministic linear temporal aggregation only, zero independent sensor noise, sufficient calendar overlap, compatible missing-data rules, valid bootstrap support.
   - In the capability matrix depth regime is PARTIALLY_IMPLEMENTED (descriptive slices only) and source composition is PARTIALLY_IMPLEMENTED (independence checks and feasibility API operational; no end-to-end comparison runs); cross-depth and cross-sensor statistical inference remains UNSUPPORTED.

**Key terms:** `execution_capability`, `equivalence_margin`, `bootstrap_replications`, `random_seed`, `moving_block_bootstrap`, `unsupported_dimension`, `schema_only_capability`, `temporal_window`, `sampling_without_replacement`

**Next step:** Watch the run in the Execution Monitor

**Implementation source:** ConfigureExperimentView; views/experimentConfig.ts; SAMPLING_DEFAULTS

### Execution Monitor: watching a run

**Section id:** `monitor`
**Research title:** Experiment Lifecycle & Per-Representation Execution Telemetry

1. **What am I looking at?** Live status for the selected experiment: overall lifecycle state, per-representation progress, and any recorded errors.
2. **Why does this screen exist?** Long runs need observable state, and failures need a reason that is not confused with a scientific result.
3. **What should I do here?** Wait for a terminal state. If a representation failed, read the error and fix the input or configuration; do not read the failure as a finding.
4. **What do the displayed values mean?**

   - **Lifecycle state:** Current stage of the run. Terminal states are completed or failed.
   - **Per-representation status:** Which representations are pending, running, completed, failed or ineligible, with counts.
   - **Error detail:** The engine reason, such as too few valid observations for HAC inference (minimum 4).
   - **Diagnostic outcomes:** Semiannual-misspecification results such as PASSED or an explicit INCONCLUSIVE_* status. These are non-gating.

5. **What should I understand before moving on?** This screen answers "what is happening", not "what does it mean". Scientific meaning appears only after a completed comparison is evaluated.
6. **What does this screen NOT establish?**

   - Execution status is separate from scientific finding status.
   - A failed representation is excluded from evidence, not counted as unstable or inconclusive.
   - A diagnostic PASSED is absence of evidence of misspecification, not proof the model is exact.

7. **Research View details (method and evidence)**

   - Stability pipeline minimum 30 observations; HAC inference requires at least 4 valid observations.
   - Sieve diagnostic: AR(p) with 0 ≤ p ≤ 6, 4,999 resamples, seed 42, burn-in 200, α = 0.01, non-gating.
   - Fail-closed operating domain: insufficient span, support or stationarity yields an explicit INCONCLUSIVE_* status.

**Key terms:** `failed_execution`, `stability_classification`, `minimum_observations`, `sieve_bootstrap`, `diagnostic_alpha`, `experiment`

**Next step:** Inspect the produced results

**Implementation source:** ExecutionMonitorView

### Reports: the written record

**Section id:** `reports`
**Research title:** Scientific Stability Report & Authenticated Export

1. **What am I looking at?** A structured report of the selected experiment, and the controls to export it as a file.
2. **Why does this screen exist?** Reviewers, mentors and archives need one stable document rather than a set of screenshots.
3. **What should I do here?** Generate the report for a completed experiment, check that reference and live values are labelled, then export if you need a durable copy.
4. **What do the displayed values mean?**

   - **Report sections:** Project and question, region and coverage, representations, stability, attribution, multisource, limitations, provenance and interpretation.
   - **Reference vs live labels:** Each value states whether it is documented pilot background or computed for this experiment.
   - **RSI source label:** The report preserves which RSI identity is being shown; the canonical value is never rounded.
   - **Export format:** The file type produced from the same persisted records as the screen.

5. **What should I understand before moving on?** The report is a faithful presentation of the evidence, including its limitations. It is not a new analysis and not an endorsement.
6. **What does this screen NOT establish?**

   - A report does not convert provisional findings into validated science.
   - An exported file is not more authoritative than the stored records it came from.
   - Report completeness is not scientific validation.

7. **Research View details (method and evidence)**

   - Exports preserve reference/live distinctions and RSI source labels by construction.
   - Downloads require tenant authentication and are produced server-side from persisted records.

**Key terms:** `report`, `export`, `live_result`, `reference_guide`, `rsi_source`, `provenance`

**Next step:** Return to the workflow or open a controlled investigation

**Implementation source:** ReportsView

### Research Workbench: controlled investigations

**Section id:** `workbench`
**Research title:** Controlled Investigation Profile & Persisted Evidence Configuration

1. **What am I looking at?** A workspace for structured studies that record which evidence configurations they used and store their own result profile.
2. **Why does this screen exist?** It is the intended path for comparing studies with a declared evidence basis, beyond one experiment at a time.
3. **What should I do here?** Inspect an existing investigation profile if one is available. Do not expect to create one: no evidence configurations are registered in this release.
4. **What do the displayed values mean?**

   - **Investigation profile:** The stored result profile for the selected investigation, including its own RSI value.
   - **Persisted investigation RSI:** A stored, investigation-specific score. It is not the canonical governance RSI and not a four-score mean.
   - **Evidence configuration:** The registered description of permitted evidence. The table exists but is empty in the release database.
   - **Replay status:** Whether the investigation profile reproduces from its recorded evidence.

5. **What should I understand before moving on?** Controlled investigations are partially implemented: the structure and profile display exist, but creation cannot be exercised because zero evidence configurations are registered. That fact is shown rather than hidden.
6. **What does this screen NOT establish?**

   - Investigation-specific persisted RSI values are not canonical governance values.
   - A profile display does not establish scientific validation.
   - No synthetic evidence configuration is presented as if it were real.

7. **Research View details (method and evidence)**

   - Schema v7 provides investigation, evidence-configuration and transformation tables; the evidence tables are empty in the release database.
   - Creation end-to-end remains NOT VERIFIED; this is recorded in the Phase 5B migration report.
   - Investigation RSI values always render with their own source label.

**Key terms:** `controlled_investigation`, `evidence_configuration`, `current_investigation`, `rsi`, `rsi_source`, `provenance`

**Next step:** Review the benchmark evaluation

**Implementation source:** ResearchWorkbenchView; schema v7 investigation tables

### Evaluation: method checks against synthetic truth

**Section id:** `evaluation`
**Research title:** Synthetic Benchmark Evaluation vs Empirical Telemetry

1. **What am I looking at?** Results of controlled synthetic benchmarks, where the correct answer is known in advance, shown separately from real-data results.
2. **Why does this screen exist?** Software correctness and statistical behaviour can be tested against synthetic ground truth; that is how method defects are found.
3. **What should I do here?** Read the separation notice first. Use these numbers to judge the method, never as evidence about the ocean.
4. **What do the displayed values mean?**

   - **Classification accuracy:** Share of synthetic scenarios whose stability class the method recovered. A method check, not a result.
   - **Scenario counts:** How many synthetic scenarios the benchmark ran.
   - **Empirical telemetry:** Real-data measurements shown alongside for comparison, kept visually distinct from synthetic ground truth.

5. **What should I understand before moving on?** Synthetic benchmarks test the software. They cannot validate a scientific conclusion about the Bay of Bengal.
6. **What does this screen NOT establish?**

   - Passing software tests does not establish scientific validation.
   - Synthetic scenarios are not real observations and must never be presented as such.
   - Benchmark accuracy says nothing about whether calibration is accepted.

7. **Research View details (method and evidence)**

   - The evaluation view carries an explicit evidence-separation banner between synthetic benchmarks and empirical telemetry.
   - Calibration remains CALIBRATION_NOT_ACCEPTED regardless of benchmark outcomes.

**Key terms:** `evidence`, `scientific_finding`, `calibration`, `stability_classification`

**Next step:** Return to the scientific workflow

**Implementation source:** EvaluationPlatformView

## 5. Terms per screen (reverse index)

### Attribution

- `spatial_resolution` — Spatial resolution (Implemented)
- `temporal_resolution` — Temporal resolution / cadence (Implemented)
- `baseline` — Baseline representation (REP_0) (Implemented)
- `alternative_representation` — Alternative (controlled OAT) representation (Implemented)
- `spatial_aggregation` — Spatial aggregation / coarsening (Implemented)
- `temporal_aggregation` — Temporal aggregation (Implemented)
- `representation_sensitivity` — Representation sensitivity (Implemented)
- `attribution` — Attribution (descriptive OAT decomposition) (Implemented)
- `statistical_significance` — Statistical significance (α = 0.05) (Implemented)
- `confidence_interval` — Confidence interval (90% / 95%) (Implemented)
- `harmonic_regression` — Annual-harmonic regression model (Implemented)

### Configure Experiment

- `depth` — Depth / depth regime (Partially implemented)
- `sampling` — Sampling (Implemented)
- `temporal_resolution` — Temporal resolution / cadence (Implemented)
- `temporal_window` — Temporal window (Implemented)
- `sampling_density` — Sampling density (Implemented)
- `observation_subset` — Observation subset (Partially implemented)
- `source_composition` — Source composition (Partially implemented)
- `experiment` — Experiment (Implemented)
- `equivalence_margin` — Equivalence margin (PROT) (Implemented)
- `bootstrap_replications` — Bootstrap replications (Implemented)
- `sampling_without_replacement` — Sampling without replacement (Implemented)
- `pcg64` — PCG64 generator (Implemented)
- `random_seed` — Random seed (Implemented)
- `moving_block_bootstrap` — Paired Moving Block Bootstrap (PMBB) / Method B (Partially implemented)
- `execution_capability` — Execution capability (Implemented)
- `configured_representation` — Configured representation (Implemented)
- `unsupported_dimension` — Unsupported dimension (Implemented)
- `schema_only_capability` — Schema-only capability (Implemented)
- `workspace_tool` — Supporting workspace tool (Implemented)

### Dataset Explorer

- `ocean_observation` — Ocean observation (Implemented)
- `sea_surface_temperature` — Sea surface temperature (SST) (Implemented)
- `subsurface_temperature` — Subsurface temperature (Unsupported)
- `satellite_observation` — Satellite observation (Implemented)
- `historical_dataset` — Historical dataset (Implemented)
- `spatial_coverage` — Spatial coverage (Implemented)
- `temporal_coverage` — Temporal coverage (Implemented)
- `sampling` — Sampling (Implemented)
- `study_domain` — Study domain (Implemented)
- `observation_subset` — Observation subset (Partially implemented)
- `dataset_catalog` — Dataset catalogue (Implemented)
- `ingested_records` — Ingested records (Partially implemented)

### Evaluation

- `workspace_tool` — Supporting workspace tool (Implemented)

### Execution Monitor

- `temporal_coverage` — Temporal coverage (Implemented)
- `investigation_replay` — Investigation replay / replay verification (Implemented)
- `experiment` — Experiment (Implemented)
- `tost` — TOST (two one-sided tests) (Implemented)
- `bootstrap` — Bootstrap (Implemented)
- `bootstrap_replications` — Bootstrap replications (Implemented)
- `random_seed` — Random seed (Implemented)
- `minimum_observations` — Minimum observations (Implemented)
- `diagnostic_alpha` — Diagnostic alpha (α = 0.01) (Implemented)
- `sieve_bootstrap` — Null-imposed autoregressive sieve bootstrap (Implemented)
- `stability_classification` — Stability classification (Implemented)
- `selected_representation` — Selected representation (Implemented)
- `executed_representation` — Executed representation (Implemented)
- `failed_execution` — Failed execution (Implemented)
- `workspace_tool` — Supporting workspace tool (Implemented)

### Experiments

- `experiment` — Experiment (Implemented)
- `executed_representation` — Executed representation (Implemented)
- `completed_comparison` — Completed comparison (Implemented)
- `failed_execution` — Failed execution (Implemented)
- `ingested_records` — Ingested records (Partially implemented)
- `workspace_tool` — Supporting workspace tool (Implemented)

### Interpretation

- `sea_surface_temperature` — Sea surface temperature (SST) (Implemented)
- `argo_float` — ARGO profiling float (Partially implemented)
- `spatial_coverage` — Spatial coverage (Implemented)
- `research_question` — Research question (Implemented)
- `baseline` — Baseline representation (REP_0) (Implemented)
- `multisource_evidence` — Multisource evidence (Partially implemented)
- `representation_stability` — Representation stability (Implemented)
- `robustness` — Robustness (Implemented)
- `instability` — Instability (Implemented)
- `attribution` — Attribution (descriptive OAT decomposition) (Implemented)
- `provenance` — Provenance (Implemented)
- `scientific_finding` — Scientific finding (Partially implemented)
- `equivalence_margin` — Equivalence margin (PROT) (Implemented)
- `practical_significance` — Practical significance (Implemented)
- `statistical_significance` — Statistical significance (α = 0.05) (Implemented)
- `tost` — TOST (two one-sided tests) (Implemented)
- `confidence_interval` — Confidence interval (90% / 95%) (Implemented)
- `moving_block_bootstrap` — Paired Moving Block Bootstrap (PMBB) / Method B (Partially implemented)
- `rsi` — Representation Stability Index (RSI) (Implemented)
- `rsi_source` — RSI source label (Implemented)
- `stability_classification` — Stability classification (Implemented)
- `directional_reversal` — Directional reversal (Implemented)
- `inconclusive` — INCONCLUSIVE (Implemented)
- `calibration` — Calibration status (Partially implemented)
- `live_result` — Live result (Implemented)

### Multisource

- `ocean_observation` — Ocean observation (Implemented)
- `subsurface_temperature` — Subsurface temperature (Unsupported)
- `argo_float` — ARGO profiling float (Partially implemented)
- `marine_sensor` — Marine sensor / in-situ platform (Partially implemented)
- `depth` — Depth / depth regime (Partially implemented)
- `observation_subset` — Observation subset (Partially implemented)
- `source_composition` — Source composition (Partially implemented)
- `multisource_evidence` — Multisource evidence (Partially implemented)
- `evidence` — Evidence (Implemented)
- `execution_capability` — Execution capability (Implemented)
- `unsupported_dimension` — Unsupported dimension (Implemented)
- `schema_only_capability` — Schema-only capability (Implemented)
- `reference_guide` — Reference guide value (Implemented)
- `dataset_catalog` — Dataset catalogue (Implemented)
- `ingested_records` — Ingested records (Partially implemented)

### Overview

- `sea_surface_temperature` — Sea surface temperature (SST) (Implemented)
- `satellite_observation` — Satellite observation (Implemented)
- `spatial_coverage` — Spatial coverage (Implemented)
- `study_domain` — Study domain (Implemented)
- `research_question` — Research question (Implemented)
- `temporal_window` — Temporal window (Implemented)
- `representation_stability` — Representation stability (Implemented)
- `robustness` — Robustness (Implemented)
- `experiment` — Experiment (Implemented)
- `scientific_finding` — Scientific finding (Partially implemented)
- `evidence` — Evidence (Implemented)
- `rsi` — Representation Stability Index (RSI) (Implemented)
- `rsi_source` — RSI source label (Implemented)
- `inconclusive` — INCONCLUSIVE (Implemented)
- `calibration` — Calibration status (Partially implemented)
- `execution_capability` — Execution capability (Implemented)
- `unsupported_dimension` — Unsupported dimension (Implemented)
- `reference_guide` — Reference guide value (Implemented)
- `live_result` — Live result (Implemented)
- `current_investigation` — Current investigation (Partially implemented)
- `workflow_step` — Workflow step (Implemented)

### Provenance

- `historical_dataset` — Historical dataset (Implemented)
- `investigation_replay` — Investigation replay / replay verification (Implemented)
- `provenance` — Provenance (Implemented)
- `evidence` — Evidence (Implemented)
- `bootstrap` — Bootstrap (Implemented)
- `pcg64` — PCG64 generator (Implemented)
- `random_seed` — Random seed (Implemented)
- `calibration` — Calibration status (Partially implemented)
- `selected_representation` — Selected representation (Implemented)
- `live_result` — Live result (Implemented)
- `current_investigation` — Current investigation (Partially implemented)
- `export` — Export (Implemented)

### References

- `rsi` — Representation Stability Index (RSI) (Implemented)

### Reports

- `argo_float` — ARGO profiling float (Partially implemented)
- `marine_sensor` — Marine sensor / in-situ platform (Partially implemented)
- `spatial_coverage` — Spatial coverage (Implemented)
- `research_question` — Research question (Implemented)
- `baseline` — Baseline representation (REP_0) (Implemented)
- `representation` — Representation (Implemented)
- `multisource_evidence` — Multisource evidence (Partially implemented)
- `representation_stability` — Representation stability (Implemented)
- `instability` — Instability (Implemented)
- `attribution` — Attribution (descriptive OAT decomposition) (Implemented)
- `provenance` — Provenance (Implemented)
- `scientific_finding` — Scientific finding (Partially implemented)
- `evidence` — Evidence (Implemented)
- `equivalence_margin` — Equivalence margin (PROT) (Implemented)
- `tost` — TOST (two one-sided tests) (Implemented)
- `confidence_interval` — Confidence interval (90% / 95%) (Implemented)
- `hac_standard_error` — HAC (Newey-West) standard error (Implemented)
- `rsi_source` — RSI source label (Implemented)
- `stability_classification` — Stability classification (Implemented)
- `directional_reversal` — Directional reversal (Implemented)
- `inconclusive` — INCONCLUSIVE (Implemented)
- `calibration` — Calibration status (Partially implemented)
- `completed_comparison` — Completed comparison (Implemented)
- `reference_guide` — Reference guide value (Implemented)
- `live_result` — Live result (Implemented)
- `report` — Scientific report (Implemented)
- `export` — Export (Implemented)
- `workspace_tool` — Supporting workspace tool (Implemented)

### Representations

- `ocean_observation` — Ocean observation (Implemented)
- `sea_surface_temperature` — Sea surface temperature (SST) (Implemented)
- `satellite_observation` — Satellite observation (Implemented)
- `sampling` — Sampling (Implemented)
- `spatial_resolution` — Spatial resolution (Implemented)
- `temporal_resolution` — Temporal resolution / cadence (Implemented)
- `study_domain` — Study domain (Implemented)
- `baseline` — Baseline representation (REP_0) (Implemented)
- `representation` — Representation (Implemented)
- `alternative_representation` — Alternative (controlled OAT) representation (Implemented)
- `spatial_aggregation` — Spatial aggregation / coarsening (Implemented)
- `temporal_aggregation` — Temporal aggregation (Implemented)
- `temporal_window` — Temporal window (Implemented)
- `sampling_density` — Sampling density (Implemented)
- `representation_sensitivity` — Representation sensitivity (Implemented)
- `hac_standard_error` — HAC (Newey-West) standard error (Implemented)
- `harmonic_regression` — Annual-harmonic regression model (Implemented)
- `minimum_observations` — Minimum observations (Implemented)
- `execution_capability` — Execution capability (Implemented)
- `configured_representation` — Configured representation (Implemented)
- `selected_representation` — Selected representation (Implemented)
- `executed_representation` — Executed representation (Implemented)
- `reference_guide` — Reference guide value (Implemented)

### Research Workbench

- `controlled_investigation` — Controlled investigation (Partially implemented)
- `rsi_source` — RSI source label (Implemented)
- `current_investigation` — Current investigation (Partially implemented)
- `evidence_configuration` — Evidence configuration (Documented only)
- `workspace_tool` — Supporting workspace tool (Implemented)

### Stability Analysis

- `sea_surface_temperature` — Sea surface temperature (SST) (Implemented)
- `subsurface_temperature` — Subsurface temperature (Unsupported)
- `temporal_coverage` — Temporal coverage (Implemented)
- `depth` — Depth / depth regime (Partially implemented)
- `spatial_resolution` — Spatial resolution (Implemented)
- `temporal_resolution` — Temporal resolution / cadence (Implemented)
- `baseline` — Baseline representation (REP_0) (Implemented)
- `representation` — Representation (Implemented)
- `spatial_aggregation` — Spatial aggregation / coarsening (Implemented)
- `temporal_aggregation` — Temporal aggregation (Implemented)
- `sampling_density` — Sampling density (Implemented)
- `representation_stability` — Representation stability (Implemented)
- `representation_sensitivity` — Representation sensitivity (Implemented)
- `robustness` — Robustness (Implemented)
- `instability` — Instability (Implemented)
- `equivalence_margin` — Equivalence margin (PROT) (Implemented)
- `practical_significance` — Practical significance (Implemented)
- `statistical_significance` — Statistical significance (α = 0.05) (Implemented)
- `tost` — TOST (two one-sided tests) (Implemented)
- `confidence_interval` — Confidence interval (90% / 95%) (Implemented)
- `hac_standard_error` — HAC (Newey-West) standard error (Implemented)
- `harmonic_regression` — Annual-harmonic regression model (Implemented)
- `bootstrap` — Bootstrap (Implemented)
- `bootstrap_replications` — Bootstrap replications (Implemented)
- `sampling_without_replacement` — Sampling without replacement (Implemented)
- `minimum_observations` — Minimum observations (Implemented)
- `diagnostic_alpha` — Diagnostic alpha (α = 0.01) (Implemented)
- `sieve_bootstrap` — Null-imposed autoregressive sieve bootstrap (Implemented)
- `moving_block_bootstrap` — Paired Moving Block Bootstrap (PMBB) / Method B (Partially implemented)
- `rsi` — Representation Stability Index (RSI) (Implemented)
- `rsi_source` — RSI source label (Implemented)
- `stability_classification` — Stability classification (Implemented)
- `directional_reversal` — Directional reversal (Implemented)
- `inconclusive` — INCONCLUSIVE (Implemented)
- `calibration` — Calibration status (Partially implemented)
- `executed_representation` — Executed representation (Implemented)
- `completed_comparison` — Completed comparison (Implemented)
- `failed_execution` — Failed execution (Implemented)
- `unsupported_dimension` — Unsupported dimension (Implemented)
- `reference_guide` — Reference guide value (Implemented)
- `live_result` — Live result (Implemented)

### all workflow screens

- `workflow_step` — Workflow step (Implemented)

## 6. Maintenance contract

1. Add or change a screen explanation only in `screenExplanations.ts`.
2. Keep the seven answers and at least one "not established" item; the unit test
   fails otherwise.
3. Reference glossary terms by id only.
4. If a screen is added, add its record in the same change. The test asserts the
   number of explanation records equals the number of workflow and workspace
   tabs.
5. Re-run `frontend/src/test/beginner_experience.test.tsx` and
   `frontend/e2e/beginner_experience.spec.ts`.
