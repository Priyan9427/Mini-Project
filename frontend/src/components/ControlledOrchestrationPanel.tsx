import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Cpu,
  Play,
  RotateCcw,
  ShieldCheck,
  StopCircle,
  AlertTriangle,
  CheckCircle2,
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ControlledInvestigation,
  type InvestigationReplayVerification,
  type RegisteredEvidenceConfig,
} from '../api/client';
import { useQueryScope } from '../api/queryScope';
import { RsiSourceLabel } from './RsiSourceLabel';

const ACTIVE_INV_STATUSES = new Set(['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING']);

interface ControlledOrchestrationPanelProps {
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
}

export const ControlledOrchestrationPanel: React.FC<ControlledOrchestrationPanelProps> = ({
  isAuthenticated = true,
  onRequestAuth,
}) => {
  const queryClient = useQueryClient();
  const queryScope = useQueryScope();
  const [selectedInvId, setSelectedInvId] = useState<string | null>(null);
  const [name, setName] = useState('Controlled Stability Investigation');
  const [baselineId, setBaselineId] = useState('');
  const [selectedAltIds, setSelectedAltIds] = useState<string[]>([]);
  const [execMode, setExecMode] = useState<'sequential' | 'parallel'>('parallel');
  const [maxWorkers, setMaxWorkers] = useState(2);
  const [maxRetries, setMaxRetries] = useState(1);
  const [useSynthetic, setUseSynthetic] = useState(false);
  const [replayReport, setReplayReport] = useState<InvestigationReplayVerification | null>(null);

  const { data: configs = [] } = useQuery<RegisteredEvidenceConfig[]>({
    queryKey: ['registeredEvidenceConfigs', queryScope],
    queryFn: () => api.listEvidenceConfigurations({ limit: 100 }),
    enabled: isAuthenticated,
  });

  const { data: investigations = [] } = useQuery<ControlledInvestigation[]>({
    queryKey: ['controlledInvestigations', queryScope],
    queryFn: () => api.listControlledInvestigations(25),
    enabled: isAuthenticated,
    refetchInterval: (query) => {
      if (query.state.error) return false;
      const list = query.state.data || [];
      return list.some((i) => ACTIVE_INV_STATUSES.has(i.status)) ? 1500 : false;
    },
  });

  const effectiveSelectedId = selectedInvId || investigations[0]?.investigation_id || null;

  const { data: activeInv } = useQuery<ControlledInvestigation>({
    queryKey: ['controlledInvestigationDetail', effectiveSelectedId, queryScope],
    queryFn: () => api.getControlledInvestigation(effectiveSelectedId!),
    enabled: isAuthenticated && Boolean(effectiveSelectedId),
    refetchInterval: (query) => {
      if (query.state.error) return false;
      const d = query.state.data;
      return d && ACTIVE_INV_STATUSES.has(d.status) ? 1500 : false;
    },
  });

  const baselineConfigs = configs.filter((c) => c.role === 'baseline');
  const altConfigs = configs.filter((c) => c.role !== 'baseline' && c.is_executable);
  const effectiveBaselineId = baselineId || baselineConfigs[0]?.config_id || '';

  const startMutation = useMutation({
    mutationFn: () =>
      api.startControlledInvestigation({
        name: name.trim() || 'Controlled Stability Investigation',
        baseline_config_id: effectiveBaselineId,
        alternative_config_ids: selectedAltIds,
        execution_mode: execMode,
        max_workers: maxWorkers,
        max_retries: maxRetries,
        use_fast_synthetic: useSynthetic,
      }),
    onSuccess: (created) => {
      setSelectedInvId(created.investigation_id);
      setReplayReport(null);
      queryClient.invalidateQueries({ queryKey: ['controlledInvestigations'] });
      queryClient.invalidateQueries({ queryKey: ['controlledInvestigationDetail', created.investigation_id] });
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) => api.cancelControlledInvestigation(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['controlledInvestigations'] });
      queryClient.invalidateQueries({ queryKey: ['controlledInvestigationDetail', effectiveSelectedId] });
    },
  });

  const resumeMutation = useMutation({
    mutationFn: (id: string) => api.resumeControlledInvestigation(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['controlledInvestigations'] });
      queryClient.invalidateQueries({ queryKey: ['controlledInvestigationDetail', effectiveSelectedId] });
    },
  });

  const replayMutation = useMutation({
    mutationFn: (id: string) => api.replayControlledInvestigation(id),
    onSuccess: (rep) => setReplayReport(rep),
  });

  const toggleAlt = (cfgId: string) => {
    setSelectedAltIds((prev) =>
      prev.includes(cfgId) ? prev.filter((id) => id !== cfgId) : [...prev, cfgId]
    );
  };

  return (
    <section
      data-testid="controlled-orchestration-panel"
      className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-5 text-left"
    >
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-cyan-400">
            <Cpu className="w-4 h-4" />
            <span>CONTROLLED REPEATED ANALYSIS ENGINE (MODEL A + PMBB LOCKED)</span>
          </div>
          <h3 className="text-base font-semibold text-white mt-0.5">
            Validated Configuration Scheduler, Run Diagnostics &amp; Replay
          </h3>
        </div>
        {investigations.length > 0 && (
          <select
            aria-label="Select controlled investigation"
            value={effectiveSelectedId || ''}
            onChange={(e) => {
              setSelectedInvId(e.target.value || null);
              setReplayReport(null);
            }}
            className="px-3 py-1.5 rounded bg-slate-950 border border-slate-700 text-xs font-mono text-slate-200"
          >
            {investigations.map((inv) => (
              <option key={inv.investigation_id} value={inv.investigation_id}>
                {inv.name} [{inv.status}] ({inv.progress.completed_runs}/{inv.progress.total_runs})
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Launch Form */}
      {!isAuthenticated && (
        <div className="p-3 rounded border border-amber-700/60 bg-amber-950/25 text-amber-200 text-xs flex items-center justify-between gap-2">
          <span>Session authentication required to configure or launch controlled investigations.</span>
          {onRequestAuth && (
            <button
              type="button"
              onClick={onRequestAuth}
              className="px-2.5 py-1 rounded bg-amber-600/20 border border-amber-500/40 text-amber-100 hover:bg-amber-600/30 font-mono"
            >
              Authenticate
            </button>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
        <div className="space-y-1">
          <label className="block font-mono text-slate-400">Investigation Name</label>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100"
          />
        </div>
        <div className="space-y-1">
          <label className="block font-mono text-slate-400">Baseline Evidence Config</label>
          <select
            value={effectiveBaselineId}
            onChange={(e) => setBaselineId(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100 font-mono"
          >
            {baselineConfigs.length === 0 ? (
              <option value="">No registered baseline configs yet</option>
            ) : (
              baselineConfigs.map((cfg) => (
                <option key={cfg.config_id} value={cfg.config_id}>
                  {cfg.name} (v{cfg.version})
                </option>
              ))
            )}
          </select>
        </div>
        <div className="space-y-1">
          <label className="block font-mono text-slate-400">Scheduler Mode &amp; Workers</label>
          <div className="flex gap-2">
            <select
              value={execMode}
              onChange={(e) => setExecMode(e.target.value as 'sequential' | 'parallel')}
              className="flex-1 px-2 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100 font-mono"
            >
              <option value="sequential">sequential</option>
              <option value="parallel">parallel</option>
            </select>
            <input
              type="number"
              min={1}
              max={4}
              value={maxWorkers}
              onChange={(e) => setMaxWorkers(Math.max(1, Math.min(4, Number(e.target.value) || 1)))}
              className="w-16 px-2 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100 font-mono"
              title="Bounded max workers"
            />
          </div>
        </div>
        <div className="space-y-1 flex flex-col justify-end">
          <div className="flex items-center justify-between gap-2">
            <label className="inline-flex items-center space-x-1.5 text-slate-300 font-mono">
              <input
                type="checkbox"
                checked={useSynthetic}
                onChange={(e) => setUseSynthetic(e.target.checked)}
                className="rounded border-slate-600 bg-slate-950"
              />
              <span>Synthetic Benchmark</span>
            </label>
            <label className="inline-flex items-center space-x-1 text-slate-400 font-mono">
              <span>Retries:</span>
              <input
                type="number"
                min={0}
                max={3}
                value={maxRetries}
                onChange={(e) => setMaxRetries(Math.max(0, Math.min(3, Number(e.target.value) || 0)))}
                className="w-12 px-1.5 py-0.5 rounded bg-slate-950 border border-slate-700 text-slate-100"
              />
            </label>
          </div>
          <button
            type="button"
            disabled={!effectiveBaselineId || startMutation.isPending}
            onClick={() => startMutation.mutate()}
            className="inline-flex items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 text-white font-medium transition disabled:opacity-40"
          >
            <Play className="w-3.5 h-3.5" />
            <span>{startMutation.isPending ? 'Launching...' : 'Start Controlled Run'}</span>
          </button>
        </div>
      </div>

      {altConfigs.length > 0 && (
        <div className="space-y-1.5">
          <span className="text-[11px] font-mono text-slate-400 uppercase">
            Select Validated Alternative Configurations ({selectedAltIds.length} selected)
          </span>
          <div className="flex flex-wrap gap-2">
            {altConfigs.map((cfg) => {
              const checked = selectedAltIds.includes(cfg.config_id);
              return (
                <button
                  key={cfg.config_id}
                  type="button"
                  onClick={() => toggleAlt(cfg.config_id)}
                  className={`px-2.5 py-1 rounded text-[11px] font-mono border transition ${
                    checked
                      ? 'bg-cyan-950/60 border-cyan-500 text-cyan-200'
                      : 'bg-slate-950 border-slate-800 text-slate-400 hover:border-slate-600'
                  }`}
                >
                  {cfg.name} ({cfg.latest_validation_outcome})
                </button>
              );
            })}
          </div>
        </div>
      )}

      {(startMutation.isError || cancelMutation.isError || resumeMutation.isError || replayMutation.isError) && (
        <div role="alert" className="p-3 rounded border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
          {extractFastApiErrorMessage(startMutation.error || cancelMutation.error || resumeMutation.error || replayMutation.error)}
        </div>
      )}

      {/* Active Investigation Telemetry, Runs & Metadata Comparison */}
      {activeInv && (
        <div className="space-y-4 border-t border-slate-800 pt-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-slate-300 font-semibold">{activeInv.investigation_id}</span>
              <span className="px-2 py-0.5 rounded bg-slate-950 border border-slate-700 text-cyan-300">
                {activeInv.status}
              </span>
              <span className="text-slate-400">
                Finding Status: <strong className="text-slate-200">{activeInv.overall_stability || 'UNAVAILABLE'}</strong>
              </span>
              {activeInv.rsi_score != null && (
                <RsiSourceLabel
                  value={activeInv.rsi_score}
                  source="persisted_investigation"
                  precision={3}
                />
              )}
              <span className="text-slate-400">
                Progress: {activeInv.progress.completed_runs}/{activeInv.progress.total_runs}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {ACTIVE_INV_STATUSES.has(activeInv.status) && (
                <button
                  type="button"
                  onClick={() => cancelMutation.mutate(activeInv.investigation_id)}
                  className="inline-flex items-center space-x-1 px-2.5 py-1 rounded bg-rose-950/60 border border-rose-800 text-rose-200 hover:bg-rose-900/60"
                >
                  <StopCircle className="w-3.5 h-3.5" />
                  <span>Cancel</span>
                </button>
              )}
              {['CANCELLED', 'FAILED', 'PARTIAL_FAILURE'].includes(activeInv.status) && (
                <button
                  type="button"
                  onClick={() => resumeMutation.mutate(activeInv.investigation_id)}
                  disabled={resumeMutation.isPending}
                  className="inline-flex items-center space-x-1 px-2.5 py-1 rounded bg-amber-950/50 border border-amber-700 text-amber-200 hover:bg-amber-900/50"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>{resumeMutation.isPending ? 'Resuming...' : 'Resume'}</span>
                </button>
              )}
              {!ACTIVE_INV_STATUSES.has(activeInv.status) && activeInv.baseline_finding && (
                <button
                  type="button"
                  onClick={() => replayMutation.mutate(activeInv.investigation_id)}
                  disabled={replayMutation.isPending}
                  className="inline-flex items-center space-x-1 px-2.5 py-1 rounded bg-slate-800 border border-slate-700 text-slate-200 hover:bg-slate-700"
                >
                  <ShieldCheck className="w-3.5 h-3.5" />
                  <span>{replayMutation.isPending ? 'Replaying...' : 'Verify Replay'}</span>
                </button>
              )}
            </div>
          </div>

          {activeInv.error_message && (
            <div className="p-2.5 rounded border border-amber-800/70 bg-amber-950/20 text-amber-200 text-xs font-mono flex items-start space-x-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{activeInv.error_message}</span>
            </div>
          )}

          {replayReport && (
            <div
              className={`p-2.5 rounded border text-xs font-mono flex items-center space-x-2 ${
                replayReport.replay_tier === 'EXACT_REPLAY'
                  ? 'border-emerald-700/60 bg-emerald-950/20 text-emerald-200'
                  : replayReport.replay_tier === 'COMPATIBLE_REPLAY'
                    ? 'border-amber-700/60 bg-amber-950/20 text-amber-200'
                    : 'border-rose-700/60 bg-rose-950/20 text-rose-200'
              }`}
            >
              {replayReport.replay_verified ? (
                <CheckCircle2 className="w-4 h-4 shrink-0" />
              ) : (
                <AlertTriangle className="w-4 h-4 shrink-0" />
              )}
              <span>
                Replay{' '}
                {replayReport.replay_tier === 'UNAVAILABLE'
                  ? 'UNAVAILABLE'
                  : replayReport.replay_verified
                    ? 'VERIFIED'
                    : 'MISMATCH'}{' '}
                ({replayReport.replay_tier}) | max_abs_diff={replayReport.max_abs_diff} | lineage_hash=
                {replayReport.lineage_hash_verified ? 'OK' : 'DIFF'}
                {replayReport.unavailability_reason ? ` | Reason: ${replayReport.unavailability_reason}` : ''}
              </span>
            </div>
          )}

          {activeInv.runs.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs font-mono">
                <thead className="bg-slate-950/80 text-slate-400 uppercase text-[10px] border-b border-slate-800">
                  <tr>
                    <th className="py-2 px-3">Rep / Role</th>
                    <th className="py-2 px-3">Dimensions</th>
                    <th className="py-2 px-3">Outcome</th>
                    <th className="py-2 px-3">Stability</th>
                    <th className="py-2 px-3">Effect (°C/yr)</th>
                    <th className="py-2 px-3">N</th>
                    <th className="py-2 px-3">Duration</th>
                    <th className="py-2 px-3">Worker / Attempts</th>
                    <th className="py-2 px-3">Error / Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 text-slate-300">
                  {activeInv.runs.map((run) => (
                    <tr key={run.run_id} className="hover:bg-slate-800/20">
                      <td className="py-2 px-3 whitespace-nowrap">
                        <span className="font-semibold text-white">{run.rep_id}</span>{' '}
                        <span className="text-slate-500">({run.role})</span>
                      </td>
                      <td className="py-2 px-3">{run.changed_dimensions.join(' + ') || 'baseline'}</td>
                      <td className="py-2 px-3" title="Execution outcome, not a stability verdict">
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] ${
                            run.outcome_status === 'SUCCESS'
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : run.outcome_status === 'STATISTICAL_INCONCLUSIVE'
                                ? 'bg-amber-500/15 text-amber-300'
                                : run.outcome_status === 'UNSUPPORTED_ANALYSIS'
                                  ? 'bg-orange-500/15 text-orange-300'
                                  : 'bg-rose-500/15 text-rose-300'
                          }`}
                        >
                          {run.outcome_status}
                        </span>
                      </td>
                      <td className="py-2 px-3">
                        {run.stability_status === 'BASELINE_REFERENCE' ? (
                          <span title="Reference run; not a stability verdict">
                            BASELINE_REFERENCE <span className="text-slate-500">(reference)</span>
                          </span>
                        ) : (
                          run.stability_status || '—'
                        )}
                      </td>
                      <td className="py-2 px-3">
                        {run.effect_estimate != null ? run.effect_estimate.toFixed(4) : '—'}
                      </td>
                      <td className="py-2 px-3">{run.sample_size ?? '—'}</td>
                      <td className="py-2 px-3">{run.duration_ms.toFixed(1)}ms</td>
                      <td className="py-2 px-3 text-slate-400">
                        {run.worker_id} ({run.attempt_count}x)
                      </td>
                      <td className="py-2 px-3 text-rose-300 max-w-xs truncate">
                        {run.error_message || '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  );
};
