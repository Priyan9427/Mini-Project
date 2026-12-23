import React from 'react';
import { Activity, Play, Settings, KeyRound, AlertTriangle, Info } from 'lucide-react';
import type { ExperimentSummary, WorkspaceSummary } from '../api/client';
import { extractFastApiErrorMessage } from '../api/client';
import type { ActiveTab } from '../components/Navigation';

interface Props {
  onQuickLaunch: (useFastSynthetic: boolean) => void;
  isLaunching: boolean;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string, tab?: ActiveTab) => void;
  onNavigate: (tab: ActiveTab) => void;
  workspaceSummary: WorkspaceSummary | null;
  isAuthenticated: boolean;
  onRequestAuth: () => void;
  experimentsLoading: boolean;
  experimentsError: unknown;
  workspaceSummaryLoading: boolean;
  workspaceSummaryError: unknown;
}

function statusColor(status: string) {
  switch (status) {
    case 'COMPLETED': return 'text-emerald-400 bg-emerald-900/30 border-emerald-700/50';
    case 'FAILED': return 'text-red-400 bg-red-900/30 border-red-700/50';
    case 'PARTIAL_FAILURE': return 'text-amber-400 bg-amber-900/30 border-amber-700/50';
    case 'RUNNING': case 'QUEUED': case 'VALIDATING': case 'CANCELLING': return 'text-amber-400 bg-amber-900/30 border-amber-700/50';
    case 'CANCELLED': return 'text-slate-400 bg-slate-800/50 border-slate-700';
    default: return 'text-slate-400 bg-slate-800/50 border-slate-700';
  }
}

function stabilityColor(status: string | null | undefined) {
  if (!status) return 'text-slate-500';
  if (status === 'STABLE') return 'text-emerald-400';
  if (status === 'UNSTABLE' || status === 'DIRECTIONAL_REVERSAL') return 'text-red-400';
  if (status === 'INCONCLUSIVE') return 'text-amber-400';
  return 'text-slate-400';
}

function fmt(n: number | null | undefined, decimals = 4) {
  if (n == null) return '—';
  return n >= 0 ? `+${n.toFixed(decimals)}` : n.toFixed(decimals);
}

function fmtDate(iso: string) {
  return new Date(iso).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
}

