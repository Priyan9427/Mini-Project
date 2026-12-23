# Claim-to-Evidence Matrix

Audit date: 2026-12-17. Wording corrections applied 2026-12-18 in `docs/` and frontend text (section 4). No code, test or
evidence file was changed by this work. No row is waiting for a result.

**Correction 2026-12-19:** `source_composition` is `PARTIALLY_IMPLEMENTED` (commit `47043e3`, 2026-12-18 added the
composition pipeline, independence checks, and API routes). Rows in this matrix that say "schema only" or `SCHEMA_ONLY`
for source_composition describe the state at audit time (2026-12-17); the current code and documentation say
`PARTIALLY_IMPLEMENTED` with no end-to-end comparison. Active documents (`README.md`, `SCIENTIFIC_VALIDATION.md`,
`SCIENTIFIC_METHODOLOGY.md`, education guides) have been updated.

Governing status, unchanged by this audit: operational result `INCONCLUSIVE`; calibration
`CALIBRATION_ACCEPTED`; `SCIENTIFICALLY_VALIDATED = 0`; RSI provisional.

**How to read "Validity".** *Verified* means the claim, in the narrow form written here, was checked against code or
evidence. It never means scientifically validated; nothing in the project is. *Partial* means some of the claim holds.
*Unsupported* means no evidence supports it.

**Sources.** The main paper is the Review 1 report (.docx). It is a proposal: it has no data, methods, results,
discussion or limitations section. The Review 1 slides summarise it. `OceanX(1).pdf` is the concept note, and the
Executive Summary and Prior Work files are planning memos.

**Short names.**
- Engine paths are relative to `oceanx/oceanx_engine/`.
- *Committed evidence* is `docs/evidence/sensitivity_results.json` (22 experiments).
- *Package* is `docs/evidence/seven_dimension_representation_evidence/`. It is committed and verified (`f56978e`, 2026-12-18): repeat runs of the generator gave identical files before its final status-label fix, and its 19 tests pass.
- *Audit recomputation* is a check made for this audit from the local OISST cache with the project's own functions
  (section 2).

## 1. Claim matrix

