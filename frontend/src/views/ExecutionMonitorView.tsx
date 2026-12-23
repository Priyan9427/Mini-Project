import React, { useState, useRef, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { getAuthCredentials } from '../api/authSession';
import {
  Activity, CheckCircle, XCircle, Clock, ChevronRight, KeyRound,
  StopCircle, ChevronDown, AlertTriangle,
} from 'lucide-react';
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
  if (status === 'PARTIAL_FAILURE') return <AlertTriangle className="w-5 h-5 text-amber-400" />;
  if (status === 'RUNNING') return <Activity className="w-5 h-5 text-amber-400 animate-pulse" />;
  return <Clock className="w-5 h-5 text-slate-400" />;
}

function fmtDuration(s: number | null | undefined) {
  if (s == null) return '—';
  if (s < 60) return `${s.toFixed(1)}s`;
  return `${Math.floor(s / 60)}m ${(s % 60).toFixed(0)}s`;
}

function fmtTime(iso: string) {
  return new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function eventStateColor(state: string) {
  if (['COMPLETED'].includes(state)) return 'text-emerald-400 bg-emerald-900/20 border-emerald-700/40';
  if (['FAILED', 'CANCELLED'].includes(state)) return 'text-red-400 bg-red-900/20 border-red-700/40';
  if (['PARTIAL_FAILURE'].includes(state)) return 'text-amber-400 bg-amber-900/20 border-amber-700/40';
  if (['RUNNING', 'QUEUED', 'VALIDATING'].includes(state)) return 'text-blue-400 bg-blue-900/20 border-blue-700/40';
  return 'text-slate-400 bg-slate-800/40 border-slate-700';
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
  const [showEvents, setShowEvents] = useState(false);
  const qc = useQueryClient();
  const isActive = (s: string) => ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING'].includes(s);
  const isCancellable = (s: string) => ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING'].includes(s);

  // ── WebSocket progress ────────────────────────────────────────────────────
  interface WsProgressMessage {
    experiment_id: string;
    status: string;
    is_terminal: boolean;
    progress_pct: number;
    completed_representations: number;
    total_representations: number;
    current_stage: string;
    stage_label: string;
    elapsed_seconds: number;
    message: string;
    timestamp_utc: string;
  }

  const [wsStatus, setWsStatus] = useState<WsProgressMessage | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    // Close any existing socket when experimentId changes
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setWsStatus(null);

    if (!experimentId || !isAuthenticated) return;

    // Only open WS for active experiments (we check the HTTP status or fall back to summary)
    const creds = getAuthCredentials();
    if (!creds?.apiKey) return;

    // Build WS URL dynamically from current location so it works on any host/port
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;
    const wsUrl = `${protocol}//${host}/api/v1/ws/experiments/${encodeURIComponent(experimentId)}/progress?token=${encodeURIComponent(creds.apiKey)}`;

    let ws: WebSocket;
    try {
      ws = new WebSocket(wsUrl);
    } catch {
      return;
    }
    wsRef.current = ws;

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data as string) as WsProgressMessage;
        setWsStatus(msg);
        if (msg.is_terminal) {
          // Terminal — invalidate HTTP queries to pick up final state / results
          qc.invalidateQueries({ queryKey: ['experimentStatus', experimentId] });
          qc.invalidateQueries({ queryKey: ['experimentsList'] });
          ws.close();
        }
      } catch {
        // Ignore malformed WS messages
      }
    };

    ws.onerror = () => {
      // WS unavailable — HTTP polling continues as fallback
      wsRef.current = null;
    };

    ws.onclose = () => {
      wsRef.current = null;
    };

    return () => {
      ws.close();
      wsRef.current = null;
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [experimentId, isAuthenticated]);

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

  const { data: events = [] } = useQuery({
    queryKey: ['experimentEvents', experimentId],
    queryFn: () => api.getExperimentEvents(experimentId!),
    enabled: isAuthenticated && Boolean(experimentId) && showEvents,
    refetchInterval: () => {
      if (!status) return false;
      return isActive(status.status) ? 3000 : false;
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
  const currentStatus = wsStatus?.status ?? status?.status ?? exp?.status ?? null;

  // Prefer WS-sourced progress when available; fall back to HTTP status
  const repsDone = wsStatus?.completed_representations ?? status?.completed_representations ?? 0;
  const repsTotal = wsStatus?.total_representations ?? status?.total_representations ?? 0;
  const wsProgress = wsStatus?.progress_pct != null ? Math.round(wsStatus.progress_pct) : null;
  const httpProgress = repsTotal > 0 ? Math.round((repsDone / repsTotal) * 100) : null;
  const progress = wsProgress ?? httpProgress;
  const stageLabel = wsStatus?.stage_label ?? wsStatus?.message ?? status?.stage_label ?? 'Running…';
  const currentStage = wsStatus?.current_stage ?? status?.current_stage;

  return (
    <div className="max-w-4xl mx-auto py-6 px-4 space-y-5">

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
        <>
          {/* Main status card */}
          <div className="rounded-xl border border-slate-800 bg-slate-900 overflow-hidden">
            {/* Header */}
            <div className="px-6 py-4 border-b border-slate-800 flex items-center gap-3">
              {currentStatus && statusIcon(currentStatus)}
              <div className="flex-1 min-w-0">
                <div className="text-base font-semibold text-white truncate">
                  {exp?.name ?? experimentId.slice(0, 24)}
                </div>
                {exp?.research_question && (
                  <div className="text-xs text-slate-400 italic truncate">{exp.research_question}</div>
                )}
                <div className={`text-sm font-mono ${currentStatus ? statusColor(currentStatus) : 'text-slate-500'}`}>
                  {currentStatus ?? 'Unknown'}
                  {exp?.execution_mode === 'synthetic' && (
                    <span className="ml-2 text-amber-600/70 text-xs">· synthetic</span>
                  )}
                </div>
              </div>
              <div className="shrink-0 text-xs font-mono text-slate-500">
                {exp?.experiment_id.slice(0, 12)}…
              </div>
            </div>

            <div className="p-5 space-y-4">
              {/* Progress bar */}
              {currentStatus && isActive(currentStatus) && (
                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs text-slate-400 font-mono">
                    <span className="flex items-center gap-1.5">
                      {wsRef.current && wsRef.current.readyState === WebSocket.OPEN && (
                        <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" title="WebSocket live" />
                      )}
                      {stageLabel}
                    </span>
                    <span>{progress != null ? `${progress}%` : '…'}</span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-blue-500 transition-all duration-500"
                      style={{ width: progress != null ? `${progress}%` : '30%' }}
                    />
                  </div>
                  <div className="text-xs text-slate-500 font-mono">
                    {repsDone}/{repsTotal} representations complete
                    {currentStage ? ` · ${currentStage}` : ''}
                  </div>
                </div>
              )}

              {/* Stat grid */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
                {exp?.created_at_utc && (
                  <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                    <div className="text-slate-500 uppercase mb-0.5">Created</div>
                    <div className="text-slate-200">{fmtTime(exp.created_at_utc)}</div>
                  </div>
                )}
                {exp?.started_at_utc && (
                  <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                    <div className="text-slate-500 uppercase mb-0.5">Started</div>
                    <div className="text-slate-200">{fmtTime(exp.started_at_utc)}</div>
                  </div>
                )}
                {(exp?.duration_seconds != null || status?.elapsed_seconds != null) && (
                  <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                    <div className="text-slate-500 uppercase mb-0.5">
                      {exp?.duration_seconds != null ? 'Duration' : 'Elapsed'}
                    </div>
                    <div className="text-slate-200">
                      {fmtDuration(exp?.duration_seconds ?? status?.elapsed_seconds)}
                    </div>
                  </div>
                )}
                {currentStatus === 'COMPLETED' && exp?.rsi_score != null && (
                  <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                    <div className="text-slate-500 uppercase mb-0.5">RSI</div>
                    <div className="text-blue-300">{exp.rsi_score.toFixed(4)}</div>
                  </div>
                )}
                {currentStatus === 'COMPLETED' && exp?.overall_stability && (
                  <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                    <div className="text-slate-500 uppercase mb-0.5">Stability</div>
                    <div className={`font-semibold ${
                      exp.overall_stability === 'STABLE' ? 'text-emerald-400'
                      : exp.overall_stability === 'INCONCLUSIVE' ? 'text-amber-400'
                      : 'text-red-400'
                    }`}>{exp.overall_stability}</div>
                  </div>
                )}
                {status?.bootstrap_replications != null && (
                  <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800">
                    <div className="text-slate-500 uppercase mb-0.5">Bootstrap B</div>
                    <div className="text-slate-200">{status.bootstrap_replications}</div>
                  </div>
                )}
              </div>

              {/* Error */}
              {(exp?.error_message || status?.error_message || cancelError) && (
                <div className="p-3 rounded-lg bg-red-950/30 border border-red-800/40 text-xs text-red-300 font-mono">
                  {exp?.error_message ?? status?.error_message ?? cancelError}
                </div>
              )}

              {/* Actions */}
              <div className="flex gap-3 flex-wrap">
                {(currentStatus === 'COMPLETED' ||
                  currentStatus === 'PARTIAL_FAILURE' ||
                  (currentStatus === 'FAILED' && exp?.is_partial_scientific_failure)) && (
                  <button
                    onClick={() => onNavigateToResults(experimentId)}
                    className="flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold text-sm transition-colors"
                  >
                    View Results <ChevronRight className="w-4 h-4" />
                  </button>
                )}
                {currentStatus && isCancellable(currentStatus) && (
                  <button
                    onClick={() => { setCancelError(null); cancelMutation.mutate(experimentId); }}
                    disabled={cancelMutation.isPending}
                    className="flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border border-red-700/50 bg-red-950/20 hover:bg-red-950/40 text-red-300 text-sm font-medium transition-colors disabled:opacity-50"
                  >
                    <StopCircle className="w-4 h-4" />
                    {cancelMutation.isPending ? 'Cancelling…' : 'Cancel'}
                  </button>
                )}
              </div>
            </div>
          </div>

          {/* Lifecycle Events */}
          <div className="rounded-xl border border-slate-800 bg-slate-900 overflow-hidden">
            <button
              onClick={() => setShowEvents(!showEvents)}
              className="w-full px-5 py-3 border-b border-slate-800 flex items-center justify-between text-sm font-semibold text-slate-200 hover:bg-slate-800/40 transition-colors"
            >
              <span className="flex items-center gap-2">
                <Activity className="w-4 h-4 text-blue-400" />
                Lifecycle Events
                {status?.events_count != null && (
                  <span className="text-xs text-slate-500 font-mono">({status.events_count})</span>
                )}
              </span>
              {showEvents
                ? <ChevronDown className="w-4 h-4 text-slate-400" />
                : <ChevronRight className="w-4 h-4 text-slate-400" />
              }
            </button>

            {showEvents && (
              events.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-500 font-mono">No events yet.</div>
              ) : (
                <div className="divide-y divide-slate-800/60 max-h-72 overflow-y-auto">
                  {[...events].reverse().map((ev) => (
                    <div key={ev.event_id} className="px-5 py-2.5 flex items-start gap-3 hover:bg-slate-800/20">
                      <div className="text-xs text-slate-500 font-mono whitespace-nowrap pt-0.5 w-20 shrink-0">
                        {fmtTime(ev.timestamp_utc)}
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-[11px] font-mono border ${eventStateColor(ev.new_state)}`}>
                            {ev.new_state}
                          </span>
                          {ev.previous_state && (
                            <span className="text-xs text-slate-600 font-mono">← {ev.previous_state}</span>
                          )}
                          <span className="text-xs text-slate-500 font-mono">{ev.event_type}</span>
                        </div>
                        {Object.keys(ev.diagnostic_info || {}).length > 0 && (
                          <div className="mt-0.5 text-[11px] text-slate-600 font-mono truncate">
                            {Object.entries(ev.diagnostic_info)
                              .slice(0, 3)
                              .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
                              .join(' · ')}
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )
            )}
          </div>
        </>
      )}
    </div>
  );
};
