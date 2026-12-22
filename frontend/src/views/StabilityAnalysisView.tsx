import React, { useState } from 'react';
import { useQuery, useMutation } from '@tanstack/react-query';
import { BarChart3, AlertTriangle, KeyRound, ChevronDown, ChevronRight, Info, TrendingUp, Download, RefreshCw, CheckCircle, XCircle } from 'lucide-react';
import { api, extractFastApiErrorMessage, type ExperimentSummary, type ComparisonDetail } from '../api/client';

interface Props {
  experimentId: string | null;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string) => void;
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
}

// ── Helpers ─────────────────────────────────────────────────────────────────

function stabilityBadgeClass(status: string | null | undefined): string {
  if (!status) return 'text-slate-400 bg-slate-800 border-slate-700';
  if (status === 'STABLE') return 'text-emerald-400 bg-emerald-900/30 border-emerald-700/50';
  if (status === 'UNSTABLE' || status === 'DIRECTIONAL_REVERSAL')
    return 'text-red-400 bg-red-900/30 border-red-700/50';
  if (status === 'INCONCLUSIVE') return 'text-amber-400 bg-amber-900/30 border-amber-700/50';
  return 'text-slate-400 bg-slate-800 border-slate-700';
}


function fmt(n: number | null | undefined, d = 4): string {
  if (n == null) return '—';
  return n >= 0 ? `+${n.toFixed(d)}` : n.toFixed(d);
}

function fmtAbs(n: number | null | undefined, d = 4): string {
  if (n == null) return '—';
  return n.toFixed(d);
}

function pFmt(p: number | null | undefined): string {
  if (p == null) return '—';
  if (p < 0.001) return '<0.001';
  return p.toFixed(3);
}

function ciStr(lower: number | null | undefined, upper: number | null | undefined, d = 4): string {
  if (lower == null || upper == null) return '—';
  return `[${lower.toFixed(d)}, ${upper.toFixed(d)}]`;
}

function ciPairStr(pair: [number, number] | null | undefined, d = 4): string {
  if (!pair) return '—';
  return `[${pair[0].toFixed(d)}, ${pair[1].toFixed(d)}]`;
}

function pct(n: number | null | undefined): string {
  if (n == null) return '—';
  return `${(n * 100).toFixed(1)}%`;
}

// Sort comparisons: UNSTABLE/REVERSAL first, then INCONCLUSIVE, then STABLE, then others
function stabilityOrder(s: string | null | undefined): number {
  if (s === 'UNSTABLE' || s === 'DIRECTIONAL_REVERSAL') return 0;
  if (s === 'INCONCLUSIVE') return 1;
  if (s === 'STABLE') return 2;
  return 3;
}

// ── Sub-components ────────────────────────────────────────────────────────────

