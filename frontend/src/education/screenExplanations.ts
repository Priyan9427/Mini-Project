import type { ActiveTab } from '../components/Navigation';
import { GLOSSARY, type GlossaryEntry } from './glossary';

/**
 * Screen-by-screen explanation contract.
 *
 * One record per navigable tab. This is the canonical source behind
 * `ScreenGuide`, and it mirrors `docs/education/OCEANX_SCREEN_EXPLANATION_MAP.md`.
 * Every claim here is grounded in the implemented view named in `source`, not in
 * the original proposal. Where the implementation cannot support a statement,
 * the entry says so instead of inventing one.
 */

export interface ScreenValueExplanation {
  label: string;
  meaning: string;
}

export interface ScreenExplanation {
  id: ActiveTab;
  /** Simple View page-level title. */
  title: string;
  /** Formal title used in Research View. */
  researchTitle: string;
  /** Workflow steps this screen covers; empty for workspace tools. */
  steps: number[];
  /** 1. What am I looking at? */
  what: string;
  /** 2. Why does this screen exist? */
  why: string;
  /** 3. What should I do here? */
  doThis: string;
  /** 4. What do the displayed values mean? */
  values: ScreenValueExplanation[];
  /** 5. What should I understand before moving on? */
  takeaway: string;
  /** 6. What does this screen NOT establish? */
  notEstablished: string[];
  /** 7. Research View details. */
  research: string[];
  /** Glossary terms surfaced as TermHelp on this screen. */
  terms: string[];
  /** Next action in the workflow. */
  next: { label: string; step?: number; tab?: ActiveTab };
  /** Implementation reference for the description itself. */
  source: string;
}

