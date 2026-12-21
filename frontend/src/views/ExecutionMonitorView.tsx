import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Activity, CheckCircle, XCircle, Clock, ChevronRight, KeyRound, StopCircle } from 'lucide-react';
import { api, extractFastApiErrorMessage, type ExperimentSummary } from '../api/client';

interface Props {
  experimentId: string | null;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string) => void;
  onNavigateToResults: (id: string) => void;
  isAuthenticated: boolean;
  onRequestAuth: () => void;
}

function statusColor(status: string) {
  switch (status) {
    case 'COMPLETED': return 'text-emerald-400';
    case 'FAILED': return 'text-red-400';
    case 'PARTIAL_FAILURE': return 'text-amber-400';
    case 'RUNNING': case 'QUEUED': case 'VALIDATING': case 'CANCELLING': return 'text-amber-400';
    case 'CANCELLED': return 'text-slate-400';
    default: return 'text-slate-400';
  }
}

function statusIcon(status: string) {
  if (status === 'COMPLETED') return <CheckCircle className="w-5 h-5 text-emerald-400" />;
  if (status === 'FAILED') return <XCircle className="w-5 h-5 text-red-400" />;
  if (status === 'RUNNING') return <Activity className="w-5 h-5 text-amber-400 animate-pulse" />;
  return <Clock className="w-5 h-5 text-slate-400" />;
}

function fmtDuration(s: number | null | undefined) {
  if (s == null) return '—';
  if (s < 60) return `${s.toFixed(0)}s`;
  return `${Math.floor(s / 60)}m ${(s % 60).toFixed(0)}s`;
}

