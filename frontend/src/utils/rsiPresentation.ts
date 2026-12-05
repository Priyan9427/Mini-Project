/**
 * DOC-SPEC-RSI Section 3 & SDR-008 Option A qualitative band presentation mapping.
 * Thresholds strictly mirror backend `categorize_rsi` in `oceanx/oceanx_engine/analysis/rsi.py`.
 */

export interface RSIBandSpec {
  id: 'robustly_stable' | 'moderately_stable' | 'representation_sensitive' | 'unstable' | 'severe_instability' | 'unavailable';
  label: string;
  rangeLabel: string;
  minInclusive: number;
  badgeClass: string;
  textClass: string;
  dotClass: string;
}

export const RSI_QUALITATIVE_BANDS: readonly RSIBandSpec[] = [
  {
    id: 'robustly_stable',
    label: 'Robustly Stable',
    rangeLabel: '0.80 – 1.00',
    minInclusive: 0.80,
    badgeClass: 'text-emerald-400 border-emerald-500/30 bg-emerald-500/10',
    textClass: 'text-emerald-400',
    dotClass: 'bg-emerald-400',
  },
  {
    id: 'moderately_stable',
    label: 'Moderately Stable',
    rangeLabel: '0.60 – 0.79',
    minInclusive: 0.60,
    badgeClass: 'text-teal-300 border-teal-500/30 bg-teal-500/10',
    textClass: 'text-teal-300',
    dotClass: 'bg-teal-300',
  },
  {
    id: 'representation_sensitive',
    label: 'Representation-Sensitive',
    rangeLabel: '0.40 – 0.59',
    minInclusive: 0.40,
    badgeClass: 'text-amber-400 border-amber-500/30 bg-amber-500/10',
    textClass: 'text-amber-400',
    dotClass: 'bg-amber-400',
  },
  {
    id: 'unstable',
    label: 'Unstable',
    rangeLabel: '0.20 – 0.39',
    minInclusive: 0.20,
    badgeClass: 'text-orange-400 border-orange-500/30 bg-orange-500/10',
    textClass: 'text-orange-400',
    dotClass: 'bg-orange-400',
  },
  {
    id: 'severe_instability',
    label: 'Severe Instability / Reversal',
    rangeLabel: '0.00 – 0.19',
    minInclusive: 0.00,
    badgeClass: 'text-rose-400 border-rose-500/30 bg-rose-500/10',
    textClass: 'text-rose-400',
    dotClass: 'bg-rose-400',
  },
] as const;

const UNAVAILABLE_RSI_BAND: RSIBandSpec = {
  id: 'unavailable',
  label: 'Unavailable',
  rangeLabel: 'N/A',
  minInclusive: Number.NaN,
  badgeClass: 'text-slate-300 border-slate-700 bg-slate-800/80',
  textClass: 'text-slate-300',
  dotClass: 'bg-slate-400',
};

/** Resolve the DOC-SPEC-RSI Section 3 band specification for a numeric RSI score. */
export function getRSIBand(score: number | null | undefined): RSIBandSpec {
  if (score == null || typeof score !== 'number' || !Number.isFinite(score)) {
    return UNAVAILABLE_RSI_BAND;
  }
  for (const band of RSI_QUALITATIVE_BANDS) {
    if (band.id === 'severe_instability' || score >= band.minInclusive) {
      return band;
    }
  }
  return UNAVAILABLE_RSI_BAND;
}

/** Return badge CSS classes for a numeric RSI score across all five DOC-SPEC-RSI bands. */
export function getRSIColor(score: number | null | undefined): string {
  return getRSIBand(score).badgeClass;
}

/** Return foreground text CSS class matching the resolved RSI band. */
export function getRSITextColor(score: number | null | undefined): string {
  return getRSIBand(score).textClass;
}
