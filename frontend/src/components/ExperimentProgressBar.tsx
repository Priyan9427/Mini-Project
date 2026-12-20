/**
 * ExperimentProgressBar — live WebSocket progress display for a running experiment.
 *
 * Colors:
 *   RUNNING        → amber fill
 *   COMPLETED      → emerald fill
 *   FAILED / CANCELLED → rose fill
 *
 * Shows:
 *  • Animated progress bar (CSS transition)
 *  • Stage label and representation count
 *  • Elapsed time
 *  • Pulsing dot while WebSocket is connected
 */
import React from 'react';
import { Wifi, WifiOff } from 'lucide-react';
import type { ProgressMessage } from '../hooks/useExperimentProgress';

interface ExperimentProgressBarProps {
  progress: ProgressMessage | null;
  connected: boolean;
  error: string | null;
  /** Fallback status string when no WebSocket progress is available yet. */
  fallbackStatus?: string;
}

function barColor(status: string): string {
  if (status === 'COMPLETED') return 'bg-emerald-500';
  if (status === 'FAILED' || status === 'CANCELLED' || status === 'PARTIAL_FAILURE') return 'bg-rose-500';
  return 'bg-amber-400'; // RUNNING / QUEUED / VALIDATING
}

function trackColor(status: string): string {
  if (status === 'COMPLETED') return 'border-emerald-800/40';
  if (status === 'FAILED' || status === 'CANCELLED' || status === 'PARTIAL_FAILURE') return 'border-rose-800/40';
  return 'border-amber-800/40';
}

function dotColor(status: string): string {
  if (status === 'COMPLETED') return 'bg-emerald-400';
  if (status === 'FAILED' || status === 'CANCELLED' || status === 'PARTIAL_FAILURE') return 'bg-rose-400';
  return 'bg-amber-400';
}

function formatElapsed(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return '';
  const total = Math.floor(sec);
  const mins = Math.floor(total / 60);
  const remSec = total % 60;
  if (mins >= 60) {
    const hrs = Math.floor(mins / 60);
    return `${hrs}h ${mins % 60}m ${remSec}s elapsed`;
  }
  return mins > 0 ? `${mins}m ${remSec}s elapsed` : `${sec.toFixed(1)}s elapsed`;
}

export const ExperimentProgressBar: React.FC<ExperimentProgressBarProps> = ({
  progress,
  connected,
  error,
  fallbackStatus = 'RUNNING',
}) => {
  const status = progress?.status ?? fallbackStatus;
  const pct = Math.min(100, Math.max(0, progress?.progress_pct ?? 0));
  const fill = barColor(status);
  const track = trackColor(status);
  const dot = dotColor(status);

  const repLabel =
    progress && progress.total_representations > 0
      ? `${progress.completed_representations} of ${progress.total_representations} representations complete`
      : null;

  const stageLabel = progress?.stage_label ?? null;
  const description = [repLabel, stageLabel].filter(Boolean).join(' — ');
  const elapsed = progress ? formatElapsed(progress.elapsed_seconds) : null;
  const message = progress?.message ?? null;

  return (
    <div
      data-testid="experiment-progress-bar"
      className="rounded-lg border border-slate-800 bg-slate-900/60 px-4 py-3 space-y-2 text-xs font-mono"
      aria-label="Experiment progress"
    >
      {/* Header row: status label + WS indicator */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border text-[11px] font-semibold ${
              status === 'RUNNING'
                ? 'bg-amber-950/40 border-amber-700/50 text-amber-200'
                : status === 'COMPLETED'
                  ? 'bg-emerald-950/40 border-emerald-700/50 text-emerald-200'
                  : 'bg-rose-950/40 border-rose-700/50 text-rose-200'
            }`}
          >
            {/* Pulsing dot while connected and not terminal */}
            {connected && !progress?.is_terminal && (
              <span
                className={`inline-block w-1.5 h-1.5 rounded-full ${dot} animate-pulse`}
                aria-hidden="true"
              />
            )}
            {status}
          </span>

          {description && (
            <span className="text-slate-300 text-[11px]">{description}</span>
          )}
        </div>

        <div className="flex items-center gap-1.5 text-[11px] text-slate-400 shrink-0">
          {elapsed && <span>{elapsed}</span>}
          {connected ? (
            <Wifi
              className="w-3.5 h-3.5 text-emerald-400"
              aria-label="WebSocket connected"
            />
          ) : (
            <WifiOff
              className="w-3.5 h-3.5 text-slate-500"
              aria-label="WebSocket disconnected"
            />
          )}
        </div>
      </div>

      {/* Progress bar */}
      <div
        className={`w-full bg-slate-950 rounded-full h-2.5 border ${track} overflow-hidden`}
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={`Progress: ${pct.toFixed(0)}%`}
      >
        <div
          className={`${fill} h-2.5 rounded-full transition-all duration-500 ease-out`}
          style={{ width: `${pct}%` }}
        />
      </div>

      {/* Detail row: message + percentage */}
      <div className="flex items-center justify-between gap-2 text-[11px] text-slate-400">
        <span className="truncate">{message || '\u00A0'}</span>
        <span className="shrink-0 text-slate-300 font-semibold">{pct.toFixed(0)}%</span>
      </div>

      {/* Error display */}
      {error && (
        <div className="text-[11px] text-rose-300 bg-rose-950/30 px-2 py-1 rounded border border-rose-800/40">
          {error}
        </div>
      )}
    </div>
  );
};
