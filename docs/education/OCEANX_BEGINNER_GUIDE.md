# OceanX V2 — Beginner Guide

**Document ID:** `DOC-EDU-BEGINNER`
**Version:** 1.0.0
**Date:** 2026-12-14
**Status:** AUDIENCE GUIDE (describes implemented behaviour; changes no science)
**Content sync:** 2026-12-17 — capability and multisource wording aligned with
`scientificGovernance.ts` and the seven-dimension evidence package.
**Content sync:** 2026-12-18 — RSI value, margin and trend wording aligned with
SDR-010 to SDR-012 in `../FINAL_SPRINT/SCIENTIFIC_DECISIONS.md`.
**Audience:** readers who are new to oceanography, statistics or this codebase
**Companion documents:** `OCEANX_SCREEN_EXPLANATION_MAP.md`,
`../validation/BEGINNER_FRIENDLY_EXPERIENCE_DELIVERY.md`

---

## 1. What this guide is

This guide explains every scientific and engineering term OceanX puts on screen,
in the order a beginner meets it, with two levels of wording:

- **Simple View** (the default) explains what a term means in everyday English.
- **Research View** shows the formal definition, including assumptions,
  tolerances and limitations.

Both levels come from one glossary in the application
(`frontend/src/education/glossary.ts`, 76 entries). There is no
second set of explanations anywhere: the "what?" buttons, the page explanations
and the tests all read the same records. Changing an explanation therefore
changes it everywhere at once, and the test suite fails if a term loses either
level.

This guide is documentation. It does not compute a result, change a threshold,
re-label a classification or validate anything.

## 2. How to use it

1. Read sections 3-6 once, so the status and classification words are familiar.
2. Use the page explanations while working (each screen states what it is, why it
   exists, what to look at, what the numbers mean, what it does *not* establish,
   and what comes next).
3. Look up unfamiliar words in section 7. Every entry gives the simple wording,
   the research wording, why the project uses it, where it appears, how far the
   implementation actually goes, the exact source, and any boundary you must not
   cross.
4. Before writing or presenting anything, check section 9 (terms that must never
   be merged).

## 3. The two explanation levels

| | Simple View | Research View |
|---|---|---|
| Default | **Yes** (when no preference is stored) | No |
| Wording | Everyday English; the formal term is still visible next to the plain label | Formal definitions, assumptions, parameters, evidence identifiers |
| Method detail | Behind an expandable "What the numbers mean, method and assumptions" section | Expanded by default |
| Calculated values | Identical | Identical |
| Stored results | Identical | Identical |
| Where the choice is made | One control in each screen's "About this screen" panel | Same control |

The preference is stored in the browser under `oceanx_view_mode` and is local
only. Switching levels issues no API request, re-runs no experiment and rewrites
no stored value; the regression suite asserts zero `/api/v1/` requests during a
switch and byte-identical governance values before and after.

## 4. What OceanX is, and what it is not

OceanX asks one question: does an oceanographic warming trend stay stable when
the *same* satellite evidence is represented at different spatial and temporal
scales? The study domain is the Bay of Bengal (5.0-15.0°N, 80.0-90.0°E), using
NOAA OISST v2.1 AVHRR-only daily sea-surface temperature at 0.25°, with 1,517 of
1,600 grid cells admitted as ocean after land masking.

The overall scientific status is **INCONCLUSIVE**. Calibration is
**CALIBRATION_ACCEPTED**, and `SCIENTIFICALLY_VALIDATED = 0`. The
reported provisional RSI is **0.5995581764290283**, the mean of the four
specified scores (SDR-010). For these four alternatives the RSI cannot exceed
about 0.60 with five years of data, so this value is not evidence of moderate
stability. The value 0.5959143907173985 was used earlier, but no computation
produces it, so it is withdrawn.

OceanX is **not** trying to prove that the ocean is warming, **not** a validated
climate product, **not** able to test subsurface stability from surface data, and
**not** a source of causal explanations.

## 5. Implementation status words

Every glossary entry states how far the implementation actually goes. The words
mean exactly this:

| Status | Displayed as | Meaning |
|---|---|---|
| `IMPLEMENTED` | Implemented | The engine or interface really does this today; the source names the module that proves it. |
| `PARTIALLY_IMPLEMENTED` | Partially implemented | Part of the capability exists and part does not. The caveat says exactly which part is missing. |
| `UNSUPPORTED` | Unsupported | The data or engine cannot do this. It is shown as unsupported rather than hidden or counted as a null result. |
| `DOCUMENTED_ONLY` | Documented only | The structure or convention is written down, but no executed evidence exists behind it. |
| `NOT_APPLICABLE` | Not applicable | The concept does not apply to this study. |

A term is never marked implemented because a proposal described it. The status
records what the code in this repository does, and the source line names the
file or specification that proves it.

## 6. Result classification words

These words describe the outcome of one baseline-versus-alternative comparison.
They have a fixed precedence (INVALID → DIRECTIONAL_REVERSAL → STABLE → UNSTABLE
→ INCONCLUSIVE) and are never collapsed into a single pass/fail.

### STABLE

**Simple:** The alternative analysis agrees with the baseline closely enough. The difference stays inside the practical tolerance of ±0.010 °C per year (an exploratory value with no source that justifies it, SDR-011), and the equivalence test rejected both "too low" and "too high" hypotheses.

**Research:** Both TOST nulls rejected at α = 0.05 (p_TOST < 0.05); equivalently the 90% CI for Δβ lies entirely within ±PROT. Individual score S_k ∈ (0.60, 1.00].

**It does not mean:**

- It does not prove the warming trend is physically correct.
- It does not mean the method is calibrated or scientifically validated.
- It does not extend to depth or to other data sources.

### UNSTABLE

**Simple:** The alternative analysis gives a materially different answer. The difference is at least as large as the practical tolerance and is statistically distinguishable from zero, so the finding does not carry across this regrouping.

**Research:** |Δβ| ≥ PROT and the 95% CI for Δβ excludes zero, without meeting the directional-reversal criteria. Individual score S_k ∈ (0.00, 0.20].

**It does not mean:**

- It does not mean the data are wrong or the run failed.
- It does not identify which physical process caused the difference.
- It does not establish that the baseline is the correct representation.

### INCONCLUSIVE

**Simple:** The evidence is not strong enough to decide either way. The result could not show that the two analyses are equivalent, and could not show that they are meaningfully different. This is an honest "not established yet", not a pass and not a failure.

**Research:** The 90% CI for Δβ extends beyond ±PROT while |Δβ| fails to establish both practical breach and 95% significance (p_TOST ≥ 0.05). Score S_k ∈ [0.20, 0.50].

**It does not mean:**

- It is not stability, and it is not instability.
- It is not "no change was found" - it is "no verdict was established".
- It is not an execution failure; the run completed and was evaluated.

### DIRECTIONAL_REVERSAL

**Simple:** The sign flips: warming becomes cooling, or the reverse. Regrouping the same data changes the direction of the trend, with both trends above the noise floor and a statistically clear difference.

**Research:** All five criteria satisfied: opposing non-zero signs, |β| ≥ 0.002 °C/yr for both, |Δβ| ≥ 0.005 °C/yr, and the 95% CI for Δβ excluding zero. S_k = 0.00 and overall RSI is capped at 0.30.

**It does not mean:**

- It does not by itself say which direction is physically right.
- It does not mean the data are corrupt.
- It is not interchangeable with UNSTABLE.

### INVALID

**Simple:** This comparison could not be evaluated at all. The inputs did not meet the requirements for the test, so no score was produced for it.

**Research:** Classification INVALID; S_k = NaN and the comparison is excluded from the RSI average.

**It does not mean:**

- It is not a scientific finding about stability.
- It is not a failed execution of the whole experiment.
- It does not count as evidence either way.

### UNSUPPORTED

**Simple:** This analysis cannot be run with the available data. The system has no valid way to test this, for example depth stability from a surface-only satellite product. It is shown so the gap is visible.

**Research:** An analysis capability that is UNSUPPORTED, for example cross-depth or cross-sensor trend, TOST or stability inference against surface-only OISST. Excluded from stability and instability evidence rather than reported as a null result.

**It does not mean:**

- It is not INCONCLUSIVE - it was never testable.
- It is not evidence of stability or instability.
- It does not become supportable by changing a UI control.

### MISSING_OR_INELIGIBLE

**Simple:** There was nothing usable to evaluate here. The representation was absent or did not meet eligibility rules, so it contributes nothing to the stability evidence.

