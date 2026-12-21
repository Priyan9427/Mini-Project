import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { BarChart3, AlertTriangle, KeyRound } from 'lucide-react';
import { api, extractFastApiErrorMessage, type ExperimentSummary, type ComparisonDetail } from '../api/client';

interface Props {
  experimentId: string | null;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string) => void;
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
}

function stabilityBadge(status: string | null | undefined) {
  if (!status) return 'text-slate-400 bg-slate-800 border-slate-700';
  if (status === 'STABLE') return 'text-emerald-300 bg-emerald-900/30 border-emerald-700/50';
  if (status === 'UNSTABLE' || status === 'DIRECTIONAL_REVERSAL') return 'text-red-300 bg-red-900/30 border-red-700/50';
  if (status === 'INCONCLUSIVE') return 'text-amber-300 bg-amber-900/30 border-amber-700/50';
  return 'text-slate-400 bg-slate-800 border-slate-700';
}

function rsiColor(rsi: number | null | undefined) {
  if (rsi == null) return 'text-slate-400';
  if (rsi >= 0.7) return 'text-emerald-400';
  if (rsi >= 0.4) return 'text-amber-400';
  return 'text-red-400';
}

function fmt(n: number | null | undefined, d = 4) {
  if (n == null) return '—';
  return n >= 0 ? `+${n.toFixed(d)}` : n.toFixed(d);
}

function pFmt(p: number | null | undefined) {
  if (p == null) return '—';
  if (p < 0.001) return '<0.001';
  return p.toFixed(3);
}

