/**
 * Scientific number formatting utilities for OceanX.
 * All formatters handle null/undefined gracefully.
 */

/** Format a trend value in °C/yr with 4 significant figures */
export function formatTrend(value: number | null | undefined): string {
  if (value == null) return '—';
  const sign = value >= 0 ? '+' : '';
  return `${sign}${value.toFixed(4)} °C/yr`;
}

/** Format a p-value with appropriate precision */
export function formatPValue(value: number | null | undefined): string {
  if (value == null) return '—';
  if (value < 0.001) return `p < 0.001`;
  if (value < 0.01) return `p = ${value.toFixed(4)}`;
  return `p = ${value.toFixed(3)}`;
}

/** Format an RSI score with 4 decimal places */
export function formatRSI(value: number | null | undefined): string {
  if (value == null) return '—';
  return value.toFixed(4);
}

/** Format a standard error in °C/yr */
export function formatSE(value: number | null | undefined): string {
  if (value == null) return '—';
  return `±${value.toFixed(5)} °C/yr`;
}

/** Format a delta (difference) value in °C/yr */
export function formatDelta(value: number | null | undefined): string {
  if (value == null) return '—';
  if (Math.abs(value) < 0.0001) {
    return `${value.toExponential(2)} °C/yr`;
  }
  const sign = value >= 0 ? '+' : '';
  return `${sign}${value.toFixed(4)} °C/yr`;
}

/** Format seconds as human-readable duration: "2h 3m 15s", "45s", "1d 2h" */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null || seconds < 0) return '—';
  if (seconds < 60) return `${Math.round(seconds)}s`;
  if (seconds < 3600) {
    const m = Math.floor(seconds / 60);
    const s = Math.round(seconds % 60);
    return s > 0 ? `${m}m ${s}s` : `${m}m`;
  }
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return m > 0 ? `${h}h ${m}m` : `${h}h`;
}

/** Format a percentage with 1 decimal place */
export function formatPercent(value: number | null | undefined): string {
  if (value == null) return '—';
  return `${(value * 100).toFixed(1)}%`;
}
