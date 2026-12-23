import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  FlaskConical, KeyRound, AlertTriangle, ChevronDown, ChevronRight, CheckCircle,
  XCircle, Clock, Activity, Plus, X,
} from 'lucide-react';
import { api, extractFastApiErrorMessage, type GenerationProtocolSummary } from '../api/client';

interface Props {
  isAuthenticated: boolean;
  onRequestAuth: () => void;
}

function statusColor(s: string) {
  if (s === 'COMPLETED') return 'text-emerald-300 bg-emerald-900/30 border-emerald-700/50';
  if (s === 'FAILED') return 'text-red-300 bg-red-900/30 border-red-700/50';
  if (['RUNNING', 'QUEUED', 'PARTIAL_FAILURE', 'CANCELLING'].includes(s)) return 'text-amber-300 bg-amber-900/30 border-amber-700/50';
  if (s === 'CANCELLED') return 'text-slate-400 bg-slate-800/50 border-slate-700';
  return 'text-slate-400 bg-slate-800/50 border-slate-700';
}

function statusIcon(s: string) {
  if (s === 'COMPLETED') return <CheckCircle className="w-4 h-4 text-emerald-400" />;
  if (s === 'FAILED') return <XCircle className="w-4 h-4 text-red-400" />;
  if (s === 'PARTIAL_FAILURE') return <AlertTriangle className="w-4 h-4 text-amber-400" />;
  if (s === 'RUNNING') return <Activity className="w-4 h-4 text-amber-400 animate-pulse" />;
  if (s === 'CANCELLED') return <XCircle className="w-4 h-4 text-slate-500" />;
  return <Clock className="w-4 h-4 text-slate-400" />;
}

function stabilityColor(s: string | null | undefined) {
  if (!s) return 'text-slate-500';
  if (s === 'STABLE') return 'text-emerald-400';
  if (s === 'UNSTABLE' || s === 'DIRECTIONAL_REVERSAL') return 'text-red-400';
  if (s === 'INCONCLUSIVE') return 'text-amber-400';
  return 'text-slate-500';
}

function fmtDate(iso: string | null | undefined) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('en-GB', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  });
}

function fmtDuration(s: number | null | undefined) {
  if (s == null) return '—';
  if (s < 60) return `${s.toFixed(0)}s`;
  return `${Math.floor(s / 60)}m ${(s % 60).toFixed(0)}s`;
}

