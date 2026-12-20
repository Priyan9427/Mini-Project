import React, { useEffect, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  CheckCircle2,
  XCircle,
  Clock,
  StopCircle,
  ArrowRight,
  Terminal,
  AlertTriangle,
  ShieldCheck,
  RefreshCw
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ExperimentStatus,
  type LifecycleEvent,
  type ExperimentSummary,
} from '../api/client';
import { ControlledOrchestrationPanel } from '../components/ControlledOrchestrationPanel';
import { ExperimentProgressBar } from '../components/ExperimentProgressBar';
import { useExperimentProgress } from '../hooks/useExperimentProgress';
import { getAuthCredentials } from '../api/authSession';
import { useQueryScope } from '../api/queryScope';

const TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'PARTIAL_FAILURE', 'CANCELLED']);

function formatDurationSeconds(sec: number | null | undefined): string {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return 'Not available';
  const total = Math.floor(sec);
  const mins = Math.floor(total / 60);
  const remSec = total % 60;
  if (mins >= 60) {
    const hrs = Math.floor(mins / 60);
    const remMins = mins % 60;
    return `${hrs}h ${remMins}m ${remSec}s`;
  }
  return mins > 0 ? `${mins}m ${remSec}s` : `${sec.toFixed(1)}s`;
}

function fallbackStageLabel(status: string): string {
  switch (status) {
    case 'CREATED':
      return 'Waiting for execution (initialized)';
    case 'VALIDATING':
      return 'Validating manifest & dataset specification';
    case 'QUEUED':
      return 'Queued — awaiting isolated worker process';
    case 'RUNNING':
      return 'Running scientific analysis pipeline';
    case 'CANCELLING':
      return 'Cancelling — stopping worker safely';
    case 'COMPLETED':
      return 'Completed — findings, RSI & provenance ready';
    case 'PARTIAL_FAILURE':
      return 'Partial scientific failure — inspect diagnostics';
    case 'CANCELLED':
      return 'Cancelled — execution stopped upon request';
    case 'FAILED':
      return 'Failed — execution halted';
    default:
      return 'Checking execution status';
  }
}

interface ExecutionMonitorViewProps {
  experimentId: string | null;
  onSelectExperiment: (id: string) => void;
  recentExperiments: ExperimentSummary[];
  onNavigateToStability: (id: string) => void;
  onNavigateToProvenance?: (id: string) => void;
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
}