| Research claim | Implementation status | Experimental evidence | Validity |
|---|---|---|---|
| **Seven evidence dimensions** are tested | Seven are defined (`representation/dimensions.py`, `DIMENSION_CAPABILITIES`). **5 of 7** are fully executable. The genuine-OISST acceptance test passed on 2026-12-18 (`tests/orchestration/test_temporal_window_integrity.py`, 41 of 41, run by the coordinator). Temporal windows: daily cadence only, more than one calendar month, span of at least 365.25 days. Depth is partial (descriptive slices only). Source composition is schema only. | Five dimensions have real OISST comparisons (package). In the application, depth and sources have descriptive evidence only. | **Partial** |
| The paper's seven dimensions are the ones built | No. The paper lists "observation subsets"; the code has `spatial_subdomain`. The alias `observation_subset` resolves to `source_composition` (`dimensions.py`, alias table). | Committed evidence uses `observation_subset` for seasons and sub-regions, which the code would call window and subdomain. | **Unsupported** as worded |
| **Representation is separated from composition** | Yes in the configuration layer: separate specs (`evidence/schemas.py:303-304`), separate hashes (`:395-399`), separate relationship types (`evidence/registry.py:8-9`). The taxonomy blurs it (section 3). | Package configurations carry both hashes. | **Partial** |
| **Repeated analysis**: same method re-run on each alternative | Implemented; the procedure is locked and hashed (`orchestration/investigation_engine.py`, `build_analysis_procedure_lock`). | 21 numeric comparisons in committed evidence; 8 in the package. Exception: the committed weekly and monthly HAC errors used the daily bandwidth rule (section 2). | **Verified** for one finding, the OISST SST trend |
| The baseline SST trend is statistically distinguishable from zero | HAC regression, 8-lag bandwidth (`analysis/hac.py`). | With an annual cycle: +0.0807, p = 0.0015 at 8 lags only; 0.0637 at 30 lags and 0.121 at 60. The block bootstrap gives 95% CI -0.051 to +0.184 (package). With a semiannual cycle added: +0.0575, p below 0.03 at every bandwidth tested. Full table: [README section 8.1](../../README.md). | **Partial**: depends on the bandwidth and on the seasonal model |
| **Stability classification** | TOST with limit +/-0.010 degC/yr (`analysis/stability.py:35,42,304`). | Committed: 3 STABLE, 18 INCONCLUSIVE, 1 unsupported, 0 UNSTABLE, 0 reversals. Package: 4 STABLE, 4 INCONCLUSIVE. | **Partial**: the rule runs, but most comparisons could not have returned STABLE (section 2). Synthetic Case A: grid, sampling and subdomain STABLE in 20 of 20 seeds; weekly and monthly INCONCLUSIVE in 20 of 20 although the truth was stable |
| Findings are sorted into weakened, disappeared, reversed or "different explanation" | Labels exist (`stability/comparator.py:44-55`). Weakened, disappeared and differently explained are reachable only from UNSTABLE (`:241-257`). | None of these outcomes has occurred on real data. In synthetic data at realistic noise, a true weakening was named in 12 of 20 seeds and a true reversal in 0 of 20; both were flagged UNSTABLE in 20 of 20. | **Partial**: synthetic only |
| **Instability attribution** | One-at-a-time shares of mean absolute trend shift (`analysis/attribution.py`). | No instability has been observed, so there is none to attribute. The output is a share of observed differences. It omits windows and subdomains, and it supports no conclusion when the differences are below the 0.010 margin, as they are here. In synthetic Case C the engine gave spatial coarsening 100% in 20 of 20 seeds, although the instability needed two changes together. | **Partial**: descriptive only. **Case C fails its registered pass rule** |
| **ARGO integration** | Ingestion, QC, depth conversion and binning (`ingestion/argo.py`). | January 2024 only: 8,152 accepted observations over 30.4 days. 294 ARGO-OISST pairs, mean difference +0.070 degC. Not independent, because OISST v2.1 uses Argo. | **Partial**: ingestion and description in the application. A separate script computed ARGO trends for 2021-2025 (next rows) |
| **RAMA integration** | Ingestion and QC (`ingestion/rama.py`). | 2021 file (BOBOA): 735 rows, 1 finite value, 0 accepted. 2024 file: 1,141 accepted, at 8.0 S, 65.0 E, outside the study region. A 2016-2020 record at 8 S, 67 E was used for the depth experiment, also outside the region. | **Unsupported** as evidence about the study region |
| **Depth analysis** | Depth slicing of ARGO works; OISST depth requests are refused (`representation/generators/depth.py:116-123`). | Descriptive depth bins for one month. Separate script, RAMA 8 S 67 E, 2016-2020: no trend at seven depths and none of three depth differences resolved (`DEPTH_SENSITIVITY_EXPERIMENT.md`). | **Unsupported** for stability. The experiment is depth sensitivity at one site outside the study region |
| Source-removal testing | Configurations are generated (`representation/generators/composition.py`), but a composition change is ruled `NOT_COMPARABLE` (`evidence/validator.py:913-930`). | The application has re-estimated no finding after removing a real source. Synthetic Case B: the statistics flag every source removal in 20 of 20 seeds but do not say which source is at fault. The test harness merged the sources; OceanX refused to. | **Unsupported** end to end |
| Multisource evidence | OISST is the only source used for inference in the application. It shows one descriptive ARGO-OISST comparison (January 2024). | Second comparison, by a script outside the application and its gate, 2021-2025: sampling effect -0.010 (-0.032 to +0.012) and source effect +0.016 (-0.003 to +0.035) degC/yr, neither resolved. **Night profiles only: both exclude zero, with opposite signs** (`REAL_DATA_EXPERIMENT_REPORT.md`). `multisource_results.json` is synthetic; do not cite as observations. | **Partial**: one real trend comparison, unresolved and not independent |
| **Reproducibility** | Fixed seeds, hashes, lockfile, Docker files. Source NetCDF files are not in git; a manifest is. | This audit reproduced the baseline trend, HAC error and p-value, and the committed weekly and monthly trends. The canonical RSI cannot be reproduced. | **Partial**. On 2026-12-18 the full test suites passed, including a browser test that replays and exports a run with known trends (`E2E_AND_REPRODUCIBILITY_REPORT.md`, section 5.3) |
| Classification is robust to the random seed | Seeds are fixed, not varied. | Subdomain result: STABLE for 38 of 60 seeds, INCONCLUSIVE for 22 (`SYNTHETIC_VALIDATION_REPORT.md` section 2.2). My own check gave 4 of 10. | **Unsupported** for that result |
| RSI is a meaningful stability score | Implemented (`analysis/rsi.py:31-108`). | Temporal score of 0.20 is the floor for imprecise comparisons, so RSI mixes precision with sensitivity. | **Partial**: provisional and descriptive |
| High benchmark accuracy | Synthetic benchmark runs. | 97.34% on 1,204 decided runs; 196 inconclusive runs excluded. Simulated errors are about 0.0014 against 0.06 or more for real temporal comparisons. The attribution score looks up a label that the benchmark itself assigned (`SYNTHETIC_VALIDATION_REPORT.md` section 2.9). | **Partial**: synthetic only, does not transfer |
| "AI-assisted" system | No AI, LLM or machine-learning code or dependency found. The research question is stored text. | None. | **Unsupported** |
| Seasonal calibration | Implemented. | Unconditional false-alarm rate 60/4,000 = 1.500%, at the inclusive 1.5% corridor boundary. Conditional rate 60/3,982 = 1.507% (historical). Governing metric is unconditional. All 15 SUPPORTED scenarios pass. | **CALIBRATION_ACCEPTED** (unconditional rate metric) |
| Synthetic cases validate the method | Cases A to C and three extra scenarios, 20 seeds each, registered before running. | All predictions were met, including predicted failures. The predictions came from studying the code, so this shows that the code was understood, not that the method is right. The single engine run in Case A failed on a subdomain defect, since fixed in the current tree; no rerun is reported. | **Unsupported** as validation |
| Multi-factor interactions | Three targeted pairs. | All INCONCLUSIVE. INT03 repeats SUB04, so it is not an independent test. Synthetic Case C: the joint instability is detected in 20 of 20 seeds if the combination is run, and missed if it is not. | **Partial** |