export const ExecutionMonitorView: React.FC<Props> = ({
  experimentId,
  recentExperiments,
  onSelectExperiment,
  onNavigateToResults,
  isAuthenticated,
  onRequestAuth,
}) => {
  const [cancelError, setCancelError] = useState<string | null>(null);
  const qc = useQueryClient();
  const isActive = (s: string) => ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING'].includes(s);
  const isCancellable = (s: string) => ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING'].includes(s);

  const cancelMutation = useMutation({
    mutationFn: (id: string) => api.cancelExperiment(id),
    onSuccess: () => {
      setCancelError(null);
      qc.invalidateQueries({ queryKey: ['experimentsList'] });
      qc.invalidateQueries({ queryKey: ['experimentStatus', experimentId] });
    },
    onError: (err) => setCancelError(extractFastApiErrorMessage(err)),
  });

  const { data: status } = useQuery({
    queryKey: ['experimentStatus', experimentId],
    queryFn: () => api.getExperimentStatus(experimentId!),
    enabled: isAuthenticated && Boolean(experimentId),
    refetchInterval: (query) => {
      const s = query.state.data?.status ?? '';
      if (!s || !isActive(s)) return false;
      return 2000;
    },
  });

  if (!isAuthenticated) {
    return (
      <div className="max-w-2xl mx-auto py-24 px-4 text-center space-y-4">
        <KeyRound className="w-8 h-8 text-blue-400 mx-auto" />
        <p className="text-slate-400">Authentication required.</p>
        <button onClick={onRequestAuth} className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium">
          <KeyRound className="w-4 h-4" />Configure API Key
        </button>
      </div>
    );
  }

  const exp = recentExperiments.find((e) => e.experiment_id === experimentId);
  const currentStatus = status?.status ?? exp?.status ?? null;

  const repsDone = status?.completed_representations ?? 0;
  const repsTotal = status?.total_representations ?? 0;
  const progress = repsTotal > 0 ? Math.round((repsDone / repsTotal) * 100) : null;

  return (
    <div className="max-w-4xl mx-auto py-8 px-4 space-y-6">

      {/* Experiment selector */}
      {recentExperiments.length > 0 && (
        <div className="flex gap-2 items-center">
          <label className="text-xs text-slate-400 font-mono uppercase tracking-wide shrink-0">Experiment</label>
          <select
            value={experimentId ?? ''}
            onChange={(e) => onSelectExperiment(e.target.value)}
            className="flex-1 max-w-sm px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-sm text-slate-200 focus:outline-none focus:border-blue-500"
          >
            <option value="" disabled>Select…</option>
            {recentExperiments.map((e) => (
              <option key={e.experiment_id} value={e.experiment_id}>
                {e.name} ({e.status})
              </option>
            ))}
          </select>
        </div>
      )}

      {!experimentId ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-12 text-center text-slate-500">
          No experiment selected. Launch one from Overview or Run.
        </div>
      ) : (
        <div className="rounded-xl border border-slate-800 bg-slate-900 overflow-hidden">
          {/* Header */}
          <div className="px-6 py-5 border-b border-slate-800 flex items-center gap-3">
            {currentStatus && statusIcon(currentStatus)}
            <div className="flex-1 min-w-0">
              <div className="text-lg font-semibold text-white truncate">
                {exp?.name ?? experimentId.slice(0, 20)}
              </div>
              {exp?.research_question && (
                <div className="text-xs text-slate-400 italic truncate">{exp.research_question}</div>
              )}
              <div className={`text-sm font-mono ${currentStatus ? statusColor(currentStatus) : 'text-slate-500'}`}>
                {currentStatus ?? 'Unknown'}
              </div>
            </div>
          </div>

          <div className="p-6 space-y-4">
            {/* Progress bar */}
            {currentStatus && isActive(currentStatus) && (
              <div className="space-y-2">
                <div className="flex justify-between text-xs text-slate-400 font-mono">
                  <span>{status?.stage_label ?? 'Running…'}</span>
                  <span>{progress != null ? `${progress}%` : '…'}</span>
                </div>
                <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-blue-500 transition-all duration-500"
                    style={{ width: progress != null ? `${progress}%` : '30%' }}
                  />
                </div>
                {repsTotal > 0 && (
                  <div className="text-xs text-slate-500 font-mono">
                    {repsDone} / {repsTotal} representations
                  </div>
                )}
              </div>
            )}

            {/* Stats */}
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-sm font-mono">
              {exp?.created_at_utc && (
                <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                  <div className="text-xs text-slate-500 uppercase mb-0.5">Started</div>
                  <div className="text-slate-200">
                    {new Date(exp.started_at_utc ?? exp.created_at_utc).toLocaleTimeString()}
                  </div>
                </div>
              )}
              {(exp?.duration_seconds != null || status?.elapsed_seconds != null) && (
                <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                  <div className="text-xs text-slate-500 uppercase mb-0.5">Elapsed</div>
                  <div className="text-slate-200">
                    {fmtDuration(exp?.duration_seconds ?? status?.elapsed_seconds)}
                  </div>
                </div>
              )}
              {currentStatus === 'COMPLETED' && exp?.rsi_score != null && (
                <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                  <div className="text-xs text-slate-500 uppercase mb-0.5">RSI</div>
                  <div className="text-blue-300">{exp.rsi_score.toFixed(4)}</div>
                </div>
              )}
            </div>

            {/* Error */}
            {(exp?.error_message || status?.error_message || cancelError) && (
              <div className="p-3 rounded-lg bg-red-950/30 border border-red-800/40 text-sm text-red-300 font-mono">
                {exp?.error_message ?? status?.error_message ?? cancelError}
              </div>
            )}

            {/* Action buttons */}
            <div className="flex gap-3">
              {currentStatus === 'COMPLETED' && (
                <button
                  onClick={() => onNavigateToResults(experimentId)}
                  className="flex-1 flex items-center justify-center gap-2 px-5 py-3 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold transition-colors"
                >
                  View Results <ChevronRight className="w-4 h-4" />
                </button>
              )}
              {currentStatus && isCancellable(currentStatus) && (
                <button
                  onClick={() => { setCancelError(null); cancelMutation.mutate(experimentId); }}
                  disabled={cancelMutation.isPending}
                  className="flex items-center justify-center gap-2 px-4 py-3 rounded-lg border border-red-700/50 bg-red-950/20 hover:bg-red-950/40 text-red-300 text-sm font-medium transition-colors disabled:opacity-50"
                >
                  <StopCircle className="w-4 h-4" />
                  {cancelMutation.isPending ? 'Cancelling…' : 'Cancel'}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
