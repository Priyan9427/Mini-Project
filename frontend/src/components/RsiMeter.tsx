import React from 'react';
import { getRSIBand } from '../utils/rsiPresentation';

interface RsiMeterProps {
  value: number | null | undefined;
  /**
   * Label shown below the bar. Defaults to the band's qualitative label.
   * Pass an explicit label such as "Near design ceiling (0.60)" for the
   * canonical governance RSI shown on the dashboard.
   */
  overrideLabel?: string;
  className?: string;
  showValue?: boolean;
}

const SEGMENTS = [
  { from: 0, to: 0.20, color: 'bg-rose-500' },
  { from: 0.20, to: 0.40, color: 'bg-orange-500' },
  { from: 0.40, to: 0.60, color: 'bg-amber-400' },
  { from: 0.60, to: 0.80, color: 'bg-teal-400' },
  { from: 0.80, to: 1.00, color: 'bg-emerald-400' },
];

/**
 * Horizontal RSI progress meter with five colour-coded segments.
 * Red 0–0.20, orange 0.20–0.40, amber 0.40–0.60, teal 0.60–0.80, green 0.80–1.00.
 */
export const RsiMeter: React.FC<RsiMeterProps> = ({
  value,
  overrideLabel,
  className = '',
  showValue = true,
}) => {
  const band = getRSIBand(value);
  const pct = value != null && Number.isFinite(value) ? Math.max(0, Math.min(1, value)) * 100 : 0;
  const label = overrideLabel ?? band.label;

  return (
    <div className={`space-y-1.5 ${className}`}>
      {/* Track with five static colour segments; filled area uses an overlay */}
      <div className="relative h-3 w-full rounded-full overflow-hidden bg-slate-800 flex">
        {SEGMENTS.map((seg) => {
          const segWidthPct = (seg.to - seg.from) * 100;
          const segFillPct =
            pct <= seg.from * 100
              ? 0
              : pct >= seg.to * 100
              ? 100
              : ((pct - seg.from * 100) / segWidthPct) * 100;
          return (
            <div
              key={`${seg.from}-${seg.to}`}
              className="relative"
              style={{ width: `${segWidthPct}%` }}
            >
              {/* Background (unfilled) */}
              <div className="absolute inset-0 opacity-20" style={{ background: 'currentColor' }} />
              {/* Foreground (filled) */}
              <div
                className={`absolute inset-y-0 left-0 ${seg.color}`}
                style={{ width: `${segFillPct}%` }}
              />
            </div>
          );
        })}
        {/* Needle */}
        {value != null && (
          <div
            className="absolute top-0 bottom-0 w-0.5 bg-white/80 rounded-full"
            style={{ left: `calc(${pct}% - 1px)` }}
          />
        )}
      </div>

      <div className="flex items-center justify-between text-[10px] font-mono">
        <span className="text-slate-500">0</span>
        <span className={`font-semibold ${band.textClass}`}>
          {showValue && value != null ? `RSI ${value.toFixed(4)} — ` : ''}
          {label}
        </span>
        <span className="text-slate-500">1.0</span>
      </div>
    </div>
  );
};
