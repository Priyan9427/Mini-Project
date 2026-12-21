import React from 'react';
import { Info } from 'lucide-react';
import type { StabilityCategoryCounts } from '../utils/stabilityUtils';

interface StabilityCategorySummaryProps {
  counts: StabilityCategoryCounts;
  variant?: 'compact' | 'full';
  className?: string;
  title?: string;
}

const CATEGORIES: readonly {
  key: keyof StabilityCategoryCounts;
  label: string;
  className: string;
}[] = [
  { key: 'stable_count', label: 'STABLE', className: 'border-emerald-700/60 bg-emerald-950/30 text-emerald-300' },
  { key: 'unstable_count', label: 'UNSTABLE', className: 'border-rose-700/60 bg-rose-950/30 text-rose-300' },
  { key: 'inconclusive_count', label: 'INCONCLUSIVE', className: 'border-purple-700/60 bg-purple-950/30 text-purple-300' },
  {
    key: 'reversal_count',
    label: 'DIRECTIONAL_REVERSAL',
    className: 'border-orange-700/60 bg-orange-950/30 text-orange-300',
  },
  { key: 'unsupported_count', label: 'UNSUPPORTED', className: 'border-amber-700/60 bg-amber-950/30 text-amber-300' },
  {
    key: 'missing_or_ineligible_count',
    label: 'MISSING_OR_INELIGIBLE',
    className: 'border-slate-600/70 bg-slate-800/50 text-slate-300',
  },
];

function resolveCount(
  counts: StabilityCategoryCounts,
  key: (typeof CATEGORIES)[number]['key'],
): number | null | undefined {
  if (key === 'missing_or_ineligible_count') {
    return counts.missing_or_ineligible_count ?? counts.failed_or_ineligible_count;
  }
  return counts[key];
}

export const StabilityCategorySummary: React.FC<StabilityCategorySummaryProps> = ({
  counts,
  variant = 'full',
  className = '',
  title = 'Six-category stability accounting',
}) => {
  return (
    <div
      data-testid="stability-category-summary"
      data-variant={variant}
      className={`rounded-xl border border-slate-800 bg-slate-900/50 p-3.5 space-y-2.5 ${className}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-[11px] font-mono font-bold uppercase tracking-wider text-slate-200">
          {title}
        </h3>
        <span className="text-[10px] font-mono text-slate-500">
          Execution status is separate from scientific finding status
        </span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-1.5">
        {CATEGORIES.map((category) => {
          const value = resolveCount(counts, category.key);
          const reported = value != null;
          return (
            <div
              key={category.key}
              data-testid={`stability-category-${category.label.toLowerCase()}`}
              data-category={category.label}
              data-reported={reported ? 'true' : 'false'}
              className={`rounded-lg border px-2 py-1.5 ${category.className} ${
                reported ? '' : 'opacity-80'
              }`}
            >
              <div className="text-[9px] font-mono uppercase tracking-wide opacity-90">
                {category.label}
              </div>
              <div className="text-sm font-mono font-bold">
                {reported ? value : 'Not reported'}
              </div>
            </div>
          );
        })}
      </div>

      {variant === 'full' && (
        <div className="flex items-start gap-1.5 border-t border-slate-800 pt-2 text-[10px] text-slate-400">
          <Info className="w-3 h-3 shrink-0 mt-0.5 text-cyan-400" aria-hidden="true" />
          <span>
            Counts come from the backend comparison classification. Baseline reference runs are
            excluded. Failed or ineligible runs are not instability evidence and share the backend
            MISSING_OR_INELIGIBLE bucket because no separate sub-counts are exposed. WEAKENED,
            DISAPPEARED and DIFFERENTLY_EXPLAINED remain separate backend categories and are not
            collapsed into these six counts.
          </span>
        </div>
      )}
    </div>
  );
};

