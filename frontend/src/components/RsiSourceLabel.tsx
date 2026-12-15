import React from 'react';

export type RsiSource =
  | 'canonical_governance'
  | 'four_score_mean'
  | 'persisted_investigation'
  | 'recomputed_profile'
  | 'experiment_comparisons';

interface RsiSourceLabelProps {
  value: number | null | undefined;
  source: RsiSource;
  precision?: number;
  className?: string;
  showValue?: boolean;
}

const SOURCE_LABELS: Record<RsiSource, string> = {
  canonical_governance: 'Canonical provisional governance RSI',
  four_score_mean: 'Four-score arithmetic mean (descriptive)',
  persisted_investigation: 'Persisted investigation RSI',
  recomputed_profile: 'Recomputed profile RSI',
  experiment_comparisons: 'RSI recomputed from this experiment’s persisted comparisons',
};

const SOURCE_BADGES: Record<RsiSource, string> = {
  canonical_governance: 'border-cyan-700/60 bg-cyan-950/40 text-cyan-300',
  four_score_mean: 'border-slate-600/70 bg-slate-800/60 text-slate-200',
  persisted_investigation: 'border-purple-700/60 bg-purple-950/40 text-purple-300',
  recomputed_profile: 'border-blue-700/60 bg-blue-950/40 text-blue-300',
  experiment_comparisons: 'border-blue-700/60 bg-blue-950/40 text-blue-300',
};

/**
 * RSI source label: keeps canonical, four-score mean, persisted-investigation
 * and recomputed values distinguishable everywhere they appear.
 */
export const RsiSourceLabel: React.FC<RsiSourceLabelProps> = ({
  value,
  source,
  precision = 4,
  className = '',
  showValue = true,
}) => {
  const isCanonical = source === 'canonical_governance';
  const formatted =
    value == null
      ? 'Not available'
      : isCanonical
        ? value.toFixed(16)
        : value.toFixed(precision);

  return (
    <span
      data-testid="rsi-source-label"
      data-rsi-source={source}
      className={`inline-flex flex-wrap items-center gap-1.5 ${className}`}
    >
      <span
        className={`rounded border px-1.5 py-0.5 text-[9px] font-mono font-bold uppercase tracking-wide ${SOURCE_BADGES[source]}`}
      >
        {SOURCE_LABELS[source]}
      </span>
      {showValue && (
        <span className="font-mono font-bold break-all" data-testid="rsi-source-value">
          {formatted}
        </span>
      )}
    </span>
  );
};