export const InvestigationsView: React.FC<Props> = ({ isAuthenticated, onRequestAuth }) => {
  const [expanded, setExpanded] = useState<string | null>(null);

  // ── Wizard state ────────────────────────────────────────────────────────────
  const [showWizard, setShowWizard] = useState(false);
  const [wizardStep, setWizardStep] = useState<1 | 2 | 3>(1);
  const [wizardError, setWizardError] = useState<string | null>(null);

  // Step 1 form
  const [wizardName, setWizardName] = useState('');
  const [wizardQuestion, setWizardQuestion] = useState('');
  const [wizardStartDate, setWizardStartDate] = useState('2021-01-01');
  const [wizardEndDate, setWizardEndDate] = useState('2025-12-31');
  const [wizardSynthetic, setWizardSynthetic] = useState(false);
  const [wizardSeed, setWizardSeed] = useState(42);

  // Step 1 result
  const [configId, setConfigId] = useState<string | null>(null);

  // Step 2 form
  const [temporalResolutions, setTemporalResolutions] = useState<string[]>([]);
  const [spatialResolutions, setSpatialResolutions] = useState<number[]>([]);
  const [samplingDensities, setSamplingDensities] = useState<number[]>([]);

  // Step 2 result
  const [generationResult, setGenerationResult] = useState<GenerationProtocolSummary | null>(null);

  // Step 3 form
  const [executionMode, setExecutionMode] = useState<'sequential' | 'parallel'>('sequential');

  const queryClient = useQueryClient();

  function closeWizard() {
    setShowWizard(false);
    setWizardStep(1);
    setWizardError(null);
    setWizardName('');
    setWizardQuestion('');
    setWizardStartDate('2021-01-01');
    setWizardEndDate('2025-12-31');
    setWizardSynthetic(false);
    setWizardSeed(42);
    setConfigId(null);
    setTemporalResolutions([]);
    setSpatialResolutions([]);
    setSamplingDensities([]);
    setGenerationResult(null);
    setExecutionMode('sequential');
  }

  const baselineMutation = useMutation({
    mutationFn: () =>
      api.defineBaselineInvestigation({
        name: wizardName,
        research_question: wizardQuestion,
        start_date: wizardStartDate,
        end_date: wizardEndDate,
        is_synthetic: wizardSynthetic,
      }),
    onSuccess: (data) => {
      setConfigId(data.config_id);
      setWizardError(null);
      setWizardStep(2);
    },
    onError: (err) => {
      setWizardError(extractFastApiErrorMessage(err));
    },
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      api.generateRepresentations({
        baseline_config_id: configId!,
        protocol: {
          temporal_resolutions: temporalResolutions,
          spatial_resolutions: spatialResolutions,
          sampling_densities: samplingDensities.length > 0 ? samplingDensities : undefined,
        },
        is_synthetic: wizardSynthetic,
        register_accepted: true,
      }),
    onSuccess: (data) => {
      setGenerationResult(data);
      setWizardError(null);
      if (data.accepted_count === 0) {
        setWizardError(`All ${data.generated_count} generated configurations were rejected. Try selecting different temporal, spatial, or sampling density combinations.`);
      } else {
        setWizardStep(3);
      }
    },
    onError: (err) => {
      setWizardError(extractFastApiErrorMessage(err));
    },
  });

  const investigationMutation = useMutation({
    mutationFn: () =>
      api.startControlledInvestigation({
        name: wizardName,
        baseline_config_id: configId!,
        alternative_config_ids: (generationResult?.accepted ?? [])
          .map((c) => (c as { config_id?: string }).config_id ?? '')
          .filter(Boolean),
        execution_mode: executionMode,
        use_fast_synthetic: wizardSynthetic,
        global_seed: wizardSeed,
        run_sync: false,
      }),
    onSuccess: () => {
      setWizardError(null);
      queryClient.invalidateQueries({ queryKey: ['investigationsList'] });
      queryClient.invalidateQueries({ queryKey: ['workspaceSummary'] });
      // Brief delay so the user sees success before close
      setTimeout(() => closeWizard(), 800);
    },
    onError: (err) => {
      setWizardError(extractFastApiErrorMessage(err));
    },
  });

  // ── Investigations data ─────────────────────────────────────────────────────
  const { data: investigations = [], isLoading, error } = useQuery({
    queryKey: ['investigationsList'],
    queryFn: () => api.listControlledInvestigations(50),
    enabled: isAuthenticated,
    refetchInterval: (query) => {
      const items = query.state.data ?? [];
      const hasActive = items.some((inv) =>
        ['RUNNING', 'QUEUED', 'PARTIAL_FAILURE'].includes(inv.status)
      );
      return hasActive ? 4000 : false;
    },
  });

  const { data: profile, isLoading: profileLoading } = useQuery({
    queryKey: ['investigationProfile', expanded],
    queryFn: () => api.getControlledInvestigationStabilityProfile(expanded!),
    enabled: Boolean(expanded) && isAuthenticated,
    staleTime: 60000,
  });

  const [showRuns, setShowRuns] = useState(false);
  const { data: invDetail } = useQuery({
    queryKey: ['investigationDetail', expanded],
    queryFn: () => api.getControlledInvestigation(expanded!),
    enabled: Boolean(expanded) && isAuthenticated && showRuns,
    staleTime: 60000,
  });

  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [sortBy, setSortBy] = useState<'created' | 'rsi' | 'stability'>('created');
  // These must be declared before any early return to satisfy Rules of Hooks
  const [searchText, setSearchText] = useState('');
  const [dataFilter, setDataFilter] = useState<'ALL' | 'empirical' | 'synthetic'>('ALL');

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
  const filteredInvestigations = investigations
    .filter((inv) => {
      if (statusFilter !== 'ALL' && inv.status !== statusFilter) return false;
      if (dataFilter === 'empirical' && inv.is_synthetic) return false;
      if (dataFilter === 'synthetic' && !inv.is_synthetic) return false;
      if (searchText.trim()) {
        const q = searchText.toLowerCase();
        return (inv.name.toLowerCase().includes(q) ||
                (inv.research_question && inv.research_question.toLowerCase().includes(q)) ||
                inv.investigation_id.toLowerCase().includes(q));
      }
      return true;
    })
    .sort((a, b) => {
      if (sortBy === 'rsi') return (b.rsi_score ?? -1) - (a.rsi_score ?? -1);
      if (sortBy === 'stability') {
        const order: Record<string, number> = { STABLE: 0, DIRECTIONAL_REVERSAL: 1, UNSTABLE: 2, INCONCLUSIVE: 3, UNAVAILABLE: 4, UNSUPPORTED: 5 };
        return (order[a.overall_stability ?? 'UNAVAILABLE'] ?? 4) - (order[b.overall_stability ?? 'UNAVAILABLE'] ?? 4);
      }
      // created = API order (most-recent first), but put RUNNING/QUEUED first
      const activeA = ['RUNNING', 'QUEUED'].includes(a.status) ? -1 : 0;
      const activeB = ['RUNNING', 'QUEUED'].includes(b.status) ? -1 : 0;
      return activeA - activeB;
    });

  const stepLabels = ['Define Baseline', 'Generate Representations', 'Start Investigation'];

  return (
    <div className="max-w-6xl mx-auto py-6 px-4 space-y-5">
      {/* Header */}
      <div className="flex items-center gap-2 flex-wrap">
        <FlaskConical className="w-5 h-5 text-blue-400" />
        <h1 className="text-lg font-bold text-white">Controlled Investigations</h1>
        {investigations.length > 0 && (
          <span className="text-xs text-slate-500 font-mono">({filteredInvestigations.length}/{investigations.length})</span>
        )}
        <div className="ml-auto flex items-center gap-2">
          <input
            type="text"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            placeholder="Search name, question, ID…"
            className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs text-slate-300 font-mono focus:outline-none focus:border-blue-500 w-32"
          />
          <select
            value={dataFilter}
            onChange={(e) => setDataFilter(e.target.value as 'ALL' | 'empirical' | 'synthetic')}
            className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs text-slate-300 font-mono focus:outline-none"
          >
            <option value="ALL">All data</option>
            <option value="empirical">Empirical</option>
            <option value="synthetic">Synthetic</option>
          </select>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as 'created' | 'rsi' | 'stability')}
            className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs text-slate-300 font-mono focus:outline-none"
          >
            <option value="created">↓ Date</option>
            <option value="rsi">RSI ↓</option>
            <option value="stability">Stability</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs text-slate-300 font-mono focus:outline-none"
          >
            <option value="ALL">All</option>
            <option value="COMPLETED">Completed</option>
            <option value="RUNNING">Running</option>
            <option value="PARTIAL_FAILURE">Partial</option>
            <option value="FAILED">Failed</option>
            <option value="CANCELLED">Cancelled</option>
          </select>
          {filteredInvestigations.length > 0 && (
            <button
              onClick={() => {
                const header = 'investigation_id,name,status,is_synthetic,overall_stability,rsi_score,created_at_utc,start_date,end_date,duration_seconds';
                const rows = filteredInvestigations.map((inv) => [
                  inv.investigation_id, `"${inv.name.replace(/"/g, '""')}"`, inv.status,
                  inv.is_synthetic, inv.overall_stability ?? '', inv.rsi_score ?? '',
                  inv.created_at_utc, inv.start_date ?? '', inv.end_date ?? '',
                  inv.duration_seconds ?? '',
                ].join(','));
                const csv = [header, ...rows].join('\n');
                const blob = new Blob([csv], { type: 'text/csv' });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url; a.download = 'oceanx_investigations.csv'; a.click();
                URL.revokeObjectURL(url);
              }}
              className="px-2 py-1.5 rounded-md border border-slate-700 text-xs text-slate-400 hover:text-slate-200 font-mono transition-colors"
            >
              ↓ list.csv
            </button>
          )}
          <button
            onClick={() => setShowWizard(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium transition-colors"
          >
            <Plus className="w-3.5 h-3.5" />
            New
          </button>
        </div>
      </div>

      <p className="text-xs text-slate-500 font-mono">
        Formal multidimensional stability investigations with locked analysis procedure (model_a · TOST · HAC),
        deterministic replay verification, and 7-dimension attribution.
        Click <strong className="text-slate-400">New</strong> to start the 3-step wizard: define baseline → generate representations → launch.
      </p>

      {/* Quick stats bar across all investigations */}
      {investigations.length > 0 && (
        <div className="flex items-center gap-4 flex-wrap text-[11px] font-mono text-slate-600">
          <span className="text-slate-500">{investigations.length} investigation{investigations.length !== 1 ? 's' : ''}</span>
          {investigations.filter((i) => i.status === 'COMPLETED').length > 0 && (
            <span className="text-emerald-700">{investigations.filter((i) => i.status === 'COMPLETED').length} completed</span>
          )}
          {investigations.filter((i) => ['RUNNING', 'QUEUED'].includes(i.status)).length > 0 && (
            <span className="text-amber-600 animate-pulse">{investigations.filter((i) => ['RUNNING', 'QUEUED'].includes(i.status)).length} active</span>
          )}
          {investigations.filter((i) => i.status === 'FAILED').length > 0 && (
            <span className="text-red-700">{investigations.filter((i) => i.status === 'FAILED').length} failed</span>
          )}
          {investigations.filter((i) => i.overall_stability === 'STABLE').length > 0 && (
            <span className="text-emerald-700">{investigations.filter((i) => i.overall_stability === 'STABLE').length} STABLE</span>
          )}
          {investigations.filter((i) => i.overall_stability === 'INCONCLUSIVE').length > 0 && (
            <span className="text-amber-700">{investigations.filter((i) => i.overall_stability === 'INCONCLUSIVE').length} INCONCLUSIVE</span>
          )}
          {investigations.filter((i) => ['UNSTABLE', 'DIRECTIONAL_REVERSAL'].includes(i.overall_stability ?? '')).length > 0 && (
            <span className="text-red-700">{investigations.filter((i) => ['UNSTABLE', 'DIRECTIONAL_REVERSAL'].includes(i.overall_stability ?? '')).length} UNSTABLE</span>
          )}
          {investigations.filter((i) => i.rsi_score != null).length > 0 && (
            <span>RSI scores: {investigations.filter((i) => i.rsi_score != null).length}</span>
          )}
          {investigations.some((i) => i.is_synthetic === false) && (
            <span>empirical: {investigations.filter((i) => !i.is_synthetic).length}</span>
          )}
          {investigations.some((i) => i.is_synthetic === true) && (
            <span className="text-amber-700/70">synthetic: {investigations.filter((i) => i.is_synthetic).length}</span>
          )}
          {(() => {
            const totalRuns = investigations.reduce((acc, i) => acc + (i.progress.total_runs || 0), 0);
            return totalRuns > 0 ? <span>runs: {totalRuns}</span> : null;
          })()}
          {(() => {
            const totalSecs = investigations.reduce((acc, i) => acc + (i.duration_seconds ?? 0), 0);
            if (totalSecs < 1) return null;
            const mins = Math.floor(totalSecs / 60);
            const secs = Math.round(totalSecs % 60);
            return <span>compute: {mins > 0 ? `${mins}m ${secs}s` : `${secs}s`}</span>;
          })()}
        </div>
      )}

      {error ? (
        <div className="rounded-xl border border-red-800/40 bg-red-950/20 p-4 flex items-center gap-2 text-sm text-red-300">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          {extractFastApiErrorMessage(error)}
        </div>
      ) : isLoading ? (
        <div className="p-8 space-y-2">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-14 rounded bg-slate-800 animate-pulse" />
          ))}
        </div>
      ) : filteredInvestigations.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-12 text-center space-y-2">
          <FlaskConical className="w-6 h-6 text-slate-600 mx-auto" />
          <p className="text-slate-500 text-sm">
            {searchText.trim() ? `No investigations matching "${searchText}".` :
             statusFilter !== 'ALL' || dataFilter !== 'ALL' ? 'No investigations match the current filters.' :
             'No controlled investigations yet.'}
          </p>
          {(searchText.trim() || statusFilter !== 'ALL' || dataFilter !== 'ALL') && (
            <button
              onClick={() => { setSearchText(''); setStatusFilter('ALL'); setDataFilter('ALL'); }}
              className="text-xs text-blue-500 hover:text-blue-400 font-mono transition-colors"
            >
              ← Clear filters
            </button>
          )}
          <p className="text-xs text-slate-600 font-mono">
            Click <span className="text-slate-500 font-semibold">New</span> above to start the 3-step wizard.
            Investigations run HAC+TOST across multiple representation alternatives with a locked analysis procedure.
          </p>
        </div>
      ) : (
        <div className="rounded-xl border border-slate-800 bg-slate-900 overflow-hidden divide-y divide-slate-800">
          {filteredInvestigations.map((inv) => {
            const isOpen = expanded === inv.investigation_id;
            const prog = inv.progress;
            const progressPct = prog.total_runs > 0
              ? Math.round((prog.completed_runs / prog.total_runs) * 100) : 0;

            return (
              <div key={inv.investigation_id}>
                {/* Row */}
                <button
                  onClick={() => setExpanded(isOpen ? null : inv.investigation_id)}
                  className="w-full px-4 py-3.5 flex items-start gap-3 hover:bg-slate-800/40 transition-colors text-left"
                >
                  <div className="mt-0.5 shrink-0">{statusIcon(inv.status)}</div>
                  <div className="flex-1 min-w-0 space-y-0.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-semibold text-slate-100 font-mono truncate">
                        {inv.name}
                      </span>
                      <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-mono border ${statusColor(inv.status)}`}>
                        {inv.status}
                      </span>
                      {inv.is_synthetic && (
                        <span className="text-[10px] font-mono text-amber-600/70">synthetic</span>
                      )}
                    </div>
                    {inv.research_question && (
                      <div className="text-xs text-slate-400 italic truncate" title={inv.research_question}>{inv.research_question}</div>
                    )}
                    <div className="flex items-center gap-3 text-[11px] font-mono text-slate-500 flex-wrap">
                      <span
                        className="text-slate-600 cursor-pointer hover:text-slate-400 transition-colors"
                        title={`Full ID: ${inv.investigation_id} (click to copy)`}
                        onClick={(e) => { e.stopPropagation(); navigator.clipboard.writeText(inv.investigation_id).catch(() => {}); }}
                      >{inv.investigation_id.slice(0, 12)}…</span>
                      <span title={`Created: ${fmtDate(inv.created_at_utc)}`}>
                        {inv.completed_at_utc ? fmtDate(inv.completed_at_utc) : fmtDate(inv.created_at_utc)}
                      </span>
                      {inv.alternative_config_ids.length > 0 && (
                        <span className="text-slate-600" title={`${inv.alternative_config_ids.length} alternative representation configurations (+1 baseline)`}>{inv.alternative_config_ids.length} configs</span>
                      )}
                      {inv.start_date && inv.end_date && (() => {
                        const days = Math.round((new Date(inv.end_date).getTime() - new Date(inv.start_date).getTime()) / 86400000);
                        const hacM = Math.max(7, Math.round(4 * Math.pow(days / 100, 2 / 9)));
                        return (
                          <span className="text-slate-700" title={`${days} days · HAC m=${hacM} lags`}>{inv.start_date} → {inv.end_date}</span>
                        );
                      })()}
                      {inv.duration_seconds != null && <span>{fmtDuration(inv.duration_seconds)}</span>}
                      {inv.duration_seconds == null && inv.started_at_utc && ['RUNNING', 'QUEUED'].includes(inv.status) && (
                        <span className="text-slate-600">running…</span>
                      )}
                      {inv.rsi_score != null && (
                        <span
                          className="text-blue-400 cursor-pointer hover:text-blue-300 transition-colors"
                          title={`RSI Option A: ${inv.rsi_score} (provisional, near design ceiling ~0.60) — click to copy`}
                          onClick={(e) => { e.stopPropagation(); navigator.clipboard.writeText(inv.rsi_score!.toFixed(10)).catch(() => {}); }}
                        >
                          RSI {inv.rsi_score.toFixed(4)}
                        </span>
                      )}
                      {inv.overall_stability && (
                        <span
                          className={stabilityColor(inv.overall_stability)}
                          title={
                            inv.overall_stability === 'STABLE' ? 'TOST: p_TOST < 0.05; 90% CI within ±0.010 °C/yr (PROT)' :
                            inv.overall_stability === 'INCONCLUSIVE' ? 'TOST: p_TOST ≥ 0.05; insufficient SE for ±0.010 °C/yr PROT — NOT evidence of instability' :
                            inv.overall_stability === 'UNSTABLE' ? 'TOST: equivalence rejected; trend changes across representations' :
                            inv.overall_stability === 'DIRECTIONAL_REVERSAL' ? 'TOST: trend reversed direction across representations' :
                            undefined
                          }
                        >
                          {inv.overall_stability}
                        </span>
                      )}
                      {inv.latest_replay_verification?.replay_verified === true && (
                        <span className="text-emerald-600 text-[10px]">✓ replayed</span>
                      )}
                      {inv.latest_replay_verification?.replay_verified === false && (
                        <span className="text-red-600 text-[10px]">⚠ replay mismatch</span>
                      )}
                      {['COMPLETED', 'PARTIAL_FAILURE'].includes(inv.status) && inv.progress && (
                        <span className="text-slate-600 text-[10px]">
                          {inv.progress.succeeded_runs}✓ {inv.progress.inconclusive_runs > 0 ? `${inv.progress.inconclusive_runs}? ` : ''}
                          {inv.progress.failed_runs > 0 ? <span className="text-red-600">{inv.progress.failed_runs}✗</span> : ''}
                        </span>
                      )}
                    </div>
                    {/* Research question subtitle */}
                    {inv.research_question && (
                      <div className="text-[11px] text-slate-400 truncate italic" title={inv.research_question}>
                        {inv.research_question.length > 90
                          ? inv.research_question.slice(0, 90) + '…'
                          : inv.research_question}
                      </div>
                    )}
                    {/* Error message for failed investigations */}
                    {['FAILED', 'PARTIAL_FAILURE'].includes(inv.status) && inv.error_message && (
                      <div className="text-[11px] font-mono text-red-700 truncate max-w-sm" title={inv.error_message}>
                        {inv.error_message.slice(0, 60)}{inv.error_message.length > 60 ? '…' : ''}
                      </div>
                    )}
                    {/* Progress bar for running */}
                    {['RUNNING', 'QUEUED'].includes(inv.status) && prog.total_runs > 0 && (
                      <div className="flex items-center gap-2 mt-1">
                        <div className="flex-1 h-1 rounded-full bg-slate-800 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-blue-500 transition-all"
                            style={{ width: `${progressPct}%` }}
                          />
                        </div>
                        <span className="text-[10px] font-mono text-slate-500 shrink-0">
                          {prog.completed_runs}/{prog.total_runs}
                          {prog.failed_runs > 0 && <span className="text-red-500 ml-1">· {prog.failed_runs}✗</span>}
                        </span>
                      </div>
                    )}
                  </div>
                  <div className="shrink-0 mt-1">
                    {isOpen
                      ? <ChevronDown className="w-4 h-4 text-slate-500" />
                      : <ChevronRight className="w-4 h-4 text-slate-500" />
                    }
                  </div>
                </button>

                {/* Expanded: stability profile */}
                {isOpen && (
                  <div className="border-t border-slate-800 bg-slate-950/40 p-4 space-y-4">
                    {/* Research question header */}
                    {inv.research_question && (
                      <div className="border-l-2 border-blue-700 pl-3 py-1 bg-blue-950/20 rounded-r">
                        <div className="text-[10px] font-mono text-blue-600 uppercase tracking-wider mb-0.5">Research Question</div>
                        <div className="text-xs text-blue-200 italic leading-snug">{inv.research_question}</div>
                      </div>
                    )}
                    {profileLoading ? (
                      <div className="text-xs text-slate-500 font-mono">Loading stability profile…</div>
                    ) : !profile ? (
                      <div className="text-xs text-slate-500 font-mono">Profile not available.</div>
                    ) : (
                      <>
                        {/* Analysis lock */}
                        <div className="flex items-center gap-3 flex-wrap text-[11px] font-mono text-slate-600">
                          <span>model: {inv.analysis_lock.model_specification}</span>
                          <span>·</span>
                          <span>SE: {inv.analysis_lock.uncertainty_method}</span>
                          <span>·</span>
                          <span>v{inv.analysis_lock.analysis_version}</span>
                          <span>·</span>
                          <span>{inv.execution_mode}</span>
                          <span>·</span>
                          <span title="Global random seed for reproducibility">seed {inv.global_seed}</span>
                          <span>·</span>
                          <span
                            className="text-slate-700 font-mono text-[10px] cursor-pointer hover:text-slate-500 transition-colors"
                            title={`Full lock SHA-256: ${inv.analysis_lock.lock_sha256} (click to copy)`}
                            onClick={() => navigator.clipboard.writeText(inv.analysis_lock.lock_sha256).catch(() => {})}
                          >
                            lock {inv.analysis_lock.lock_sha256.slice(0, 12)}…
                          </span>
                          {inv.lineage_sha256 && (
                            <span
                              className="text-slate-700 font-mono text-[10px] cursor-pointer hover:text-slate-500 transition-colors"
                              title={`Full lineage SHA-256: ${inv.lineage_sha256} (click to copy)`}
                              onClick={() => navigator.clipboard.writeText(inv.lineage_sha256!).catch(() => {})}
                            >
                              lineage {inv.lineage_sha256.slice(0, 12)}…
                            </span>
                          )}
                        </div>

                        {/* Overall */}
                        <div className="flex items-center gap-3 flex-wrap text-xs font-mono">
                          <span className="text-slate-500">Overall:</span>
                          <span className={`font-bold ${stabilityColor(profile.overall_finding_status)}`}>
                            {profile.overall_finding_status}
                          </span>
                          {profile.rsi_result && (
                            <>
                              <span className="text-amber-400">
                                RSI {(profile.rsi_result['rsi_final'] as number)?.toFixed(4) ?? '—'}
                              </span>
                              {profile.rsi_result['rsi_temporal'] != null && (
                                <span className="text-slate-500 text-[10px]">
                                  T:{(profile.rsi_result['rsi_temporal'] as number).toFixed(3)}
                                  {' '}S:{((profile.rsi_result['rsi_spatial'] as number) ?? 0).toFixed(3)}
                                  {profile.rsi_result['rsi_sampling'] != null && (
                                    <>{' '}Smp:{((profile.rsi_result['rsi_sampling'] as number)).toFixed(3)}</>
                                  )}
                                </span>
                              )}
                            </>
                          )}
                          <span className="text-slate-600">
                            {profile.valid_comparisons_count} valid · {profile.inconclusive_count} inconclusive
                            {profile.reversals_count > 0 && <span className="text-red-400"> · {profile.reversals_count} reversal(s)</span>}
                          </span>
                          {profile.attribution?.primary_associated_dimensions?.length > 0 && (
                            <span className="text-slate-600 text-[10px]">
                              dom: {profile.attribution.primary_associated_dimensions.slice(0, 2).join(', ')}
                            </span>
                          )}
                        </div>

                        {/* Overall explanation */}
                        {profile.overall_status_explanation && (
                          <p className="text-xs text-slate-500 font-mono italic">{profile.overall_status_explanation}</p>
                        )}

                        {/* Dimension profiles table */}
                        {Object.keys(profile.dimension_profiles).length > 0 && (
                          <div className="overflow-x-auto">
                            <table className="w-full text-xs font-mono">
                              <thead>
                                <tr className="border-b border-slate-800 text-[10px] text-slate-500 uppercase">
                                  <th className="text-left px-3 py-2">Dimension</th>
                                  <th className="text-left px-3 py-2">Rating</th>
                                  <th className="text-right px-3 py-2">Tested</th>
                                  <th className="text-right px-3 py-2">Valid</th>
                                  <th className="text-right px-3 py-2">Stable</th>
                                  <th className="text-right px-3 py-2">Inconcl</th>
                                  <th className="text-right px-3 py-2">Unstable</th>
                                  <th className="text-right px-3 py-2">Mean |Δ|</th>
                                </tr>
                              </thead>
                              <tbody>
                                {Object.entries(profile.dimension_profiles).map(([dimKey, dim], i) => (
                                  <tr
                                    key={dimKey}
                                    className={`border-b border-slate-800/50 ${i % 2 ? 'bg-slate-950/40' : ''}`}
                                  >
                                    <td className="px-3 py-1.5 text-slate-300">{dim.display_label}</td>
                                    <td className={`px-3 py-1.5 font-bold ${
                                      dim.rating === 'HIGH' ? 'text-emerald-400'
                                      : dim.rating === 'INCONCLUSIVE' ? 'text-amber-400'
                                      : ['LOW', 'UNSUPPORTED', 'UNAVAILABLE'].includes(dim.rating) ? 'text-red-400'
                                      : dim.rating === 'MEDIUM' ? 'text-amber-300'
                                      : 'text-slate-500'
                                    }`}>{dim.rating}</td>
                                    <td className="px-3 py-1.5 text-right text-slate-400">{dim.tested_count}</td>
                                    <td className="px-3 py-1.5 text-right text-slate-400">{dim.valid_count}</td>
                                    <td className="px-3 py-1.5 text-right text-emerald-400">{dim.stable_count}</td>
                                    <td className="px-3 py-1.5 text-right">
                                      <span className={dim.inconclusive_count > 0 ? 'text-amber-400' : 'text-slate-600'}>
                                        {dim.inconclusive_count}
                                      </span>
                                    </td>
                                    <td className="px-3 py-1.5 text-right">
                                      <span className={(dim.unstable_count + dim.reversal_count) > 0 ? 'text-red-400' : 'text-slate-500'}>
                                        {dim.unstable_count + dim.reversal_count}
                                      </span>
                                    </td>
                                    <td className="px-3 py-1.5 text-right text-slate-400">
                                      {dim.mean_abs_delta_effect != null
                                        ? dim.mean_abs_delta_effect.toFixed(4)
                                        : '—'}
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        )}

                        {/* Attribution statement */}
                        {profile.attribution?.overall_statement && (
                          <p className="text-xs text-slate-500 font-mono italic border-t border-slate-800 pt-2">
                            {profile.attribution.overall_statement}
                          </p>
                        )}

                        {/* Warnings */}
                        {profile.warnings.length > 0 && (
                          <div className="space-y-1">
                            {profile.warnings.map((w, i) => (
                              <div key={i} className="flex items-start gap-1.5 text-[11px] font-mono text-amber-600">
                                <AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" />
                                {w}
                              </div>
                            ))}
                          </div>
                        )}

                        {/* Per-run results (collapsible) */}
                        <div className="border-t border-slate-800/60 pt-2">
                          <button
                            onClick={() => setShowRuns((v) => !v)}
                            className="text-[11px] font-mono text-slate-500 hover:text-slate-300 transition-colors"
                          >
                            {showRuns ? '▾ Hide' : '▸ Show'} per-run results ({inv.progress.total_runs} runs)
                          </button>
                          {showRuns && invDetail && (
                            <div className="mt-2 overflow-x-auto">
                              <table className="w-full text-[11px] font-mono">
                                <thead>
                                  <tr className="border-b border-slate-800 text-[10px] text-slate-500 uppercase">
                                    <th className="text-left px-2 py-1.5">Rep</th>
                                    <th className="text-left px-2 py-1.5">Role</th>
                                    <th className="text-left px-2 py-1.5">Dimensions</th>
                                    <th className="text-right px-2 py-1.5">Effect (°C/yr)</th>
                                    <th className="text-right px-2 py-1.5">Δ</th>
                                    <th className="text-right px-2 py-1.5">TOST p</th>
                                    <th className="text-right px-2 py-1.5">SE</th>
                                    <th className="text-left px-2 py-1.5">90% CI</th>
                                    <th className="text-left px-2 py-1.5">Stability</th>
                                    <th className="text-left px-2 py-1.5">Outcome</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {invDetail.runs.map((run, ri) => {
                                    const sc = run.stability_status;
                                    const scColor = sc === 'STABLE' ? 'text-emerald-400' : sc === 'INCONCLUSIVE' ? 'text-amber-400' : sc === 'UNSTABLE' || sc === 'DIRECTIONAL_REVERSAL' ? 'text-red-400' : 'text-slate-500';
                                    return (
                                      <tr key={run.run_id} className={`border-b border-slate-800/40 ${ri % 2 ? 'bg-slate-950/40' : ''}`}>
                                        <td className="px-2 py-1.5 text-slate-300">{run.rep_id}</td>
                                        <td className="px-2 py-1.5 text-slate-500">{run.role}</td>
                                        <td className="px-2 py-1.5 text-slate-500 max-w-24 truncate">{run.changed_dimensions.join('+') || '—'}</td>
                                        <td className="px-2 py-1.5 text-right text-slate-300">
                                          {run.effect_estimate != null ? (run.effect_estimate >= 0 ? '+' : '') + run.effect_estimate.toFixed(5) : '—'}
                                        </td>
                                        <td className="px-2 py-1.5 text-right text-slate-400">
                                          {run.delta_trend != null ? (run.delta_trend >= 0 ? '+' : '') + run.delta_trend.toFixed(5) : '—'}
                                        </td>
                                        <td className="px-2 py-1.5 text-right text-slate-400">
                                          {run.tost_p_value != null ? run.tost_p_value.toFixed(3) : '—'}
                                        </td>
                                        <td className="px-2 py-1.5 text-right text-slate-400 text-[10px]">
                                          {(run.effective_se ?? run.paired_se ?? run.uncertainty_se) != null
                                            ? (run.effective_se ?? run.paired_se ?? run.uncertainty_se)!.toFixed(5) : '—'}
                                        </td>
                                        <td className="px-2 py-1.5 text-slate-500 text-[10px]">
                                          {run.paired_ci_90 ? `[${run.paired_ci_90[0].toFixed(4)}, ${run.paired_ci_90[1].toFixed(4)}]` : '—'}
                                        </td>
                                        <td className={`px-2 py-1.5 ${scColor}`}>{sc ?? '—'}</td>
                                        <td className="px-2 py-1.5 text-slate-500 text-[10px]">{String(run.outcome_status)}</td>
                                      </tr>
                                    );
                                  })}
                                </tbody>
                              </table>
                            </div>
                          )}
                        </div>

                        {/* Action buttons */}
                        <div className="flex items-center gap-2 border-t border-slate-800/60 pt-2 flex-wrap">
                          {/* Cancel for running */}
                          {['RUNNING', 'QUEUED'].includes(inv.status) && (
                            <button
                              onClick={() => api.cancelControlledInvestigation(inv.investigation_id)
                                .then(() => queryClient.invalidateQueries({ queryKey: ['investigationsList'] }))
                                .catch((e: unknown) => alert(extractFastApiErrorMessage(e)))}
                              className="px-2.5 py-1 rounded border border-red-700/50 text-[11px] font-mono text-red-400 hover:text-red-300 hover:border-red-600/60 transition-colors"
                            >
                              Cancel
                            </button>
                          )}
                          {/* Resume for failed/cancelled */}
                          {['FAILED', 'CANCELLED', 'PARTIAL_FAILURE'].includes(inv.status) && (
                            <button
                              onClick={() => api.resumeControlledInvestigation(inv.investigation_id)
                                .then(() => queryClient.invalidateQueries({ queryKey: ['investigationsList'] }))
                                .catch((e: unknown) => alert(extractFastApiErrorMessage(e)))}
                              className="px-2.5 py-1 rounded border border-blue-700/50 text-[11px] font-mono text-blue-400 hover:text-blue-300 hover:border-blue-600/60 transition-colors"
                            >
                              Resume
                            </button>
                          )}
                          {/* Replay for completed */}
                          {inv.status === 'COMPLETED' && (
                            <button
                              onClick={() => api.replayControlledInvestigation(inv.investigation_id)
                                .then(() => queryClient.invalidateQueries({ queryKey: ['investigationsList'] }))
                                .catch((e: unknown) => alert(extractFastApiErrorMessage(e)))}
                              className="px-2.5 py-1 rounded border border-emerald-700/50 text-[11px] font-mono text-emerald-400 hover:text-emerald-300 hover:border-emerald-600/60 transition-colors"
                            >
                              Replay
                            </button>
                          )}
                          {/* Export buttons */}
                          {(['json', 'csv', 'markdown'] as const).map((fmt) => (
                            <button
                              key={fmt}
                              onClick={() => api.exportControlledInvestigation(inv.investigation_id, fmt)}
                              className="flex items-center gap-1 px-2.5 py-1 rounded border border-slate-700 text-[11px] font-mono text-slate-400 hover:text-slate-200 hover:border-slate-600 transition-colors"
                            >
                              ↓ .{fmt === 'markdown' ? 'md' : fmt}
                            </button>
                          ))}
                        </div>

                        {/* Scope note */}
                        <p className="text-[10px] text-slate-700 font-mono">
                          INCONCLUSIVE ≠ STABLE · RSI provisional · SCIENTIFICALLY_VALIDATED = 0 · CALIBRATION_ACCEPTED (1.500%) · PROT ±0.010 °C/yr (exploratory)
                        </p>
                      </>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* ── New Investigation Wizard Modal ─────────────────────────────────── */}
      {showWizard && (
        <div
          className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center"
          onClick={(e) => { if (e.target === e.currentTarget) closeWizard(); }}
        >
          <div className="max-w-lg w-full mx-4 bg-slate-900 border border-slate-700 rounded-xl p-6 space-y-4">
            {/* Modal header */}
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-white flex items-center gap-2">
                <FlaskConical className="w-4 h-4 text-blue-400" />
                New Investigation
              </h2>
              <button
                onClick={closeWizard}
                className="text-slate-400 hover:text-white transition-colors"
                aria-label="Close"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Brief description */}
            <p className="text-[11px] font-mono text-slate-500">
              A controlled investigation runs the same HAC+TOST analysis across multiple representation alternatives with a locked procedure and deterministic seeds.
            </p>

            {/* Step indicator */}
            <div className="flex items-center gap-2 text-xs font-mono">
              {([1, 2, 3] as const).map((s) => (
                <React.Fragment key={s}>
                  <span
                    className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold ${
                      wizardStep === s
                        ? 'bg-blue-600 text-white'
                        : wizardStep > s
                        ? 'bg-emerald-700 text-white'
                        : 'bg-slate-800 text-slate-500'
                    }`}
                  >
                    {s}
                  </span>
                  {s < 3 && <span className="text-slate-700 text-[10px]">──</span>}
                </React.Fragment>
              ))}
              <span className="ml-2 text-slate-400">{stepLabels[wizardStep - 1]}</span>
            </div>

            {/* Error display */}
            {wizardError && (
              <div className="rounded-lg border border-red-800/40 bg-red-950/20 p-3 flex items-start gap-2 text-sm text-red-300">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <span className="font-mono text-xs">{wizardError}</span>
              </div>
            )}

            {/* ── Step 1: Define Baseline ── */}
            {wizardStep === 1 && (
              <div className="space-y-3">
                <p className="text-[11px] font-mono text-slate-600">
                  Step 1 registers a baseline EvidenceConfig for the native-resolution (0.25°, daily) NOAA OISST series over the specified date range.
                  This becomes REP_0 — the reference against which alternative representations are differenced (Δβ = β_k − β_0).
                </p>
                <div>
                  <div className="flex items-baseline justify-between">
                    <label className="block text-xs text-slate-400 mb-1 font-mono">Research Question <span className="text-slate-600">(min 5 chars, locked to this investigation)</span></label>
                    <span className={`text-[10px] font-mono ${wizardQuestion.length > 450 ? 'text-amber-500' : 'text-slate-700'}`}>{wizardQuestion.length}/500</span>
                  </div>
                  <textarea
                    value={wizardQuestion}
                    onChange={(e) => setWizardQuestion(e.target.value)}
                    rows={2}
                    autoFocus
                    maxLength={500}
                    className="w-full px-3 py-2 rounded-md bg-slate-800 border border-slate-700 text-sm text-slate-200 focus:outline-none focus:border-blue-500 font-mono resize-none"
                    placeholder="e.g. Does the Bay of Bengal SST warming trend (+0.08074 °C/yr) remain stable across spatial resolution, temporal aggregation, and sampling density choices?"
                  />
                  {wizardQuestion.trim().length > 0 && wizardQuestion.trim().length < 5 && (
                    <p className="text-[10px] font-mono text-amber-600 mt-0.5">At least 5 characters required.</p>
                  )}
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1 font-mono">Name *</label>
                  <input
                    type="text"
                    value={wizardName}
                    onChange={(e) => setWizardName(e.target.value)}
                    className="w-full px-3 py-2 rounded-md bg-slate-800 border border-slate-700 text-sm text-slate-200 focus:outline-none focus:border-blue-500 font-mono"
                    placeholder="e.g. Bay of Bengal SST Stability Investigation 2026"
                  />
                </div>
                <div className="flex items-center justify-between">
                  <p className="text-[11px] font-mono text-slate-600">Date range: NOAA OISST available 2021-01-01 to 2025-12-31 (1826 days, Bay of Bengal)</p>
                  {(wizardStartDate !== '2021-01-01' || wizardEndDate !== '2025-12-31') && (
                    <button
                      onClick={() => { setWizardStartDate('2021-01-01'); setWizardEndDate('2025-12-31'); }}
                      className="text-[11px] font-mono text-blue-500 hover:text-blue-400 transition-colors shrink-0 ml-2"
                    >
                      Use full range
                    </button>
                  )}
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-slate-400 mb-1 font-mono">Start Date</label>
                    <input
                      type="date"
                      value={wizardStartDate}
                      onChange={(e) => setWizardStartDate(e.target.value)}
                      className="w-full px-3 py-2 rounded-md bg-slate-800 border border-slate-700 text-sm text-slate-200 focus:outline-none focus:border-blue-500 font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1 font-mono">End Date</label>
                    <input
                      type="date"
                      value={wizardEndDate}
                      onChange={(e) => setWizardEndDate(e.target.value)}
                      className="w-full px-3 py-2 rounded-md bg-slate-800 border border-slate-700 text-sm text-slate-200 focus:outline-none focus:border-blue-500 font-mono"
                    />
                  </div>
                </div>
                {wizardStartDate && wizardEndDate && wizardStartDate < wizardEndDate && (
                  <div className="text-[11px] font-mono text-slate-700">
                    {(() => {
                      const days = Math.round((new Date(wizardEndDate).getTime() - new Date(wizardStartDate).getTime()) / 86400000);
                      const hacM = Math.max(7, Math.round(4 * Math.pow(days / 100, 2 / 9)));
                      return `${days} days (${(days / 365.25).toFixed(1)} years) · HAC m=${hacM} lags`;
                    })()}
                  </div>
                )}
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={wizardSynthetic}
                    onChange={(e) => setWizardSynthetic(e.target.checked)}
                    className="rounded border-slate-600"
                  />
                  <span className="text-xs text-slate-400 font-mono">Use synthetic data <span className="text-amber-600">(fast demo — not empirical ocean data)</span></span>
                </label>
                {!wizardSynthetic && wizardStartDate && wizardEndDate &&
                 (wizardStartDate < '2021-01-01' || wizardEndDate > '2025-12-31') && (
                  <div className="text-[11px] font-mono text-amber-600">
                    ⚠ Selected range extends beyond NOAA OISST availability (2021-01-01 to 2025-12-31).
                  </div>
                )}
                <div className="flex justify-end gap-2 pt-2 border-t border-slate-800">
                  <button
                    onClick={closeWizard}
                    className="px-4 py-1.5 rounded-md text-sm text-slate-400 hover:text-white border border-slate-700 hover:border-slate-500 transition-colors font-mono"
                  >
                    Cancel
                  </button>
                  <button
                    onClick={() => baselineMutation.mutate()}
                    disabled={
                      !wizardName.trim() ||
                      wizardQuestion.trim().length < 5 ||
                      !wizardStartDate || !wizardEndDate ||
                      wizardStartDate >= wizardEndDate ||
                      baselineMutation.isPending
                    }
                    className="px-4 py-1.5 rounded-md bg-blue-600 hover:bg-blue-500 text-white text-sm disabled:opacity-50 disabled:cursor-not-allowed transition-colors font-mono"
                  >
                    {baselineMutation.isPending ? 'Defining…' : 'Next →'}
                  </button>
                </div>
              </div>
            )}

            {/* ── Step 2: Generate Representations ── */}
            {wizardStep === 2 && configId && (
              <div className="space-y-3">
                {wizardQuestion && (
                  <div className="text-xs font-mono text-slate-400 italic border-l-2 border-blue-500/40 pl-3">
                    "{wizardQuestion.length > 80 ? wizardQuestion.slice(0, 80) + '…' : wizardQuestion}"
                  </div>
                )}
                <div className="flex items-center justify-between">
                  <div className="text-xs font-mono text-slate-500 bg-slate-800 rounded px-3 py-2 flex-1">
                    <span className="text-slate-300">{wizardName}</span>
                    {' · '}Baseline config: <span className="text-blue-300">{configId.slice(0, 16)}…</span>
                  </div>
                  <div className="flex gap-2 ml-2 shrink-0">
                    <button
                      onClick={() => {
                        setTemporalResolutions(['weekly', 'monthly']);
                        setSpatialResolutions([0.5, 1.0]);
                        setSamplingDensities([]);
                      }}
                      className="text-[11px] font-mono text-blue-500 hover:text-blue-400 transition-colors"
                    >
                      All temporal+spatial
                    </button>
                    {(temporalResolutions.length > 0 || spatialResolutions.length > 0 || samplingDensities.length > 0) && (
                      <button
                        onClick={() => {
                          setTemporalResolutions([]);
                          setSpatialResolutions([]);
                          setSamplingDensities([]);
                          setGenerationResult(null);
                        }}
                        className="text-[11px] font-mono text-slate-500 hover:text-slate-300 transition-colors"
                      >
                        Clear
                      </button>
                    )}
                  </div>
                </div>
                <div>
                  <div className="text-xs text-slate-400 mb-2 font-mono">Temporal Resolutions <span className="text-slate-600">(aggregate daily → weekly/monthly before fitting)</span></div>
                  <div className="flex gap-4">
                    {(['weekly', 'monthly'] as const).map((res) => (
                      <label key={res} className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer font-mono">
                        <input
                          type="checkbox"
                          checked={temporalResolutions.includes(res)}
                          onChange={(e) =>
                            setTemporalResolutions((prev) =>
                              e.target.checked ? [...prev, res] : prev.filter((r) => r !== res)
                            )
                          }
                          className="rounded border-slate-600"
                        />
                        {res}
                      </label>
                    ))}
                  </div>
                </div>
                <div>
                  <div className="text-xs text-slate-400 mb-2 font-mono">Spatial Resolutions <span className="text-slate-600">(coarsen 0.25° grid to 0.5° or 1.0° before fitting)</span></div>
                  <div className="flex gap-4">
                    {([0.5, 1.0] as const).map((res) => (
                      <label key={res} className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer font-mono">
                        <input
                          type="checkbox"
                          checked={spatialResolutions.includes(res)}
                          onChange={(e) =>
                            setSpatialResolutions((prev) =>
                              e.target.checked ? [...prev, res] : prev.filter((r) => r !== res)
                            )
                          }
                          className="rounded border-slate-600"
                        />
                        {res}°
                      </label>
                    ))}
                  </div>
                </div>
                <div>
                  <div className="text-xs text-slate-400 mb-2 font-mono">Sampling Densities <span className="text-slate-600">(random subsample % of ocean cells before fitting)</span></div>
                  <div className="flex gap-4">
                    {([0.75, 0.5, 0.25] as const).map((d) => (
                      <label key={d} className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer font-mono">
                        <input
                          type="checkbox"
                          checked={samplingDensities.includes(d)}
                          onChange={(e) =>
                            setSamplingDensities((prev) =>
                              e.target.checked ? [...prev, d] : prev.filter((r) => r !== d)
                            )
                          }
                          className="rounded border-slate-600"
                        />
                        {(d * 100).toFixed(0)}%
                      </label>
                    ))}
                  </div>
                </div>
                {/* Why depth and source composition are unavailable */}
                <div className="text-[10px] font-mono text-slate-700 border border-slate-800 rounded px-2 py-1.5 space-y-0.5">
                  <div><span className="text-slate-500">Depth dimension</span>: requires subsurface temperature profiles. NOAA OISST v2.1 is a surface-only (~0.2 m) product — depth stability cannot execute.</div>
                  <div><span className="text-slate-500">Source composition</span>: requires ≥365 days of independent in-situ data. Current ARGO archive spans ~30 days and is non-independent (OISST uses ARGO for bias correction).</div>
                </div>
                {temporalResolutions.length === 0 && spatialResolutions.length === 0 && samplingDensities.length === 0 && !generationResult && (
                  <div className="text-[11px] font-mono text-slate-600">
                    Select at least one temporal resolution, spatial resolution, or sampling density to generate alternatives.
                  </div>
                )}
                {(temporalResolutions.length > 0 || spatialResolutions.length > 0 || samplingDensities.length > 0) && !generationResult && (
                  <div className="text-[11px] font-mono text-slate-500">
                    ~{temporalResolutions.length + spatialResolutions.length + samplingDensities.length} alternative(s) expected
                    {' · '}1 baseline + {temporalResolutions.length + spatialResolutions.length + samplingDensities.length} alternatives = {1 + temporalResolutions.length + spatialResolutions.length + samplingDensities.length} total runs
                  </div>
                )}
                {generationResult && (
                  <div className="space-y-1">
                    <div className="text-xs font-mono text-emerald-400 bg-emerald-900/20 border border-emerald-800/30 rounded px-3 py-2">
                      ✓ {generationResult.accepted_count} configuration(s) accepted
                      {generationResult.rejected_count > 0 && (
                        <span className="text-amber-400 ml-2" title="Rejected: insufficient data, duplicate config, or min_obs not met">
                          · {generationResult.rejected_count} rejected
                        </span>
                      )}
                    </div>
                    {generationResult.accepted.length > 0 && (
                      <div className="text-[11px] font-mono text-slate-500 max-h-24 overflow-y-auto">
                        {generationResult.accepted.slice(0, 8).map((cfg, i) => (
                          <div key={i} className="text-slate-500">
                            · {String((cfg as Record<string,unknown>)['config_id'] || (cfg as Record<string,unknown>)['name'] || `config-${i+1}`).slice(0, 40)}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
                <div className="flex justify-between gap-2 pt-2 border-t border-slate-800">
                  <button
                    onClick={() => { setWizardStep(1); setWizardError(null); }}
                    className="px-4 py-1.5 rounded-md text-sm text-slate-400 hover:text-white border border-slate-700 hover:border-slate-500 transition-colors font-mono"
                  >
                    ← Back
                  </button>
                  <div className="flex gap-2">
                    <button
                      onClick={closeWizard}
                      className="px-4 py-1.5 rounded-md text-sm text-slate-400 hover:text-white border border-slate-700 hover:border-slate-500 transition-colors font-mono"
                    >
                      Cancel
                    </button>
                    <button
                      onClick={() => generateMutation.mutate()}
                      disabled={
                        generateMutation.isPending ||
                        (temporalResolutions.length === 0 && spatialResolutions.length === 0 && samplingDensities.length === 0)
                      }
                      className="px-4 py-1.5 rounded-md bg-blue-600 hover:bg-blue-500 text-white text-sm disabled:opacity-50 disabled:cursor-not-allowed transition-colors font-mono"
                    >
                      {generateMutation.isPending ? 'Generating…' : 'Next →'}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* ── Step 3: Start Investigation ── */}
            {wizardStep === 3 && generationResult && (
              <div className="space-y-3">
                {wizardQuestion && (
                  <div className="text-xs font-mono text-slate-400 italic border-l-2 border-blue-500/40 pl-3">
                    "{wizardQuestion.length > 80 ? wizardQuestion.slice(0, 80) + '…' : wizardQuestion}"
                  </div>
                )}
                <div className="text-xs font-mono text-slate-400">
                  <span className="text-slate-300">{wizardName}</span>
                  {' · '}Baseline: <span className="text-blue-300">{configId?.slice(0, 20)}…</span>
                  {' · '}{wizardStartDate} to {wizardEndDate}
                  {' · '}{generationResult.accepted_count} alternative(s) ready to run
                  {' · '}<span className="text-slate-300">{1 + generationResult.accepted_count} total runs</span>
                  {wizardSynthetic && <span className="text-amber-500 ml-2">· synthetic data</span>}
                </div>
                {generationResult.accepted.length > 0 && (
                  <div className="space-y-1 max-h-28 overflow-y-auto rounded bg-slate-800 p-2">
                    {generationResult.accepted.slice(0, 6).map((c, i) => {
                      const cid = (c as { config_id?: string }).config_id ?? 'unknown';
                      return (
                        <div key={i} className="text-[11px] font-mono text-slate-400">
                          {cid.length > 24 ? `${cid.slice(0, 24)}…` : cid}
                        </div>
                      );
                    })}
                    {generationResult.accepted.length > 6 && (
                      <div className="text-[11px] font-mono text-slate-500">
                        +{generationResult.accepted.length - 6} more
                      </div>
                    )}
                  </div>
                )}
                {!wizardSynthetic && wizardStartDate && wizardEndDate &&
                 (wizardStartDate < '2021-01-01' || wizardEndDate > '2025-12-31') && (
                  <div className="text-[11px] font-mono text-amber-600">
                    ⚠ Date range extends beyond NOAA OISST availability (2021–2025).
                  </div>
                )}
                {/* Analysis parameters note */}
                <div className="text-[11px] font-mono text-slate-600 bg-slate-800/50 rounded px-2 py-1.5">
                  {(() => {
                    const days = wizardStartDate && wizardEndDate
                      ? Math.round((new Date(wizardEndDate).getTime() - new Date(wizardStartDate).getTime()) / 86400000)
                      : 1826;
                    const hacM = Math.max(7, Math.round(4 * Math.pow(days / 100, 2 / 9)));
                    return `Analysis lock: model_a · TOST PROT ±0.010 °C/yr · α=0.05 · B=500 · HAC m=${hacM} (${days} days) · seed ${wizardSeed}`;
                  })()}
                </div>
                <div className="flex items-center gap-3">
                  <label className="text-xs text-slate-400 font-mono shrink-0">Global Seed <span className="text-slate-600">(default: 42)</span></label>
                  <input
                    type="number"
                    value={wizardSeed}
                    onChange={(e) => setWizardSeed(Math.max(0, Math.min(2147483647, parseInt(e.target.value) || 42)))}
                    className="w-28 px-2 py-1 rounded bg-slate-800 border border-slate-700 text-xs text-slate-300 font-mono focus:outline-none focus:border-blue-500"
                    min={0}
                    max={2147483647}
                  />
                  <button
                    onClick={() => setWizardSeed(Math.floor(Math.random() * 2147483647))}
                    className="text-[11px] font-mono text-slate-500 hover:text-slate-300 transition-colors shrink-0"
                    title="Generate a random seed"
                  >
                    ↻ random
                  </button>
                  <span className="text-[10px] font-mono text-slate-600">All bootstrap and sampling operations use seeds derived from this value.</span>
                </div>
                <div>
                  <div className="text-xs text-slate-400 mb-2 font-mono">Execution Mode <span className="text-slate-600">(sequential = same thread, fully deterministic; parallel = concurrent threads, faster but seed order may vary)</span></div>
                  <div className="flex gap-4">
                    {(['sequential', 'parallel'] as const).map((mode) => (
                      <label key={mode} className="flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer font-mono">
                        <input
                          type="radio"
                          name="wizard-execution-mode"
                          value={mode}
                          checked={executionMode === mode}
                          onChange={() => setExecutionMode(mode)}
                          className="border-slate-600"
                        />
                        {mode}
                      </label>
                    ))}
                  </div>
                </div>
                <div className="flex justify-between gap-2 pt-2 border-t border-slate-800">
                  <button
                    onClick={() => { setWizardStep(2); setWizardError(null); }}
                    className="px-4 py-1.5 rounded-md text-sm text-slate-400 hover:text-white border border-slate-700 hover:border-slate-500 transition-colors font-mono"
                  >
                    ← Back
                  </button>
                  <div className="flex gap-2">
                    <button
                      onClick={closeWizard}
                      className="px-4 py-1.5 rounded-md text-sm text-slate-400 hover:text-white border border-slate-700 hover:border-slate-500 transition-colors font-mono"
                    >
                      Cancel
                    </button>
                    <button
                      onClick={() => investigationMutation.mutate()}
                      disabled={investigationMutation.isPending || investigationMutation.isSuccess || generationResult.accepted_count === 0}
                      className={`px-4 py-1.5 rounded-md text-white text-sm disabled:opacity-50 disabled:cursor-not-allowed transition-colors font-mono ${investigationMutation.isSuccess ? 'bg-emerald-700' : 'bg-emerald-600 hover:bg-emerald-500'}`}
                    >
                      {investigationMutation.isSuccess ? '✓ Launched!' : investigationMutation.isPending ? 'Starting…' : 'Start Investigation'}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