**Research:** Tracked separately from scientific findings (investigation profiles expose the alias failed_or_ineligible_count). Excluded from the alternative count and from the coverage-adjusted RSI numerator.

**It does not mean:**

- It is not an unstable result.
- It is not an inconclusive result.
- It does not lower the finding to zero by itself; coverage discount applies instead.

### FAILED

**Simple:** The run stopped before producing a result. This is a software or input problem, such as too few valid observations. Fix the input and run again.

**Research:** Terminal non-success lifecycle state with a recorded error. Excluded from scientific evidence; never mapped to a stability or instability classification.

**It does not mean:**

- It is not a scientific finding.
- It is not INCONCLUSIVE.
- It does not invalidate results from other completed representations.

## 7. Glossary by category

### 7.1 Oceanography fundamentals (14 terms)

#### Ocean observation
*Simple label: "A measurement of the ocean" · id: `ocean_observation`*

- **Simple:** A recorded measurement of the ocean at a particular place and time - for example a temperature reading.
- **Research:** A georeferenced, time-stamped measurement of a physical ocean variable, here bulk sea surface temperature in °C. Observations carry provenance (instrument, platform, processing) and missing-data structure.
- **Why it matters:** Every number OceanX reports is derived from observations, so the evidence trail starts here.
- **Example:** One daily 0.25° OISST grid cell over the Bay of Bengal on 2021-01-01 holds one observation of bulk SST.
- **Where you see it:** Dataset Explorer, Multisource, Representations
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §1.1; oceanx ingestion and cache validation

#### Sea surface temperature (SST)
*Simple label: "Temperature of the top of the sea" · id: `sea_surface_temperature`*

- **Simple:** How warm the very top layer of the ocean is. In OceanX this is the one physical quantity every analysis is built on.
- **Research:** Bulk sea-surface temperature at approximately 0.2 m depth, from NOAA High-Resolution Daily OISST v2.1 AVHRR-only, in °C. It is a skin/bulk blend produced by satellite interpolation, not a single in-situ thermometer reading.
- **Why it matters:** The research question is whether a warming trend in SST survives changes to how the data are grouped.
- **Example:** A trend of +0.08074 °C/year means the fitted surface temperature rises about 0.08 °C each year. (That is the annual-only fit. The primary estimate, with the semiannual cycle, is +0.0575 °C/year, and it is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags); SDR-012.)
- **Where you see it:** Overview, Dataset Explorer, Representations, Stability Analysis, Interpretation
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §1.1
- **Boundary:** OISST is a surface product. It cannot establish anything about temperature below the surface.

#### Subsurface temperature
*Simple label: "Temperature below the surface" · id: `subsurface_temperature`*

- **Simple:** Water temperature measured at some depth under the surface, for example 100 m or 500 m down.
- **Research:** Temperature at a specified depth or depth range below the ocean surface, as measured by profiling floats or moorings rather than satellites.
- **Why it matters:** Subsurface behaviour is a natural extension of the research question, so OceanX must be explicit that its satellite pipeline does not test it.
- **Where you see it:** Dataset Explorer, Multisource, Stability Analysis
- **Implementation status:** Unsupported (`UNSUPPORTED`)
- **Source:** frontend/src/utils/scientificGovernance.ts DEPTH_CAPABILITY; docs/SCIENTIFIC_METHODOLOGY.md §9
- **Boundary:** Depth regime is PARTIALLY_IMPLEMENTED (descriptive slices only); cross-depth representation-stability inference is UNSUPPORTED. Depth observations shown anywhere are descriptive inspection only.

#### ARGO profiling float
*Simple label: "A drifting robot that measures the deep ocean" · id: `argo_float`*

- **Simple:** An autonomous float that sinks, drifts and rises through the water, recording temperature and salinity at many depths as it climbs.
- **Research:** An autonomous Lagrangian profiling platform providing temperature/salinity profiles over roughly 0-2,000 m, with quality-control flags per level. Profiles are irregular in space and time, unlike a satellite grid.
- **Why it matters:** ARGO is the in-situ source in the cross-source comparison the application shows: one descriptive ARGO-OISST comparison for January 2024.
- **Example:** The reference pilot records 57 ARGO profiles and 8,152 accepted quality-controlled levels across the Bay of Bengal domain.
- **Where you see it:** Multisource, Interpretation, Reports
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §9; frontend/src/components/demonstrationStages.ts step 10
- **Boundary:** ARGO 0-5 m temperature is not identical to OISST foundation SST; agreement between them is descriptive, not a validation of either product.

#### Satellite observation
*Simple label: "A measurement taken from space" · id: `satellite_observation`*

- **Simple:** A reading of the ocean surface inferred from a satellite sensor looking down at the sea.
- **Research:** Radiometric retrieval of surface temperature from a polar-orbiting sensor (here AVHRR), gap-filled by optimal interpolation onto a regular grid. Cloud cover and retrieval error are handled by interpolation, which is itself an assumption.
- **Why it matters:** Satellites are the only source with daily basin-scale coverage, which is why the baseline representation uses them.
- **Where you see it:** Overview, Dataset Explorer, Representations
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §1.1
- **Boundary:** Satellite gaps are interpolated, not observed. OceanX never fills missing values with zero or with invented data.

#### Marine sensor / in-situ platform
*Simple label: "A measuring device in the water" · id: `marine_sensor`*

- **Simple:** A physical instrument in the sea - on a float, a mooring or a ship - that records measurements directly.
- **Research:** A deployed instrument providing point measurements (mooring, float, vessel system) with its own accuracy, drift and sampling schedule, distinct from a gridded satellite product.
- **Why it matters:** OceanX distinguishes in-situ platforms from the satellite grid because the two cannot be treated as interchangeable evidence.
- **Example:** RAMA mooring 8s65e contributes 1,141 observations across 16 depths in the reference pilot.
- **Where you see it:** Multisource, Reports
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §9; frontend/src/components/demonstrationStages.ts step 10
- **Boundary:** Mooring data are descriptive only. No depth-stratified in-situ validation or cross-sensor TOST has been completed.

#### Historical dataset
*Simple label: "A long record of past measurements" · id: `historical_dataset`*

- **Simple:** An archive of measurements collected over years and kept so that trends can be studied later.
- **Research:** A versioned, checksummed archive of past observations or derived products. OceanX verifies file-level SHA-256 checksums against a cache manifest before analysis.
- **Why it matters:** Trend estimation needs a multi-year record, and reproducibility needs that record to be provably the same one.
- **Where you see it:** Dataset Explorer, Provenance
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §1.1; Dataset Explorer cache manifest inspection

#### Spatial coverage
*Simple label: "How much of the map is actually measured" · id: `spatial_coverage`*

- **Simple:** The share of the study area that has real measurements at a given time, rather than missing or land cells.
- **Research:** The fraction of the effective ocean area with valid data, A_valid(t)/A_eff. Missing cells are excluded from the area-weighted regional average instead of being treated as zero.
- **Why it matters:** Monsoon cloud cover removes large areas for days at a time; ignoring that would bias the regional mean.
- **Example:** The Bay of Bengal domain admits 1,517 ocean cells out of 1,600 grid cells; 83 are land-masked.
- **Where you see it:** Overview, Dataset Explorer, Interpretation, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §1.2, §3

#### Temporal coverage
*Simple label: "How much of the time period is actually covered" · id: `temporal_coverage`*

- **Simple:** The share of days, weeks or months in the study period that have usable data.
- **Research:** The count and continuity of valid time steps in a series, including gap structure. Several OceanX diagnostics fail closed on insufficient temporal support rather than extrapolating.
- **Why it matters:** A short or gappy series cannot support an annual-cycle model or a stable trend.
- **Example:** The semiannual-misspecification diagnostic requires at least 365.25 days of span and n >= 30; shorter series return an explicit INCONCLUSIVE status.
- **Where you see it:** Dataset Explorer, Stability Analysis, Execution Monitor
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §10.4

#### Depth / depth regime
*Simple label: "How deep in the water" · id: `depth`*

- **Simple:** The vertical position in the ocean, measured downwards from the surface.
- **Research:** The vertical coordinate or depth band of an observation. Genuine ARGO/RAMA profiles support QC, pressure→depth conversion, explicit vertical bins and descriptive depth slices; OISST itself is surface-only, so subsurface OISST values are never fabricated.
- **Why it matters:** The project explicitly separates a surface finding from a depth claim, so the UI shows the depth dimension as partial rather than implying depth stability.
- **Where you see it:** Multisource, Stability Analysis, Configure Experiment
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** oceanx/oceanx_engine/representation/dimensions.py; DEPTH_CAPABILITY
- **Boundary:** Descriptive depth ingestion and binning are not depth-stability inference. Surface-only OISST does not establish depth stability under any configuration.