## 2. Findings that most affect the paper

**1. The baseline trend's significance depends on two choices: bandwidth and seasonal model.** With an annual cycle the
estimate is +0.0807 degC/yr. Only the error model changes below:

| Error model | Standard error | p or 95% CI |
|---|---|---|
| HAC, 8 lags (reported) | 0.0254 | p = 0.0015 |
| HAC, 30 lags | 0.0435 | p = 0.0637 |
| HAC, 60 lags | 0.0521 | p = 0.121 |
| HAC, 79 lags (the bootstrap block length) | 0.0522 | p = 0.122 |
| HAC, 120 lags | 0.0446 | p = 0.071 |
| HAC, 180 lags | 0.0355 | p = 0.023 |
| Block bootstrap, 79-day blocks (package) | 0.0594 | CI -0.051 to +0.184 |

Eight days is short for persistent SST anomalies. Adding a semiannual cycle lowers the trend to +0.0575 degC/yr and raises
R-squared from 0.441 to 0.818; that trend stays distinguishable from zero at 8, 30, 60 and 90 lags (p <0.0001, 0.005,
0.015, 0.025). So "not significant" is also too simple. Source: [README section 8.1](../../README.md) and
`docs/evidence/trend_robustness/results.json`. The paper should report both seasonal models and more than one bandwidth. Five years also measures a short-term tendency, not a long-term warming rate.

**2. STABLE was out of reach for all 18 INCONCLUSIVE comparisons.** With a limit of 0.010 and alpha 0.05, STABLE needs a
standard error below about 0.0061 even if the two trends are identical. Those 18 have errors of 0.0074 or more, mostly
0.06 to 0.14. They show low precision, not sensitivity to representation. For weekly and monthly averaging, equivalence at
this margin is **not testable with five years of data**; `SYNTHETIC_VALIDATION_REPORT.md` section 2 estimates 16 to 40
years would be needed. Do not write that they are inconclusive because the effect is small.

**3. The spatial STABLE results are nearly guaranteed.** Area-weighted coarsening followed by an area-weighted regional
mean returns almost the same series (`representation/coarsening.py:99-123`, `analysis/regional.py:117-131`). Call this a
consistency check.

