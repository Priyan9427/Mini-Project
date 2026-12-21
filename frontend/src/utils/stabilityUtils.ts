/**
 * Stability category types and utilities shared across workflow surfaces.
 * Extracted from StabilityCategorySummary to satisfy the
 * react/only-export-components lint rule.
 */

/** Backend field names for the six required scientific categories. */
export interface StabilityCategoryCounts {
  stable_count?: number | null;
  unstable_count?: number | null;
  inconclusive_count?: number | null;
  reversal_count?: number | null;
  unsupported_count?: number | null;
  missing_or_ineligible_count?: number | null;
  /** Investigation-profile alias for MISSING_OR_INELIGIBLE. */
  failed_or_ineligible_count?: number | null;
}

/**
 * Derive display counts from persisted comparison records when the API does not
 * supply a summary block. Only explicit statuses are counted; unknown records are
 * left unreported instead of being treated as a category.
 */
export function countsFromComparisons(
  comparisons: readonly {
    stability_status?: string | null;
    is_directional_reversal?: boolean | null;
    conclusion_category?: string | null;
  }[],
): StabilityCategoryCounts {
  if (comparisons.length === 0) {
    return {
      stable_count: null,
      unstable_count: null,
      inconclusive_count: null,
      reversal_count: null,
      unsupported_count: null,
      missing_or_ineligible_count: null,
    };
  }
  const counts: StabilityCategoryCounts = {
    stable_count: 0,
    unstable_count: 0,
    inconclusive_count: 0,
    reversal_count: 0,
    unsupported_count: 0,
    missing_or_ineligible_count: 0,
  };
  for (const comparison of comparisons) {
    const category =
      comparison.conclusion_category ??
      (comparison.stability_status === 'INVALID' || comparison.stability_status == null
        ? 'MISSING_OR_INELIGIBLE'
        : comparison.is_directional_reversal
          ? 'DIRECTIONAL_REVERSAL'
          : comparison.stability_status);
    switch (category) {
      case 'STABLE':
        counts.stable_count = (counts.stable_count ?? 0) + 1;
        break;
      case 'UNSTABLE':
        counts.unstable_count = (counts.unstable_count ?? 0) + 1;
        break;
      case 'INCONCLUSIVE':
        counts.inconclusive_count = (counts.inconclusive_count ?? 0) + 1;
        break;
      case 'DIRECTIONAL_REVERSAL':
        counts.reversal_count = (counts.reversal_count ?? 0) + 1;
        break;
      case 'UNSUPPORTED':
        counts.unsupported_count = (counts.unsupported_count ?? 0) + 1;
        break;
      case 'MISSING_OR_INELIGIBLE':
        counts.missing_or_ineligible_count = (counts.missing_or_ineligible_count ?? 0) + 1;
        break;
      default:
        break;
    }
  }
  return counts;
}