function StatusBadge({ status }: { status: string | null | undefined }) {
  return (
    <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-xs font-mono border ${stabilityBadgeClass(status)}`}>
      {status ?? '—'}
    </span>
  );
}

// ── Main view ─────────────────────────────────────────────────────────────────

export const StabilityAnalysisView: React.FC<Props> = ({
  experimentId,
  recentExperiments,
  onSelectExperiment,
  isAuthenticated = true,
  onRequestAuth,
}) => {
  const [expandedRow, setExpandedRow] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const replayMutation = useMutation({
    mutationFn: (id: string) => api.startReplayJob(id),
    onSuccess: () => { /* replay job queued */ },
  });

  const exportMutation = useMutation({
    mutationFn: ({ id, fmt }: { id: string; fmt: 'json' | 'csv' | 'markdown' }) =>
      api.downloadExport(id, fmt),
    onError: (err) => setExportError(extractFastApiErrorMessage(err)),
    onSuccess: () => setExportError(null),
  });

  const { data, isLoading, error } = useQuery({
    queryKey: ['experimentResults', experimentId],
    queryFn: () => api.getExperimentResults(experimentId!),
    enabled: isAuthenticated && Boolean(experimentId),
    staleTime: 60000,
  });

  // ── Auth gate ────────────────────────────────────────────────────────────
  if (!isAuthenticated) {
    return (
      <div className="max-w-2xl mx-auto py-24 px-4 text-center space-y-4">
        <KeyRound className="w-8 h-8 text-blue-400 mx-auto" />
        <p className="text-slate-400 text-sm">Authentication required to view experiment results.</p>
        {onRequestAuth && (
          <button
            onClick={onRequestAuth}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium"
          >
            <KeyRound className="w-4 h-4" />
            Configure API Key
          </button>
        )}
      </div>
    );
  }

  // ── Derived data ─────────────────────────────────────────────────────────
  const summary = data?.summary;
  const rsi = data?.rsi;
  const attribution = data?.multidimensional_attribution;
  const baseline = data?.representations?.['REP_0'] ?? null;

  const comparisons: ComparisonDetail[] = data
    ? Object.values(data.comparisons).sort(
        (a, b) => stabilityOrder(a.stability_status) - stabilityOrder(b.stability_status)
      )
    : [];

  const stableCount = comparisons.filter((c) => c.stability_status === 'STABLE').length;
  const inconclusiveCount = comparisons.filter((c) => c.stability_status === 'INCONCLUSIVE').length;
  const unstableCount = comparisons.filter(
    (c) => c.stability_status === 'UNSTABLE' || c.stability_status === 'DIRECTIONAL_REVERSAL'
  ).length;

  const overallStatus = summary?.overall_stability;
  const isSynthetic = summary?.execution_mode === 'synthetic';

  // Dimension rows for attribution table
  const dimImpacts = attribution?.dimension_impacts ?? {};
  const dimRepsEval = attribution?.dimension_reps_evaluated ?? {};
  const dominantDim = attribution?.dominant_dimension ?? summary?.dominant_dimension;

  // All dimensions, ordered canonical + extras
  const canonicalDims = ['temporal_resolution', 'spatial_resolution', 'sampling_density'];
  const allDims = [
    ...canonicalDims,
    ...Object.keys(dimImpacts).filter((k) => !canonicalDims.includes(k)),
  ].filter((k) => k in dimImpacts || k in dimRepsEval);

  return (
    <div className="max-w-6xl mx-auto py-6 px-4 space-y-5">

      {/* ── Section 1: Experiment selector ─────────────────────────────── */}
      {recentExperiments.length > 0 && (
        <div className="flex gap-2 items-center">
          <label className="text-[11px] text-slate-500 font-mono uppercase tracking-wider shrink-0">
            Experiment
          </label>
          <select
            value={experimentId ?? ''}
            onChange={(e) => onSelectExperiment(e.target.value)}
            className="flex-1 max-w-md px-2.5 py-1.5 rounded-md bg-slate-900 border border-slate-700 text-sm text-slate-200 focus:outline-none focus:border-blue-500 font-mono"
          >
            <option value="" disabled>Select…</option>
            {recentExperiments
              .filter((e) => e.status === 'COMPLETED')
              .map((e) => (
                <option key={e.experiment_id} value={e.experiment_id}>
                  {e.name}
                </option>
              ))}
          </select>
        </div>
      )}

      {/* ── Empty / loading / error states ─────────────────────────────── */}
      {!experimentId ? (
        <div className="rounded-lg border border-slate-800 bg-slate-900 p-12 text-center text-slate-500 text-sm">
          Select a completed experiment to view results.
        </div>
      ) : isLoading ? (
        <div className="rounded-lg border border-slate-800 bg-slate-900 p-12 text-center space-y-3">
          <div className="inline-block w-5 h-5 rounded-full border-2 border-blue-500 border-t-transparent animate-spin" />
          <div className="text-sm text-slate-400 font-mono">Loading results…</div>
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-800/40 bg-red-950/20 p-5 flex items-start gap-2 text-sm text-red-300">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <span className="font-mono">{extractFastApiErrorMessage(error)}</span>
        </div>
      ) : (
        <>
          {/* ── Section 2: Header ─────────────────────────────────────── */}
          <div className="space-y-1">
            <div className="flex items-center gap-3 flex-wrap">
              <h2 className="text-base font-semibold text-slate-100 font-mono">
                {summary?.name ?? experimentId}
              </h2>
              {isSynthetic && (
                <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold uppercase tracking-wide text-amber-300 bg-amber-900/30 border border-amber-700/50">
                  Synthetic Benchmark
                </span>
              )}
              {summary?.execution_mode && !isSynthetic && (
                <span className="px-2 py-0.5 rounded text-[10px] font-mono text-blue-300 bg-blue-900/20 border border-blue-700/40 uppercase tracking-wide">
                  {summary.execution_mode}
                </span>
              )}
            </div>
            {summary?.research_question && (
              <p className="text-sm text-slate-400 italic">
                {summary.research_question}
              </p>
            )}
            {isSynthetic && (
              <p className="text-[11px] text-amber-500 font-mono">
                Synthetic benchmark accuracy is NOT empirical scientific validation. 1,400-evaluation benchmark uses synthetic data only.
              </p>
            )}
          </div>

          {/* ── Toolbar: Export + Replay ─────────────────────────────── */}
          {experimentId && (
            <div className="flex items-center gap-2 flex-wrap">
              {/* Export buttons */}
              {(['json', 'csv', 'markdown'] as const).map((fmt) => (
                <button
                  key={fmt}
                  onClick={() => exportMutation.mutate({ id: experimentId, fmt })}
                  disabled={exportMutation.isPending}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-700 text-xs font-mono text-slate-400 hover:text-slate-200 hover:border-slate-600 transition-colors disabled:opacity-50"
                >
                  <Download className="w-3 h-3" />
                  .{fmt === 'markdown' ? 'md' : fmt}
                </button>
              ))}
              {/* Replay verification */}
              <button
                onClick={() => experimentId && replayMutation.mutate(experimentId)}
                disabled={replayMutation.isPending}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-slate-700 text-xs font-mono text-slate-400 hover:text-slate-200 hover:border-slate-600 transition-colors disabled:opacity-50 ml-auto"
              >
                <RefreshCw className={`w-3 h-3 ${replayMutation.isPending ? 'animate-spin' : ''}`} />
                {replayMutation.isPending ? 'Queuing…' : 'Queue Replay'}
              </button>
              {replayMutation.isSuccess && (
                <span className="text-xs font-mono text-emerald-400 flex items-center gap-1">
                  <CheckCircle className="w-3 h-3" />
                  Replay queued — monitor for verification result
                </span>
              )}
              {replayMutation.isError && (
                <span className="text-xs font-mono text-red-400 flex items-center gap-1">
                  <XCircle className="w-3 h-3" />
                  {extractFastApiErrorMessage(replayMutation.error)}
                </span>
              )}
              {exportError && (
                <span className="text-xs font-mono text-red-400">{exportError}</span>
              )}
            </div>
          )}

          {/* ── Section 3: Hero stat cards ───────────────────────────── */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {/* Baseline Trend */}
            <div className="rounded-lg border border-slate-800 bg-slate-900 p-4 space-y-1">
              <div className="flex items-center gap-1">
                <TrendingUp className="w-3 h-3 text-slate-500" />
                <span className="text-[10px] text-slate-500 uppercase font-mono tracking-wider">Baseline Trend</span>
              </div>
              <div className="text-xl font-bold font-mono text-slate-100">
                {fmt(baseline?.regional_trend)}
                <span className="text-xs text-slate-400 ml-1">°C/yr</span>
              </div>
              <div className="text-[11px] text-slate-500 font-mono">
                ±{fmtAbs(baseline?.hac_se)} · p={pFmt(baseline?.p_value)}
              </div>
            </div>

            {/* Overall Stability */}
            <div className="rounded-lg border border-slate-800 bg-slate-900 p-4 space-y-1">
              <div className="text-[10px] text-slate-500 uppercase font-mono tracking-wider">Overall Stability</div>
              <div className={`text-sm font-bold font-mono px-2 py-1 rounded border inline-block ${stabilityBadgeClass(overallStatus)}`}>
                {overallStatus ?? '—'}
              </div>
              {summary?.dominant_dimension && (
                <div className="text-[11px] text-slate-500 font-mono truncate">
                  dom: {summary.dominant_dimension.replace(/_/g, ' ')}
                </div>
              )}
            </div>

            {/* RSI Score */}
            <div className="rounded-lg border border-slate-800 bg-slate-900 p-4 space-y-1">
              <div className="text-[10px] text-slate-500 uppercase font-mono tracking-wider">RSI Score</div>
              <div className="text-xl font-bold font-mono text-amber-300">
                {rsi?.rsi_final != null ? rsi.rsi_final.toFixed(4) : '—'}
              </div>
              <div className="text-[11px] text-slate-500 font-mono">
                {rsi?.qualitative_category ?? 'provisional'} · 0–1 scale
              </div>
            </div>

            {/* Comparisons */}
            <div className="rounded-lg border border-slate-800 bg-slate-900 p-4 space-y-1">
              <div className="flex items-center gap-1">
                <BarChart3 className="w-3 h-3 text-slate-500" />
                <span className="text-[10px] text-slate-500 uppercase font-mono tracking-wider">Comparisons</span>
              </div>
              <div className="text-xl font-bold font-mono text-slate-100">{comparisons.length}</div>
              <div className="text-[11px] font-mono space-x-1">
                <span className="text-emerald-400">{stableCount} stable</span>
                <span className="text-slate-600">·</span>
                <span className="text-amber-400">{inconclusiveCount} inconclusive</span>
                {unstableCount > 0 && (
                  <>
                    <span className="text-slate-600">·</span>
                    <span className="text-red-400">{unstableCount} unstable</span>
                  </>
                )}
              </div>
            </div>
          </div>

          {/* ── Section 4: Warning box ───────────────────────────────── */}
          {(overallStatus === 'INCONCLUSIVE') && (
            <div className="rounded-lg border border-amber-700/50 bg-amber-900/15 px-4 py-3 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              <div className="text-sm font-mono text-amber-300">
                <span className="font-bold">INCONCLUSIVE ≠ STABLE:</span>{' '}
                precision is insufficient to confirm equivalence. This result cannot be interpreted as evidence of stability.
              </div>
            </div>
          )}
          {(overallStatus === 'UNSTABLE' || overallStatus === 'DIRECTIONAL_REVERSAL') && (
            <div className="rounded-lg border border-red-700/50 bg-red-900/15 px-4 py-3 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
              <div className="text-sm font-mono text-red-300">
                <span className="font-bold">UNSTABLE{overallStatus === 'DIRECTIONAL_REVERSAL' ? ' — DIRECTIONAL REVERSAL' : ''}:</span>{' '}
                trend direction or magnitude changes significantly across representations.
              </div>
            </div>
          )}

          {/* ── Section 5: Dimension Analysis ────────────────────────── */}
          {(allDims.length > 0 || attribution?.attribution_statement) && (
            <div className="rounded-lg border border-slate-800 bg-slate-900 overflow-hidden">
              <div className="px-4 py-2.5 border-b border-slate-800 flex items-center gap-2 text-sm font-semibold text-slate-200">
                <Info className="w-4 h-4 text-blue-400" />
                Dimension Analysis
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-800 text-[10px] text-slate-500 font-mono uppercase tracking-wide">
                      <th className="text-left px-4 py-2">Dimension</th>
                      <th className="text-right px-4 py-2">Reps Evaluated</th>
                      <th className="text-right px-4 py-2">Mean |Δtrend| (°C/yr)</th>
                      <th className="text-left px-4 py-2">Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {allDims.map((dim, i) => {
                      const impact = dimImpacts[dim];
                      const repsForDim = dimRepsEval[dim] ?? [];
                      const isDominant = dim === dominantDim;
                      return (
                        <tr
                          key={dim}
                          className={`border-b border-slate-800/50 ${i % 2 !== 0 ? 'bg-slate-950/40' : ''} ${isDominant ? 'ring-1 ring-inset ring-amber-700/40' : ''}`}
                        >
                          <td className="px-4 py-2 font-mono text-slate-300">
                            {dim.replace(/_/g, ' ')}
                            {isDominant && (
                              <span className="ml-2 text-[9px] font-semibold text-amber-400 uppercase tracking-wide border border-amber-700/50 px-1 rounded">
                                dominant
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-2 text-right font-mono text-slate-400">
                            {repsForDim.length > 0 ? repsForDim.length : '—'}
                          </td>
                          <td className="px-4 py-2 text-right font-mono text-slate-300">
                            {impact != null && impact !== 0 ? fmtAbs(impact) : '—'}
                          </td>
                          <td className="px-4 py-2 text-xs text-slate-500 font-mono">
                            {repsForDim.length > 0 ? repsForDim.slice(0, 3).join(', ') + (repsForDim.length > 3 ? '…' : '') : '—'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {attribution?.attribution_statement && (
                <div className="px-4 py-2.5 border-t border-slate-800 text-xs text-slate-500 italic font-mono">
                  {attribution.attribution_statement}
                </div>
              )}
              {attribution?.limitations && (
                <div className="px-4 pb-2.5 text-[11px] text-slate-600 font-mono">
                  {attribution.limitations}
                </div>
              )}
            </div>
          )}

          {/* ── Section 6: Representation Comparisons ────────────────── */}
          <div className="rounded-lg border border-slate-800 bg-slate-900 overflow-hidden">
            <div className="px-4 py-2.5 border-b border-slate-800 flex items-center gap-2 text-sm font-semibold text-slate-200">
              <BarChart3 className="w-4 h-4 text-blue-400" />
              Representation Comparisons
              <span className="ml-auto text-[10px] text-slate-600 font-mono font-normal">click row to expand TOST</span>
            </div>
            {comparisons.length === 0 ? (
              <div className="p-8 text-center text-slate-500 text-sm font-mono">No comparisons available.</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-800 text-[10px] text-slate-500 font-mono uppercase tracking-wide">
                      <th className="text-left px-3 py-2 w-6"></th>
                      <th className="text-left px-3 py-2">Rep</th>
                      <th className="text-left px-3 py-2">Dimension</th>
                      <th className="text-right px-3 py-2">Δtrend (°C/yr)</th>
                      <th className="text-right px-3 py-2">90% CI</th>
                      <th className="text-right px-3 py-2">SE</th>
                      <th className="text-left px-3 py-2">Method</th>
                      <th className="text-right px-3 py-2">TOST p</th>
                      <th className="text-left px-3 py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparisons.map((cmp, i) => {
                      const isExpanded = expandedRow === cmp.comparison_id;
                      const tost = cmp.tost_result;
                      return (
                        <React.Fragment key={cmp.comparison_id}>
                          <tr
                            className={`border-b border-slate-800/50 cursor-pointer hover:bg-slate-800/30 ${i % 2 !== 0 ? 'bg-slate-950/40' : ''}`}
                            onClick={() => setExpandedRow(isExpanded ? null : cmp.comparison_id)}
                          >
                            <td className="px-3 py-2 text-slate-600">
                              {isExpanded
                                ? <ChevronDown className="w-3 h-3" />
                                : <ChevronRight className="w-3 h-3" />}
                            </td>
                            <td className="px-3 py-2 font-mono text-slate-300 text-xs">
                              {cmp.alternative_id}
                            </td>
                            <td className="px-3 py-2 font-mono text-slate-500 text-xs">
                              {cmp.changed_dimension?.replace(/_/g, ' ') ?? '—'}
                            </td>
                            <td className="px-3 py-2 text-right font-mono text-slate-300">
                              {fmt(cmp.delta_trend)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono text-slate-400 text-xs whitespace-nowrap">
                              {ciPairStr(cmp.paired_ci_90)}
                            </td>
                            <td className="px-3 py-2 text-right font-mono text-slate-400 text-xs">
                              {fmtAbs(cmp.effective_se, 5)}
                            </td>
                            <td className="px-3 py-2 font-mono text-slate-500 text-xs">
                              {cmp.se_method ?? '—'}
                            </td>
                            <td className="px-3 py-2 text-right font-mono text-slate-400">
                              {pFmt(cmp.tost_p_value)}
                            </td>
                            <td className="px-3 py-2">
                              <StatusBadge status={cmp.stability_status} />
                              {cmp.is_directional_reversal && (
                                <span className="ml-1 text-[9px] text-red-400 font-mono">↕reversal</span>
                              )}
                            </td>
                          </tr>
                          {isExpanded && (
                            <tr className={`border-b border-slate-700/50 ${i % 2 !== 0 ? 'bg-slate-950/60' : 'bg-slate-950/30'}`}>
                              <td colSpan={9} className="px-6 py-3">
                                <div className="text-[11px] font-mono space-y-2">
                                  <div className="text-slate-400 font-semibold uppercase tracking-wide text-[9px]">TOST Detail</div>
                                  {tost ? (
                                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-1 text-slate-400">
                                      <span>t₁ = <span className="text-slate-200">{tost.t1.toFixed(4)}</span></span>
                                      <span>p₁ = <span className="text-slate-200">{pFmt(tost.p1)}</span></span>
                                      <span>t₂ = <span className="text-slate-200">{tost.t2.toFixed(4)}</span></span>
                                      <span>p₂ = <span className="text-slate-200">{pFmt(tost.p2)}</span></span>
                                      <span>df = <span className="text-slate-200">{tost.df != null ? tost.df.toFixed(1) : '—'}</span></span>
                                      <span>α = <span className="text-slate-200">{tost.alpha}</span></span>
                                      <span>equivalent = <span className={tost.is_equivalent ? 'text-emerald-400' : 'text-red-400'}>{tost.is_equivalent ? 'YES' : 'NO'}</span></span>
                                      <span>PROT = <span className="text-slate-200">±{tost.prot_threshold.toFixed(3)}</span></span>
                                      <span className="col-span-2">CI 90% = <span className="text-slate-200">{ciStr(tost.ci_90_lower, tost.ci_90_upper)}</span></span>
                                      <span className="col-span-2">CI 95% = <span className="text-slate-200">{ciStr(tost.ci_95_lower, tost.ci_95_upper)}</span></span>
                                    </div>
                                  ) : (
                                    <span className="text-slate-600">TOST detail not available</span>
                                  )}
                                  {cmp.justification && (
                                    <div className="text-slate-500 italic mt-1 border-t border-slate-800 pt-1">
                                      {cmp.justification}
                                    </div>
                                  )}
                                  {tost?.inference_limitations && (
                                    <div className="text-amber-600 mt-1">
                                      {tost.inference_limitations}
                                    </div>
                                  )}
                                </div>
                              </td>
                            </tr>
                          )}
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* ── Section 7: Baseline Stats (REP_0) ────────────────────── */}
          {baseline && (
            <div className="rounded-lg border border-slate-800 bg-slate-900 overflow-hidden">
              <div className="px-4 py-2.5 border-b border-slate-800 text-sm font-semibold text-slate-200">
                Baseline (REP_0)
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <tbody className="font-mono">
                    {[
                      ['Regional Trend', `${fmt(baseline.regional_trend)} °C/yr`],
                      ['HAC SE', `${fmtAbs(baseline.hac_se)} °C/yr`],
                      ['p-value', pFmt(baseline.p_value)],
                      ['t-statistic', fmtAbs(baseline.t_stat, 4)],
                      ['95% CI', ciStr(baseline.ci_95_lower, baseline.ci_95_upper)],
                      ['90% CI', ciStr(baseline.ci_90_lower, baseline.ci_90_upper)],
                      ['n observations', baseline.n_observations?.toString() ?? '—'],
                      ['Temporal completeness', pct(baseline.temporal_completeness)],
                      ['Seasonal amplitude', baseline.seasonal_amplitude != null ? `${fmtAbs(baseline.seasonal_amplitude)} °C` : '—'],
                    ].map(([label, value], i) => (
                      <tr
                        key={label}
                        className={`border-b border-slate-800/50 ${i % 2 !== 0 ? 'bg-slate-950/40' : ''}`}
                      >
                        <td className="px-4 py-1.5 text-slate-500 text-xs w-56">{label}</td>
                        <td className="px-4 py-1.5 text-slate-200 text-xs">{value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ── Section 8: RSI Breakdown ──────────────────────────────── */}
          {rsi && (
            <div className="rounded-lg border border-slate-800 bg-slate-900 overflow-hidden">
              <div className="px-4 py-2.5 border-b border-slate-800 text-sm font-semibold text-slate-200">
                RSI Breakdown
                <span className="ml-2 text-[10px] font-mono font-normal text-amber-500">provisional — 0–1 scale, near design ceiling ~0.60</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-800 text-[10px] text-slate-500 font-mono uppercase tracking-wide">
                      <th className="text-left px-4 py-2">Sub-index</th>
                      <th className="text-right px-4 py-2">Score</th>
                    </tr>
                  </thead>
                  <tbody className="font-mono">
                    {[
                      ['RSI Final', rsi.rsi_final],
                      ['RSI Temporal', rsi.rsi_temporal],
                      ['RSI Spatial', rsi.rsi_spatial],
                      ['RSI Sampling', rsi.rsi_sampling],
                      ['RSI Equal-weight', rsi.rsi_dimension_equal],
                    ].map(([label, val], i) => (
                      <tr
                        key={label as string}
                        className={`border-b border-slate-800/50 ${i % 2 !== 0 ? 'bg-slate-950/40' : ''}`}
                      >
                        <td className="px-4 py-1.5 text-slate-400 text-xs">{label as string}</td>
                        <td className={`px-4 py-1.5 text-right text-xs ${i === 0 ? 'text-amber-300 font-bold' : 'text-slate-300'}`}>
                          {val != null ? (val as number).toFixed(4) : '—'}
                        </td>
                      </tr>
                    ))}
                    <tr className="border-b border-slate-800/50">
                      <td className="px-4 py-1.5 text-slate-400 text-xs">Directional Reversal</td>
                      <td className={`px-4 py-1.5 text-right text-xs ${rsi.has_directional_reversal ? 'text-red-400' : 'text-emerald-400'}`}>
                        {rsi.has_directional_reversal ? 'YES' : 'NO'}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              {rsi.interpretation && (
                <div className="px-4 py-2.5 border-t border-slate-800 text-xs text-slate-500 font-mono italic">
                  {rsi.interpretation}
                </div>
              )}
            </div>
          )}

          {/* ── Section 9: Scope note ─────────────────────────────────── */}
          <div className="rounded-lg border border-slate-800/60 bg-slate-900/50 px-4 py-3 flex items-start gap-2">
            <Info className="w-3.5 h-3.5 text-slate-600 shrink-0 mt-0.5" />
            <p className="text-[11px] text-slate-600 font-mono leading-relaxed">
              INCONCLUSIVE ≠ STABLE. RSI is provisional (0–1 scale, near design ceiling ~0.60).
              Five-year SST study is insufficient for climate attribution.
              CALIBRATION_ACCEPTED (unconditional false-alarm rate 1.500% ≤ 1.5%).
              SCIENTIFICALLY_VALIDATED = 0.
            </p>
          </div>
        </>
      )}
    </div>
  );
};