#### Sampling
*Simple label: "Which measurements we actually use" · id: `sampling`*

- **Simple:** The rule that decides which measurements enter an analysis and which are left out.
- **Research:** The selection of observational units (days, cells, profiles) by cadence, mask and validity criteria. OceanX never samples with replacement when building representations and never zero-fills gaps.
- **Why it matters:** Different sampling rules would change the answer for a reason that has nothing to do with the ocean.
- **Where you see it:** Dataset Explorer, Representations, Configure Experiment
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §2, §3

#### Spatial resolution
*Simple label: "How we divide the ocean area" · id: `spatial_resolution`*

- **Simple:** The size of the map squares used to average the ocean, such as quarter-degree or one-degree boxes.
- **Research:** Grid-cell size of a representation. OceanX compares 0.25° (~27.8 km), 0.50° (~55.5 km) and 1.00° (~111.0 km) cells built by area-weighted block averaging, retaining a coarse cell only above 50% valid ocean area.
- **Why it matters:** If the warming trend only appears at one grid size, the finding depends on an arbitrary choice.
- **Example:** REP_3 averages 2x2 fine cells into 0.50° cells; REP_4 averages 4x4 into 1.00° cells.
- **Where you see it:** Representations, Stability Analysis, Attribution
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §2.1; dimension `spatial_resolution`

#### Temporal resolution / cadence
*Simple label: "How often the data are summarised" · id: `temporal_resolution`*

- **Simple:** Whether the series uses every day, every week or every month.
- **Research:** The time step of a representation: daily native cadence, ISO weekly means (minimum 4 valid days), or calendar-month means (minimum 15 valid days). Changing cadence changes both N and the autocorrelation structure.
- **Why it matters:** Temporal aggregation is the dominant source of sensitivity in the reference pilot, so it is a first-class dimension.
- **Where you see it:** Representations, Stability Analysis, Attribution, Configure Experiment
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §2, §6.2

#### Study domain
*Simple label: "The patch of ocean being studied" · id: `study_domain`*

- **Simple:** The exact geographic box the project looks at - here the Bay of Bengal between 5-15°N and 80-90°E.
- **Research:** A bounded latitude/longitude domain with a land-sea mask and an area integration rule. Domain changes are a separate representation dimension (`spatial_subdomain`), not a spatial-resolution change.
- **Why it matters:** A trend is only meaningful relative to a stated area; widening the box would answer a different question.
- **Example:** 1,600 grid cells, 1,517 admitted ocean cells, effective ocean area 1,152,651.66 km².
- **Where you see it:** Overview, Dataset Explorer, Representations
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §1.1

### 7.2 Research concepts (22 terms)

#### Research question
*Simple label: "The question the project is trying to answer" · id: `research_question`*

- **Simple:** Does the ocean warming we measure stay the same when we group the same satellite data into different time and space blocks?
- **Research:** Whether an oceanographic warming trend remains stable when identical satellite evidence is represented across alternative spatial and temporal scales, tested against a predefined practical equivalence corridor.
- **Why it matters:** Every screen exists to advance or audit this one question; nothing in OceanX answers a different one.
- **Example:** If daily data say +0.08 °C/year and monthly data say +0.08 °C/year within ±0.01 °C/year, the finding is scale-robust for this design.
- **Where you see it:** Overview, Interpretation, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** frontend/src/components/demonstrationStages.ts step 1; docs/SCIENTIFIC_METHODOLOGY.md §6

#### Baseline representation (REP_0)
*Simple label: "Original reference result" · id: `baseline`*

- **Simple:** The first, most detailed version of the analysis. Everything else is compared against it.
- **Research:** REP_0: native daily cadence at 0.25° on the admitted ocean mask, fitted with the annual-harmonic model. It is the reference against which alternative representations are differenced (Δβ_k = β_k − β_0).
- **Why it matters:** A comparison needs a fixed reference; without it, "stability" would have no meaning.
- **Example:** Reference pilot baseline: +0.08074 °C/year with HAC SE 0.02540. p = 0.0015 holds only at the default 8-day HAC bandwidth (0.0637 at 30 days), and a semiannual cycle lowers the trend to +0.0575 °C/year. The +0.0575 value is the primary estimate; the annual-only +0.08074 is inflated by the omitted semiannual cycle (~0.023 °C/yr). The trend is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags), so the p value is not evidence of warming (SDR-012).
- **Where you see it:** Representations, Stability Analysis, Attribution, Interpretation, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §2; docs/RSI_SPECIFICATION.md §2.1

#### Representation
*Simple label: "A way of grouping the same observations" · id: `representation`*

- **Simple:** One specific choice of time step and map-square size applied to the same underlying measurements.
- **Research:** A frozen transformation of the identical baseline observations by a defined aggregation operator, with stated validity criteria, producing one regional time series and therefore one trend estimate.
- **Why it matters:** The whole project tests whether the conclusion depends on this grouping choice, so each representation must be reproducible and explicitly defined.
- **Example:** REP_1 = weekly ISO means at 0.25°, requiring at least 4 valid days per week.
- **Where you see it:** Representations, Stability Analysis, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §2

#### Alternative (controlled OAT) representation
*Simple label: "Alternative version of the analysis" · id: `alternative_representation`*

- **Simple:** A version where exactly one thing is changed - the time step or the square size - so the effect of that single change can be seen.
- **Research:** A one-at-a-time (OAT) variation of REP_0 along one canonical dimension only, holding every other choice fixed. REP_1/REP_2 vary cadence; REP_3/REP_4 vary grid resolution.
- **Why it matters:** OAT design keeps the comparison interpretable: if two things changed at once, the cause of any difference would be ambiguous.
- **Where you see it:** Representations, Attribution
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §2, §7

#### Spatial aggregation / coarsening
*Simple label: "Averaging over bigger map squares" · id: `spatial_aggregation`*

- **Simple:** Combining fine map cells into larger boxes so the data are smoother but less detailed.
- **Research:** Area-weighted block averaging over nested fine cells, with a 50% valid-ocean-area retention rule and no zero filling. Coarsening reduces noise but can smooth real gradients.
- **Why it matters:** Coarser grids are cheaper and smoother, so the project must show the finding does not depend on that convenience.
- **Example:** In the reference pilot, coarser grids moved the fitted trend by less than 0.0001 °C/yr, far below the exploratory 0.010 °C/yr margin (SDR-011).
- **Where you see it:** Representations, Attribution, Stability Analysis
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §2.1, §7

#### Temporal aggregation
*Simple label: "Averaging over longer time steps" · id: `temporal_aggregation`*

- **Simple:** Combining daily readings into weekly or monthly values.
- **Research:** Deterministic linear temporal smoothing into ISO weeks or calendar months with minimum-valid-day rules. It reduces N, changes the autocorrelation structure and interacts with the annual harmonic.
- **Why it matters:** It is often used to reduce noise, so its effect on the trend must be measured rather than assumed harmless.
- **Example:** In the reference pilot, weekly averaging moved the fitted trend by about 0.0013 °C/yr, well below the exploratory 0.010 °C/yr margin (SDR-011).
- **Where you see it:** Representations, Attribution, Stability Analysis
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §2, §6.2, §7

#### Temporal window
*Simple label: "Time period being studied" · id: `temporal_window`*

- **Simple:** The start and end dates that define which measurements count.
- **Research:** The analysis interval or seasonal selection, a separate canonical dimension (`temporal_window`, IMPLEMENTED_AND_EXECUTABLE). A selection is refused if it removes no days, keeps no days, keeps a single calendar month, spans less than 365.25 days, or is combined with weekly or monthly aggregation. Changing the window changes the question - it is not the same intervention as changing cadence within a fixed period.
- **Why it matters:** A different window is different evidence, so it must never be silently folded into a resolution comparison.
- **Example:** The reference pilot spans 2021-01-01 to 2025-12-31 (1,826 days). A single-year window such as 2022 is refused because it spans less than 365.25 days.
- **Where you see it:** Overview, Configure Experiment, Representations
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §7.1; dimension `temporal_window`

#### Sampling density
*Simple label: "How many observations are used" · id: `sampling_density`*