export const StabilityAnalysisView: React.FC<Props> = ({
  experimentId,
  recentExperiments,
  onSelectExperiment,
  isAuthenticated = true,
  onRequestAuth,
}) => {
  const { data, isLoading, error } = useQuery({
    queryKey: ['experimentResults', experimentId],
    queryFn: () => api.getExperimentResults(experimentId!),
    enabled: isAuthenticated && Boolean(experimentId),
    staleTime: 60000,
  });

  if (!isAuthenticated) {
    return (
      <div className="max-w-2xl mx-auto py-24 px-4 text-center space-y-4">
        <KeyRound className="w-8 h-8 text-blue-400 mx-auto" />
        <p className="text-slate-400">Authentication required.</p>
        {onRequestAuth && (
          <button onClick={onRequestAuth} className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium">
            <KeyRound className="w-4 h-4" />Configure API Key
          </button>
        )}
      </div>
    );
  }

  const rsi = data?.rsi;
  const summary = data?.summary;
  const comparisons: ComparisonDetail[] = data ? Object.values(data.comparisons) : [];
  const baseline = data?.representations?.['REP_0'] ?? null;

  return (
    <div className="max-w-6xl mx-auto py-8 px-4 space-y-6">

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
            {recentExperiments.filter((e) => e.status === 'COMPLETED').map((e) => (
              <option key={e.experiment_id} value={e.experiment_id}>
                {e.name}
              </option>
            ))}
          </select>
        </div>
      )}

      {!experimentId ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-12 text-center text-slate-500">
          Select a completed experiment to view results.
        </div>
      ) : isLoading ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-12 text-center">
          <div className="inline-block w-6 h-6 rounded-full border-2 border-blue-500 border-t-transparent animate-spin" />
          <div className="mt-3 text-sm text-slate-400">Loading results…</div>
        </div>
      ) : error ? (
        <div className="rounded-xl border border-red-800/40 bg-red-950/20 p-6 flex items-center gap-2 text-sm text-red-300">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          {extractFastApiErrorMessage(error)}
        </div>
      ) : (
        <>
          {/* Research question + synthetic indicator banner */}
          {(summary?.research_question || summary?.execution_mode === 'synthetic') && (
            <div className="rounded-xl border border-blue-800/40 bg-blue-950/15 px-4 py-3 text-xs text-blue-200 font-mono space-y-1">
              {summary.execution_mode === 'synthetic' && (
                <div className="text-amber-400 font-semibold text-[10px] uppercase tracking-wide">
                  Synthetic benchmark — not empirical ocean evidence
                </div>
              )}
              {summary?.research_question && (
                <div>
                  <span className="text-blue-400 uppercase tracking-wide font-semibold text-[10px]">Research Question: </span>
                  <span className="italic">{summary.research_question}</span>
                </div>
              )}
            </div>
          )}

          {/* Hero stats */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-1">
              <div className="text-xs text-slate-500 uppercase font-mono tracking-wide">RSI Score</div>
              <div className={`text-3xl font-bold font-mono ${rsiColor(rsi?.rsi_final)}`}>
                {rsi?.rsi_final != null ? rsi.rsi_final.toFixed(4) : '—'}
              </div>
              <div className="text-xs text-slate-500 font-mono">0–1 scale · provisional</div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-1">
              <div className="text-xs text-slate-500 uppercase font-mono tracking-wide">Overall Stability</div>
              <div className={`text-lg font-bold font-mono px-2 py-1 rounded border inline-block ${stabilityBadge(summary?.overall_stability)}`}>
                {summary?.overall_stability ?? '—'}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-1">
              <div className="text-xs text-slate-500 uppercase font-mono tracking-wide">Baseline Trend</div>
              <div className="text-xl font-bold font-mono text-slate-100">
                {fmt(baseline?.regional_trend)} <span className="text-sm text-slate-400">°C/yr</span>
              </div>
              <div className="text-xs text-slate-500 font-mono">
                ±{baseline?.hac_se?.toFixed(4) ?? '—'} · p={pFmt(baseline?.p_value)}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-1">
              <div className="text-xs text-slate-500 uppercase font-mono tracking-wide">Comparisons</div>
              <div className="text-3xl font-bold font-mono text-slate-100">{comparisons.length}</div>
              <div className="text-xs text-slate-500 font-mono">
                {comparisons.filter(c => c.stability_status === 'STABLE').length} stable ·{' '}
                {comparisons.filter(c => c.stability_status === 'INCONCLUSIVE').length} inconclusive
                {comparisons.filter(c => c.stability_status === 'UNSTABLE' || c.stability_status === 'DIRECTIONAL_REVERSAL').length > 0 && (
                  <> · <span className="text-red-400">{comparisons.filter(c => c.stability_status === 'UNSTABLE' || c.stability_status === 'DIRECTIONAL_REVERSAL').length} unstable</span></>
                )}
              </div>
            </div>
          </div>

          {/* RSI breakdown + dominant dimension */}
          {(rsi?.rsi_temporal != null || rsi?.rsi_spatial != null || summary?.dominant_dimension) && (
            <div className="rounded-xl border border-slate-800 bg-slate-900 px-4 py-3 flex flex-wrap gap-4 text-xs font-mono">
              {summary?.dominant_dimension && (
                <div>
                  <span className="text-slate-500 uppercase tracking-wide">Dominant Dimension: </span>
                  <span className="text-amber-300">{summary.dominant_dimension.replace(/_/g, ' ')}</span>
                </div>
              )}
              {rsi?.rsi_temporal != null && (
                <div>
                  <span className="text-slate-500">RSI Temporal: </span>
                  <span className="text-blue-300">{rsi.rsi_temporal.toFixed(4)}</span>
                </div>
              )}
              {rsi?.rsi_spatial != null && (
                <div>
                  <span className="text-slate-500">RSI Spatial: </span>
                  <span className="text-blue-300">{rsi.rsi_spatial.toFixed(4)}</span>
                </div>
              )}
              {rsi?.rsi_sampling != null && (
                <div>
                  <span className="text-slate-500">RSI Sampling: </span>
                  <span className="text-blue-300">{rsi.rsi_sampling.toFixed(4)}</span>
                </div>
              )}
              {rsi?.has_directional_reversal && (
                <div className="text-red-400">Directional reversal detected</div>
              )}
            </div>
          )}

          {/* Comparisons table */}
          <div className="rounded-xl border border-slate-800 bg-slate-900 overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-800 flex items-center gap-2 text-sm font-semibold text-slate-200">
              <BarChart3 className="w-4 h-4 text-blue-400" />
              Representation Comparisons
            </div>
            {comparisons.length === 0 ? (
              <div className="p-8 text-center text-slate-500 text-sm">No comparisons available.</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-800 text-xs text-slate-500 font-mono uppercase">
                      <th className="text-left px-4 py-2.5">Representation</th>
                      <th className="text-left px-4 py-2.5">Status</th>
                      <th className="text-right px-4 py-2.5">Δ Trend (°C/yr)</th>
                      <th className="text-right px-4 py-2.5">HAC SE</th>
                      <th className="text-right px-4 py-2.5">TOST p</th>
                      <th className="text-left px-4 py-2.5">Dimension</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparisons.map((cmp, i) => (
                      <tr
                        key={cmp.comparison_id}
                        className={`border-b border-slate-800/50 ${i % 2 === 0 ? '' : 'bg-slate-950/40'}`}
                      >
                        <td className="px-4 py-2.5 font-mono text-slate-300">
                          {cmp.alternative_id}
                        </td>
                        <td className="px-4 py-2.5">
                          <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-mono border ${stabilityBadge(cmp.stability_status)}`}>
                            {cmp.stability_status ?? '—'}
                          </span>
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono text-slate-300">
                          {fmt(cmp.delta_trend)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono text-slate-400">
                          {cmp.effective_se?.toFixed(5) ?? '—'}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono text-slate-400">
                          {pFmt(cmp.tost_p_value)}
                        </td>
                        <td className="px-4 py-2.5 text-xs font-mono text-slate-500">
                          {cmp.changed_dimension ?? '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
};
