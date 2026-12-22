import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  FlaskConical, KeyRound, AlertTriangle, ChevronDown, ChevronRight, CheckCircle,
  XCircle, Clock, Activity,
} from 'lucide-react';
import { api, extractFastApiErrorMessage } from '../api/client';

interface Props {
  isAuthenticated: boolean;
  onRequestAuth: () => void;
}

function statusColor(s: string) {
  if (s === 'COMPLETED') return 'text-emerald-300 bg-emerald-900/30 border-emerald-700/50';
  if (s === 'FAILED') return 'text-red-300 bg-red-900/30 border-red-700/50';
  if (['RUNNING', 'QUEUED', 'PARTIAL_FAILURE'].includes(s)) return 'text-amber-300 bg-amber-900/30 border-amber-700/50';
  if (s === 'CANCELLED') return 'text-slate-400 bg-slate-800/50 border-slate-700';
  return 'text-slate-400 bg-slate-800/50 border-slate-700';
}

function statusIcon(s: string) {
  if (s === 'COMPLETED') return <CheckCircle className="w-4 h-4 text-emerald-400" />;
  if (s === 'FAILED') return <XCircle className="w-4 h-4 text-red-400" />;
  if (s === 'RUNNING') return <Activity className="w-4 h-4 text-amber-400 animate-pulse" />;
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

  return (
    <div className="max-w-6xl mx-auto py-6 px-4 space-y-5">
      {/* Header */}
      <div className="flex items-center gap-2">
        <FlaskConical className="w-5 h-5 text-blue-400" />
        <h1 className="text-lg font-bold text-white">Controlled Investigations</h1>
        {investigations.length > 0 && (
          <span className="text-xs text-slate-500 font-mono">({investigations.length})</span>
        )}
      </div>

      <p className="text-xs text-slate-500 font-mono">
        Formal multidimensional stability investigations with locked analysis procedure,
        replay verification, and 7-dimension attribution. Use the Evidence API to register
        configurations and launch investigations.
      </p>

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
      ) : investigations.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-12 text-center space-y-2">
          <FlaskConical className="w-6 h-6 text-slate-600 mx-auto" />
          <p className="text-slate-500 text-sm">No controlled investigations yet.</p>
          <p className="text-xs text-slate-600 font-mono">
            Register evidence configurations via POST /api/v1/evidence/investigations/baseline,
            generate representations, then POST /api/v1/investigations.
          </p>
        </div>
      ) : (
        <div className="rounded-xl border border-slate-800 bg-slate-900 overflow-hidden divide-y divide-slate-800">
          {investigations.map((inv) => {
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
                      <div className="text-xs text-slate-400 italic truncate">{inv.research_question}</div>
                    )}
                    <div className="flex items-center gap-3 text-[11px] font-mono text-slate-500 flex-wrap">
                      <span>{inv.investigation_id.slice(0, 12)}…</span>
                      <span>{fmtDate(inv.created_at_utc)}</span>
                      {inv.duration_seconds != null && <span>{fmtDuration(inv.duration_seconds)}</span>}
                      {inv.rsi_score != null && (
                        <span className="text-blue-400">RSI {inv.rsi_score.toFixed(4)}</span>
                      )}
                      {inv.overall_stability && (
                        <span className={stabilityColor(inv.overall_stability)}>
                          {inv.overall_stability}
                        </span>
                      )}
                    </div>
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
                    {profileLoading ? (
                      <div className="text-xs text-slate-500 font-mono">Loading stability profile…</div>
                    ) : !profile ? (
                      <div className="text-xs text-slate-500 font-mono">Profile not available.</div>
                    ) : (
                      <>
                        {/* Overall */}
                        <div className="flex items-center gap-3 flex-wrap text-xs font-mono">
                          <span className="text-slate-500">Overall:</span>
                          <span className={`font-bold ${stabilityColor(profile.overall_finding_status)}`}>
                            {profile.overall_finding_status}
                          </span>
                          {profile.rsi_result && (
                            <span className="text-amber-400">
                              RSI {(profile.rsi_result['rsi_final'] as number)?.toFixed(4) ?? '—'}
                            </span>
                          )}
                          <span className="text-slate-600">
                            {profile.valid_comparisons_count} valid · {profile.inconclusive_count} inconclusive
                            {profile.reversals_count > 0 && <span className="text-red-400"> · {profile.reversals_count} reversal(s)</span>}
                          </span>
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

                        {/* Scope note */}
                        <p className="text-[10px] text-slate-700 font-mono border-t border-slate-800/60 pt-2">
                          INCONCLUSIVE ≠ STABLE · RSI provisional · SCIENTIFICALLY_VALIDATED = 0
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
    </div>
  );
};