- **Simple:** How many measurements are left after filtering, and therefore how much the average can be trusted.
- **Research:** Observation count per unit time or area after validity filtering. It is an executable dimension and one of the three dimensions with a defined RSI sub-index.
- **Why it matters:** Thinning data is a common shortcut; the project tests whether it changes the trend.
- **Where you see it:** Representations, Configure Experiment, Stability Analysis
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §7.1; docs/RSI_SPECIFICATION.md §2.3

#### Observation subset
*Simple label: "A slice of the measurements" · id: `observation_subset`*

- **Simple:** A chosen part of the data, such as one season, one region or one depth band.
- **Research:** A filtered selection of the observation set by mask, subdomain, window or validity. Subsetting reduces evidence and can change effective coverage, so it is tracked as its own dimension.
- **Why it matters:** Subsets are how oceanographers ask narrower questions, but a narrower question cannot inherit the wider answer.
- **Where you see it:** Configure Experiment, Multisource, Dataset Explorer
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §7.1; dimension `spatial_subdomain`

#### Source composition
*Simple label: "Which data sources are combined" · id: `source_composition`*

- **Simple:** The mix of satellites, floats and moorings that feed the analysis.
- **Research:** The set of included or combined physical sources (`source_composition`, PARTIALLY_IMPLEMENTED). Independence checks, feasibility assessments, and composition pipeline run via API routes. No comparison executes end-to-end: archive sources are insufficient (ARGO 30 days vs 365.25-day minimum) or non-independent (OISST v2.1 uses ARGO in bias correction). Cross-sensor statistical inference remains UNSUPPORTED.
- **Why it matters:** Combining sources is the natural next step, and the interface must not imply that statistical cross-sensor integration already happens.
- **Where you see it:** Multisource, Configure Experiment
- **Implementation status:** Partial implementation (`PARTIALLY_IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §7.1; frontend/src/utils/scientificGovernance.ts
- **Boundary:** Validating a composition is not running one. Source validation and descriptive colocation are not cross-sensor fusion, equivalence or stability inference. OISST bias correction incorporates in-situ observations including ARGO, so ARGO–OISST agreement is not independent source validation.

#### Multisource evidence
*Simple label: "Evidence from more than one instrument" · id: `multisource_evidence`*

- **Simple:** Comparing what different instruments say about the same patch of ocean, to see whether they broadly agree.
- **Research:** Cross-platform comparison (satellite vs ARGO vs mooring) requiring colocation, matching rules and an inferential design. OceanX currently reports only a descriptive ARGO-versus-OISST comparison; formal cross-sensor TOST is UNSUPPORTED.
- **Why it matters:** The application shows one descriptive comparison, ARGO against OISST for January 2024. It shows no multisource trend or stability result.
- **Example:** Genuine re-execution: ARGO minus NOAA mean bias +0.070436 °C (RMSE 0.257068 °C) over 294 matched pairs on 23 dates, 57 platform-day clusters and 18 platforms. The older demo payload displayed +0.0729 °C / 0.2595 °C and is disclosed as historical.
- **Where you see it:** Multisource, Interpretation, Reports
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §9; docs/SCIENTIFIC_VALIDATION.md §7
- **Boundary:** Geographic colocation is not sensor fusion, and a descriptive bias is not a validated inter-sensor agreement. OISST bias correction incorporates in-situ observations including ARGO, so ARGO–OISST agreement is not independent source validation.

#### Representation stability
*Simple label: "Does the finding stay consistent?" · id: `representation_stability`*

- **Simple:** Whether the warming estimate stays within the practical tolerance (an exploratory value, SDR-011) when the data are grouped differently.
- **Research:** Equivalence of alternative representation trends to the baseline within the predefined corridor PROT = ±0.010 °C/year, established by two one-sided tests at α = 0.05 and reported as STABLE only when both null hypotheses are rejected.
- **Why it matters:** It is the project's central claim, so it needs a stated tolerance and a stated test rather than a visual impression.
- **Where you see it:** Stability Analysis, Overview, Interpretation, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.3
- **Boundary:** INCONCLUSIVE is not stability, and STABLE is equivalence within ±0.010 °C/year for this design - not proof of physical truth.

#### Representation sensitivity
*Simple label: "How much the answer moves when grouping changes" · id: `representation_sensitivity`*

- **Simple:** How much the trend estimate differs when the time step or the map-square size is changed.
- **Research:** The magnitude of Δβ_k = β_k − β_0 across controlled representations, summarised per dimension and in total by the Representation Sensitivity Index.
- **Why it matters:** The size of the difference is measured before any stability verdict is claimed.
- **Example:** Reference pilot: trend estimates span +0.07944 to +0.08182 °C/year, max |Δtrend| = 0.00130 °C/yr.
- **Where you see it:** Representations, Attribution, Stability Analysis
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6-7; docs/RSI_SPECIFICATION.md

#### Robustness
*Simple label: "Strength of the finding under change" · id: `robustness`*

- **Simple:** Whether a conclusion survives reasonable changes to how the analysis is set up, and how much uncertainty remains.
- **Research:** Invariance of a finding under a defined class of perturbations (here: controlled representation changes), together with explicit uncertainty accounting. It is a property of the evidence-under-design, not of the ocean itself.
- **Why it matters:** Robustness is what makes a single analysis publishable rather than anecdotal.
- **Where you see it:** Overview, Stability Analysis, Interpretation
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/RSI_SPECIFICATION.md §1
- **Boundary:** Robustness across representations does not imply calibration acceptance or scientific validation.

#### Instability
*Simple label: "The finding depends on the grouping choice" · id: `instability`*

- **Simple:** The estimate moves outside the configured tolerance, so the conclusion cannot be carried across scales.
- **Research:** A classification of UNSTABLE (|Δβ| ≥ PROT with a 95% CI excluding zero) or SEVERE INSTABILITY / reversal at the RSI level. It is a statement about representation dependence, not about instrument failure.
- **Why it matters:** Detecting instability is as valuable as detecting stability; both are legitimate research outcomes.
- **Where you see it:** Stability Analysis, Interpretation, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.3; docs/RSI_SPECIFICATION.md §3

#### Attribution (share of observed differences)
*Simple label: "Which change went with the larger difference?" · id: `attribution`*

- **Simple:** A comparison of how much the estimate differed when the time grouping changed and when the area grouping changed.
- **Research:** One-factor-at-a-time decomposition into temporal impact I_temporal and spatial impact I_spatial with relative shares W_d. It is descriptive sensitivity accounting, not causal inference or variance decomposition from a fitted model.
- **Why it matters:** It shows where the larger differences were observed, and it bounds how the finding may be described.
- **Example:** Reference pilot: mean difference 0.001188 °C/year for time grouping and 0.000022 °C/year for area grouping. Both are below the ±0.010 °C/year margin, so a percentage split is not meaningful.
- **Where you see it:** Attribution, Interpretation, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §7
- **Boundary:** Attribution is not causal. It cannot show that temporal aggregation physically causes a change in the ocean.

#### Investigation replay / replay verification
*Simple label: "Re-running the analysis to check it repeats" · id: `investigation_replay`*

- **Simple:** Running the same stored analysis again and confirming that the numbers come out the same as before.
- **Research:** Independent re-execution of a persisted investigation and numerical comparison of outputs against the stored results within a stated tolerance (< 1e-12 target). It verifies reproducibility, not correctness.
- **Why it matters:** Reproducibility is a prerequisite for anyone - including the author - to trust the reported numbers.
- **Where you see it:** Provenance, Execution Monitor
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md; ProvenanceView replay ledger
- **Boundary:** Replay verification establishes reproducibility of persisted records. It is not scientific acceptance or empirical validation.

#### Provenance
*Simple label: "Where the evidence came from" · id: `provenance`*

- **Simple:** The record of which data, code and settings produced a result, so the result can be traced and repeated.
- **Research:** Cryptographically linked lineage: input dataset identity, transformation chain, engine and method version, parameters, seeds, artifacts and their digests, plus replay verification status.
- **Why it matters:** Without provenance a number is unverifiable, which is unacceptable for a scientific claim.
- **Where you see it:** Provenance, Reports, Interpretation
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** ProvenanceView manifest inspector; docs/SCIENTIFIC_VALIDATION.md

#### Experiment
*Simple label: "One analysis run" · id: `experiment`*

- **Simple:** A single configured run: chosen data, chosen representations, chosen settings, and the results produced from them.
- **Research:** A persisted execution record containing configuration, lifecycle state, per-representation estimates, comparisons, RSI, artifacts and provenance, scoped to one tenant.
- **Why it matters:** Experiments are the unit of evidence and the unit of audit.
- **Where you see it:** Overview, Experiments, Configure Experiment, Execution Monitor
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** oceanx API experiment lifecycle; ExperimentsHistoryView

#### Controlled investigation
*Simple label: "A structured study with registered evidence" · id: `controlled_investigation`*

- **Simple:** A planned study that records exactly which evidence configurations were used and stores its profile of results.
- **Research:** A persisted investigation entity with registered evidence configurations, a frozen analysis profile and replay support. In the current release the schema exists but no evidence configurations are registered, so end-to-end creation remains unverified.
- **Why it matters:** It is the mechanism that would make cross-study comparison possible.
- **Where you see it:** Research Workbench
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** schema v7 investigation tables; docs/validation/UI_WORKFLOW_PHASE5B_RELEASE_MIGRATION.md
- **Boundary:** Creation is NOT VERIFIED (0 registered evidence configurations). No fabricated evidence is displayed to fill the gap.

#### Scientific finding
*Simple label: "What the evidence supports" · id: `scientific_finding`*

- **Simple:** A statement the evidence actually justifies, no stronger and no weaker than the classification allows.
- **Research:** A bounded claim tied to a classification, a design, a tolerance and a coverage condition. Findings are provisional. Calibration is CALIBRATION_ACCEPTED; no result is scientifically validated (SCIENTIFICALLY_VALIDATED = 0).
- **Why it matters:** The project must never let a passing test or a plausible number become a scientific claim.
- **Where you see it:** Interpretation, Reports, Overview
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_VALIDATION.md; SCIENTIFIC_GOVERNANCE
- **Boundary:** Overall status remains INCONCLUSIVE, calibration is CALIBRATION_ACCEPTED, and SCIENTIFICALLY_VALIDATED = 0.

#### Evidence
*Simple label: "The data a claim rests on" · id: `evidence`*

- **Simple:** The measurements, their processing and the recorded settings that together support (or fail to support) a statement.
- **Research:** Observations plus transformation chain plus configuration plus execution integrity. A successful API response, a rendered chart or a passing software test is not evidence for a scientific claim.
- **Why it matters:** Distinguishing evidence from UI output prevents accidental overclaiming.
- **Where you see it:** Overview, Provenance, Multisource, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/validation/OCEANX_CLAIM_EVIDENCE_REGISTER.md

### 7.3 Statistical concepts (22 terms)

#### Equivalence margin (PROT)
*Simple label: "How much difference still counts as "the same"" · id: `equivalence_margin`*

- **Simple:** The biggest change in the warming rate we are willing to call practically unimportant - here ±0.010 °C per year.
- **Research:** A pre-specified practical tolerance PROT = ±0.010 °C/year defining the equivalence corridor for Δβ_k. It is fixed before looking at the results and is never learned from them. That does not justify its size: no source supports it, so it is exploratory (SDR-011). It numerically equals the GCOS threshold for the stability of an SST data record, which concerns drift of a data record, not agreement between analyses. In the committed comparisons the labels are the same for every margin from 0.001 to 0.020 °C/year.
- **Why it matters:** Without a fixed margin, "stable" would just mean "the numbers look close", which is not a scientific statement.
- **Example:** A trend of +0.08074 vs +0.08182 °C/year differs by 0.00108, well inside the ±0.010 corridor. (These are annual-only fits; see SDR-012 for the primary trend.)
- **Where you see it:** Stability Analysis, Configure Experiment, Interpretation, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.3; SAMPLING_DEFAULTS.protThreshold
- **Boundary:** The margin is an exploratory convention for this study, not a physical constant and not a justified threshold (SDR-011).

#### Practical significance
*Simple label: "Does the difference matter in the real world?" · id: `practical_significance`*

- **Simple:** Whether a difference is large enough to care about oceanographically, independent of whether it is statistically detectable.
- **Research:** Relevance judged against a domain-defined tolerance (PROT) rather than against zero. OceanX treats practical breach and statistical detectability as separate conditions.
- **Why it matters:** A tiny but precisely measured difference is statistically significant and practically irrelevant; the project needs both ideas.
- **Where you see it:** Stability Analysis, Interpretation
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.3

#### Statistical significance (α = 0.05)
*Simple label: "Is the pattern unlikely to be chance?" · id: `statistical_significance`*

- **Simple:** A convention that a result counts as statistically detectable when the chance of seeing it by luck is below 5%.
- **Research:** Rejection of a null hypothesis at the two-sided α = 0.05 level, expressed through TOST p-values and 90% confidence intervals for Δβ. It quantifies detectability under the model, not effect size or importance.
- **Why it matters:** It keeps "we saw a difference" from being an impression.
- **Where you see it:** Stability Analysis, Attribution, Interpretation
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.3
- **Boundary:** Statistical significance is not practical significance, and not evidence of physical truth.

#### TOST (two one-sided tests)
*Simple label: "The "is it close enough?" test" · id: `tost`*

- **Simple:** Two checks in opposite directions. If both pass, the estimate is inside the tolerance band and the result can be called equivalent.
- **Research:** Schuirmann's two one-sided tests: H01: Δβ ≤ −PROT and H02: Δβ ≥ +PROT are rejected at α = 0.05; equivalence is declared when max(p1, p2) < 0.05, equivalently when the 90% CI for Δβ lies entirely within ±PROT.
- **Why it matters:** It is the only defensible way to claim that two analyses agree, rather than merely failing to prove they differ.
- **Example:** p_TOST < 0.05 for both spatial coarsenings produced STABLE in the reference pilot.
- **Where you see it:** Stability Analysis, Interpretation, Reports, Execution Monitor
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.3
- **Boundary:** A non-significant TOST is INCONCLUSIVE, not proof of instability and not proof of stability.

#### Confidence interval (90% / 95%)
*Simple label: "The plausible range for the estimate" · id: `confidence_interval`*

- **Simple:** A range around the estimate that shows how uncertain it is. Wider range means less certainty.
- **Research:** Interval estimates derived from the chosen standard error. TOST equivalence uses the 90% interval inside ±PROT; UNSTABLE requires the 95% interval to exclude zero. Intervals inherit every assumption of the SE choice.
- **Why it matters:** Reporting a single number hides how much the data can actually pin it down.
- **Where you see it:** Stability Analysis, Attribution, Interpretation, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.3; docs/RSI_SPECIFICATION.md §2.2

#### HAC (Newey-West) standard error
*Simple label: "Uncertainty that accounts for day-to-day carry-over" · id: `hac_standard_error`*

- **Simple:** A way of measuring uncertainty that allows for the fact that today's ocean temperature is related to yesterday's.
- **Research:** Heteroskedasticity- and autocorrelation-consistent covariance with a Bartlett triangular kernel and a bandwidth rule per cadence (N ≈ 1,826 daily yields m = 8 lags). Ordinary OLS standard errors understate uncertainty in red-noise series.
- **Why it matters:** Ignoring autocorrelation would make every result look more precise than it is.
- **Where you see it:** Representations, Stability Analysis, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §5.1

#### Annual-harmonic regression model
*Simple label: "Separating the long-term trend from the seasons" · id: `harmonic_regression`*

- **Simple:** A model that fits a straight-line trend plus a yearly wave, so the seasonal cycle does not get mistaken for climate change.
- **Research:** y(t) = β0 + β1 t + β2 cos(ωt) + β3 sin(ωt) + ε(t), solved by reduced QR (κ(X) > 1e12 or rank < 4 rejected). β1 is the reported trend in °C/year; amplitude and phase are derived from β2, β3.
- **Why it matters:** The annual cycle in the Bay of Bengal is far larger than the trend; without it, the trend would be meaningless.
- **Where you see it:** Representations, Stability Analysis, Attribution
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §4
- **Boundary:** The model assumes one annual harmonic. Semiannual misspecification is screened by a separate diagnostic, which is non-gating.

#### Bootstrap
*Simple label: "Repeated resampling to see how stable a number is" · id: `bootstrap`*

- **Simple:** Re-running the analysis many times on resampled versions of the data to see how much the answer wobbles.
- **Research:** Resampling-based uncertainty estimation. OceanX uses fixed-regressor residual resampling with a circular moving block scheme, preserving the harmonic design and the empirical missing-data mask.
- **Why it matters:** It checks the analytic standard errors against an empirical alternative without assuming normality.
- **Where you see it:** Stability Analysis, Execution Monitor, Provenance
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §5.3, §6.1

#### Bootstrap replications
*Simple label: "How many resampling rounds are run" · id: `bootstrap_replications`*

- **Simple:** The number of times the analysis is repeated. More rounds give a steadier estimate of the wobble.
- **Research:** The count of resampled replicates. OceanX uses 200 replications for the stability bootstrap and 4,999 for the null-imposed sieve diagnostic; both values are fixed defaults, not user-tuned in the reference run.
- **Why it matters:** Too few replicates make the uncertainty estimate itself noisy.
- **Where you see it:** Configure Experiment, Execution Monitor, Stability Analysis
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** SAMPLING_DEFAULTS.bootstrapReplications = 200; sieveBootstraps = 4999

#### Sampling without replacement
*Simple label: "Never using the same measurement twice" · id: `sampling_without_replacement`*

- **Simple:** Choosing each measurement at most once, so the resample is not biased by duplicates.
- **Research:** Selection with replace = False over the observation index space. Alternatives share the underlying daily observations and therefore overlap; they are not independent samples.
- **Why it matters:** Duplicating points would shrink apparent uncertainty artificially.
- **Where you see it:** Configure Experiment, Stability Analysis
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** SAMPLING_DEFAULTS.replacement = false

#### PCG64 generator
*Simple label: "The random-number engine" · id: `pcg64`*

- **Simple:** The algorithm that produces the pseudo-random numbers used for resampling. It is modern, fast and repeatable.
- **Research:** PCG64 (NumPy BitGenerator) with a fixed seed, giving reproducibility across runs on the same platform. It is deterministic pseudo-randomness, not true randomness.
- **Why it matters:** Reproducibility requires the random choices to be identical on replay.
- **Where you see it:** Configure Experiment, Provenance
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** SAMPLING_DEFAULTS.rng = "PCG64"

#### Random seed
*Simple label: "The starting number for the random generator" · id: `random_seed`*

- **Simple:** A fixed starting value that makes a random procedure repeat exactly the same way every time.
- **Research:** The integer that initialises PCG64. OceanX fixes seeds (42 for both sampling and the sieve diagnostic) so that replays reproduce results bit-for-bit within tolerance.
- **Why it matters:** Without a fixed seed, "reproducible" would be false even for the same data.
- **Where you see it:** Configure Experiment, Provenance, Execution Monitor
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** SAMPLING_DEFAULTS.samplingSeed / diagnosticSeed = 42

#### Minimum observations
*Simple label: "The smallest sample we will analyse" · id: `minimum_observations`*

- **Simple:** A floor on how few measurements are still enough to attempt the calculation. Below it, the system refuses instead of guessing.
- **Research:** A hard eligibility threshold (30 for the stability pipeline; 4 valid observations for HAC inference in the engine guard). Below it the representation fails eligibility with an explicit reason.
- **Why it matters:** Fitting a trend to a handful of points produces confident-looking nonsense.
- **Where you see it:** Execution Monitor, Stability Analysis, Representations
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** SAMPLING_DEFAULTS.minObservations = 30; engine HAC guard

#### Diagnostic alpha (α = 0.01)
*Simple label: "The stricter bar for the extra check" · id: `diagnostic_alpha`*

- **Simple:** A separate, stricter threshold used only by the seasonal-model check, so it rarely raises a false alarm.
- **Research:** The significance level for the semiannual sieve-bootstrap diagnostic. POTENTIAL_MISSPECIFICATION_DETECTED is triggered strictly by p̂ < 0.01. It is a diagnostic, deliberately not identical to the α = 0.05 stability test.
- **Why it matters:** A screening check that fires constantly would be ignored; a stricter level keeps it meaningful.
- **Where you see it:** Execution Monitor, Stability Analysis
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §10.3; SAMPLING_DEFAULTS.diagnosticAlpha = 0.01
- **Boundary:** This diagnostic is non-gating: it never silently changes the production estimator or the reported classification.

#### Null-imposed autoregressive sieve bootstrap
*Simple label: "The seasonal-model sanity check" · id: `sieve_bootstrap`*

- **Simple:** A stricter test that asks whether the yearly-wave model might be missing a second seasonal pattern.
- **Research:** A misspecification diagnostic: an AR(p), 0 ≤ p ≤ 6, fitted to augmented residuals, innovations resampled under the null conditional mean with a 200-step burn-in and 4,999 replicates, producing a spectral-gain studentized statistic and a Monte-Carlo p-value.
- **Why it matters:** If the ocean has a semiannual cycle the annual-only model ignores, the trend estimate could be biased.
- **Where you see it:** Execution Monitor, Stability Analysis
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §10
- **Boundary:** PASSED means no strong evidence of semiannual misspecification was found - not proof that the model is exact.

#### Paired Moving Block Bootstrap (PMBB) / Method B
*Simple label: "Resampling whole time blocks together" · id: `moving_block_bootstrap`*

- **Simple:** Instead of resampling single days, resampling stretches of days so the natural day-to-day pattern is preserved in both versions being compared.
- **Research:** Synchronised block resampling across contemporaneous calendar intervals, accounting for the covariance between two estimators built from the same ocean. It reduces the standard error of the difference by roughly 40-75% compared with independent summation.
- **Why it matters:** Ignoring that both series come from the same water overstates uncertainty and hides real agreement.
- **Where you see it:** Stability Analysis, Configure Experiment, Interpretation
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.1-6.2
- **Boundary:** Method B is permitted only when all seven applicability clauses hold. Method A remains the production default and Method B is not scientifically ratified.

#### Representation Stability Index (RSI)
*Simple label: "A single 0-1 score for how well the finding survives regrouping" · id: `rsi`*

- **Simple:** One number between 0 and 1 summarising how close the alternative versions stay to the original, after penalising missing evidence.
- **Research:** A normalized index in [0,1]: per-representation scores S_k mapped by classification and discrepancy ratio, averaged, multiplied by a coverage factor C = K_valid/4, then capped at 0.30 if any directional reversal occurs.
- **Why it matters:** A single index makes experiments comparable, provided its limitations are stated every time it is shown.
- **Example:** Reference pilot reported provisional RSI = 0.5995581764290283 (mean of the four specified scores, SDR-010).
- **Where you see it:** Stability Analysis, Overview, Interpretation, References
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/RSI_SPECIFICATION.md §2; SCIENTIFIC_GOVERNANCE.reportedRsi
- **Boundary:** RSI is not a probability of truth, nor a measure of sensor accuracy, nor a causal claim. Several distinct RSI values exist and must not be substituted for one another.

#### RSI source label
*Simple label: "Which RSI value am I looking at?" · id: `rsi_source`*

- **Simple:** A tag that says where a particular score came from, because OceanX shows several different RSI numbers that look similar but are not the same.
- **Research:** Distinguishable identities: the reported provisional RSI (0.5995581764290283, the mean of the four specified scores; the four-score mean label names the same value), persisted investigation RSI, recomputed profile RSI, and RSI recomputed from an experiment's persisted comparisons. The earlier value 0.5959143907173985 has no traceable origin and is withdrawn (SDR-010).
- **Why it matters:** Mixing these would silently change the project's headline number.
- **Where you see it:** Overview, Stability Analysis, Interpretation, Research Workbench, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** frontend/src/components/RsiSourceLabel.tsx; utils/rsiPresentation.ts
- **Boundary:** A value is never relabelled to a different source, and the reported value is never rounded to 4 decimals.

#### Stability classification
*Simple label: "The verdict for one comparison" · id: `stability_classification`*

- **Simple:** The label attached to one alternative analysis: stable, unstable, inconclusive, reversed, invalid, unsupported or missing.
- **Research:** Mutually exclusive states evaluated in strict precedence: INVALID → DIRECTIONAL_REVERSAL → STABLE → UNSTABLE → INCONCLUSIVE, with UNSUPPORTED and MISSING_OR_INELIGIBLE tracked separately from scientific findings.
- **Why it matters:** Each label carries a different claim, so they must never be collapsed into a single "passed/failed".
- **Where you see it:** Stability Analysis, Interpretation, Reports, Execution Monitor
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.3; StabilityCategorySummary

#### Directional reversal
*Simple label: "The sign flips - warming becomes cooling" · id: `directional_reversal`*

- **Simple:** When regrouping the data turns a warming trend into a cooling trend, or the reverse.
- **Research:** A distinct classification requiring all five conditions: opposing non-zero signs; |β0| and |βk| above the 0.002 °C/year noise floor; |Δβ| ≥ 0.005 °C/year; and a 95% CI for the difference excluding zero. It sets S_k = 0.00 and caps the overall RSI at 0.30.
- **Why it matters:** A sign flip is the most serious form of representation dependence, so it overrides ordinary stability.
- **Where you see it:** Stability Analysis, Interpretation, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.3; stability.py:check_directional_reversal

#### INCONCLUSIVE
*Simple label: "Not enough evidence to decide" · id: `inconclusive`*

- **Simple:** The evidence was not strong enough to show the finding is the same, and not strong enough to show it is different. It is an honest "don't know yet".
- **Research:** The 90% CI extends beyond ±PROT while |Δβ| fails to establish both practical breach and 95% significance, so neither equivalence nor non-equivalence is demonstrated. It is a scientific outcome, not an execution failure.
- **Why it matters:** Reporting an honest non-result prevents the project from overstating what it has shown.
- **Example:** In the reference pilot the weekly and monthly comparisons are INCONCLUSIVE because equivalence within ±0.010 °C/year is not testable with five years of data. Both spatial coarsenings are STABLE.
- **Where you see it:** Overview, Stability Analysis, Interpretation, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_METHODOLOGY.md §6.3
- **Boundary:** INCONCLUSIVE is not stability, not instability, not "no change", and not a failed run. Overall scientific status is INCONCLUSIVE.

#### Calibration status
*Simple label: "Whether the method has been formally accepted" · id: `calibration`*

- **Simple:** A record of whether the pipeline has passed its own statistical acceptance checks. At present it has not.
- **Research:** The calibration gate verdict, machine status CALIBRATION_ACCEPTED, pending resolution of a documented residual defect (1.51% finite-sieve exceedance under MA(1) θ = +0.40). SCIENTIFICALLY_VALIDATED = 0.
- **Why it matters:** A provisional method must say so, or every downstream number inherits false authority.
- **Where you see it:** Overview, Stability Analysis, Interpretation, Reports, Provenance
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** docs/SCIENTIFIC_VALIDATION.md; SCIENTIFIC_GOVERNANCE.calibrationStatus
- **Boundary:** No screen may present results as calibrated, validated or production-accepted.

### 7.4 Application terminology (18 terms)

#### Execution capability
*Simple label: "What the system can actually test" · id: `execution_capability`*

- **Simple:** Whether a kind of change can really be run today, can only be partly run, cannot be run at all, or exists only as a data structure.
- **Research:** The engine capability matrix entry per canonical dimension: IMPLEMENTED_AND_EXECUTABLE, PARTIALLY_IMPLEMENTED, UNSUPPORTED or SCHEMA_ONLY, read from canonical API metadata rather than inferred from visible controls.
- **Why it matters:** A control that exists is not a capability that works; the project states the difference explicitly.
- **Example:** Spatial resolution, temporal resolution, sampling density, temporal window and spatial subdomain are fully executable; depth is partially implemented because only descriptive slices run; source composition is PARTIALLY_IMPLEMENTED because independence checks and feasibility API are operational but no end-to-end comparison runs. No canonical dimension is currently UNSUPPORTED or SCHEMA_ONLY.
- **Where you see it:** Configure Experiment, Overview, Representations, Multisource
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** frontend/src/utils/scientificGovernance.ts; ScientificScopeDisclosure
- **Boundary:** When capability metadata is unavailable the UI shows the documented profile and says so; it never infers capability from a control.

#### Configured representation
*Simple label: "A version that is set up but not necessarily run" · id: `configured_representation`*

- **Simple:** An analysis variant that exists in the configuration, whether or not it has been executed.
- **Research:** A representation present in an experiment configuration (including the eight configured defaults). Configured counts are not execution counts.
- **Why it matters:** Mixing "configured" with "executed" would inflate apparent evidence.
- **Where you see it:** Configure Experiment, Representations
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** ConfigureExperimentView; ScientificScopeDisclosure CONTEXT_NOTES.representations

#### Selected representation
*Simple label: "The version you are currently looking at" · id: `selected_representation`*

- **Simple:** Whichever analysis variant the screen is focused on right now.
- **Research:** The representation whose detail the UI is displaying. Selection is a view state; it is independent of execution state and of the stability verdict.
- **Why it matters:** Users need to inspect one variant at a time without that implying it ran or passed.
- **Where you see it:** Representations, Execution Monitor, Provenance
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** RepresentationsView; ProvenanceView

#### Executed representation
*Simple label: "A version that actually ran" · id: `executed_representation`*

- **Simple:** An analysis variant that the engine really computed for this experiment, with stored results.
- **Research:** A representation with a persisted execution record and derived estimates. Only executed records can contribute to a comparison, and only completed ones can contribute evidence.
- **Why it matters:** Evidence must come from something that was computed, not from something that was merely configured.
- **Where you see it:** Experiments, Representations, Execution Monitor, Stability Analysis
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** oceanx experiment lifecycle; ExperimentsHistoryView

#### Completed comparison
*Simple label: "A comparison that finished properly" · id: `completed_comparison`*

- **Simple:** A finished baseline-versus-alternative comparison whose numbers can be used as evidence.
- **Research:** A persisted comparison record with a terminal successful status and a classification. Failed or ineligible executions are excluded from alternative counts and from stability evidence.
- **Why it matters:** Counting a crashed run as evidence would bias the stability picture.
- **Where you see it:** Stability Analysis, Experiments, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** oceanx comparison records; belt-and-braces exclusion in stability aggregation

#### Failed execution
*Simple label: "A run that did not finish" · id: `failed_execution`*

- **Simple:** The engine stopped, for example because there were too few observations. This is an operational problem, not a scientific result.
- **Research:** A non-terminal-success lifecycle outcome with a recorded error. It is excluded from scientific evidence and must never be rendered as a stability, instability or inconclusive finding.
- **Why it matters:** Conflating a crash with a scientific verdict would misreport the project.
- **Example:** A representation with 2 valid observations fails at the HAC minimum of 4 and is excluded.
- **Where you see it:** Execution Monitor, Experiments, Stability Analysis
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** ExecutionMonitorView; engine eligibility guards
- **Boundary:** Execution status is separate from scientific finding status on every screen.

#### Unsupported dimension
*Simple label: "Something the system honestly cannot do" · id: `unsupported_dimension`*

- **Simple:** A kind of analysis the current data or engine cannot perform, shown as unsupported instead of hidden.
- **Research:** An analysis or dimension capability that cannot be executed. No canonical dimension is currently UNSUPPORTED or SCHEMA_ONLY: `depth_regime` is PARTIALLY_IMPLEMENTED (genuine ingestion and descriptive slicing run; statistical inference blocked) and `source_composition` is PARTIALLY_IMPLEMENTED (independence checks, feasibility assessments, and API routes operational; no end-to-end comparison runs). Cross-depth and cross-sensor trend/TOST/stability inference is UNSUPPORTED. It is excluded from evidence rather than reported as a null result.
- **Why it matters:** A silent gap looks like a passed test; an explicit gap is honest.
- **Where you see it:** Configure Experiment, Multisource, Stability Analysis, Overview
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** DEPTH_CAPABILITY; dimension capability matrix
- **Boundary:** UNSUPPORTED is distinct from INCONCLUSIVE and must not be counted as either stability or instability.

#### Schema-only capability
*Simple label: "The structure exists, but nothing is run" · id: `schema_only_capability`*

- **Simple:** The database can store this kind of analysis, but the engine does not execute it yet.
- **Research:** A dimension with persistence support but no execution path. No current canonical dimension has this status: `source_composition` was promoted from SCHEMA_ONLY to PARTIALLY_IMPLEMENTED when the composition pipeline became operational. The concept is retained for future dimensions that may have schema support before execution is wired up.
- **Why it matters:** It separates "we designed for this" from "we can measure this".
- **Where you see it:** Configure Experiment, Multisource
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** dimension capability matrix; MULTISOURCE_DISCLOSURE
- **Boundary:** Schema support is not empirical multisource integration.

#### Reference guide value
*Simple label: "Background information, not your result" · id: `reference_guide`*

- **Simple:** Numbers taken from the documented pilot study to explain the workflow. They are not computed from the experiment you have open.
- **Research:** A documented value from the reference 5-year Bay of Bengal pilot, labelled as reference. It is never merged with, substituted for, or used to fill a missing live value.
- **Why it matters:** The interface must teach the workflow before any experiment exists, without pretending data were produced.
- **Where you see it:** Overview, Representations, Stability Analysis, Multisource, Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** ScientificScopeDisclosure CONTEXT_NOTES; dashboard reference guide label
- **Boundary:** Reference values do not describe the selected experiment and do not constitute evidence for it.

#### Live result
*Simple label: "Your actual computed result" · id: `live_result`*

- **Simple:** A number produced by the experiment currently selected, read from stored results.
- **Research:** A value returned by the API for the selected experiment from persisted execution records, carrying its own RSI source label and provenance. Absence is reported as unavailable.
- **Why it matters:** Only live results can support a claim about the selected experiment.
- **Where you see it:** Overview, Stability Analysis, Interpretation, Reports, Provenance
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** api/client.ts; views conditional on activeExperimentId
- **Boundary:** A live result is still provisional: calibration is CALIBRATION_ACCEPTED; no result is scientifically validated (SCIENTIFICALLY_VALIDATED = 0).

#### Current investigation
*Simple label: "The study you have open" · id: `current_investigation`*

- **Simple:** The controlled investigation selected in the address bar, if any.
- **Research:** The investigation referenced by the `inv` URL parameter, whose persisted profile and results are displayed with investigation-specific labels distinct from canonical governance values.
- **Why it matters:** Investigation context must survive refresh and navigation without being confused with a single experiment.
- **Where you see it:** Research Workbench, Overview, Provenance
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** App.tsx navigation state; ResearchWorkbenchView
- **Boundary:** Creating a controlled investigation is NOT VERIFIED in this release (0 registered evidence configurations).

#### Dataset catalogue
*Simple label: "The list of available datasets" · id: `dataset_catalog`*

- **Simple:** An inventory of datasets the system knows about, with their metadata and access rules.
- **Research:** A tenant-scoped registry of dataset entries with metadata and availability. Catalogue presence is metadata, not proof that observations were ingested or analysed.
- **Why it matters:** Users need to see what is available before choosing evidence.
- **Where you see it:** Multisource, Dataset Explorer
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** MultisourceView tenant source catalogue; MULTISOURCE_DISCLOSURE
- **Boundary:** Catalogue availability is not ingestion.

#### Ingested records
*Simple label: "Data actually loaded into the system" · id: `ingested_records`*

- **Simple:** Measurements that were really read in and stored, not just listed as available.
- **Research:** Persisted observation rows traceable to a source file and ingestion event, with counts reported from the database rather than inferred from metadata.
- **Why it matters:** The difference between "we have the file" and "we analysed the file" is the difference between a plan and evidence.
- **Where you see it:** Dataset Explorer, Multisource, Experiments
- **Implementation status:** Partially implemented (`PARTIALLY_IMPLEMENTED`)
- **Source:** workspace summary record counts; Dataset Explorer
- **Boundary:** An empty workspace is reported as empty, never as zero-valued science.

#### Evidence configuration
*Simple label: "A registered description of the evidence" · id: `evidence_configuration`*

- **Simple:** A stored definition of which evidence a controlled investigation is allowed to use.
- **Research:** A persisted configuration registering dataset identity, eligibility and provenance rules for an investigation. The table exists in schema v7 but contains zero rows in the release database.
- **Why it matters:** Controlled investigations need an auditable statement of their evidence before they can be replayed.
- **Where you see it:** Research Workbench
- **Implementation status:** Documented only (`DOCUMENTED_ONLY`)
- **Source:** schema v7 investigation tables; Phase 5B migration report
- **Boundary:** Zero registered configurations. No synthetic configuration is displayed to hide this.

#### Scientific report
*Simple label: "The written summary of one analysis" · id: `report`*

- **Simple:** A structured document assembled from the selected experiment, with sections for method, results, disclosures and provenance.
- **Research:** A rendered report assembled from persisted results, preserving reference/live distinctions and RSI source labels. It is a presentation of evidence, not a new analysis.
- **Why it matters:** A report is what a mentor or reviewer reads; it must not upgrade provisional findings.
- **Where you see it:** Reports
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** ReportsView
- **Boundary:** A report does not convert provisional results into validated science.

#### Export
*Simple label: "Downloading the result as a file" · id: `export`*

- **Simple:** Saving the report or data to a file you can keep, print or share.
- **Research:** Server-generated artifact download (Markdown/JSON and related formats) produced from the same persisted records as the on-screen view, subject to tenant authentication.
- **Why it matters:** Review and archiving require a durable artifact rather than a screenshot.
- **Where you see it:** Reports, Provenance
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** ReportsView export actions; authenticated blob download

#### Supporting workspace tool
*Simple label: "A tool rather than a step in the study" · id: `workspace_tool`*

- **Simple:** A helper screen - experiments list, configuration, monitor, reports, workbench - that supports the study without being part of its 13 steps.
- **Research:** An operational surface in the WORKSPACE navigation group. Tools keep their own routes, claim no workflow progress, and offer an explicit "resume workflow" control back into the 13-step sequence.
- **Why it matters:** Operational work is necessary but must not be mistaken for scientific progress.
- **Where you see it:** Experiments, Configure Experiment, Execution Monitor, Reports, Research Workbench, Evaluation
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** frontend/src/components/navigationState.ts WORKSPACE_TABS; App.tsx workspace context bar

#### Workflow step
*Simple label: "A stage of the study" · id: `workflow_step`*

- **Simple:** One of the 13 ordered stages that take the project from question to verified evidence.
- **Research:** A canonical stage in DEMONSTRATION_STAGES, authoritative for navigation: the active section is derived from the step, and selecting a section opens its first step.
- **Why it matters:** A stable, ordered journey is what makes the project teachable and auditable.
- **Where you see it:** Overview, all workflow screens
- **Implementation status:** Implemented (`IMPLEMENTED`)
- **Source:** frontend/src/components/demonstrationStages.ts; navigationState.ts


## 8. Where the wording comes from

Every entry cites its source. The authoritative in-repository documents are:

- `docs/SCIENTIFIC_METHODOLOGY.md` — domain, representations, harmonic model,
  HAC inference, TOST, attribution, multisource scope.
- `docs/RSI_SPECIFICATION.md` — the Representation Stability Index, its bands,
  coverage factor and reversal cap.
- `docs/SCIENTIFIC_VALIDATION.md` — calibration state, validation status,
  multisource limitations.
- `frontend/src/utils/scientificGovernance.ts` — frozen governance values and the
  capability matrix.
- `frontend/src/components/demonstrationStages.ts` — the canonical 13 steps.
- The implemented views, components and API client.

### The five source research documents were not available

The phase brief named five supporting research documents:

1. `OceanX(1).pdf`
2. `212224230237-...w1-report-Review1.docx`
3. `Executive Summary.docx`
4. `Prior Work_ Robustness Methods and Ocean Observing.docx`
5. `212224230237-...presentation_AIDS-Review1.pptx`

They were searched for across this repository, the `Mini-Project` worktree, the
Desktop, Downloads, Documents, OneDrive and the user profile, and **none of them
exists on this machine**. Nothing in this guide is attributed to them, and no
wording was reconstructed from the brief's description of them. If they are
supplied later, the glossary can be checked against them and every difference
recorded; until then their content is simply unknown.

## 9. Terms and values that must never be merged

| Keep separate | Why |
|---|---|
| Reported provisional RSI `0.5995581764290283` vs persisted or recomputed investigation RSIs | Different quantities; only the first is the governance value. `0.5959143907173985` is withdrawn (SDR-010) |
| Reference-guide values (documented pilot) vs live results (selected experiment) | Reference values are background, not evidence for the selected run |
| Configured representation vs executed representation vs completed comparison | Only executed, completed records can contribute evidence |
| INCONCLUSIVE vs STABLE vs UNSTABLE vs UNSUPPORTED vs MISSING_OR_INELIGIBLE vs FAILED | Six different claims; only the middle four are scientific findings |
| Statistical significance vs practical significance | Inside a tolerance is a different question from detectable difference |
| Reproducibility (replay) vs scientific validation | A replay that matches proves repeatability, not correctness |
| Surface SST vs subsurface temperature | The product is surface-only; depth stability is UNSUPPORTED |
| Descriptive multisource comparison vs formal cross-sensor equivalence | The application shows only the descriptive comparison |

## 10. Maintenance rules

1. Add or edit a term only in `frontend/src/education/glossary*.ts`.
2. Give it both a `simple` and a `research` explanation; the module throws at
   import time if either is empty or if the id duplicates another.
3. Record its real `status` and a citable `source`; if the capability is
   partial, add a boundary.
4. Reference it from a screen only by id; `screenTerms()` throws on an unknown
   id, and `frontend/src/test/beginner_experience.test.tsx` fails if a screen
   loses its terms.
5. Re-run the unit and end-to-end suites. The beginner contract suite checks
   glossary fidelity, unsupported wording, INCONCLUSIVE wording and responsive
   containment in both views.