export const ExecutionMonitorView: React.FC<ExecutionMonitorViewProps> = ({
  experimentId,
  onSelectExperiment,
  recentExperiments,
  onNavigateToStability,
  onNavigateToProvenance,
  isAuthenticated = true,
  onRequestAuth,
}) => {
  const queryClient = useQueryClient();
  const queryScope = useQueryScope();
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  // WebSocket live progress — only active while the experiment is RUNNING/VALIDATING/QUEUED.
  const wsToken = getAuthCredentials()?.apiKey;
  const { progress: wsProgress, connected: wsConnected, error: wsError } = useExperimentProgress(
    experimentId ?? undefined,
    wsToken
  );

  const {
    data: status,
    isLoading: statusLoading,
    error: statusError,
    refetch: refetchStatus,
  } = useQuery<ExperimentStatus>({
    queryKey: ['experimentStatus', experimentId, queryScope],
    queryFn: () => api.getExperimentStatus(experimentId!),
    enabled: Boolean(experimentId),
    refetchInterval: (query) => {
      if (query.state.error) return false;
      const data = query.state.data;
      if (!data) return 1500;
      if (data.is_terminal || TERMINAL_STATUSES.has(data.status)) {
        return false;
      }
      return 1500;
    },
  });

  const isStatusTerminal = Boolean(status && (status.is_terminal || TERMINAL_STATUSES.has(status.status)));

  useEffect(() => {
    if (!experimentId || !status || isStatusTerminal) {
      return;
    }
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [experimentId, status, isStatusTerminal]);

  const { data: events = [] } = useQuery<LifecycleEvent[]>({
    queryKey: ['experimentEvents', experimentId, queryScope],
    queryFn: () => api.getExperimentEvents(experimentId!),
    enabled: Boolean(experimentId),
    refetchInterval: () => {
      if (status && !isStatusTerminal) {
        return 1500;
      }
      return false;
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => api.cancelExperiment(experimentId!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['experimentStatus', experimentId] });
      queryClient.invalidateQueries({ queryKey: ['experimentEvents', experimentId] });
      queryClient.invalidateQueries({ queryKey: ['experimentsList'] });
    },
  });

  if (!experimentId) {
    return (
      <div className="max-w-4xl mx-auto py-12 px-4 text-center space-y-4">
        <Activity className="w-12 h-12 text-slate-600 mx-auto" />
        <h2 className="text-lg font-semibold text-slate-200">No Experiment Selected for Monitoring</h2>
        <p className="text-xs text-slate-400 max-w-md mx-auto">
          Select a recently launched run below or configure a new experiment from the navigation bar.
        </p>
        {recentExperiments.length > 0 && (
          <div className="pt-4 flex flex-wrap justify-center gap-2">
            {recentExperiments.slice(0, 5).map((exp) => (
              <button
                key={exp.experiment_id}
                type="button"
                onClick={() => onSelectExperiment(exp.experiment_id)}
                className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-200 border border-slate-700"
              >
                {exp.name} ({exp.status})
              </button>
            ))}
          </div>
        )}
        <div className="pt-6 text-left">
          <ControlledOrchestrationPanel isAuthenticated={isAuthenticated} onRequestAuth={onRequestAuth} />
        </div>
      </div>
    );
  }

  if (statusError) {
    return (
      <div className="max-w-5xl mx-auto py-6 px-4">
        <div role="alert" className="p-6 rounded-xl border border-rose-800 bg-rose-950/20 text-rose-300 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-sm">Failed to query experiment status</h3>
            <button
              type="button"
              onClick={() => void refetchStatus()}
              className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700 text-xs font-mono"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Retry Status Poll</span>
            </button>
          </div>
          <p className="text-xs font-mono">{extractFastApiErrorMessage(statusError)}</p>
        </div>
      </div>
    );
  }

  const currentStatus = status?.status || 'UNKNOWN';
  const isCompleted = currentStatus === 'COMPLETED';
  const isPartialFailure = currentStatus === 'PARTIAL_FAILURE';
  const isFailed = currentStatus === 'FAILED';
  const isCancelled = currentStatus === 'CANCELLED';
  const isCancelling = currentStatus === 'CANCELLING';
  const isActive = status ? !isStatusTerminal : false;

  const interruptedEvent = events.find((e) => e.event_type === 'INTERRUPTED_RECOVERY');
  const partialFailureEvent = events.find((e) => e.event_type === 'PARTIAL_FAILURE');

  const repTotal = status?.total_representations || 5;
  const compTotal = status?.total_comparisons || 4;
  const repProgress = status ? Math.round((status.completed_representations / repTotal) * 100) : 0;
  const compProgress = status ? Math.round((status.completed_comparisons / compTotal) * 100) : 0;

  let displayElapsedSec: number | null = status?.elapsed_seconds ?? null;
  if (!isStatusTerminal && (status?.started_at_utc || status?.created_at_utc)) {
    const startMs = Date.parse(status.started_at_utc || status.created_at_utc || '');
    if (Number.isFinite(startMs)) {
      displayElapsedSec = Math.max(0, (nowMs - startMs) / 1000);
    }
  }

  const stageCode = status?.current_stage || currentStatus;
  const stageLabel = status?.stage_label || fallbackStageLabel(currentStatus);

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      <div className="flex flex-col sm:flex-row sm:flex-wrap sm:items-center sm:justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-blue-400">
            <Activity className="w-4 h-4" />
            <span>EXECUTION TELEMETRY &amp; LIFECYCLE AUDIT</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight flex items-center space-x-3">
            <span className="font-mono text-lg text-slate-300">Run:</span>
            <span>{experimentId}</span>
          </h1>
          <div className="flex flex-wrap items-center gap-3 text-[11px] font-mono text-slate-400 mt-1">
            <span>Elapsed: <strong className="text-slate-200">{formatDurationSeconds(displayElapsedSec)}</strong></span>
            {status?.bootstrap_replications != null && (
              <span>Bootstrap Replications (B): <strong className="text-slate-200" data-testid="monitor-bootstrap-reps">{status.bootstrap_replications}</strong></span>
            )}
            {status?.last_updated_utc && (
              <span>Last Update: <strong className="text-slate-300">{status.last_updated_utc.replace('T', ' ').slice(0, 19)} UTC</strong></span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full">
          {recentExperiments.length > 1 && (
            <select
              value={experimentId}
              onChange={(e) => onSelectExperiment(e.target.value)}
              aria-label="Select monitored experiment"
              className="min-w-0 max-w-full px-3 py-1.5 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200 focus:outline-none"
            >
              {experimentId && !recentExperiments.some((exp) => exp.experiment_id === experimentId) && (
                <option value={experimentId}>{experimentId} (current)</option>
              )}
              {recentExperiments.map((exp) => (
                <option key={exp.experiment_id} value={exp.experiment_id}>
                  {exp.name} ({exp.status})
                </option>
              ))}
            </select>
          )}

          {isActive && (
            <button
              type="button"
              onClick={() => cancelMutation.mutate()}
              disabled={cancelMutation.isPending || isCancelling}
              className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded bg-rose-950/60 hover:bg-rose-900/60 border border-rose-800 text-rose-300 text-xs font-medium transition disabled:opacity-50"
            >
              <StopCircle className="w-3.5 h-3.5" />
              <span>{isCancelling ? 'Cancelling...' : 'Cancel Run'}</span>
            </button>
          )}

          {(isCompleted || (isPartialFailure && (status?.completed_representations || 0) > 0)) && (
            <button
              type="button"
              onClick={() => onNavigateToStability(experimentId)}
              className="inline-flex items-center space-x-1.5 px-4 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium shadow-md transition"
            >
              <span>View Stability Findings</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}

          {isStatusTerminal && onNavigateToProvenance && (
            <button
              type="button"
              onClick={() => onNavigateToProvenance(experimentId)}
              className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-xs font-medium transition"
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>Provenance &amp; Artifacts</span>
            </button>
          )}
        </div>
      </div>

      {/* Stage Banner */}
      {status && (
        <div
          data-testid="monitor-current-stage"
          className="rounded-lg border border-slate-800 bg-slate-900/60 px-4 py-2.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs font-mono"
        >
          <div className="flex items-center space-x-2 text-slate-300">
            <span className="text-slate-400 uppercase">Current Stage:</span>
            <span className="px-2 py-0.5 rounded bg-slate-950 border border-slate-700 text-cyan-300 font-semibold">
              {stageCode}
            </span>
            <span className="text-slate-200 font-sans">{stageLabel}</span>
          </div>
          {status.completed_at_utc && (
            <span className="text-[11px] text-slate-400">
              Completed: {status.completed_at_utc.replace('T', ' ').slice(0, 19)} UTC
            </span>
          )}
        </div>
      )}

      {/* Backend-Grounded 10-Stage Pipeline Tracker */}
      {status && (() => {
        const orderMap: Record<string, number> = {
          WAITING_FOR_EXECUTION: 0,
          DATASET_VALIDATION: 1,
          BASELINE_ANALYSIS: 3,
          ALTERNATIVE_ANALYSIS: 5,
          COMPARISON_AND_CLASSIFICATION: 7,
          ATTRIBUTION_AND_PROFILE: 9,
          COMPLETED: 10,
          PARTIAL_FAILURE: 10,
        };
        const activeRank = orderMap[stageCode] ?? (isCompleted ? 10 : 0);
        const steps = [
          { idx: 1, label: 'Dataset validation' },
          { idx: 2, label: 'Baseline representation' },
          { idx: 3, label: 'Baseline analysis' },
          { idx: 4, label: 'Alternative generation' },
          { idx: 5, label: 'Alternative analysis' },
          { idx: 6, label: 'Statistical comparison' },
          { idx: 7, label: 'Stability classification' },
          { idx: 8, label: 'Attribution' },
          { idx: 9, label: 'Provenance persistence' },
          { idx: 10, label: 'Finalization' },
        ];
        return (
          <div
            data-testid="monitor-stage-checklist"
            className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-2"
          >
            <div className="text-[11px] font-mono text-slate-400 uppercase">
              Backend Pipeline Milestones (Grounded in Authoritative Lifecycle Events)
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-[11px] font-mono">
              {steps.map((s) => {
                const done = isCompleted || activeRank > s.idx;
                const current = !isStatusTerminal && activeRank === s.idx;
                const halted = (isFailed || isCancelled) && activeRank === s.idx;
                return (
                  <div
                    key={s.idx}
                    className={`px-2.5 py-1.5 rounded border ${
                      done
                        ? 'border-emerald-700/50 bg-emerald-950/20 text-emerald-300'
                        : current
                          ? 'border-blue-500/60 bg-blue-950/30 text-blue-200 font-bold'
                          : halted
                            ? 'border-rose-700/60 bg-rose-950/25 text-rose-300'
                            : 'border-slate-800 bg-slate-950/50 text-slate-500'
                    }`}
                  >
                    {s.idx}. {s.label}
                  </div>
                );
              })}
            </div>
          </div>
        );
      })()}

      {/* WebSocket live progress bar — shown for all non-terminal states */}
      {!isStatusTerminal && experimentId && (
        <ExperimentProgressBar
          progress={wsProgress}
          connected={wsConnected}
          error={wsError}
          fallbackStatus={currentStatus}
        />
      )}
      {/* Show final progress bar snapshot after terminal state so user can see 100% / end state */}
      {isStatusTerminal && wsProgress && (
        <ExperimentProgressBar
          progress={wsProgress}
          connected={false}
          error={null}
          fallbackStatus={currentStatus}
        />
      )}

      {cancelMutation.isError && (
        <div role="alert" className="p-3 rounded-lg border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
          Cancel request failed: {extractFastApiErrorMessage(cancelMutation.error)}
        </div>
      )}

      {/* Interrupted Recovery Callout */}
      {interruptedEvent && (
        <div
          data-testid="interrupted-recovery-banner"
          className="rounded-xl border border-amber-700/60 bg-amber-950/30 p-4 text-amber-200 space-y-1.5 text-xs"
        >
          <div className="flex items-center space-x-2 text-amber-300 font-semibold">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>Interrupted Run Recovered on Backend Startup</span>
          </div>
          <p className="font-mono text-[11px] text-amber-200/90">
            {String(interruptedEvent.diagnostic_info?.reason || 'Execution was interrupted and safely marked FAILED on restart.')}
          </p>
        </div>
      )}

      {/* Distinct Cancellation Callout */}
      {(isCancelled || isCancelling) && (
        <div
          data-testid="monitor-cancelled-banner"
          className="rounded-xl border border-slate-700 bg-slate-900/70 p-4 text-slate-200 space-y-1.5 text-xs"
        >
          <div className="flex items-center space-x-2 text-slate-100 font-semibold">
            <StopCircle className="w-4 h-4 text-amber-300 shrink-0" />
            <span>{isCancelled ? 'Experiment Cancelled (Terminal State — Polling Stopped)' : 'Cancellation Requested'}</span>
          </div>
          <p className="font-mono text-[11px] text-slate-300">
            {status?.cancellation_reason || 'Execution halted safely upon cancellation request.'}
          </p>
        </div>
      )}

      {/* Failure / Partial Failure Diagnostic Banner */}
      {(isFailed || isPartialFailure || (!isCancelled && !isCancelling && status?.error_message)) && (
        <div
          className={`rounded-xl border p-4 sm:p-5 space-y-2 ${
            isPartialFailure
              ? 'border-amber-800/70 bg-amber-950/25 text-amber-200'
              : 'border-rose-900/60 bg-rose-950/30 text-rose-200'
          }`}
        >
          <div className="flex items-center space-x-2 font-semibold text-sm">
            <AlertTriangle className="w-5 h-5 flex-shrink-0" />
            <span>
              {isPartialFailure
                ? 'Partial Scientific Failure (Terminal State — Polling Stopped)'
                : 'Scientific Pipeline Execution Diagnostic'}
            </span>
          </div>
          <p className="text-xs font-mono bg-slate-950/80 p-3 rounded border border-slate-800 break-words">
            {status?.error_message ||
              (partialFailureEvent ? JSON.stringify(partialFailureEvent.diagnostic_info) : 'Pipeline halted. Inspect lifecycle stream below.')}
          </p>
        </div>
      )}

      {/* State & Metrics Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 space-y-1">
          <span className="text-xs font-mono text-slate-400">LIFECYCLE STATE</span>
          <div className="flex items-center space-x-2 pt-1">
            <span
              data-testid="monitor-lifecycle-status"
              className={`inline-flex items-center space-x-1 px-2.5 py-1 rounded text-xs font-mono font-bold ${
                isCompleted
                  ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30'
                  : isActive
                    ? 'bg-amber-500/10 text-amber-300 border border-amber-500/30 animate-pulse'
                    : isPartialFailure
                      ? 'bg-amber-600/20 text-amber-300 border border-amber-600/50'
                      : isFailed
                        ? 'bg-rose-500/10 text-rose-400 border border-rose-500/30'
                        : 'bg-slate-800 text-slate-300 border border-slate-700'
              }`}
            >
              {isCompleted && <CheckCircle2 className="w-3.5 h-3.5" />}
              {isActive && <Clock className="w-3.5 h-3.5 animate-spin" />}
              {(isFailed || isPartialFailure || isCancelled) && <XCircle className="w-3.5 h-3.5" />}
              <span>{statusLoading && !status ? 'LOADING...' : currentStatus}</span>
            </span>
          </div>
          <p data-testid="monitor-polling-state" className="text-[11px] text-slate-500 font-mono pt-1">
            {isStatusTerminal ? 'Terminal state — polling stopped' : 'Process worker active — polling'}
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 space-y-1">
          <div className="flex justify-between text-xs font-mono">
            <span className="text-slate-400">REPRESENTATIONS</span>
            <span className="text-slate-200">
              {status?.completed_representations ?? 0} / {repTotal}
            </span>
          </div>
          <div className="w-full bg-slate-950 rounded-full h-2 mt-2 border border-slate-800">
            <div className="bg-blue-500 h-2 rounded-full transition-all duration-300" style={{ width: `${repProgress}%` }} />
          </div>
          <p className="text-[11px] text-slate-500 font-mono pt-1">
            {status?.completed_representations ?? 0} of {repTotal} completed
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 space-y-1">
          <div className="flex justify-between text-xs font-mono">
            <span className="text-slate-400">PAIRED COMPARISONS</span>
            <span className="text-slate-200">
              {status?.completed_comparisons ?? 0} / {compTotal}
            </span>
          </div>
          <div className="w-full bg-slate-950 rounded-full h-2 mt-2 border border-slate-800">
            <div className="bg-purple-500 h-2 rounded-full transition-all duration-300" style={{ width: `${compProgress}%` }} />
          </div>
          <p className="text-[11px] text-slate-500 font-mono pt-1">
            {status?.completed_comparisons ?? 0} of {compTotal} TOST audits complete
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 space-y-1">
          <span className="text-xs font-mono text-slate-400">RECORDED EVENTS</span>
          <p className="text-base font-semibold text-slate-100 font-mono pt-1">{events.length} State Transitions</p>
          <p className="text-[11px] text-slate-500 font-mono">All transitions logged in SQLite WAL</p>
        </div>
      </div>

      {/* Live Event Stream */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden space-y-0">
        <div className="p-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Terminal className="w-4 h-4 text-blue-400" />
            <h2 className="text-sm font-semibold text-slate-200">Lifecycle State Transition Stream</h2>
          </div>
          <span className="text-xs font-mono text-slate-400">Chronological transition log</span>
        </div>

        {events.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500 font-mono">
            Awaiting first lifecycle transition event...
          </div>
        ) : (
          <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-slate-950/70 text-slate-400 uppercase text-[10px] border-b border-slate-800 sticky top-0">
                <tr>
                  <th className="py-2.5 px-4">Timestamp (UTC)</th>
                  <th className="py-2.5 px-4">Transition</th>
                  <th className="py-2.5 px-4">Event Type</th>
                  <th className="py-2.5 px-4">Diagnostics / Payload</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-300">
                {events.map((ev) => (
                  <tr key={ev.event_id} className="hover:bg-slate-800/20 transition">
                    <td className="py-2 px-4 whitespace-nowrap text-slate-400">
                      {ev.timestamp_utc.replace('T', ' ').slice(11, 23)}
                    </td>
                    <td className="py-2 px-4 whitespace-nowrap">
                      <span className="text-slate-400">{ev.previous_state || 'INITIAL'}</span>
                      <span className="mx-1 text-slate-600">&rarr;</span>
                      <span className="text-blue-400 font-semibold">{ev.new_state}</span>
                    </td>
                    <td className="py-2 px-4 whitespace-nowrap font-semibold text-slate-200">{ev.event_type}</td>
                    <td className="py-2 px-4 font-sans text-slate-400 text-[11px] truncate max-w-md">
                      {JSON.stringify(ev.diagnostic_info)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <ControlledOrchestrationPanel isAuthenticated={isAuthenticated} onRequestAuth={onRequestAuth} />
    </div>
  );
};
