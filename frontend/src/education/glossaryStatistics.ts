import type { GlossaryEntry } from './glossaryTypes';

/**
 * Category C - statistical concepts.
 *
 * Source basis: `docs/SCIENTIFIC_METHODOLOGY.md` §4-6 and §10,
 * `docs/RSI_SPECIFICATION.md`, and the frozen defaults in
 * `frontend/src/utils/scientificGovernance.ts` (SAMPLING_DEFAULTS).
 * Every parameter value quoted here is the value the implementation uses; none
 * is rounded or inferred.
 */
export const STATISTICS_TERMS: GlossaryEntry[] = [
  {
    id: 'equivalence_margin',
    formal: 'Equivalence margin (PROT)',
    simpleLabel: 'How much difference still counts as "the same"',
    simple:
      'The biggest change in the warming rate we are willing to call practically unimportant - here ±0.010 °C per year.',
    research:
      'An exploratory tolerance PROT = ±0.010 °C/year defining the equivalence corridor for Δβ_k. No derivation supports its size (SDR-011). It equals the GCOS threshold for the stability of a sea surface temperature record, which concerns data-record drift, not agreement between analyses. The 22 pilot comparisons get the same labels for any tolerance from 0.001 to 0.020 °C/year.',
    why:
      'Without a fixed margin, "stable" would just mean "the numbers look close", which is not a scientific statement.',
    example:
      'A trend of +0.08074 vs +0.08182 °C/year differs by 0.00108, well inside the ±0.010 corridor.',
    where: ['Stability Analysis', 'Configure Experiment', 'Interpretation', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.3; SAMPLING_DEFAULTS.protThreshold',
    caveat: 'The margin is a practical convention for this study, not a physical constant.',
  },
  {
    id: 'practical_significance',
    formal: 'Practical significance',
    simpleLabel: 'Does the difference matter in the real world?',
    simple:
      'Whether a difference is large enough to care about oceanographically, independent of whether it is statistically detectable.',
    research:
      'Relevance judged against a domain-defined tolerance (PROT) rather than against zero. OceanX treats practical breach and statistical detectability as separate conditions.',
    why: 'A tiny but precisely measured difference is statistically significant and practically irrelevant; the project needs both ideas.',
    where: ['Stability Analysis', 'Interpretation'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.3',
  },
  {
    id: 'statistical_significance',
    formal: 'Statistical significance (α = 0.05)',
    simpleLabel: 'Is the pattern unlikely to be chance?',
    simple:
      'A convention that a result counts as statistically detectable when the chance of seeing it by luck is below 5%.',
    research:
      'Rejection of a null hypothesis at the two-sided α = 0.05 level, expressed through TOST p-values and 90% confidence intervals for Δβ. It quantifies detectability under the model, not effect size or importance.',
    why: 'It keeps "we saw a difference" from being an impression.',
    where: ['Stability Analysis', 'Attribution', 'Interpretation'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.3',
    caveat: 'Statistical significance is not practical significance, and not evidence of physical truth.',
  },
  {
    id: 'tost',
    formal: 'TOST (two one-sided tests)',
    simpleLabel: 'The "is it close enough?" test',
    simple:
      'Two checks in opposite directions. If both pass, the estimate is inside the tolerance band and the result can be called equivalent.',
    research:
      'Schuirmann\'s two one-sided tests: H01: Δβ ≤ −PROT and H02: Δβ ≥ +PROT are rejected at α = 0.05; equivalence is declared when max(p1, p2) < 0.05, equivalently when the 90% CI for Δβ lies entirely within ±PROT.',
    why: 'It is the only defensible way to claim that two analyses agree, rather than merely failing to prove they differ.',
    example: 'p_TOST < 0.05 for both spatial coarsenings produced STABLE in the reference pilot.',
    where: ['Stability Analysis', 'Interpretation', 'Reports', 'Execution Monitor'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.3',
    caveat:
      'A non-significant TOST is INCONCLUSIVE, not proof of instability and not proof of stability.',
  },
  {
    id: 'confidence_interval',
    formal: 'Confidence interval (90% / 95%)',
    simpleLabel: 'The plausible range for the estimate',
    simple:
      'A range around the estimate that shows how uncertain it is. Wider range means less certainty.',
    research:
      'Interval estimates derived from the chosen standard error. TOST equivalence uses the 90% interval inside ±PROT; UNSTABLE requires the 95% interval to exclude zero. Intervals inherit every assumption of the SE choice.',
    why: 'Reporting a single number hides how much the data can actually pin it down.',
    where: ['Stability Analysis', 'Attribution', 'Interpretation', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.3; docs/RSI_SPECIFICATION.md §2.2',
  },
  {
    id: 'hac_standard_error',
    formal: 'HAC (Newey-West) standard error',
    simpleLabel: 'Uncertainty that accounts for day-to-day carry-over',
    simple:
      'A way of measuring uncertainty that allows for the fact that today\'s ocean temperature is related to yesterday\'s.',
    research:
      'Heteroskedasticity- and autocorrelation-consistent covariance with a Bartlett triangular kernel and a bandwidth rule per cadence (N ≈ 1,826 daily yields m = 8 lags). Ordinary OLS standard errors understate uncertainty in red-noise series.',
    why: 'Ignoring autocorrelation would make every result look more precise than it is.',
    where: ['Representations', 'Stability Analysis', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §5.1',
  },
  {
    id: 'harmonic_regression',
    formal: 'Annual-harmonic regression model',
    simpleLabel: 'Separating the long-term trend from the seasons',
    simple:
      'A model that fits a straight-line trend plus a yearly wave, so the seasonal cycle does not get mistaken for climate change.',
    research:
      'y(t) = β0 + β1 t + β2 cos(ωt) + β3 sin(ωt) + ε(t), solved by reduced QR (κ(X) > 1e12 or rank < 4 rejected). β1 is the reported trend in °C/year; amplitude and phase are derived from β2, β3.',
    why: 'The annual cycle in the Bay of Bengal is far larger than the trend; without it, the trend would be meaningless.',
    where: ['Representations', 'Stability Analysis', 'Attribution'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §4',
    caveat:
      'The model assumes one annual harmonic. Semiannual misspecification is screened by a separate diagnostic, which is non-gating.',
  },
  {
    id: 'bootstrap',
    formal: 'Bootstrap',
    simpleLabel: 'Repeated resampling to see how stable a number is',
    simple:
      'Re-running the analysis many times on resampled versions of the data to see how much the answer wobbles.',
    research:
      'Resampling-based uncertainty estimation. OceanX uses fixed-regressor residual resampling with a circular moving block scheme, preserving the harmonic design and the empirical missing-data mask.',
    why: 'It checks the analytic standard errors against an empirical alternative without assuming normality.',
    where: ['Stability Analysis', 'Execution Monitor', 'Provenance'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §5.3, §6.1',
  },
  {
    id: 'bootstrap_replications',
    formal: 'Bootstrap replications',
    simpleLabel: 'How many resampling rounds are run',
    simple: 'The number of times the analysis is repeated. More rounds give a steadier estimate of the wobble.',
    research:
      'The count of resampled replicates. OceanX uses 200 replications for the stability bootstrap and 4,999 for the null-imposed sieve diagnostic; both values are fixed defaults, not user-tuned in the reference run.',
    why: 'Too few replicates make the uncertainty estimate itself noisy.',
    where: ['Configure Experiment', 'Execution Monitor', 'Stability Analysis'],
    status: 'IMPLEMENTED',
    source: 'SAMPLING_DEFAULTS.bootstrapReplications = 200; sieveBootstraps = 4999',
  },
  {
    id: 'sampling_without_replacement',
    formal: 'Sampling without replacement',
    simpleLabel: 'Never using the same measurement twice',
    simple: 'Choosing each measurement at most once, so the resample is not biased by duplicates.',
    research:
      'Selection with replace = False over the observation index space. Alternatives share the underlying daily observations and therefore overlap; they are not independent samples.',
    why: 'Duplicating points would shrink apparent uncertainty artificially.',
    where: ['Configure Experiment', 'Stability Analysis'],
    status: 'IMPLEMENTED',
    source: 'SAMPLING_DEFAULTS.replacement = false',
  },
  {
    id: 'pcg64',
    formal: 'PCG64 generator',
    simpleLabel: 'The random-number engine',
    simple:
      'The algorithm that produces the pseudo-random numbers used for resampling. It is modern, fast and repeatable.',
    research:
      'PCG64 (NumPy BitGenerator) with a fixed seed, giving reproducibility across runs on the same platform. It is deterministic pseudo-randomness, not true randomness.',
    why: 'Reproducibility requires the random choices to be identical on replay.',
    where: ['Configure Experiment', 'Provenance'],
    status: 'IMPLEMENTED',
    source: 'SAMPLING_DEFAULTS.rng = "PCG64"',
  },
  {
    id: 'random_seed',
    formal: 'Random seed',
    simpleLabel: 'The starting number for the random generator',
    simple:
      'A fixed starting value that makes a random procedure repeat exactly the same way every time.',
    research:
      'The integer that initialises PCG64. OceanX fixes seeds (42 for both sampling and the sieve diagnostic) so that replays reproduce results bit-for-bit within tolerance.',
    why: 'Without a fixed seed, "reproducible" would be false even for the same data.',
    where: ['Configure Experiment', 'Provenance', 'Execution Monitor'],
    status: 'IMPLEMENTED',
    source: 'SAMPLING_DEFAULTS.samplingSeed / diagnosticSeed = 42',
  },
  {
    id: 'minimum_observations',
    formal: 'Minimum observations',
    simpleLabel: 'The smallest sample we will analyse',
    simple:
      'A floor on how few measurements are still enough to attempt the calculation. Below it, the system refuses instead of guessing.',
    research:
      'A hard eligibility threshold (30 for the stability pipeline; 4 valid observations for HAC inference in the engine guard). Below it the representation fails eligibility with an explicit reason.',
    why: 'Fitting a trend to a handful of points produces confident-looking nonsense.',
    where: ['Execution Monitor', 'Stability Analysis', 'Representations'],
    status: 'IMPLEMENTED',
    source: 'SAMPLING_DEFAULTS.minObservations = 30; engine HAC guard',
  },
  {
    id: 'diagnostic_alpha',
    formal: 'Diagnostic alpha (α = 0.01)',
    simpleLabel: 'The stricter bar for the extra check',
    simple:
      'A separate, stricter threshold used only by the seasonal-model check, so it rarely raises a false alarm.',
    research:
      'The significance level for the semiannual sieve-bootstrap diagnostic. POTENTIAL_MISSPECIFICATION_DETECTED is triggered strictly by p̂ < 0.01. It is a diagnostic, deliberately not identical to the α = 0.05 stability test.',
    why: 'A screening check that fires constantly would be ignored; a stricter level keeps it meaningful.',
    where: ['Execution Monitor', 'Stability Analysis'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §10.3; SAMPLING_DEFAULTS.diagnosticAlpha = 0.01',
    caveat: 'This diagnostic is non-gating: it never silently changes the production estimator or the reported classification.',
  },
  {
    id: 'sieve_bootstrap',
    formal: 'Null-imposed autoregressive sieve bootstrap',
    simpleLabel: 'The seasonal-model sanity check',
    simple:
      'A stricter test that asks whether the yearly-wave model might be missing a second seasonal pattern.',
    research:
      'A misspecification diagnostic: an AR(p), 0 ≤ p ≤ 6, fitted to augmented residuals, innovations resampled under the null conditional mean with a 200-step burn-in and 4,999 replicates, producing a spectral-gain studentized statistic and a Monte-Carlo p-value.',
    why: 'If the ocean has a semiannual cycle the annual-only model ignores, the trend estimate could be biased.',
    where: ['Execution Monitor', 'Stability Analysis'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §10',
    caveat:
      'PASSED means no strong evidence of semiannual misspecification was found - not proof that the model is exact.',
  },
  {
    id: 'moving_block_bootstrap',
    formal: 'Paired Moving Block Bootstrap (PMBB) / Method B',
    simpleLabel: 'Resampling whole time blocks together',
    simple:
      'Instead of resampling single days, resampling stretches of days so the natural day-to-day pattern is preserved in both versions being compared.',
    research:
      'Synchronised block resampling across contemporaneous calendar intervals, accounting for the covariance between two estimators built from the same ocean. It reduces the standard error of the difference by roughly 40-75% compared with independent summation.',
    why: 'Ignoring that both series come from the same water overstates uncertainty and hides real agreement.',
    where: ['Stability Analysis', 'Configure Experiment', 'Interpretation'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.1-6.2',
    caveat:
      'Method B is permitted only when all seven applicability clauses hold. Method A remains the production default and Method B is not scientifically ratified.',
  },
  {
    id: 'rsi',
    formal: 'Representation Stability Index (RSI)',
    simpleLabel: 'A single 0-1 score for how well the finding survives regrouping',
    simple:
      'One number between 0 and 1 summarising how close the alternative versions stay to the original, after penalising missing evidence.',
    research:
      'A normalized index in [0,1]: per-representation scores S_k mapped by classification and discrepancy ratio, averaged, multiplied by a coverage factor C = K_valid/4, then capped at 0.30 if any directional reversal occurs.',
    why: 'A single index makes experiments comparable, provided its limitations are stated every time it is shown.',
    example: 'Reference pilot reported provisional RSI = 0.5995581764290283 (mean of the four specified scores, SDR-010).',
    where: ['Stability Analysis', 'Overview', 'Interpretation', 'References'],
    status: 'IMPLEMENTED',
    source: 'docs/RSI_SPECIFICATION.md §2; SCIENTIFIC_GOVERNANCE.reportedRsi',
    caveat:
      'RSI is not a probability of truth, nor a measure of sensor accuracy, nor a causal claim. Several distinct RSI values exist and must not be substituted for one another.',
  },
  {
    id: 'rsi_source',
    formal: 'RSI source label',
    simpleLabel: 'Which RSI value am I looking at?',
    simple:
      'A tag that says where a particular score came from, because OceanX shows several different RSI numbers that look similar but are not the same.',
    research:
      'Distinguishable identities: the reported provisional RSI (0.5995581764290283, the mean of the four specified scores; the four-score mean label names the same value), persisted investigation RSI, recomputed profile RSI, and RSI recomputed from an experiment\'s persisted comparisons. The earlier value 0.5959143907173985 has no traceable origin and is withdrawn (SDR-010).',
    why: 'Mixing these would silently change the project\'s headline number.',
    where: ['Overview', 'Stability Analysis', 'Interpretation', 'Research Workbench', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'frontend/src/components/RsiSourceLabel.tsx; utils/rsiPresentation.ts',
    caveat: 'A value is never relabelled to a different source, and the reported value is never rounded to 4 decimals.',
  },
  {
    id: 'stability_classification',
    formal: 'Stability classification',
    simpleLabel: 'The verdict for one comparison',
    simple:
      'The label attached to one alternative analysis: stable, unstable, inconclusive, reversed, invalid, unsupported or missing.',
    research:
      'Mutually exclusive states evaluated in strict precedence: INVALID → DIRECTIONAL_REVERSAL → STABLE → UNSTABLE → INCONCLUSIVE, with UNSUPPORTED and MISSING_OR_INELIGIBLE tracked separately from scientific findings.',
    why: 'Each label carries a different claim, so they must never be collapsed into a single "passed/failed".',
    where: ['Stability Analysis', 'Interpretation', 'Reports', 'Execution Monitor'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.3; StabilityCategorySummary',
  },
  {
    id: 'directional_reversal',
    formal: 'Directional reversal',
    simpleLabel: 'The sign flips - warming becomes cooling',
    simple:
      'When regrouping the data turns a warming trend into a cooling trend, or the reverse.',
    research:
      'A distinct classification requiring all five conditions: opposing non-zero signs; |β0| and |βk| above the 0.002 °C/year noise floor; |Δβ| ≥ 0.005 °C/year; and a 95% CI for the difference excluding zero. It sets S_k = 0.00 and caps the overall RSI at 0.30.',
    why: 'A sign flip is the most serious form of representation dependence, so it overrides ordinary stability.',
    where: ['Stability Analysis', 'Interpretation', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.3; stability.py:check_directional_reversal',
  },
  {
    id: 'inconclusive',
    formal: 'INCONCLUSIVE',
    simpleLabel: 'Not enough evidence to decide',
    simple:
      'The evidence was not strong enough to show the finding is the same, and not strong enough to show it is different. It is an honest "don\'t know yet".',
    research:
      'The 90% CI extends beyond ±PROT while |Δβ| fails to establish both practical breach and 95% significance, so neither equivalence nor non-equivalence is demonstrated. It is a scientific outcome, not an execution failure.',
    why: 'Reporting an honest non-result prevents the project from overstating what it has shown.',
    example:
      'In the reference pilot the weekly and monthly comparisons are INCONCLUSIVE because equivalence within ±0.010 °C/year is not testable with five years of data. Both spatial coarsenings are STABLE.',
    where: ['Overview', 'Stability Analysis', 'Interpretation', 'Reports'],
    status: 'IMPLEMENTED',
    source: 'docs/SCIENTIFIC_METHODOLOGY.md §6.3',
    caveat:
      'INCONCLUSIVE is not stability, not instability, not "no change", and not a failed run. Overall scientific status is INCONCLUSIVE.',
  },
  {
    id: 'calibration',
    formal: 'Calibration status',
    simpleLabel: 'Whether the method has been formally accepted',
    simple:
      'A record of whether the pipeline has passed its own statistical acceptance checks. The unconditional type-I error rate meets the 1.5% ceiling.',
    research:
      'The calibration gate verdict, machine status CALIBRATION_ACCEPTED. Unconditional type-I error rate: MA(1) θ=+0.40 holdout 60/4000 = 1.500% ≤ 1.5% ceiling. SCIENTIFICALLY_VALIDATED = 0.',
    why: 'A provisional method must say so, or every downstream number inherits false authority.',
    where: ['Overview', 'Stability Analysis', 'Interpretation', 'Reports', 'Provenance'],
    status: 'PARTIALLY_IMPLEMENTED',
    source: 'docs/SCIENTIFIC_VALIDATION.md; SCIENTIFIC_GOVERNANCE.calibrationStatus',
    caveat: 'No screen may present results as calibrated, validated or production-accepted.',
  },
];