export const SCREEN_EXPLANATIONS: readonly ScreenExplanation[] = [
  {
    id: 'dashboard',
    title: 'Overview: the question and the study area',
    researchTitle: 'Project Framing, Research Question & Study Domain',
    steps: [1, 2],
    what:
      'This page states the question the whole project asks, and pins down exactly which patch of ocean and which time period the answer applies to.',
    why:
      'A stability claim only means something relative to a fixed question, area and period. This screen fixes all three before any number appears.',
    doThis:
      'Read the question and the study box first. Then look at the workspace summary to see whether any experiment exists yet. If none does, nothing further on the page is a result.',
    values: [
      {
        label: 'Study domain',
        meaning:
          'The latitude/longitude box being studied: 5.0-15.0°N, 80.0-90.0°E, with 1,517 of 1,600 grid cells admitted as ocean after land masking.',
      },
      {
        label: 'Reference period',
        meaning:
          'The documented 5-year pilot window (2021-01-01 to 2025-12-31, 1,826 days). Labelled as reference unless a live experiment supplies its own window.',
      },
      {
        label: 'Representation Stability Index (RSI)',
        meaning:
          'A 0-1 score for how well the finding survives regrouping. Only meaningful with its source label: reported provisional RSI, persisted investigation, recomputed profile, or recomputed from this experiment.',
      },
      {
        label: 'Scientific status chips',
        meaning:
          'INCONCLUSIVE, CALIBRATION_ACCEPTED and SCIENTIFICALLY_VALIDATED = 0 describe the project as a whole, not this screen.',
      },
    ],
    takeaway:
      'OceanX is testing whether a warming estimate depends on how the data are grouped. It is not trying to prove that the ocean is warming, and it has not validated its own method.',
    notEstablished: [
      'The research question is not a hypothesis test result; nothing on this page is evidence.',
      'Reference-guide values describe the documented pilot, not the experiment you have selected.',
      'An RSI of any value does not establish calibration acceptance or scientific validation.',
    ],
    research: [
      'Domain: 40 x 40 cells at 0.25°, 1,517 admitted ocean cells, effective ocean area 1,152,651.66 km² (docs/SCIENTIFIC_METHODOLOGY.md §1).',
      'Reported provisional RSI 0.5995581764290283 is the mean of the four specified scores (SDR-010). The earlier value 0.5959143907173985 has no traceable origin and is withdrawn.',
      'Calibration gate: CALIBRATION_ACCEPTED (unconditional type-I rate 1.500% ≤ 1.5% ceiling); SCIENTIFICALLY_VALIDATED = 0.',
    ],
    terms: [
      'research_question',
      'study_domain',
      'rsi',
      'rsi_source',
      'reference_guide',
      'live_result',
      'calibration',
      'inconclusive',
    ],
    next: { label: 'Check the data archive next', step: 3 },
    source: 'DashboardView; demonstrationStages.ts steps 1-2',
  },
  {
    id: 'dataset',
    title: 'Dataset Explorer: what data we have',
    researchTitle: 'Physical Production NetCDF Archive & Coverage Inspection',
    steps: [3],
    what:
      'A file-by-file view of the archived daily satellite files that feed the study, including checksum verification and the geographic area they cover.',
    why:
      'Before trusting any trend, the project must show that the files are the expected ones, unmodified, and that they actually cover the study area.',
    doThis:
      'Confirm the file count and checksum status, then look at variable names and grid coverage. If the archive is empty or unverifiable, stop: later screens cannot supply real results.',
    values: [
      {
        label: 'Cache files / missing count',
        meaning:
          'How many daily NetCDF files are present versus expected. Zero missing means the documented reference archive is complete.',
      },
      {
        label: 'SHA-256 checksum status',
        meaning:
          'A fingerprint match between each file and the cache manifest. It proves file identity, not scientific correctness.',
      },
      {
        label: 'Grid coverage',
        meaning:
          'Which 0.25° cells have valid ocean values after the land-sea mask, and which are land or empty.',
      },
      { label: 'Variables and units', meaning: 'The physical quantity (bulk SST in °C) and coordinate variables in the NetCDF files.' },
    ],
    takeaway:
      'Dataset verification is a prerequisite, not a result. A complete archive tells you the inputs are the expected ones; it says nothing about whether the analysis is scientifically valid.',
    notEstablished: [
      'A verified file is not a completed analysis, and file presence is not empirical ingestion into an experiment.',
      'Checksums prove identity, not scientific accuracy of the underlying product.',
      'Coverage maps describe availability, not the quality of any individual observation.',
    ],
    research: [
      'Cache integrity is verified against data/cache/cache_manifest.json by SHA-256 per file.',
      'Grid: 40 x 40 cells at 0.25°, cell centres from 5.125°N/80.125°E; 1,517 ocean cells after the NOAA lsmask >= 0.50 rule.',
      'Missing values stay NaN throughout; no zero filling is performed at ingest or aggregation.',
    ],
    terms: [
      'historical_dataset',
      'ocean_observation',
      'spatial_coverage',
      'temporal_coverage',
      'dataset_catalog',
      'ingested_records',
      'sampling',
    ],
    next: { label: 'Define the baseline and alternative representations', step: 4 },
    source: 'DatasetExplorerView; demonstrationStages.ts step 3',
  },
  {
    id: 'representations',
    title: 'Representations: the same data, grouped five ways',
    researchTitle: 'Baseline, Controlled Alternatives & Re-estimation Matrix',
    steps: [4, 5, 6],
    what:
      'Five versions of the same satellite record, differing only in time step or map-square size, each with its own warming estimate.',
    why:
      'This is the comparison that makes the research question testable. Without alternative groupings there would be nothing for a stability claim to be stable across.',
    doThis:
      'Start with the baseline row, then compare each alternative. Look at the trend and its uncertainty, not just the trend. Use the step banner to move between steps 4, 5 and 6 on this same screen.',
    values: [
      {
        label: 'Trend (°C/year)',
        meaning:
          'The fitted linear warming rate from the annual-harmonic model. Positive means warming. Reference pilot (Model A, annual cycle): +0.08074 °C/year (HAC p=0.0015 at 8-day bandwidth; p=0.0637 at 30-day bandwidth). Alternative semiannual correction: +0.0575 °C/year; HAC significance is lag-sensitive. Overall system finding is INCONCLUSIVE — TOST tests are power-limited for cross-cadence comparisons.',
      },
      {
        label: 'HAC standard error',
        meaning:
          'Uncertainty of the trend estimate after allowing for day-to-day carry-over. A smaller number means a more precise estimate, not a truer one.',
      },
      {
        label: 'p value',
        meaning:
          'How unusual the estimated trend would be if there were no trend. It is not the probability that the finding is correct. The pilot value of 0.0015 holds only at the default 8-day HAC bandwidth; it is 0.0637 at 30 days. Do not quote it as evidence of warming.',
      },
      {
        label: 'N / sample count',
        meaning:
          'Number of valid time steps in that representation: about 1,826 daily, 262 weekly, 60 monthly for the reference period.',
      },
      {
        label: 'Δtrend',
        meaning:
          'Difference between an alternative and the baseline, in °C/year. This is the quantity the stability test actually evaluates.',
      },
      {
        label: 'Representation status',
        meaning:
          'Whether that representation was configured, executed and completed. A configured row is not evidence.',
      },
    ],
    takeaway:
      'If all five estimates cluster within the ±0.010 °C/year tolerance, the finding is scale-robust for this design. The reference pilot spans +0.07944 to +0.08182 °C/year, a maximum difference of 0.00130 °C/year.',
    notEstablished: [
      'Five standard representations, eight configured defaults and the set actually executed are different counts and must not be mixed.',
      'Agreement across representations does not establish that the trend is physically correct or that the method is calibrated.',
      'A single representation cannot be stable on its own; stability is a relation between baseline and alternatives.',
    ],
    research: [
      'REP_0 daily 0.25°; REP_1 ISO weekly (>= 4 valid days); REP_2 calendar month (>= 15 valid days); REP_3 0.50° and REP_4 1.00° by area-weighted 2x2 and 4x4 block averaging with a 50% valid-area rule.',
      'Model: y(t) = β0 + β1t + β2cos(ωt) + β3sin(ωt) + ε(t) via reduced QR; κ(X) > 1e12 or rank < 4 is rejected.',
      'HAC covariance: Newey-West with Bartlett kernel; daily bandwidth m = 8 at N = 1,826.',
    ],
    terms: [
      'baseline',
      'representation',
      'alternative_representation',
      'spatial_resolution',
      'temporal_resolution',
      'harmonic_regression',
      'hac_standard_error',
      'configured_representation',
      'executed_representation',
      'reference_guide',
    ],
    next: { label: 'Test whether the differences are practically equivalent', step: 7 },
    source: 'RepresentationsView; demonstrationStages.ts steps 4-6',
  },
  {
    id: 'stability',
    title: 'Stability Analysis: is each difference small enough?',
    researchTitle: 'TOST Equivalence Testing & Representation Stability Index',
    steps: [7],
    what:
      'For each alternative representation, a verdict on whether its trend is practically equivalent to the baseline, plus the overall RSI score.',
    why:
      'This is where the project answers its question. It is also where an honest "not enough evidence" must be allowed to stand.',
    doThis:
      'Read the verdicts row by row, then the six-category accounting, then the RSI with its source label. Do not read INCONCLUSIVE as a pass or a failure.',
    values: [
      {
        label: 'Δβ and its standard error',
        meaning:
          'The trend difference and the uncertainty used to test it. Same-cadence comparisons use a paired standard error; cross-cadence comparisons use an independent one.',
      },
      {
        label: '90% confidence interval',
        meaning:
          'The plausible range for Δβ. For STABLE it must sit entirely inside ±0.010 °C/year.',
      },
      {
        label: 'p_TOST',
        meaning:
          'The larger of the two one-sided p-values. Below 0.05 means both equivalence hypotheses were rejected.',
      },
      {
        label: 'STABLE / UNSTABLE / INCONCLUSIVE / DIRECTIONAL_REVERSAL',
        meaning:
          'Mutually exclusive verdicts evaluated in that fixed precedence. INCONCLUSIVE means neither equivalence nor a significant breach was demonstrated.',
      },
      {
        label: 'UNSUPPORTED / MISSING_OR_INELIGIBLE',
        meaning:
          'Categories kept separate from scientific findings. They are not counted as stable, unstable or inconclusive.',
      },
      {
        label: 'RSI and source label',
        meaning:
          'The 0-1 summary score, always tagged with which RSI identity it is. The reported provisional value is 0.5995581764290283.',
      },
    ],
    takeaway:
      'In the reference pilot the two spatial coarsenings are STABLE. The weekly and monthly comparisons are INCONCLUSIVE because equivalence at this margin is not testable with five years of data. There are zero directional reversals. Overall scientific status is still INCONCLUSIVE.',
    notEstablished: [
      'INCONCLUSIVE is not stability, not instability, not "no change", and not a failed execution.',
      'A STABLE verdict is equivalence within ±0.010 °C/year for this design, not proof of physical truth.',
      'Depth regime statistical inference is UNSUPPORTED: surface results never establish subsurface stability.',
      'RSI is not a probability of correctness nor a measure of sensor accuracy.',
    ],
    research: [
      'Decision precedence: INVALID → DIRECTIONAL_REVERSAL → STABLE → UNSTABLE → INCONCLUSIVE (docs/SCIENTIFIC_METHODOLOGY.md §6.3).',
      'TOST: H01 Δβ ≤ −PROT, H02 Δβ ≥ +PROT; equivalence when max(p1,p2) < 0.05, i.e. the 90% CI inside ±0.010 °C/yr.',
      'S_k brackets: STABLE (0.60,1.00], INCONCLUSIVE [0.20,0.50], UNSTABLE (0.00,0.20], reversal 0.00; coverage C = K_valid/4; reversal cap min(0.30, RSI_adj).',
    ],
    terms: [
      'tost',
      'equivalence_margin',
      'confidence_interval',
      'statistical_significance',
      'stability_classification',
      'inconclusive',
      'directional_reversal',
      'unsupported_dimension',
      'rsi',
      'rsi_source',
      'calibration',
    ],
    next: { label: 'See the observed differences by dimension', step: 8 },
    source: 'StabilityAnalysisView; demonstrationStages.ts step 7',
  },
  {
    id: 'attribution',
    title: 'Attribution: share of observed differences',
    researchTitle: 'Representation Sensitivity Index & Share of Observed Differences',
    steps: [8, 9],
    what:
      'A comparison of how much the estimate differed when the time step changed and when the map-square size changed.',
    why:
      'It shows where the larger differences were observed. That is useful for reporting caveats and for deciding what to investigate next.',
    doThis:
      'Read the two impact values and their shares. Note that the decomposition is descriptive and one factor at a time.',
    values: [
      {
        label: 'I_temporal / I_spatial',
        meaning:
          'Mean absolute trend difference observed for the temporal (REP_1, REP_2) and spatial (REP_3, REP_4) alternatives, in °C/year. Reference pilot: 0.001188 and 0.000022, both below the ±0.010 margin.',
      },
      {
        label: 'W_d (relative share)',
        meaning:
          'Each value divided by their sum: a share of observed differences. It is not meaningful when the differences are below the ±0.010 °C/year margin, as in the reference pilot.',
      },
      {
        label: 'Per-representation score S_k',
        meaning:
          'The 0-1 score each alternative contributes to the RSI, determined by its classification and discrepancy ratio.',
      },
      {
        label: 'RSI and source label',
        meaning:
          'The same index shown on Stability Analysis, with the same requirement to state which RSI identity it is.',
      },
    ],
    takeaway:
      'In the reference pilot both differences are below the ±0.010 °C/year margin, so the split between them supports no conclusion about which choice matters more.',
    notEstablished: [
      'This is not causal attribution: it cannot show that temporal aggregation physically causes anything.',
      'It is not a variance decomposition from a fitted model, and the shares are not probabilities.',
      'It does not test whether the differences are larger than chance, and it does not say why they occur.',
    ],
    research: [
      'I_temporal = mean(|Δβ_REP_1|, |Δβ_REP_2|); I_spatial = mean(|Δβ_REP_3|, |Δβ_REP_4|); W_d = I_d / (I_temporal + I_spatial).',
      'RSI Option A defines sub-indices only for temporal_resolution, spatial_resolution and sampling_density; other dimensions feed the overall mean without a sub-index.',
      'Legacy ambiguous buckets "spatial" and "temporal" are never silently mapped onto a resolution axis.',
    ],
    terms: [
      'attribution',
      'representation_sensitivity',
      'rsi',
      'rsi_source',
      'practical_significance',
      'sampling_density',
      'directional_reversal',
    ],
    next: { label: 'Bring in other instruments', step: 10 },
    source: 'AttributionView; demonstrationStages.ts steps 8-9',
  },
  {
    id: 'sources',
    title: 'Multisource: what other instruments say',
    researchTitle: 'In-Situ Source Inventory & Descriptive ARGO-OISST Colocation (January 2024)',
    steps: [10, 11],
    what:
      'The list of datasets available to this tenant, plus a descriptive comparison between satellite and in-situ measurements at matching places and dates.',
    why:
      'It shows what in-situ data exist and how ARGO and OISST differed in January 2024. That comparison is descriptive, and OISST already uses ARGO data, so it cannot confirm the trend.',
    doThis:
      'Separate the two ideas: what the catalogue lists, and what was actually compared. Only the second can support a statement about agreement.',
    values: [
      {
        label: 'Catalogue entries',
        meaning:
          'Datasets the system knows about for this tenant, with metadata and access state. Availability is not ingestion.',
      },
      {
        label: 'ARGO profiles / QC levels',
        meaning:
          'Counts of quality-accepted profiles and depth levels. Reference pilot: 57 profiles, 8,152 accepted levels.',
      },
      {
        label: 'Mean bias (ARGO − NOAA)',
        meaning:
          'Average difference between in-situ and satellite values at colocated points. Genuine Jan 2024 pilot: +0.0704 °C over 294 pairs on 23 dates (descriptive; not independent source validation).',
      },
      {
        label: 'UNSUPPORTED markers',
        meaning:
          'Cross-sensor TOST and depth-stability inference are explicitly unsupported, not merely uncomputed.',
      },
    ],
    takeaway:
      'The project can describe how satellite and float values differ in this pilot and reports descriptive in-situ depth slices, but it must say plainly that no formal cross-sensor equivalence test and no depth-stability statistical inference have been completed.',
    notEstablished: [
      'Catalogue availability is not ingestion; a listed dataset may have no empirical records.',
      'Geographic colocation is not sensor fusion, and composition validation is not cross-sensor statistical integration.',
      'ARGO 0-5 m temperature is not identical to OISST foundation SST.',
      'A descriptive bias is not a validated agreement, and depth stability statistical inference remains UNSUPPORTED.',
      'NOAA OISST v2.1 bias correction incorporates in-situ observations including ARGO; ARGO–OISST agreement is not independent source validation.',
    ],
    research: [
      'Cross-source comparison shown in this application: descriptive ARGO surface (0-5 m) vs NOAA OISST for January 2024 (docs/SCIENTIFIC_VALIDATION.md §7, docs/SCIENTIFIC_METHODOLOGY.md §9).',
      'Party-to-grid nearest-cell matching; no TOST, no RSI and no stability classification is reported from multisource data.',
      'In the capability matrix `depth_regime` is PARTIALLY_IMPLEMENTED (genuine ingestion, QC and descriptive slices run) and `source_composition` is PARTIALLY_IMPLEMENTED (independence checks, feasibility assessments, and API routes operational; no comparison executes end-to-end). Cross-sensor and cross-depth statistical inference remains UNSUPPORTED.',
    ],
    terms: [
      'multisource_evidence',
      'argo_float',
      'marine_sensor',
      'dataset_catalog',
      'ingested_records',
      'source_composition',
      'schema_only_capability',
      'subsurface_temperature',
    ],
    next: { label: 'Read the synthesis of everything so far', step: 12 },
    source: 'MultisourceView; demonstrationStages.ts steps 10-11',
  },
  {
    id: 'interpretation',
    title: 'Interpretation: putting the evidence together',
    researchTitle: 'In-Depth Researcher Interpretation (Sections A-H)',
    steps: [12],
    what:
      'A structured synthesis of the selected experiment: what the trend is, how stable it is, which of cadence, grid and sampling shows the largest observed difference, what is unsupported, and how it reproduces.',
    why:
      'Individual screens show pieces. This one states what may be concluded when the pieces are read together, and what may not.',
    doThis:
      'Read the stability and RSI sections first, then the limitations, then provenance. Treat anything marked reference as background rather than a result.',
    values: [
      {
        label: 'Persisted trend and interval',
        meaning:
          'The baseline estimate and its uncertainty for the selected experiment, read from stored results.',
      },
      {
        label: 'Stability verdicts',
        meaning:
          'The same four-way classification as Stability Analysis, including INCONCLUSIVE where equivalence was not demonstrated.',
      },
      {
        label: 'RSI and source',
        meaning:
          'The overall score with its source identity: experiment-derived, investigation-persisted, recomputed profile, or the reported provisional RSI.',
      },
      {
        label: 'Limitations and unsupported items',
        meaning:
          'Depth, cross-sensor inference and multisource composition are listed as unsupported rather than omitted.',
      },
      {
        label: 'Replay status',
        meaning:
          'Whether the persisted records reproduce numerically within the stated tolerance.',
      },
    ],
    takeaway:
      'The synthesis must sound exactly as strong as the evidence: a stable result within a tolerance, alongside an overall INCONCLUSIVE status and an unaccepted calibration.',
    notEstablished: [
      'Writing a synthesis does not upgrade evidence; a summarised INCONCLUSIVE stays INCONCLUSIVE.',
      'Reference-guide text quoted here is background, not a result of the selected experiment.',
      'Provenance and replay status establish reproducibility, not correctness or validation.',
    ],
    research: [
      'Sections A-H are bound to the active experiment results, TOST intervals, attribution output, multisource accounting and replay ledger.',
      'Reference and live values are labelled separately; absence of a live value is reported as unavailable.',
      'Governance values surface unchanged: INCONCLUSIVE, CALIBRATION_ACCEPTED, SCIENTIFICALLY_VALIDATED = 0.',
    ],
    terms: [
      'scientific_finding',
      'evidence',
      'inconclusive',
      'rsi',
      'rsi_source',
      'calibration',
      'report',
      'live_result',
    ],
    next: { label: 'Audit where the evidence came from', step: 13 },
    source: 'InterpretationView; demonstrationStages.ts step 12',
  },
  {
    id: 'provenance',
    title: 'Provenance: proving the result can be repeated',
    researchTitle: 'Cryptographic Provenance Audit & Replay Verification',
    steps: [13],
    what:
      'The recorded lineage of the selected experiment - inputs, configuration, artifacts and digests - plus a replay that re-runs it and compares the numbers.',
    why:
      'A result nobody can reproduce is not evidence. This screen closes that loop.',
    doThis:
      'Check the manifest digest and artifact list, then run or inspect replay verification and read its status and tolerance.',
    values: [
      {
        label: 'Manifest hash / artifact digests',
        meaning:
          'Content fingerprints of the configuration and outputs. They show identity and integrity, not scientific meaning.',
      },
      {
        label: 'Replay status and tolerance',
        meaning:
          'Whether re-execution reproduced the stored numbers, compared against the < 1e-12 target.',
      },
      {
        label: 'Engine and method version',
        meaning:
          'The exact code path and method identifiers used, so a replay uses the same rules.',
      },
      { label: 'Seeds', meaning: 'Fixed random seeds (42 with PCG64) that make resampling reproducible.' },
    ],
    takeaway:
      'Reproducibility is demonstrated when replay matches within tolerance. That is a software and integrity property, and it is deliberately not presented as scientific validation.',
    notEstablished: [
      'Replay verification is not scientific acceptance and not empirical validation.',
      'A matching digest does not show that the method or the data are correct.',
      'Provenance covers this experiment; it does not extend to results from other datasets.',
    ],
    research: [
      'Replay re-executes the persisted investigation and compares outputs numerically against stored results.',
      'Artifacts are registered per result with SHA-256; the manifest inspector exposes the raw JSON.',
      'Fixed configuration: PCG64, seed 42, sampling with replace = False.',
    ],
    terms: ['provenance', 'investigation_replay', 'random_seed', 'pcg64', 'export', 'evidence'],
    next: { label: 'Review or export the report', tab: 'reports' },
    source: 'ProvenanceView; demonstrationStages.ts step 13',
  },
  {
    id: 'experiments',
    title: 'Experiments: every run you have made',
    researchTitle: 'Experiment History & Cross-Run Comparison',
    steps: [],
    what:
      'A list of stored experiment runs with their lifecycle state, and a side-by-side comparison of selected runs.',
    why:
      'Scientific work needs an audit trail of what was run, when, with which configuration, and what came out.',
    doThis:
      'Pick a completed run to inspect. Ignore failed runs as evidence, and open one only to diagnose why it stopped.',
    values: [
      {
        label: 'Lifecycle state',
        meaning:
          'Queued, running, completed or failed. This is operational status, not a scientific verdict.',
      },
      {
        label: 'Persisted RSI',
        meaning:
          'The score stored with that run, labelled as a persisted or recomputed value rather than the canonical governance RSI.',
      },
      {
        label: 'Comparison panel',
        meaning:
          'Differences between two runs, useful for checking whether a configuration change altered the result.',
      },
    ],
    takeaway:
      'History is a lifecycle record. It lets you audit your own work and confirm which runs may be used as evidence.',
    notEstablished: [
      'A completed run is not a validated result; execution success is not scientific success.',
      'A persisted RSI is not the canonical governance RSI and does not imply calibration acceptance.',
      'Failed runs are excluded from evidence; they are not inconclusive findings.',
    ],
    research: [
      'Records are tenant-scoped; cross-tenant access returns 404 rather than an empty list.',
      'Failed and ineligible executions are excluded from alternative counts and stability evidence.',
    ],
    terms: [
      'experiment',
      'completed_comparison',
      'failed_execution',
      'executed_representation',
      'rsi_source',
      'live_result',
    ],
    next: { label: 'Configure a new controlled experiment', tab: 'configure' },
    source: 'ExperimentsHistoryView',
  },
  {
    id: 'configure',
    title: 'Configure Experiment: setting up a run',
    researchTitle: 'Controlled Representation Experiment Specification',
    steps: [],
    what:
      'The form where you choose the study area, time period and which representations to run, and where the engine states what it can actually execute.',
    why:
      'Every result inherits the configuration that produced it, so the choices must be explicit and reviewable.',
    doThis:
      'Keep the defaults unless you have a reason to change them. Read the capability disclosure before assuming a visible control is executed.',
    values: [
      {
        label: 'Domain and period',
        meaning:
          'The latitude/longitude box and date range. Changing either changes the question, not just the settings.',
      },
      {
        label: 'Equivalence margin (PROT)',
        meaning:
          'The tolerance in °C/year that later decides STABLE versus UNSTABLE. It is exploratory: no derivation supports its size (SDR-011).',
      },
      {
        label: 'Bootstrap replications, seed, generator',
        meaning:
          '200 replications, seed 42, PCG64, sampling without replacement - the reproducibility settings for resampling.',
      },
      {
        label: 'Capability chips',
        meaning:
          'Canonical execution capability per dimension: fully executable, partial, unsupported or schema-only.',
      },
    ],
    takeaway:
      'A configured experiment is a plan. Nothing on this screen is evidence until an execution completes and its comparison is evaluated.',
    notEstablished: [
      'Visible configuration controls do not establish execution capability.',
      'Method B (paired moving block bootstrap) is permitted only when all seven applicability clauses hold; Method A remains the production default.',
      'Saving a configuration does not create a scientific finding or register evidence.',
    ],
    research: [
      'Defaults: PROT ±0.010 °C/yr, 200 bootstrap replications, 4,999 sieve bootstraps, min 30 observations, diagnostic α = 0.01, seed 42, PCG64, replace = False.',
      'Method B requires: identical source provenance, identical daily observations, deterministic linear temporal aggregation only, zero independent sensor noise, sufficient calendar overlap, compatible missing-data rules, valid bootstrap support.',
      'In the capability matrix depth regime is PARTIALLY_IMPLEMENTED (descriptive slices only) and source composition is PARTIALLY_IMPLEMENTED (independence checks and feasibility API operational; no end-to-end comparison runs); cross-depth and cross-sensor statistical inference remains UNSUPPORTED.',
    ],
    terms: [
      'execution_capability',
      'equivalence_margin',
      'bootstrap_replications',
      'random_seed',
      'moving_block_bootstrap',
      'unsupported_dimension',
      'schema_only_capability',
      'temporal_window',
      'sampling_without_replacement',
    ],
    next: { label: 'Watch the run in the Execution Monitor', tab: 'monitor' },
    source: 'ConfigureExperimentView; views/experimentConfig.ts; SAMPLING_DEFAULTS',
  },
  {
    id: 'monitor',
    title: 'Execution Monitor: watching a run',
    researchTitle: 'Experiment Lifecycle & Per-Representation Execution Telemetry',
    steps: [],
    what:
      'Live status for the selected experiment: overall lifecycle state, per-representation progress, and any recorded errors.',
    why:
      'Long runs need observable state, and failures need a reason that is not confused with a scientific result.',
    doThis:
      'Wait for a terminal state. If a representation failed, read the error and fix the input or configuration; do not read the failure as a finding.',
    values: [
      {
        label: 'Lifecycle state',
        meaning: 'Current stage of the run. Terminal states are completed or failed.',
      },
      {
        label: 'Per-representation status',
        meaning:
          'Which representations are pending, running, completed, failed or ineligible, with counts.',
      },
      {
        label: 'Error detail',
        meaning:
          'The engine reason, such as too few valid observations for HAC inference (minimum 4).',
      },
      {
        label: 'Diagnostic outcomes',
        meaning:
          'Semiannual-misspecification results such as PASSED or an explicit INCONCLUSIVE_* status. These are non-gating.',
      },
    ],
    takeaway:
      'This screen answers "what is happening", not "what does it mean". Scientific meaning appears only after a completed comparison is evaluated.',
    notEstablished: [
      'Execution status is separate from scientific finding status.',
      'A failed representation is excluded from evidence, not counted as unstable or inconclusive.',
      'A diagnostic PASSED is absence of evidence of misspecification, not proof the model is exact.',
    ],
    research: [
      'Stability pipeline minimum 30 observations; HAC inference requires at least 4 valid observations.',
      'Sieve diagnostic: AR(p) with 0 ≤ p ≤ 6, 4,999 resamples, seed 42, burn-in 200, α = 0.01, non-gating.',
      'Fail-closed operating domain: insufficient span, support or stationarity yields an explicit INCONCLUSIVE_* status.',
    ],
    terms: [
      'failed_execution',
      'stability_classification',
      'minimum_observations',
      'sieve_bootstrap',
      'diagnostic_alpha',
      'experiment',
    ],
    next: { label: 'Inspect the produced results', step: 7 },
    source: 'ExecutionMonitorView',
  },
  {
    id: 'reports',
    title: 'Reports: the written record',
    researchTitle: 'Scientific Stability Report & Authenticated Export',
    steps: [],
    what:
      'A structured report of the selected experiment, and the controls to export it as a file.',
    why:
      'Reviewers, mentors and archives need one stable document rather than a set of screenshots.',
    doThis:
      'Generate the report for a completed experiment, check that reference and live values are labelled, then export if you need a durable copy.',
    values: [
      {
        label: 'Report sections',
        meaning:
          'Project and question, region and coverage, representations, stability, attribution, multisource, limitations, provenance and interpretation.',
      },
      {
        label: 'Reference vs live labels',
        meaning:
          'Each value states whether it is documented pilot background or computed for this experiment.',
      },
      {
        label: 'RSI source label',
        meaning:
          'The report preserves which RSI identity is being shown; the canonical value is never rounded.',
      },
      { label: 'Export format', meaning: 'The file type produced from the same persisted records as the screen.' },
    ],
    takeaway:
      'The report is a faithful presentation of the evidence, including its limitations. It is not a new analysis and not an endorsement.',
    notEstablished: [
      'A report does not convert provisional findings into validated science.',
      'An exported file is not more authoritative than the stored records it came from.',
      'Report completeness is not scientific validation.',
    ],
    research: [
      'Exports preserve reference/live distinctions and RSI source labels by construction.',
      'Downloads require tenant authentication and are produced server-side from persisted records.',
    ],
    terms: ['report', 'export', 'live_result', 'reference_guide', 'rsi_source', 'provenance'],
    next: { label: 'Return to the workflow or open a controlled investigation', tab: 'workbench' },
    source: 'ReportsView',
  },
  {
    id: 'workbench',
    title: 'Research Workbench: controlled investigations',
    researchTitle: 'Controlled Investigation Profile & Persisted Evidence Configuration',
    steps: [],
    what:
      'A workspace for structured studies that record which evidence configurations they used and store their own result profile.',
    why:
      'It is the intended path for comparing studies with a declared evidence basis, beyond one experiment at a time.',
    doThis:
      'Inspect an existing investigation profile if one is available. Do not expect to create one: no evidence configurations are registered in this release.',
    values: [
      {
        label: 'Investigation profile',
        meaning:
          'The stored result profile for the selected investigation, including its own RSI value.',
      },
      {
        label: 'Persisted investigation RSI',
        meaning:
          'A stored, investigation-specific score. It is not the canonical governance RSI and not a four-score mean.',
      },
      {
        label: 'Evidence configuration',
        meaning:
          'The registered description of permitted evidence. The table exists but is empty in the release database.',
      },
      {
        label: 'Replay status',
        meaning: 'Whether the investigation profile reproduces from its recorded evidence.',
      },
    ],
    takeaway:
      'Controlled investigations are partially implemented: the structure and profile display exist, but creation cannot be exercised because zero evidence configurations are registered. That fact is shown rather than hidden.',
    notEstablished: [
      'Investigation-specific persisted RSI values are not canonical governance values.',
      'A profile display does not establish scientific validation.',
      'No synthetic evidence configuration is presented as if it were real.',
    ],
    research: [
      'Schema v7 provides investigation, evidence-configuration and transformation tables; the evidence tables are empty in the release database.',
      'Creation end-to-end remains NOT VERIFIED; this is recorded in the Phase 5B migration report.',
      'Investigation RSI values always render with their own source label.',
    ],
    terms: [
      'controlled_investigation',
      'evidence_configuration',
      'current_investigation',
      'rsi',
      'rsi_source',
      'provenance',
    ],
    next: { label: 'Review the benchmark evaluation', tab: 'evaluation' },
    source: 'ResearchWorkbenchView; schema v7 investigation tables',
  },
  {
    id: 'evaluation',
    title: 'Evaluation: method checks against synthetic truth',
    researchTitle: 'Synthetic Benchmark Evaluation vs Empirical Telemetry',
    steps: [],
    what:
      'Results of controlled synthetic benchmarks, where the correct answer is known in advance, shown separately from real-data results.',
    why:
      'Software correctness and statistical behaviour can be tested against synthetic ground truth; that is how method defects are found.',
    doThis:
      'Read the separation notice first. Use these numbers to judge the method, never as evidence about the ocean.',
    values: [
      {
        label: 'Classification accuracy',
        meaning:
          'Share of synthetic scenarios whose stability class the method recovered. A method check, not a result.',
      },
      {
        label: 'Scenario counts',
        meaning: 'How many synthetic scenarios the benchmark ran.',
      },
      {
        label: 'Empirical telemetry',
        meaning:
          'Real-data measurements shown alongside for comparison, kept visually distinct from synthetic ground truth.',
      },
    ],
    takeaway:
      'Synthetic benchmarks test the software. They cannot validate a scientific conclusion about the Bay of Bengal.',
    notEstablished: [
      'Passing software tests does not establish scientific validation.',
      'Synthetic scenarios are not real observations and must never be presented as such.',
      'Benchmark accuracy says nothing about whether calibration is accepted.',
    ],
    research: [
      'The evaluation view carries an explicit evidence-separation banner between synthetic benchmarks and empirical telemetry.',
      'Calibration is CALIBRATION_ACCEPTED (1.500% ≤ 1.5% ceiling). Benchmark outcomes do not change this determination.',
    ],
    terms: ['evidence', 'scientific_finding', 'calibration', 'stability_classification'],
    next: { label: 'Return to the scientific workflow', step: 1 },
    source: 'EvaluationPlatformView',
  },
];

export const SCREEN_BY_ID: Record<ActiveTab, ScreenExplanation> = SCREEN_EXPLANATIONS.reduce(
  (acc, screen) => {
    acc[screen.id] = screen;
    return acc;
  },
  {} as Record<ActiveTab, ScreenExplanation>,
);

export function getScreenExplanation(id: ActiveTab): ScreenExplanation {
  return SCREEN_BY_ID[id];
}

/** Resolve the glossary entries referenced by a screen. */
export function screenTerms(id: ActiveTab): GlossaryEntry[] {
  return SCREEN_BY_ID[id].terms.map((term) => {
    const entry = GLOSSARY[term];
    if (!entry) {
      throw new Error(`Screen ${id} references unknown glossary term: ${term}`);
    }
    return entry;
  });
}
