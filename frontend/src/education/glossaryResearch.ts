import type { GlossaryEntry } from './glossaryTypes';

/**
 * Category B - research concepts.
 *
 * Source basis: `docs/SCIENTIFIC_METHODOLOGY.md`, `docs/RSI_SPECIFICATION.md`,
 * `docs/SCIENTIFIC_VALIDATION.md`, `docs/validation/KNOWN_LIMITATIONS.md` and
 * the implemented engine/API surface. Proposal intent is never used as evidence
 * that a capability exists.
 */
export const RESEARCH_TERMS: GlossaryEntry[] = [
  {
    id: 'research_question',
    formal: 'Research question',
    simpleLabel: 'The question the project is trying to answer',
    simple:
      'Does the ocean warming we measure stay the same when we group the same satellite data into different time and space blocks?',
    research:
      'Whether an oceanographic warming trend remains stable when identical satellite evidence is represented across alternative spatial and temporal scales, tested against a predefined practical equivalence corridor.',
    why: 'Every screen exists to advance or audit this one question; nothing in OceanX answers a different one.',
    example:
      'If daily data say +0.08 °C/year and monthly data say +0.08 °C/year within ±0.01 °C/year, the finding is scale-robust for this design.',
    where: ['Overview', 'Interpretation', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'frontend/src/components/demonstrationStages.ts step 1; docs/SCIENTIFIC_METHODOLOGY.md §6',
  },
  {
    id: 'baseline',
    formal: 'Baseline representation (REP_0)',
    simpleLabel: 'Original reference result',
    simple:
      'The first, most detailed version of the analysis. Everything else is compared against it.',
    research:
      'REP_0: native daily cadence at 0.25° on the admitted ocean mask, fitted with the annual-harmonic model. It is the reference against which alternative representations are differenced (Δβ_k = β_k − β_0).',
    why: 'A comparison needs a fixed reference; without it, "stability" would have no meaning.',
    example: 'Reference pilot, annual-cycle run: +0.08074 °C/year with HAC SE 0.02540. p = 0.0015 holds only at the default 8-day HAC bandwidth (0.0637 at 30 days). The primary estimate (Model B, annual + semiannual cycle) is +0.0575 °C/year — statistically significant at all tested HAC bandwidths (SDR-012), with similar warming direction to Model A.',
    where: ['Representations', 'Stability Analysis', 'Attribution', 'Interpretation', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §2; docs/RSI_SPECIFICATION.md §2.1',
  },
  {
    id: 'representation',
    formal: 'Representation',
    simpleLabel: 'A way of grouping the same observations',
    simple:
      'One specific choice of time step and map-square size applied to the same underlying measurements.',
    research:
      'A frozen transformation of the identical baseline observations by a defined aggregation operator, with stated validity criteria, producing one regional time series and therefore one trend estimate.',
    why:
      'The whole project tests whether the conclusion depends on this grouping choice, so each representation must be reproducible and explicitly defined.',
    example: 'REP_1 = weekly ISO means at 0.25°, requiring at least 4 valid days per week.',
    where: ['Representations', 'Stability Analysis', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §2',
  },
  {
    id: 'alternative_representation',
    formal: 'Alternative (controlled OAT) representation',
    simpleLabel: 'Alternative version of the analysis',
    simple:
      'A version where exactly one thing is changed - the time step or the square size - so the effect of that single change can be seen.',
    research:
      'A one-at-a-time (OAT) variation of REP_0 along one canonical dimension only, holding every other choice fixed. REP_1/REP_2 vary cadence; REP_3/REP_4 vary grid resolution.',
    why: 'OAT design keeps the comparison interpretable: if two things changed at once, the cause of any difference would be ambiguous.',
    where: ['Representations', 'Attribution'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §2, §7',
  },
  {
    id: 'spatial_aggregation',
    formal: 'Spatial aggregation / coarsening',
    simpleLabel: 'Averaging over bigger map squares',
    simple: 'Combining fine map cells into larger boxes so the data are smoother but less detailed.',
    research:
      'Area-weighted block averaging over nested fine cells, with a 50% valid-ocean-area retention rule and no zero filling. Coarsening reduces noise but can smooth real gradients.',
    why: 'Coarser grids are cheaper and smoother, so the project must show the finding does not depend on that convenience.',
    example: 'In the reference pilot, coarser grids moved the fitted trend by less than 0.0001 °C/yr, far below the 0.010 °C/yr margin.',
    where: ['Representations', 'Attribution', 'Stability Analysis'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §2.1, §7',
  },
  {
    id: 'temporal_aggregation',
    formal: 'Temporal aggregation',
    simpleLabel: 'Averaging over longer time steps',
    simple: 'Combining daily readings into weekly or monthly values.',
    research:
      'Deterministic linear temporal smoothing into ISO weeks or calendar months with minimum-valid-day rules. It reduces N, changes the autocorrelation structure and interacts with the annual harmonic.',
    why: 'It is often used to reduce noise, so its effect on the trend must be measured rather than assumed harmless.',
    example: 'In the reference pilot, weekly averaging moved the fitted trend by about 0.0013 °C/yr, well below the 0.010 °C/yr margin.',
    where: ['Representations', 'Attribution', 'Stability Analysis'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §2, §6.2, §7',
  },
  {
    id: 'temporal_window',
    formal: 'Temporal window',
    simpleLabel: 'Time period being studied',
    simple: 'The start and end dates that define which measurements count.',
    research:
      'The analysis interval or seasonal selection, a separate canonical dimension (`temporal_window`, IMPLEMENTED_AND_EXECUTABLE). Registered experiments and controlled investigations materialize windows/seasons at daily cadence and run trend comparison and stability classification. A selection is refused if it removes no days, keeps no days, keeps a single calendar month, spans less than 365.25 days, or is combined with weekly or monthly aggregation. Changing the window changes the question - it is not the same intervention as changing cadence within a fixed period.',
    why: 'A different window is different evidence, so it must never be silently folded into a resolution comparison.',
    example:
      'The reference pilot spans 2021-01-01 to 2025-12-31 (1,826 days); JJAS and 2022-2023 windows execute as restricted-period sensitivity analyses. A single-year window such as 2022 is refused because it spans less than 365.25 days.',
    where: ['Overview', 'Configure Experiment', 'Representations'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §7.1; dimension `temporal_window`',
  },
  {
    id: 'sampling_density',
    formal: 'Sampling density',
    simpleLabel: 'How many observations are used',
    simple: 'How many measurements are left after filtering, and therefore how much the average can be trusted.',
    research:
      'Observation count per unit time or area after validity filtering. It is an executable dimension and one of the three dimensions with a defined RSI sub-index.',
    why: 'Thinning data is a common shortcut; the project tests whether it changes the trend.',
    where: ['Representations', 'Configure Experiment', 'Stability Analysis'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §7.1; docs/RSI_SPECIFICATION.md §2.3',
  },
  {
    id: 'observation_subset',
    formal: 'Observation subset',
    simpleLabel: 'A slice of the measurements',
    simple: 'A chosen part of the data, such as one season, one region or one depth band.',
    research:
      'A filtered selection of the observation set by mask, subdomain, window or validity. Subsetting reduces evidence and can change effective coverage, so it is tracked as its own dimension.',
    why: 'Subsets are how oceanographers ask narrower questions, but a narrower question cannot inherit the wider answer.',
    where: ['Configure Experiment', 'Multisource', 'Dataset Explorer'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §7.1; dimension `spatial_subdomain`',
  },
  {
    id: 'source_composition',
    formal: 'Source composition',
    simpleLabel: 'Which data sources are combined',
    simple: 'The mix of satellites, floats and moorings that feed the analysis.',
    research:
      'The set of included or combined physical sources (`source_composition`, PARTIALLY_IMPLEMENTED). Independence checks, feasibility assessments, and composition pipeline (`multisource/composition_pipeline.py`) run via API routes `/sources/composition/status` and `/sources/composition/assess`. No comparison executes end-to-end: current archive sources are insufficient (ARGO 30 days vs 365.25-day minimum) or non-independent (OISST v2.1 uses ARGO in bias correction). Cross-sensor statistical fusion, trend/TOST/stability inference and source-removal trend stability remain UNSUPPORTED.',
    why:
      'Combining sources is the natural next step, and the interface must not imply that statistical cross-sensor integration already happens.',
    where: ['Multisource', 'Configure Experiment'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §7.1; frontend/src/utils/scientificGovernance.ts',
    caveat:
      'Validating a composition is not running one, and it is not cross-sensor statistical support. NOAA OISST v2.1 bias correction incorporates in-situ observations including ARGO, so ARGO–OISST agreement is not independent source validation.',
  },
  {
    id: 'multisource_evidence',
    formal: 'Multisource evidence',
    simpleLabel: 'Evidence from more than one instrument',
    simple:
      'Comparing what different instruments say about the same patch of ocean, to see whether they broadly agree.',
    research:
      'Cross-platform comparison (satellite vs ARGO vs mooring) requiring colocation, matching rules and an inferential design. OceanX currently reports only a descriptive ARGO-versus-OISST comparison; formal cross-sensor TOST is UNSUPPORTED.',
    why: 'The application shows one descriptive comparison, ARGO against OISST for January 2024. It shows no multisource trend or stability result.',
    example:
      'Genuine Jan 2024 pilot: ARGO minus NOAA mean bias +0.0704 °C over 294 matched pairs on 23 dates (descriptive only; not independent source validation).',
    where: ['Multisource', 'Interpretation', 'Reports'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §9; docs/SCIENTIFIC_VALIDATION.md §7',
    caveat:
      'Geographic colocation is not sensor fusion, and a descriptive bias is not a validated inter-sensor agreement.',
  },
  {
    id: 'representation_stability',
    formal: 'Representation stability',
    simpleLabel: 'Does the finding stay consistent?',
    simple:
      'Whether the warming estimate stays within the exploratory tolerance when the data are grouped differently.',
    research:
      'Equivalence of alternative representation trends to the baseline within the exploratory corridor PROT = ±0.010 °C/year (SDR-011), established by two one-sided tests at α = 0.05 and reported as STABLE only when both null hypotheses are rejected.',
    why: 'It is the project\'s central claim, so it needs a stated tolerance and a stated test rather than a visual impression.',
    where: ['Stability Analysis', 'Overview', 'Interpretation', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.3',
    caveat:
      'INCONCLUSIVE is not stability, and STABLE is equivalence within ±0.010 °C/year for this design - not proof of physical truth.',
  },
  {
    id: 'representation_sensitivity',
    formal: 'Representation sensitivity',
    simpleLabel: 'How much the answer moves when grouping changes',
    simple:
      'How much the trend estimate differs when the time step or the map-square size is changed.',
    research:
      'The magnitude of Δβ_k = β_k − β_0 across controlled representations, summarised per dimension and in total by the Representation Sensitivity Index.',
    why: 'The size of the difference is measured before any stability verdict is claimed.',
    example: 'Reference pilot: trend estimates span +0.07944 to +0.08182 °C/year, max |Δtrend| = 0.00130 °C/yr.',
    where: ['Representations', 'Attribution', 'Stability Analysis'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6-7; docs/RSI_SPECIFICATION.md',
  },
  {
    id: 'robustness',
    formal: 'Robustness',
    simpleLabel: 'Strength of the finding under change',
    simple:
      'Whether a conclusion survives reasonable changes to how the analysis is set up, and how much uncertainty remains.',
    research:
      'Invariance of a finding under a defined class of perturbations (here: controlled representation changes), together with explicit uncertainty accounting. It is a property of the evidence-under-design, not of the ocean itself.',
    why: 'Robustness is what makes a single analysis publishable rather than anecdotal.',
    where: ['Overview', 'Stability Analysis', 'Interpretation'],
    status: 'IMPLEMENTED',
    source: 'docs/RSI_SPECIFICATION.md §1',
    caveat: 'Robustness across representations does not imply calibration acceptance or scientific validation.',
  },
  {
    id: 'instability',
    formal: 'Instability',
    simpleLabel: 'The finding depends on the grouping choice',
    simple:
      'The estimate moves outside the agreed tolerance, so the conclusion cannot be carried across scales.',
    research:
      'A classification of UNSTABLE (|Δβ| ≥ PROT with a 95% CI excluding zero) or SEVERE INSTABILITY / reversal at the RSI level. It is a statement about representation dependence, not about instrument failure.',
    why: 'Detecting instability is as valuable as detecting stability; both are legitimate research outcomes.',
    where: ['Stability Analysis', 'Interpretation', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.3; docs/RSI_SPECIFICATION.md §3',
  },
  {
    id: 'attribution',
    formal: 'Attribution (share of observed differences)',
    simpleLabel: 'Which change went with the larger difference?',
    simple:
      'A comparison of how much the estimate differed when the time grouping changed and when the area grouping changed.',
    research:
      'One-factor-at-a-time decomposition into temporal impact I_temporal and spatial impact I_spatial with relative shares W_d. It is descriptive sensitivity accounting, not causal inference or variance decomposition from a fitted model.',
    why: 'It shows where the larger differences were observed, and it bounds how the finding may be described.',
    example: 'Reference pilot: mean difference 0.001188 °C/year for time grouping and 0.000022 °C/year for area grouping. Both are below the ±0.010 °C/year margin, so a percentage split is not meaningful.',
    where: ['Attribution', 'Interpretation', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §7',
    caveat: 'Attribution is not causal. It cannot show that temporal aggregation physically causes a change in the ocean.',
  },
  {
    id: 'investigation_replay',
    formal: 'Investigation replay / replay verification',
    simpleLabel: 'Re-running the analysis to check it repeats',
    simple:
      'Running the same stored analysis again and confirming that the numbers come out the same as before.',
    research:
      'Independent re-execution of a persisted investigation and numerical comparison of outputs against the stored results within a stated tolerance (< 1e-12 target). It verifies reproducibility, not correctness.',
    why: 'Reproducibility is a prerequisite for anyone - including the author - to trust the reported numbers.',
    where: ['Provenance', 'Execution Monitor'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md; ProvenanceView replay ledger',
    caveat: 'Replay verification establishes reproducibility of persisted records. It is not scientific acceptance or empirical validation.',
  },
  {
    id: 'provenance',
    formal: 'Provenance',
    simpleLabel: 'Where the evidence came from',
    simple:
      'The record of which data, code and settings produced a result, so the result can be traced and repeated.',
    research:
      'Cryptographically linked lineage: input dataset identity, transformation chain, engine and method version, parameters, seeds, artifacts and their digests, plus replay verification status.',
    why: 'Without provenance a number is unverifiable, which is unacceptable for a scientific claim.',
    where: ['Provenance', 'Reports', 'Interpretation'],
    status: 'IMPLEMENTED',
    source: 'ProvenanceView manifest inspector; docs/SCIENTIFIC_VALIDATION.md',
  },
  {
    id: 'experiment',
    formal: 'Experiment',
    simpleLabel: 'One analysis run',
    simple:
      'A single configured run: chosen data, chosen representations, chosen settings, and the results produced from them.',
    research:
      'A persisted execution record containing configuration, lifecycle state, per-representation estimates, comparisons, RSI, artifacts and provenance, scoped to one tenant.',
    why: 'Experiments are the unit of evidence and the unit of audit.',
    where: ['Overview', 'Experiments', 'Configure Experiment', 'Execution Monitor'],
    status: 'IMPLEMENTED',
    source: 'oceanx API experiment lifecycle; ExperimentsHistoryView',
  },
  {
    id: 'controlled_investigation',
    formal: 'Controlled investigation',
    simpleLabel: 'A structured study with registered evidence',
    simple:
      'A planned study that records exactly which evidence configurations were used and stores its profile of results.',
    research:
      'A persisted investigation entity with registered evidence configurations, a frozen analysis profile and replay support. In the current release the schema exists but no evidence configurations are registered, so end-to-end creation remains unverified.',
    why: 'It is the mechanism that would make cross-study comparison possible.',
    where: ['Research Workbench'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'schema v7 investigation tables; docs/DATABASE_STRUCTURE.md',
    caveat:
      'Creation is NOT VERIFIED (0 registered evidence configurations). No fabricated evidence is displayed to fill the gap.',
  },
  {
    id: 'scientific_finding',
    formal: 'Scientific finding',
    simpleLabel: 'What the evidence supports',
    simple:
      'A statement the evidence actually justifies, no stronger and no weaker than the classification allows.',
    research:
      'A bounded claim tied to a classification, a design, a tolerance and a coverage condition. Findings are provisional while calibration is not accepted and no result is scientifically validated.',
    why: 'The project must never let a passing test or a plausible number become a scientific claim.',
    where: ['Interpretation', 'Reports', 'Overview'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'docs/SCIENTIFIC_VALIDATION.md; SCIENTIFIC_GOVERNANCE',
    caveat:
      'Overall status remains INCONCLUSIVE, calibration is CALIBRATION_ACCEPTED (1.500% ≤ 1.5% ceiling), and SCIENTIFICALLY_VALIDATED = 0.',
  },
  {
    id: 'evidence',
    formal: 'Evidence',
    simpleLabel: 'The data a claim rests on',
    simple:
      'The measurements, their processing and the recorded settings that together support (or fail to support) a statement.',
    research:
      'Observations plus transformation chain plus configuration plus execution integrity. A successful API response, a rendered chart or a passing software test is not evidence for a scientific claim.',
    why: 'Distinguishing evidence from UI output prevents accidental overclaiming.',
    where: ['Overview', 'Provenance', 'Multisource', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/validation/OCEANX_CLAIM_EVIDENCE_REGISTER.md',
  },
];