**4. The subdomain STABLE result depends on the seed.** The package reports TOST p = 0.0489. Ten other seeds at the same
200 replications gave p from 0.035 to 0.055: 4 STABLE, 6 INCONCLUSIVE. A later run over 60 seeds gave 38 and 22. `KNOWN_LIMITATIONS.md` section 3.3 also says a
nested region is a different estimand and must not be reported as same-estimand stability.

**5. The committed weekly and monthly HAC errors are wrong.** `scripts/run_phase7_3_multidimensional_evaluation.py:137`
looks for "week" or "month" in the ID, but the IDs are `REP_1` and `REP_2`, so both use the daily rule. Recomputing both
ways reproduces each value:

| Series | Committed SE / p | Correct SE / p |
|---|---|---|
| Weekly | 0.0512 / 0.123 | 0.0452 / 0.081 |
| Monthly | 0.0428 / 0.061 | 0.0527 / 0.126 |

Classifications are unaffected because they use bootstrap errors. Separately, line 384 uses right-closed weeks, while
production uses left-closed weeks (`preprocessing/temporal.py:235-279`). That moves the weekly trend shift from -0.00130
to -0.00153.

**6. The tolerance has no recorded justification.** I found no scientific rationale for +/-0.010 degC/yr in the docs or code.
It equals the GCOS threshold stability requirement for SST, 0.1 K per decade (`SYNTHETIC_VALIDATION_REPORT.md` section 2.1),
but the project has not recorded that as its reason. Settled by SDR-011: the tolerance is labelled exploratory.

**7. The source experiment changes with one planned check.** The main result resolves neither effect. With night profiles
only, sampling is -0.030 (-0.053 to -0.007) and source +0.026 (+0.007 to +0.045). Quote both or neither. The seasonal
model moved the OISST trend by -0.023, more than either main effect.

**8. The five-year intervals are too narrow.** In a synthetic check in `DEPTH_SENSITIVITY_EXPERIMENT.md`, the rule used by both
experiments covered the true value 87%, 84% and 69% of the time at persistence 0.5, 0.7 and 0.9, not 95%. This
strengthens "not resolved" and weakens the night-only exception.

## 3. Positioning check

| Owner's position | Supported by the papers? | Supported by the code? |
|---|---|---|
| Methodological framework, not a new AI algorithm | Yes in both memos. **The report, slides and concept note conflict**: all say "AI-assisted" (report Abstract, 2.5, 4; slides 5 and 21; PDF section 2). | Yes: there is no AI component. |
| Integrates multiverse / specification-curve ideas | Yes. | Partly: one finding is re-run across several defensible alternatives. There is no full specification curve or joint inference. |
| Integrates observing-system-experiment ideas | Yes, as an intention. | **Not demonstrated in the application.** Source-removal configurations are refused. A separate script compared OISST and ARGO trends; that is source substitution, not removal. |
| Separates representation from composition | Defined in Executive Summary section 2 and Prior Work. **The main report never defines it** and lists source removal as a "representation dimension"; section 4 alone says "representation or source-composition dimension". | Yes in the schema and hashes, with the gaps below. |

Gaps in the representation/composition split:

1. `source_composition` is one of the "seven canonical representation dimensions", which contradicts the split.
2. The Executive Summary defines composition as "which subsets of data/sources are used". By that definition, temporal
   windows, subdomains and sampling density are composition; the code treats them as representation.
3. `observation_subsets` appears in both specs (`evidence/schemas.py`, sampling and source sections).
4. The code holds composition fixed and refuses to compare across it. That is sound, but it means the composition half of
   the contribution is a guard, not a result.
5. OISST already blends satellite, ship, buoy and Argo data. Removing Argo from the finished product is not possible, so a
   true source-removal test needs separate sources or reprocessing.

**Suggested definitions (owner decision).**
- *Representation*: the same observations, transformed (grid, time averaging).
- *Evidence selection*: which part of one source is used (window, subdomain, sampling, depth range).
- *Composition*: which sources contribute.

With these, say "seven evidence dimensions", not "seven representation dimensions".

**Suggested contribution statement.**

