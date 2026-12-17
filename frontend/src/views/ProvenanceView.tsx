import React, { useEffect, useRef, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  ShieldCheck,
  Download,
  Copy,
  Check,
  FileCode,
  Cpu,
  Database,
  RefreshCw,
  Hash,
  Play,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  FileText,
  StopCircle,
  Clock
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ArtifactMetadata,
  type Provenance,
  type ExperimentSummary,
  type ReplayJobStatus,
  type RepresentationCapabilities,
} from '../api/client';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import { useQueryScope } from '../api/queryScope';

interface ProvenanceViewProps {
  experimentId: string | null;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string) => void;
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

function presentOrNa(val: unknown): string {
  if (val === null || val === undefined) return 'Not available';
  const s = String(val).trim();
  return s.length > 0 ? s : 'Not available';
}

export const ProvenanceView: React.FC<ProvenanceViewProps> = (props) => (
  <ProvenanceViewBody key={props.experimentId ?? '__none__'} {...props} />
);

const ProvenanceViewBody: React.FC<ProvenanceViewProps> = ({
  experimentId,
  recentExperiments,
  onSelectExperiment,
  capabilities = null,
  capabilitiesLoading = false,
  capabilitiesError = null,
}) => {
  const queryClient = useQueryClient();
  const queryScope = useQueryScope();
  const replayStorageKey = experimentId ? `oceanx_active_replay_${queryScope}_${experimentId}` : null;
  const [copied, setCopied] = useState(false);
  const copyTimerRef = useRef<number | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [downloadNotice, setDownloadNotice] = useState<string | null>(null);
  const [downloadBusy, setDownloadBusy] = useState<string | null>(null);
  const [activeReplayId, setActiveReplayId] = useState<string | null>(() => {
    if (!replayStorageKey || typeof window === 'undefined') return null;
    return window.sessionStorage.getItem(replayStorageKey);
  });
  const [launchingNewReplay, setLaunchingNewReplay] = useState(false);
  const [replayError, setReplayError] = useState<string | null>(null);
  const invalidatedTerminalsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null && typeof window !== 'undefined') {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const {
    data: provenance,
    isLoading,
    error,
    refetch: refetchProvenance,
  } = useQuery<Provenance>({
    queryKey: ['provenance', experimentId, queryScope],
    queryFn: () => api.getProvenance(experimentId!),
    enabled: Boolean(experimentId),
  });

  const {
    data: artifacts = [],
    isLoading: artifactsLoading,
    error: artifactsError,
    refetch: refetchArtifacts,
  } = useQuery<ArtifactMetadata[]>({
    queryKey: ['artifacts', experimentId, queryScope],
    queryFn: () => api.listArtifacts(experimentId!),
    enabled: Boolean(experimentId),
  });

  const {
    data: replayHistory = [],
    error: replayHistoryError,
    refetch: refetchReplayHistory,
  } = useQuery<ReplayJobStatus[]>({
    queryKey: ['replayJobs', experimentId, queryScope],
    queryFn: () => api.listReplayJobs(experimentId!),
    enabled: Boolean(experimentId),
  });

  const autoSelectedJob =
    !launchingNewReplay && !activeReplayId && replayHistory.length > 0
      ? (replayHistory.find((r) => !r.is_terminal) ?? replayHistory[0])
      : null;
  const effectiveReplayId = launchingNewReplay ? null : (activeReplayId ?? autoSelectedJob?.replay_id ?? null);

  useEffect(() => {
    if (!replayStorageKey || !effectiveReplayId || typeof window === 'undefined') return;
    window.sessionStorage.setItem(replayStorageKey, effectiveReplayId);
  }, [replayStorageKey, effectiveReplayId]);

  const {
    data: polledReplayJob,
    error: replayPollError,
  } = useQuery<ReplayJobStatus>({
    queryKey: ['replayJobStatus', experimentId, effectiveReplayId, queryScope],
    queryFn: async () => {
      try {
        return await api.getReplayJobStatus(experimentId!, effectiveReplayId!);
      } catch (err) {
        const errStatus = (err as { response?: { status?: number } } | null)?.response?.status;
        if (errStatus === 404 && replayStorageKey && typeof window !== 'undefined') {
          window.sessionStorage.removeItem(replayStorageKey);
        }
        throw err;
      }
    },
    enabled: Boolean(experimentId && effectiveReplayId),
    initialData: autoSelectedJob ?? undefined,
    refetchInterval: (query) => {
      const err = query.state.error as { response?: { status?: number } } | null;
      const errStatus = err?.response?.status;
      if (errStatus === 401 || errStatus === 403 || errStatus === 404 || errStatus === 410) {
        return false;
      }
      if (query.state.error && query.state.errorUpdateCount >= 5) {
        return false;
      }
      const data = query.state.data;
      if (!data) return 1500;
      return data.is_terminal ? false : 1500;
    },
  });

  const activeReplayJob = launchingNewReplay ? undefined : (polledReplayJob ?? autoSelectedJob ?? undefined);
  const replayResult = launchingNewReplay ? null : (activeReplayJob?.result ?? null);
  // A FAILED replay without mismatches compared nothing: the run produced no finding, or
  // the replay stopped early. Its false parity flags do not mean that values diverged.
  const parityNotAssessed = replayResult?.replay_status === 'FAILED' && replayResult.mismatches.length === 0;

  useEffect(() => {
    if (!experimentId || !activeReplayJob?.is_terminal) return;
    const key = `${experimentId}:${activeReplayJob.replay_id}`;
    if (invalidatedTerminalsRef.current.has(key)) return;
    invalidatedTerminalsRef.current.add(key);
    queryClient.invalidateQueries({ queryKey: ['provenance', experimentId] });
    queryClient.invalidateQueries({ queryKey: ['replayJobs', experimentId] });
  }, [activeReplayJob?.is_terminal, activeReplayJob?.replay_id, experimentId, queryClient]);

  const startReplayMutation = useMutation({
    mutationFn: () => api.startReplayJob(experimentId!),
    onMutate: () => {
      setReplayError(null);
      setLaunchingNewReplay(true);
    },
    onSuccess: (job) => {
      setLaunchingNewReplay(false);
      setActiveReplayId(job.replay_id);
      if (replayStorageKey && typeof window !== 'undefined') {
        window.sessionStorage.setItem(replayStorageKey, job.replay_id);
      }
      queryClient.setQueryData(['replayJobStatus', experimentId, job.replay_id, queryScope], job);
      queryClient.invalidateQueries({ queryKey: ['replayJobs', experimentId] });
    },
    onError: (err) => {
      setLaunchingNewReplay(false);
      setReplayError(extractFastApiErrorMessage(err));
    },
  });

  const cancelReplayMutation = useMutation({
    mutationFn: () => api.cancelReplayJob(experimentId!, effectiveReplayId!),
    onSuccess: (job) => {
      queryClient.setQueryData(['replayJobStatus', experimentId, job.replay_id, queryScope], job);
      queryClient.invalidateQueries({ queryKey: ['replayJobs', experimentId] });
    },
    onError: (err) => {
      setReplayError(extractFastApiErrorMessage(err));
    },
  });

  const isReplayActive = Boolean(activeReplayJob && !activeReplayJob.is_terminal) || startReplayMutation.isPending;
  const currentExperiment = experimentId
    ? recentExperiments.find((e) => e.experiment_id === experimentId)
    : undefined;
  const isExperimentActive = Boolean(
    currentExperiment &&
      ['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING'].includes(currentExperiment.status)
  );

  const handleCopyJson = () => {
    if (!provenance || typeof navigator === 'undefined' || !navigator.clipboard?.writeText) return;
    navigator.clipboard
      .writeText(JSON.stringify(provenance, null, 2))
      .then(() => {
        setCopied(true);
        if (copyTimerRef.current !== null && typeof window !== 'undefined') {
          window.clearTimeout(copyTimerRef.current);
        }
        copyTimerRef.current = window.setTimeout(() => setCopied(false), 2000);
      })
      .catch(() => {
        setCopied(false);
      });
  };

  const handleExportDownload = async (format: 'json' | 'csv' | 'markdown') => {
    if (!experimentId || downloadBusy) return;
    setDownloadError(null);
    setDownloadNotice(null);
    setDownloadBusy(`export-${format}`);
    try {
      const fn = await api.downloadExport(experimentId, format);
      setDownloadNotice(`Downloaded ${fn}`);
    } catch (err) {
      setDownloadError(extractFastApiErrorMessage(err));
    } finally {
      setDownloadBusy(null);
    }
  };

  const handleArtifactDownload = async (artifact: ArtifactMetadata) => {
    if (!experimentId || downloadBusy) return;
    setDownloadError(null);
    setDownloadNotice(null);
    setDownloadBusy(artifact.artifact_id);
    try {
      const fn = await api.downloadArtifact(experimentId, artifact.artifact_id, artifact.filename);
      setDownloadNotice(`Downloaded ${fn}`);
    } catch (err) {
      setDownloadError(extractFastApiErrorMessage(err));
    } finally {
      setDownloadBusy(null);
    }
  };

  if (!experimentId) {
    return (
      <div className="max-w-4xl mx-auto py-8 px-4 space-y-6">
        <ScientificScopeDisclosure
          capabilities={capabilities}
          capabilitiesLoading={capabilitiesLoading}
          capabilitiesError={capabilitiesError}
          context="provenance"
          variant="compact"
        />
        <div className="py-4 text-center space-y-4">
          <ShieldCheck className="w-12 h-12 text-slate-600 mx-auto" />
          <h2 className="text-lg font-semibold text-slate-200">No Experiment Selected</h2>
          <p className="text-xs text-slate-400">Select an experiment to inspect cryptographic provenance, artifacts, and replay verification.</p>
          {recentExperiments.length > 0 && (
            <div className="pt-4 flex flex-wrap justify-center gap-2">
              {recentExperiments.map((exp) => (
                <button
                  key={exp.experiment_id}
                  type="button"
                  onClick={() => onSelectExperiment(exp.experiment_id)}
                  className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-200"
                >
                  {exp.name}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  const srcProv = (provenance?.source_provenance || {}) as Record<string, unknown>;
  const analProv = (provenance?.analysis_provenance || {}) as Record<string, unknown>;
  const softProv = (provenance?.software_provenance || {}) as Record<string, unknown>;
  const depVersions = (softProv.dependency_versions || {}) as Record<string, unknown>;
  const depEntries = Object.entries(depVersions);

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      {/* Header, Experiment Selector, Authenticated Exports & Replay */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-blue-400">
            <ShieldCheck className="w-4 h-4" />
            <span>CRYPTOGRAPHIC PROVENANCE, ARTIFACTS &amp; REPLAY</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
            Scientific Provenance &amp; Verification
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            RFC 8785 Canonical SHA-256 Digests &amp; Authenticated Re-Execution Verification
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full">
          {recentExperiments.length > 1 && (
            <select
              value={experimentId}
              onChange={(e) => {
                onSelectExperiment(e.target.value);
              }}
              aria-label="Select provenance experiment"
              className="min-w-0 max-w-full w-full sm:w-auto px-3 py-1.5 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200 focus:outline-none"
            >
              {experimentId && !recentExperiments.some((exp) => exp.experiment_id === experimentId) && (
                <option value={experimentId}>{experimentId} (current)</option>
              )}
              {recentExperiments.map((exp) => (
                <option key={exp.experiment_id} value={exp.experiment_id}>
                  {exp.name}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={() => handleExportDownload('json')}
            disabled={downloadBusy !== null}
            className="inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-mono text-slate-200 transition disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export JSON</span>
          </button>

          <button
            type="button"
            onClick={() => handleExportDownload('csv')}
            disabled={downloadBusy !== null}
            className="inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-mono text-slate-200 transition disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export CSV</span>
          </button>

          <button
            type="button"
            onClick={() => handleExportDownload('markdown')}
            disabled={downloadBusy !== null}
            className="inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-mono text-slate-200 transition disabled:opacity-50"
          >
            <FileText className="w-3.5 h-3.5" />
            <span>Export Markdown</span>
          </button>

          <button
            type="button"
            onClick={() => startReplayMutation.mutate()}
            disabled={isReplayActive || isExperimentActive}
            data-testid="trigger-replay-button"
            title={
              isExperimentActive
                ? 'Replay verification requires a terminal experiment so persisted artifacts are complete.'
                : 'Re-execute the experiment in an isolated worker and verify numerical parity.'
            }
            className="inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3.5 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-xs font-mono text-white font-semibold transition shadow-sm disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5 fill-current" />
            <span>
              {isExperimentActive
                ? 'Awaiting Run Completion'
                : isReplayActive
                  ? 'Replay Active...'
                  : 'Verify Replay'}
            </span>
          </button>
        </div>
      </div>

      <ScientificScopeDisclosure
        capabilities={capabilities}
        capabilitiesLoading={capabilitiesLoading}
        capabilitiesError={capabilitiesError}
        context="provenance"
        variant="compact"
      />

      {downloadError && (
        <div role="alert" className="p-3 rounded-lg border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
          Download failed: {downloadError}
        </div>
      )}

      {downloadNotice && (
        <div
          role="status"
          data-testid="provenance-download-notice"
          className="p-3 rounded-lg border border-emerald-800/60 bg-emerald-950/20 text-emerald-200 text-xs font-mono"
        >
          {downloadNotice}
        </div>
      )}

      {replayHistoryError && (
        <div role="alert" className="p-3 rounded-lg border border-amber-800 bg-amber-950/30 text-amber-200 text-xs font-mono flex flex-wrap items-center justify-between gap-2">
          <span>Replay history unavailable: {extractFastApiErrorMessage(replayHistoryError)}</span>
          <button
            type="button"
            onClick={() => void refetchReplayHistory()}
            className="inline-flex items-center space-x-1 px-2 py-0.5 rounded bg-amber-900/40 hover:bg-amber-900/60 border border-amber-700"
          >
            <RefreshCw className="w-3 h-3" />
            <span>Retry Replay History</span>
          </button>
        </div>
      )}

      {replayError && (
        <div role="alert" className="p-3 rounded-lg border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
          Replay error: {replayError}
        </div>
      )}

      {replayPollError && !activeReplayJob && (
        <div role="alert" className="p-3 rounded-lg border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
          Replay status polling failed: {extractFastApiErrorMessage(replayPollError)}
        </div>
      )}

      {activeReplayJob && (!activeReplayJob.is_terminal || activeReplayJob.status === 'CANCELLED' || (!replayResult && activeReplayJob.status === 'FAILED')) && (
        <div
          data-testid="replay-progress-panel"
          className={`rounded-xl border p-4 space-y-2 text-xs font-mono ${
            activeReplayJob.status === 'CANCELLED'
              ? 'border-slate-700 bg-slate-900/70 text-slate-200'
              : activeReplayJob.status === 'FAILED'
                ? 'border-rose-800 bg-rose-950/30 text-rose-200'
                : 'border-blue-800/60 bg-blue-950/20 text-blue-100'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center space-x-2">
              {activeReplayJob.is_terminal ? (
                <XCircle className="w-4 h-4 text-rose-400 shrink-0" />
              ) : (
                <Clock className="w-4 h-4 text-blue-400 animate-spin shrink-0" />
              )}
              <span className="font-bold">Replay Job {activeReplayJob.replay_id}: {activeReplayJob.status}</span>
              <span className="px-2 py-0.5 rounded bg-slate-950 border border-slate-700 text-[11px] text-cyan-300">
                {activeReplayJob.stage}
              </span>
            </div>
            <div className="flex items-center space-x-3">
              {activeReplayJob.elapsed_seconds != null && (
                <span className="text-slate-300">Elapsed: {activeReplayJob.elapsed_seconds.toFixed(1)}s</span>
              )}
              {!activeReplayJob.is_terminal && (
                <button
                  type="button"
                  onClick={() => cancelReplayMutation.mutate()}
                  disabled={cancelReplayMutation.isPending || activeReplayJob.status === 'CANCELLING'}
                  data-testid="cancel-replay-button"
                  className="inline-flex items-center space-x-1 px-2.5 py-1 rounded bg-rose-950/70 hover:bg-rose-900/70 border border-rose-700 text-rose-200 text-[11px] disabled:opacity-50"
                >
                  <StopCircle className="w-3.5 h-3.5" />
                  <span>{activeReplayJob.status === 'CANCELLING' ? 'Cancelling...' : 'Cancel Replay'}</span>
                </button>
              )}
            </div>
          </div>
          <p className="font-sans text-slate-300 text-xs">{activeReplayJob.stage_label}</p>
          {activeReplayJob.worker_pid != null && (
            <div className="text-[11px] text-slate-400">Worker PID: {activeReplayJob.worker_pid}</div>
          )}
          {(activeReplayJob.cleanup_pending || activeReplayJob.recovery_pending) && (
            <div className="text-[11px] text-amber-300">
              Temporary replay workspace preserved pending confirmed worker reap cleanup.
            </div>
          )}
          {replayPollError && !activeReplayJob.is_terminal && (
            <div className="text-[11px] text-amber-300">
              Transient poll error ({extractFastApiErrorMessage(replayPollError)}) — backend worker continues independently; polling continues.
            </div>
          )}
          {activeReplayJob.error_message && (
            <div className="p-2 rounded bg-slate-950/80 border border-slate-800 text-[11px] text-rose-200">
              {activeReplayJob.error_message}
            </div>
          )}
        </div>
      )}

      {/* Replay Verification Result Panel */}
      {replayResult && (
        <div
          data-testid="replay-verification-panel"
          className={`rounded-xl border p-5 space-y-4 ${
            replayResult.replay_status === 'VERIFIED'
              ? 'border-emerald-700/60 bg-emerald-950/20'
              : replayResult.replay_status === 'NUMERICAL_MISMATCH'
                ? 'border-amber-700/60 bg-amber-950/25'
                : 'border-rose-800 bg-rose-950/30'
          }`}
        >
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-800 pb-3">
            <div className="flex items-center space-x-2">
              {replayResult.replay_status === 'VERIFIED' ? (
                <CheckCircle2 className="w-5 h-5 text-emerald-400" />
              ) : replayResult.replay_status === 'NUMERICAL_MISMATCH' ? (
                <AlertTriangle className="w-5 h-5 text-amber-400" />
              ) : (
                <XCircle className="w-5 h-5 text-rose-400" />
              )}
              <div>
                <h2 className="text-sm font-bold text-white">
                  Replay Execution &amp; Parity Verification: {replayResult.replay_status}
                </h2>
                <p className="text-[11px] font-mono text-slate-400">
                  Replay ID: {replayResult.replay_id} &bull; Executed: {replayResult.executed_at_utc}
                </p>
              </div>
            </div>
            <span className="px-2.5 py-1 rounded bg-slate-950 border border-slate-800 text-xs font-mono text-slate-200">
              Tol: {replayResult.tolerance.toExponential(1)}
            </span>
          </div>

          <p className="text-[10px] text-slate-400 leading-relaxed">
            Replay verification establishes byte and numerical reproducibility of persisted records.
            A VERIFIED replay is not scientific acceptance, calibration acceptance or empirical
            validation, and it does not upgrade any provisional finding.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs font-mono">
            <div className="p-3 rounded bg-slate-950/70 border border-slate-800">
              <span className="text-[10px] text-slate-400 block">EXECUTION / REPLAY STATUS</span>
              <span className="font-bold text-slate-100">{replayResult.replay_status}</span>
              <span className="block text-[10px] text-slate-500 mt-0.5">
                Worker PID: {replayResult.worker_pid ?? 'Not available'}
              </span>
            </div>
            <div className="p-3 rounded bg-slate-950/70 border border-slate-800">
              <span className="text-[10px] text-slate-400 block">MANIFEST HASH VERIFIED</span>
              <span className={`font-bold ${replayResult.manifest_hash_verified ? 'text-emerald-400' : 'text-rose-400'}`}>
                {replayResult.manifest_hash_verified ? 'VERIFIED' : 'MISMATCH'}
              </span>
              <span className="block text-[10px] text-slate-500 truncate mt-0.5">
                Computed: {replayResult.computed_manifest_hash || 'Not available'}
              </span>
            </div>
            <div className="p-3 rounded bg-slate-950/70 border border-slate-800">
              <span className="text-[10px] text-slate-400 block">NUMERICAL PARITY</span>
              <span
                data-testid="replay-numerical-parity"
                className={`font-bold ${
                  parityNotAssessed
                    ? 'text-slate-300'
                    : replayResult.numerical_parity_verified
                      ? 'text-emerald-400'
                      : 'text-amber-300'
                }`}
              >
                {parityNotAssessed ? 'NOT ASSESSED' : replayResult.numerical_parity_verified ? 'MATCHED' : 'DIVERGED'}
              </span>
              <span className="block text-[10px] text-slate-500 mt-0.5">
                Max Diff:{' '}
                {!parityNotAssessed && replayResult.max_numerical_diff != null
                  ? replayResult.max_numerical_diff.toExponential(3)
                  : 'Not available'}
              </span>
            </div>
            <div className="p-3 rounded bg-slate-950/70 border border-slate-800">
              <span className="text-[10px] text-slate-400 block">CLASSIFICATION PARITY</span>
              <span
                data-testid="replay-classification-parity"
                className={`font-bold ${
                  parityNotAssessed
                    ? 'text-slate-300'
                    : replayResult.classification_parity_verified
                      ? 'text-emerald-400'
                      : 'text-rose-400'
                }`}
              >
                {parityNotAssessed
                  ? 'NOT ASSESSED'
                  : replayResult.classification_parity_verified
                    ? 'MATCHED'
                    : 'MISMATCHED'}
              </span>
              <span className="block text-[10px] text-slate-500 truncate mt-0.5">
                Prov SHA: {replayResult.replay_provenance_sha256 ? `${replayResult.replay_provenance_sha256.slice(0, 16)}...` : 'Not available'}
              </span>
            </div>
          </div>

          {replayResult.error_message && (
            <div className="p-2.5 rounded bg-rose-950/50 border border-rose-800 text-xs font-mono text-rose-200">
              {replayResult.error_message}
            </div>
          )}

          {replayResult.mismatches.length > 0 && (
            <div className="p-3 rounded bg-slate-950/80 border border-amber-800/60 text-xs font-mono text-amber-200 space-y-1">
              <div className="font-bold">Observed Numerical / Classification Mismatches:</div>
              {replayResult.mismatches.map((m, idx) => (
                <div key={idx}>&bull; {m}</div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Provenance Section */}
      {isLoading ? (
        <div className="flex flex-col items-center justify-center min-h-[240px] space-y-3">
          <RefreshCw className="w-7 h-7 text-blue-400 animate-spin" />
          <p className="text-sm font-mono text-slate-400">Verifying cryptographic integrity &amp; compiling provenance...</p>
        </div>
      ) : error || !provenance ? (
        <div role="alert" className="p-5 rounded-xl border border-amber-800 bg-amber-950/20 text-amber-200 text-xs font-mono space-y-3">
          <p>Provenance record unavailable: {extractFastApiErrorMessage(error)}</p>
          <button
            type="button"
            onClick={() => void refetchProvenance()}
            className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-amber-900/40 hover:bg-amber-900/60 border border-amber-700"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry Provenance Loading</span>
          </button>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-2">
              <div className="flex items-center space-x-2 text-xs font-mono text-blue-400">
                <Hash className="w-4 h-4" />
                <span>PROVENANCE CANONICAL SHA-256</span>
              </div>
              <p className="font-mono text-xs text-blue-300 break-all bg-slate-950 p-2.5 rounded border border-slate-800">
                {presentOrNa(provenance.canonical_sha256)}
              </p>
              <div className="text-[11px] font-mono text-slate-400 space-y-0.5">
                <div>Model: {presentOrNa(analProv.model_identifier)}</div>
                <div>
                  PROT: {analProv.prot_threshold != null ? `±${analProv.prot_threshold} °C/yr` : 'Not available'} &bull;{' '}
                  Bootstraps: {presentOrNa(analProv.bootstrap_replications)} &bull; Seed: {presentOrNa(analProv.random_seed)}
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-2">
              <div className="flex items-center space-x-2 text-xs font-mono text-emerald-400">
                <Database className="w-4 h-4" />
                <span>SOURCE DATASET PROVENANCE</span>
              </div>
              <div className="text-xs font-mono space-y-1 bg-slate-950 p-2.5 rounded border border-slate-800 text-slate-300">
                <div>Dataset: <span className="text-slate-100">{presentOrNa(srcProv.dataset_name)}</span></div>
                <div>Provider / Product: <span className="text-slate-100">{presentOrNa(srcProv.dataset_provider)} / {presentOrNa(srcProv.product_type)}</span></div>
                <div>Source File: <span className="text-slate-100">{presentOrNa(srcProv.source_file_name)}</span></div>
                <div>Checksum (SHA-256): <span className="text-emerald-400 break-all">{presentOrNa(srcProv.source_file_checksum)}</span></div>
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
            <div className="text-sm font-semibold text-slate-200">
              Verified Provenance Lineage Chain
            </div>
            <div
              data-testid="provenance-lineage-chain"
              className="flex flex-wrap items-center gap-2 text-[11px] font-mono"
            >
              {[
                { label: 'Dataset', sub: presentOrNa(srcProv.dataset_name) },
                { label: 'Baseline (REP_0)', sub: '0.25° Daily' },
                { label: 'Representations', sub: `${artifacts.filter((a) => a.artifact_type === 'netcdf_dataset').length} saved` },
                { label: 'Analysis', sub: presentOrNa(analProv.model_identifier) },
                { label: 'Comparisons', sub: 'TOST / PMBB / Method A' },
                { label: 'Classification', sub: 'Stable / Inconclusive / Unstable / Reversal' },
                { label: 'Attribution', sub: 'OAT Sensitivity' },
                { label: 'Report & Replay', sub: replayResult ? replayResult.replay_status : 'Export Ready' },
              ].map((step, i, arr) => (
                <React.Fragment key={step.label}>
                  <div className="px-2.5 py-1.5 rounded border border-slate-800 bg-slate-950/70">
                    <div className="text-blue-300 font-bold">{step.label}</div>
                    <div className="text-[10px] text-slate-400 truncate max-w-[140px]">{step.sub}</div>
                  </div>
                  {i < arr.length - 1 && <span className="text-slate-600 font-bold">&rarr;</span>}
                </React.Fragment>
              ))}
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
            <div className="flex items-center space-x-2 text-sm font-semibold text-slate-200">
              <Cpu className="w-4 h-4 text-purple-400" />
              <span>Execution Runtime Environment</span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
              <div className="p-3 rounded bg-slate-950 border border-slate-800/80">
                <span className="text-slate-500 text-[10px] block">OS / PLATFORM</span>
                <span className="text-slate-200">{presentOrNa(softProv.os_platform)}</span>
              </div>
              <div className="p-3 rounded bg-slate-950 border border-slate-800/80">
                <span className="text-slate-500 text-[10px] block">PYTHON VERSION</span>
                <span className="text-slate-200">{presentOrNa(softProv.python_version)}</span>
              </div>
              <div className="p-3 rounded bg-slate-950 border border-slate-800/80">
                <span className="text-slate-500 text-[10px] block">APP VERSION</span>
                <span className="text-slate-200">{presentOrNa(softProv.app_version)}</span>
              </div>
              <div className="p-3 rounded bg-slate-950 border border-slate-800/80">
                <span className="text-slate-500 text-[10px] block">GIT COMMIT</span>
                <span className="text-slate-200 break-all">
                  {softProv.git_commit ? String(softProv.git_commit).slice(0, 12) : 'Not available'}
                </span>
              </div>
            </div>
            {depEntries.length > 0 && (
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 text-[11px] font-mono pt-1">
                {depEntries.map(([pkg, ver]) => (
                  <div key={pkg} className="p-2 rounded bg-slate-950 border border-slate-800/60">
                    <span className="text-slate-500 block">{pkg}</span>
                    <span className="text-slate-200">{presentOrNa(ver)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}

      {/* Registered Artifact Listing */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden space-y-0">
        <div className="p-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <FileCode className="w-4 h-4 text-emerald-400" />
            <h2 className="text-sm font-semibold text-slate-200">Registered Result Artifacts</h2>
          </div>
          <span className="text-xs font-mono text-slate-400">{artifacts.length} artifacts</span>
        </div>

        {artifactsLoading ? (
          <div className="p-6 text-xs font-mono text-slate-400">Loading artifact registry...</div>
        ) : artifactsError ? (
          <div className="p-4 text-xs font-mono text-rose-300 flex flex-wrap items-center justify-between gap-2">
            <span>Failed loading artifacts: {extractFastApiErrorMessage(artifactsError)}</span>
            <button
              type="button"
              onClick={() => void refetchArtifacts()}
              className="inline-flex items-center space-x-1 px-2 py-0.5 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700"
            >
              <RefreshCw className="w-3 h-3" />
              <span>Retry</span>
            </button>
          </div>
        ) : artifacts.length === 0 ? (
          <div className="p-6 text-xs font-mono text-slate-500">No artifacts registered for this experiment yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-slate-950/60 text-slate-400 uppercase text-[10px] border-b border-slate-800">
                <tr>
                  <th className="py-2.5 px-4">Filename</th>
                  <th className="py-2.5 px-4">Associated</th>
                  <th className="py-2.5 px-4">Type</th>
                  <th className="py-2.5 px-4">Size</th>
                  <th className="py-2.5 px-4">SHA-256</th>
                  <th className="py-2.5 px-4 text-right">Download</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-300">
                {artifacts.map((art) => (
                  <tr key={art.artifact_id} className="hover:bg-slate-800/20 transition">
                    <td className="py-2.5 px-4 font-semibold text-slate-100">{art.filename}</td>
                    <td className="py-2.5 px-4 text-blue-300">{art.associated_id}</td>
                    <td className="py-2.5 px-4 text-slate-400">{art.artifact_type}</td>
                    <td className="py-2.5 px-4 text-slate-400">{art.file_size_bytes.toLocaleString()} B</td>
                    <td className="py-2.5 px-4 text-emerald-400">{art.sha256_checksum.slice(0, 16)}...</td>
                    <td className="py-2.5 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => handleArtifactDownload(art)}
                        disabled={downloadBusy !== null}
                        className="inline-flex items-center space-x-1 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-[11px] disabled:opacity-50"
                      >
                        <Download className="w-3 h-3" />
                        <span>{downloadBusy === art.artifact_id ? 'Downloading...' : 'Download'}</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Replay Verification History */}
      {replayHistory.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden">
          <div className="p-4 border-b border-slate-800 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">Replay Verification History</h2>
            <span className="text-xs font-mono text-slate-400">{replayHistory.length} run(s)</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-slate-950/60 text-slate-400 uppercase text-[10px] border-b border-slate-800">
                <tr>
                  <th className="py-2 px-4">Replay ID</th>
                  <th className="py-2 px-4">Status</th>
                  <th className="py-2 px-4">Stage</th>
                  <th className="py-2 px-4">Max Numerical Diff</th>
                  <th className="py-2 px-4">Started</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-300">
                {replayHistory.map((rj) => (
                  <tr key={rj.replay_id} className="hover:bg-slate-800/20">
                    <td className="py-2 px-4 text-slate-100">{rj.replay_id}</td>
                    <td className="py-2 px-4 font-bold">{rj.status}</td>
                    <td className="py-2 px-4 text-slate-400">{rj.stage}</td>
                    <td className="py-2 px-4">
                      {rj.result?.max_numerical_diff != null ? rj.result.max_numerical_diff.toExponential(3) : '—'}
                    </td>
                    <td className="py-2 px-4 text-slate-400">{rj.started_at_utc ? rj.started_at_utc.slice(0, 19) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Raw JSON Provenance Inspector */}
      {provenance && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden space-y-0">
          <div className="p-4 border-b border-slate-800 flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <FileCode className="w-4 h-4 text-blue-400" />
              <h2 className="text-sm font-semibold text-slate-200">Provenance Manifest Inspector (Raw JSON)</h2>
            </div>
            <button
              type="button"
              onClick={handleCopyJson}
              className="inline-flex items-center space-x-1 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-300 transition"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
              <span>{copied ? 'Copied' : 'Copy JSON'}</span>
            </button>
          </div>

          <pre className="p-4 bg-slate-950 text-slate-300 font-mono text-xs overflow-x-auto max-h-[380px] overflow-y-auto leading-relaxed">
            {JSON.stringify(provenance, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
};