export const DashboardView: React.FC<Props> = ({
  onQuickLaunch,
  isLaunching,
  recentExperiments,
  onSelectExperiment,
  onNavigate,
  workspaceSummary,
  isAuthenticated,
  onRequestAuth,
  experimentsLoading,
  experimentsError,
  workspaceSummaryLoading,
  workspaceSummaryError,
}) => {
  if (!isAuthenticated) {
    return (
      <div className="max-w-2xl mx-auto py-24 px-4 text-center space-y-4">
        <div className="p-4 inline-flex rounded-full bg-blue-600/10 border border-blue-600/30">
          <KeyRound className="w-8 h-8 text-blue-400" />
        </div>
        <h1 className="text-2xl font-bold text-white">Welcome to OceanX</h1>
        <p className="text-slate-400">Enter your API key to get started.</p>
        <button
          onClick={onRequestAuth}
          className="inline-flex items-center gap-2 px-6 py-3 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-medium transition-colors"
        >
          <KeyRound className="w-4 h-4" />
          Configure API Key
        </button>
      </div>
    );
  }

  const sci = workspaceSummary?.latest_scientific;
  const counts = workspaceSummary?.experiments;

  return (
    <div className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 space-y-6">

      {/* Workspace summary error */}
      {Boolean(workspaceSummaryError) && !workspaceSummaryLoading && (
        <div className="rounded-lg border border-amber-700/40 bg-amber-950/20 px-3 py-2 text-xs text-amber-300 flex items-center gap-2">
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          <span>Workspace stats unavailable — {extractFastApiErrorMessage(workspaceSummaryError)}</span>
        </div>
      )}

      {/* Stat tiles */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-1">
          <div className="text-xs text-slate-500 uppercase font-mono tracking-wide">RSI Score</div>
          {workspaceSummaryLoading ? (
            <div className="h-8 w-24 rounded bg-slate-800 animate-pulse" />
          ) : (
            <div className="text-2xl font-bold text-blue-300 font-mono">
              {sci?.rsi_final != null ? sci.rsi_final.toFixed(4) : '—'}
            </div>
          )}
          <div className="text-xs text-slate-500 font-mono">
            {sci?.rsi_category ? `${sci.rsi_category} · provisional` : 'provisional'}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-1">
          <div className="text-xs text-slate-500 uppercase font-mono tracking-wide">Baseline Trend</div>
          {workspaceSummaryLoading ? (
            <div className="h-8 w-32 rounded bg-slate-800 animate-pulse" />
          ) : (
            <div className="text-2xl font-bold text-slate-100 font-mono">
              {fmt(sci?.baseline_trend)} <span className="text-sm font-normal text-slate-400">°C/yr</span>
            </div>
          )}
          <div className="text-xs text-slate-500 font-mono">HAC 8-lag</div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-1">
          <div className="text-xs text-slate-500 uppercase font-mono tracking-wide">Status</div>
          {workspaceSummaryLoading ? (
            <div className="h-8 w-28 rounded bg-slate-800 animate-pulse" />
          ) : (
            <div className={`text-xl font-bold font-mono ${stabilityColor(sci?.overall_stability)}`}>
              {sci?.overall_stability ?? '—'}
            </div>
          )}
          <div className="text-xs text-slate-500 font-mono">
            {sci != null ? [
              sci.stable_count != null && sci.stable_count > 0 ? `${sci.stable_count}S` : null,
              sci.inconclusive_count > 0 ? `${sci.inconclusive_count}I` : null,
              sci.unstable_count > 0 ? `${sci.unstable_count}U` : null,
              sci.reversal_count > 0 ? `${sci.reversal_count}R` : null,
            ].filter(Boolean).join(' · ') || 'overall stability' : 'overall stability'}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 space-y-1">
          <div className="text-xs text-slate-500 uppercase font-mono tracking-wide">Experiments</div>
          {workspaceSummaryLoading ? (
            <div className="h-8 w-16 rounded bg-slate-800 animate-pulse" />
          ) : (
            <div className="text-2xl font-bold text-slate-100 font-mono">
              {counts?.total ?? '—'}
            </div>
          )}
          <div className="text-xs text-slate-500 font-mono">
            {counts ? [
              `${counts.completed} done`,
              counts.failed > 0 ? `${counts.failed} failed` : null,
              counts.partial_failure > 0 ? `${counts.partial_failure} partial` : null,
              counts.running > 0 ? `${counts.running} running` : null,
              counts.controlled_investigations_total > 0
                ? `${counts.controlled_investigations_total} investigations`
                : null,
            ].filter(Boolean).join(' · ') : ''}
          </div>
        </div>
      </div>

      {/* Scientific Governance bar */}
      <div className="border-b border-slate-800/60 py-3 px-4 flex items-center gap-2">
        <Info className="w-3.5 h-3.5 text-slate-600 shrink-0" />
        <p className="text-xs font-mono text-slate-500 leading-relaxed">
          OVERALL: INCONCLUSIVE
          {' · '}CALIBRATION_ACCEPTED (1.500% ≤ 1.5%)
          {' · '}RSI: PROVISIONAL
          {' · '}VALIDATED CLAIMS: 0
          {' · '}Lag-8 p=0.0015
          {' · '}Lag-30 p=0.0637 (n.s.)
        </p>
      </div>

      {/* Recent experiments */}
      <div className="rounded-xl border border-slate-800 bg-slate-900">
        <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-200">
            <Activity className="w-4 h-4 text-blue-400" />
            Recent Experiments
          </div>
          <button
            onClick={() => onNavigate('experiments')}
            className="text-xs text-blue-400 hover:text-blue-300"
          >
            View all →
          </button>
        </div>

        {experimentsLoading ? (
          <div className="p-6 space-y-3">
            {[0,1,2].map(i => (
              <div key={i} className="h-10 rounded bg-slate-800 animate-pulse" />
            ))}
          </div>
        ) : experimentsError ? (
          <div className="p-6 flex items-center gap-2 text-sm text-red-400">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            {extractFastApiErrorMessage(experimentsError)}
          </div>
        ) : recentExperiments.length === 0 ? (
          <div className="p-8 text-center text-slate-500 text-sm">
            No experiments yet. Launch one below.
          </div>
        ) : (
          <div className="divide-y divide-slate-800">
            {recentExperiments.slice(0, 5).map((exp) => (
              <button
                key={exp.experiment_id}
                onClick={() => onSelectExperiment(exp.experiment_id,
                  ['COMPLETED', 'PARTIAL_FAILURE'].includes(exp.status) ||
                  (exp.status === 'FAILED' && exp.is_partial_scientific_failure) ? 'stability' : 'monitor')}
                className="w-full flex items-center gap-3 px-4 py-3 hover:bg-slate-800/50 transition-colors text-left"
              >
                <span
                  className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-mono border ${statusColor(exp.status)}`}
                >
                  {exp.status}
                </span>
                <div className="flex-1 min-w-0">
                  <span className="text-sm text-slate-200 truncate block">{exp.name}</span>
                  {exp.execution_mode === 'synthetic' && (
                    <span className="text-[10px] text-amber-500/70 font-mono">synthetic</span>
                  )}
                </div>
                <span className="text-xs text-slate-500 font-mono shrink-0">
                  {fmtDate(exp.created_at_utc)}
                </span>
                {exp.rsi_score != null && (
                  <span className="text-xs text-blue-400 font-mono shrink-0">
                    RSI {exp.rsi_score.toFixed(3)}
                  </span>
                )}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Action buttons */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="flex flex-col gap-2">
          <button
            onClick={() => onQuickLaunch(true)}
            disabled={isLaunching}
            className="flex items-center justify-center gap-2 px-6 py-4 rounded-xl border border-blue-600/50 bg-blue-600/10 hover:bg-blue-600/20 text-blue-300 font-semibold transition-colors disabled:opacity-50"
          >
            <Play className="w-5 h-5" />
            {isLaunching ? 'Launching…' : 'Quick Launch — Synthetic Benchmark'}
          </button>
          <button
            onClick={() => onQuickLaunch(false)}
            disabled={isLaunching}
            className="flex items-center justify-center gap-2 px-6 py-4 rounded-xl border border-slate-700 bg-slate-800/50 hover:bg-slate-800 text-slate-300 font-semibold transition-colors disabled:opacity-50"
          >
            <Play className="w-5 h-5" />
            {isLaunching ? 'Launching…' : 'Run with NOAA Data (2021–2025)'}
          </button>
        </div>
        <div className="flex flex-col gap-2">
          <button
            onClick={() => onNavigate('configure')}
            className="flex items-center justify-center gap-2 px-6 py-4 rounded-xl border border-slate-700 bg-slate-800/50 hover:bg-slate-800 text-slate-200 font-semibold transition-colors"
          >
            <Settings className="w-5 h-5" />
            Configure Custom Experiment
          </button>
          <button
            onClick={() => onNavigate('evaluation')}
            className="flex items-center justify-center gap-2 px-6 py-3 rounded-xl border border-slate-700/60 bg-slate-800/30 hover:bg-slate-800/60 text-slate-400 font-medium text-sm transition-colors"
          >
            Controlled Investigations →
          </button>
        </div>
      </div>
    </div>
  );
};