> OceanX is a methodological framework for testing whether an ocean finding holds when its evidence is configured
> differently. It adapts multiverse and specification-curve analysis, and the source-removal logic of observing system
> experiments, to a single scientific finding instead of forecast skill. It records how evidence is represented separately
> from which sources compose it. It uses established statistics (harmonic regression, HAC and block-bootstrap errors, TOST
> equivalence tests) and introduces no new statistical method or AI algorithm. The current demonstration covers one sea
> surface temperature trend from one gridded product; source-removal testing is designed but not demonstrated.

No document claims a new statistical method. Avoid "first" and "no prior work": Boyer et al. (2016) already tested how
ocean heat content trends change with mapping method, bias correction and baseline climatology.

## 4. Corrected wording

Report, slide, PDF and memo rows are **not applied**; the originals are untouched. Full old and new text is in
`PAPER_CORRECTIONS.md`. The last two rows concern project files; their status is given in the row.

| Where | Current wording | Use instead |
|---|---|---|
| Report Abstract, 2.5, 4; slides 5 and 21; PDF 2 | "AI-assisted" | "automated, rule-based" |
| Report title and Abstract | "Multisource Ocean Evidence" | Keep only as the framework's aim; state that results use OISST alone |
| Report Introduction | "the dimension ... at which that change was caused is identified automatically" | "the dimension associated with the change is reported" |
| Report 2 | "decide if its result is valid ... pinpoint which representation factors are responsible" | "assess whether its result is consistent across the tested configurations and report which dimensions are associated with differences" |
| Report 5 | "identify which representation dimension is responsible" | "identify which dimension is associated" (section 4 already says this well) |
| Report 5; slide 5 | "stable, weakened, disappeared, reversed, or changed to support an alternative explanation" | "stable, unstable, directional reversal, inconclusive or unsupported" |
| Report workflow figure | Ends in "Stable / Unstable" | Add "Inconclusive" and "Unsupported" |
| Report 6.1 | "Accuracy" | "Rule-based classification"; no accuracy is shown on real data |
| Report 4 and 5 | "observation subsets" as a dimension | "spatial subdomain" |
| Slide 6 | "CAUSE OF INSTABILITY: Attribute the exact dimension responsible" | "ASSOCIATED DIMENSION: report the dimension linked to the largest shift" |
| PDF 1, 2, 3.3, 6 | "cause the conclusion to change", "caused the change", "identifies the cause" | "are associated with a change in the conclusion" |
| PDF 3.4, 3.5 | Finding A/B example; HIGH / LOW profile | Label as hypothetical |
| Executive Summary 2 | "we say 'spatial scale' is the cause" | "we report spatial scale as the associated dimension" |
| Executive Summary 8 | "first unified stability profiling" | "a unified stability profile for ocean findings" |
| Prior Work | "due purely to the evidence variation" | "associated with the evidence variation, within sampling uncertainty" |
| Prior Work | "no work explicitly analyzes finding stability ... in oceanography" | "we found few general frameworks; Boyer et al. (2016) is a close example" |
| `analysis/attribution.py` | "primarily driven by TEMPORAL AGGREGATION" | "The largest share of the observed ... difference is associated with ...". **Applied** (commit b2454b8). Percentages are still shown, with a note when every difference is below the margin |
| `oceanx/reporting/stability_report.py` | "accounts for X%" | Being changed by the coordinator |
| `SCIENTIFIC_VALIDATION.md` section 4, README section 8.1 | "statistically distinguishable from zero" | Qualified by bandwidth and seasonal model. **Applied** in both |

The attribution message is also misleading on content. It ranks temporal aggregation first, but the mean shift for temporal
windows (0.112) is about 94 times larger than for temporal aggregation (0.0012) and is left out of the shares (package).
The message and the labels now name what is left out (`86cd56f`, `3d85357`). The calculation is unchanged.

## 5. Reference check

Existence was checked by title and author search.

### Main report

