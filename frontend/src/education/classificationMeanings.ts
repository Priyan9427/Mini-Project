/**
 * Canonical beginner-safe interpretations of every classification OceanX shows.
 *
 * These strings are deliberately guarded by tests: INCONCLUSIVE must never be
 * described as stable, unstable, "no change" or a failed run, and a failed
 * execution must never be described as a scientific finding.
 */

export type ClassificationTone = 'positive' | 'negative' | 'neutral' | 'warning';

export interface ClassificationMeaning {
  id: string;
  label: string;
  tone: ClassificationTone;
  /** One-sentence plain meaning. */
  headline: string;
  /** Slightly longer plain explanation, still without jargon. */
  detail: string;
  /** Formal statement for Research View. */
  research: string;
  /** Things this classification specifically does not mean. */
  doesNotMean: string[];
}

export const CLASSIFICATION_MEANINGS: Record<string, ClassificationMeaning> = {
  STABLE: {
    id: 'STABLE',
    label: 'STABLE',
    tone: 'positive',
    headline: 'The alternative analysis agrees with the baseline closely enough.',
    detail:
      'The difference stays inside the agreed practical tolerance of ±0.010 °C per year, and the equivalence test rejected both "too low" and "too high" hypotheses.',
    research:
      'Both TOST nulls rejected at α = 0.05 (p_TOST < 0.05); equivalently the 90% CI for Δβ lies entirely within ±PROT. Individual score S_k ∈ (0.60, 1.00].',
    doesNotMean: [
      'It does not prove the warming trend is physically correct.',
      'It does not mean the method is calibrated or scientifically validated.',
      'It does not extend to depth or to other data sources.',
    ],
  },
  UNSTABLE: {
    id: 'UNSTABLE',
    label: 'UNSTABLE',
    tone: 'negative',
    headline: 'The alternative analysis gives a materially different answer.',
    detail:
      'The difference is at least as large as the practical tolerance and is statistically distinguishable from zero, so the finding does not carry across this regrouping.',
    research:
      '|Δβ| ≥ PROT and the 95% CI for Δβ excludes zero, without meeting the directional-reversal criteria. Individual score S_k ∈ (0.00, 0.20].',
    doesNotMean: [
      'It does not mean the data are wrong or the run failed.',
      'It does not identify which physical process caused the difference.',
      'It does not establish that the baseline is the correct representation.',
    ],
  },
  INCONCLUSIVE: {
    id: 'INCONCLUSIVE',
    label: 'INCONCLUSIVE',
    tone: 'warning',
    headline: 'The evidence is not strong enough to decide either way.',
    detail:
      'The result could not show that the two analyses are equivalent, and could not show that they are meaningfully different. This is an honest "not established yet", not a pass and not a failure.',
    research:
      'The 90% CI for Δβ extends beyond ±PROT while |Δβ| fails to establish both practical breach and 95% significance (p_TOST ≥ 0.05). Score S_k ∈ [0.20, 0.50].',
    doesNotMean: [
      'It is not stability, and it is not instability.',
      'It is not "no change was found" - it is "no verdict was established".',
      'It is not an execution failure; the run completed and was evaluated.',
    ],
  },
  DIRECTIONAL_REVERSAL: {
    id: 'DIRECTIONAL_REVERSAL',
    label: 'DIRECTIONAL_REVERSAL',
    tone: 'negative',
    headline: 'The sign flips: warming becomes cooling, or the reverse.',
    detail:
      'Regrouping the same data changes the direction of the trend, with both trends above the noise floor and a statistically clear difference.',
    research:
      'All five criteria satisfied: opposing non-zero signs, |β| ≥ 0.002 °C/yr for both, |Δβ| ≥ 0.005 °C/yr, and the 95% CI for Δβ excluding zero. S_k = 0.00 and overall RSI is capped at 0.30.',
    doesNotMean: [
      'It does not by itself say which direction is physically right.',
      'It does not mean the data are corrupt.',
      'It is not interchangeable with UNSTABLE.',
    ],
  },
  INVALID: {
    id: 'INVALID',
    label: 'INVALID',
    tone: 'neutral',
    headline: 'This comparison could not be evaluated at all.',
    detail:
      'The inputs did not meet the requirements for the test, so no score was produced for it.',
    research:
      'Classification INVALID; S_k = NaN and the comparison is excluded from the RSI average.',
    doesNotMean: [
      'It is not a scientific finding about stability.',
      'It is not a failed execution of the whole experiment.',
      'It does not count as evidence either way.',
    ],
  },
  UNSUPPORTED: {
    id: 'UNSUPPORTED',
    label: 'UNSUPPORTED',
    tone: 'warning',
    headline: 'This analysis cannot be run with the available data.',
    detail:
      'The system has no valid way to test this, for example depth stability from a surface-only satellite product. It is shown so the gap is visible.',
    research:
      'An analysis/run capability is UNSUPPORTED by the ratified scientific contract (for example cross-depth or cross-sensor trend/TOST/stability inference against surface-only OISST, or legacy API keys such as depth_representation). Unsupported runs are excluded from stability and instability evidence rather than reported as null results.',
    doesNotMean: [
      'It is not INCONCLUSIVE - it was never testable.',
      'It is not evidence of stability or instability.',
      'It does not become supportable by changing a UI control.',
    ],
  },
  MISSING_OR_INELIGIBLE: {
    id: 'MISSING_OR_INELIGIBLE',
    label: 'MISSING_OR_INELIGIBLE',
    tone: 'neutral',
    headline: 'There was nothing usable to evaluate here.',
    detail:
      'The representation was absent or did not meet eligibility rules, so it contributes nothing to the stability evidence.',
    research:
      'Tracked separately from scientific findings (investigation profiles expose the alias failed_or_ineligible_count). Excluded from the alternative count and from the coverage-adjusted RSI numerator.',
    doesNotMean: [
      'It is not an unstable result.',
      'It is not an inconclusive result.',
      'It does not lower the finding to zero by itself; coverage discount applies instead.',
    ],
  },
  FAILED: {
    id: 'FAILED',
    label: 'FAILED',
    tone: 'neutral',
    headline: 'The run stopped before producing a result.',
    detail:
      'This is a software or input problem, such as too few valid observations. Fix the input and run again.',
    research:
      'Terminal non-success lifecycle state with a recorded error. Excluded from scientific evidence; never mapped to a stability or instability classification.',
    doesNotMean: [
      'It is not a scientific finding.',
      'It is not INCONCLUSIVE.',
      'It does not invalidate results from other completed representations.',
    ],
  },
};

/** Statuses rendered by `StatusBadge` that are not stability findings. */
export const EXECUTION_ONLY_STATUSES = ['QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED'] as const;

export function getClassificationMeaning(id: string | null | undefined): ClassificationMeaning | null {
  if (!id) return null;
  return CLASSIFICATION_MEANINGS[id.toUpperCase()] ?? null;
}