| Ref. | Work | Result |
|---|---|---|
| 1 | Roemmich et al. 2009, The Argo Program | [Confirmed](https://tos.org/oceanography/article/the-argo-program-observing-the-global-ocean-with-profiling-floats) |
| 2 | Stammer et al. 2016, Ocean Data Assimilation | [Confirmed](https://data-ww3.ifremer.fr/BIB/Stammer_etal_ARMS2016.pdf); volume and pages not checked |
| 3 | Saltelli et al. 2008, Global Sensitivity Analysis | [Confirmed](https://hero.epa.gov/reference/1065450) |
| 4 | Simonsohn et al. 2020, Specification Curve Analysis | [Confirmed](https://www.doi.org/10.1038/s41562-020-0912-z); a publisher correction exists |
| 5 | Wang et al. 2023, Scientific Discovery in the Age of AI | [Confirmed](https://www.nature.com/articles/s41586-023-06221-2); a publisher correction exists |
| 6 | Evensen 1994 | [Confirmed](https://bora.uib.no/bora-xmlui/handle/1956/3035) |
| 7 | Roemmich and Gilson 2009 | [Confirmed](https://escholarship.org/content/qt3hx9k3jm/qt3hx9k3jm.pdf) |
| 8 | "J. T. Williams et al.", Data Interoperability | **Wrong author.** The paper is [Snowden et al. 2019](https://repository.library.noaa.gov/view/noaa/28547); no Williams is listed |

None of the eight is cited in the report's text, so what each supports cannot be checked.

### Executive Summary and Prior Work

Neither has a bibliography. Markers such as `【1†L43-L51】` are unresolved tool output, and the numbering differs between the
two files.

| Cited as | Result |
|---|---|
| "Multicurious et al. (2026)" | **Misdescribed.** "Multicurious" is a title word; the authors are [Short et al. 2026](https://www.psychologicalscience.org/journals/ampps/25152459261434881/) |
| Saltelli et al. (2023), sensitivity analysis in multiverse work | **Not confirmed** for 2023; nearest is a [2025 proceedings paper](https://unicamillus.iris.cineca.it/retrieve/ed3e3e5a-652f-4c24-966f-f740cf9b7d49/978-3-031-96033-8_49.pdf) |
| Garcia-Oliva et al. 2024 | Exists (DOI 10.1007/s00382-024-07170-w); **misdescribed**: it compares model initialisation schemes, not scale effects |
| Lakens et al. 2018, equivalence testing | [Confirmed](https://www.psychologicalscience.org/journals/ampps/2515245918770963/) |
| "Scoping review" of sensitivity methods; spline-knot study | **Not found** |
| NOAA/NCAR 2015 observing-system review quotation | **Not found**; the concept is on the [NOAA QOSAP page](https://qosap.research.noaa.gov/methodology/) |

The memos also call OISST "thermosalinograph data", and credit RTOFS to CMEMS and HYCOM to NASA. From general knowledge
these are wrong: OISST blends satellite, ship, buoy and Argo data, RTOFS is a NOAA product, and HYCOM is a US
consortium and Navy model. Check before citing.

### Missing work to add (all confirmed to exist)

| Topic | Works |
|---|---|
| Multiverse analysis | Steegen et al. 2016 (10.1177/1745691616658637) |
| Closest ocean precedent | [Boyer et al. 2016](https://repository.library.noaa.gov/view/noaa/20537), J. Climate 29(13) |
| Observing-system experiments | Oke and Schiller 2007 (10.1029/2007GL031549); Turpin et al. 2016, Ocean Sci. 12; Fujii et al. 2019 (10.3389/fmars.2019.00417) |
| Dataset | Huang et al. 2021, OISST v2.1 (10.1175/JCLI-D-20-0166.1) |
| Statistics used in the code | Schuirmann 1987; Newey and West 1987; Kunsch 1989 (10.1214/aos/1176347265); Politis and White 2004; Patton et al. 2009 |
| Trend length and scale effects | Weatherhead et al. 1998 (10.1029/98JD00995); Openshaw 1984 |

## 6. Internal contradictions

| Topic | Conflict | Use |
|---|---|---|
| Dimension count | 4 of 7 in records dated before 2026-12-17, such as `SCIENTIFIC_METHOD_AUDIT.md`. 5 of 7 in current documents, including `README.md` | 5 of 7, confirmed |
| Source composition status | `PARTIALLY_IMPLEMENTED` remains only in the checksummed package README | `SCHEMA_ONLY` |
| 2022 window | The package and `REPRESENTATION_DIMENSION_VALIDATION.md` report a 2022 result; the current code refuses a single-year window | Do not cite the 2022 result as current |
| RSI | 0.59591 (canonical, not reproducible); 0.59956 (four-score mean); 0.59610 (sample experiment, UI phase documents); 0.58026 (package, 8 scores); 0.72959 (equal weight per dimension) | 0.59956, with its ceiling of about 0.60 (SDR-010, 18 December). 0.59591 is withdrawn |
| RSI rounding | `DEMONSTRATION_GUIDE.md:30` shows 0.600, which looks like the "Moderately Stable" border; the unrounded value is below it | Show 0.5996 |
| Attribution share | Three runs give three different splits. All rest on differences below the 0.010 margin | No percentage. Removed from current `docs/` and frontend text; README section 8.2 and dated records still quote one |
| Largest trend shift | Register E3 says 0.00130; the committed four-alternative maximum is 0.00153 | Depends on week binning (section 2) |
| Register E6 source | Cites `T1-ATTRIBUTION-DIMENSIONS`, a label check that contains no percentages | Correct the citation |
| Classification counts | 3 STABLE of 22 (committed); 4 of 8 (package); 2 of 4 (pilot); 0 of 10 (synthetic multisource) | Different sets; always name which |
| Independent SE | `README.md` section 4 calls it HAC-based; the code uses bootstrap variances (`analysis/paired.py:444`) | Bootstrap |
| "Conservative" SE | `KNOWN_LIMITATIONS.md:72` and others say conservative; `README.md` says not guaranteed. It understates the error when the correlation is negative. An earlier package version had -0.197 for a 2022-only window, which is now refused; every correlation in the current package is positive | "Not guaranteed conservative" |
| Paired SE reduction | `SCIENTIFIC_METHODOLOGY.md:140` says 40-75%; same-cadence evidence shows about 95-99.9% | Report observed values |
| Bootstrap name | `SCIENTIFIC_METHODOLOGY.md:122` heading "Stationary"; text and code use circular blocks | Circular |
| OISST quantity | "Foundation SST" in `01_PROJECT_MASTER_BRIEF.md:80` and others; "bulk, about 0.2 m" in the methodology | Bulk, about 0.2 m |
| Calibration reason | `KNOWN_LIMITATIONS.md:91-94` blames seed sensitivity; `SCIENTIFIC_VALIDATION.md` gives the holdout rate | Holdout rate |
| Reversal rule | `SCIENTIFIC_METHODOLOGY.md:215-216` says floor "or" 1.96 SE; the code requires the larger of the two (`analysis/stability.py`, `check_directional_reversal`) | Code |
| Observation counts | 1,826 days and 2,770,042 cell-days for OISST; 8,152 ARGO at all depths and 294 colocated near the surface; RAMA at 80.5 E in an old payload and 65.0 E in the current one | State the unit; use 65.0 E |
| File citations | `SCIENTIFIC_METHOD_AUDIT.md` cites `analysis/inference.py`, `harmonic.py` and `tost.py`, which do not exist | `analysis/paired.py`, `regression/harmonic.py`, `analysis/stability.py` |

## 7. What the paper still needs

| Section | Status | Evidence needed |
|---|---|---|
| Data and Methods | Draft text in `PAPER_CORRECTIONS.md` 5.3 | None; the tolerance is reported as exploratory (SDR-011) |
| Results | Draft text in 5.4 | Nothing; the end-to-end result and package numbers are verified |
| Discussion | Missing | Why spatial results are near-automatic and temporal results are limited by precision |
| Limitations | Draft text in 5.5 | None |
| Conclusion | Missing | Must state INCONCLUSIVE; see 5.6 |

Owner decisions: the scope of "Multisource" in the title and the three-way definition in
section 3. The RSI, the tolerance and the seasonal model were settled on 18 December (`SCIENTIFIC_DECISIONS.md`).

## 8. NOT_ASSESSED

- Page and volume numbers for Stammer et al. 2016.
- Visual layout of the slides (text only was read).
- Full rerun of any experiment beyond the checks in section 2. The package was regenerated later.
- Whether the synthetic benchmark still holds under the newer reversal rule.
