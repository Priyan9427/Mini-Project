import React, { useState } from 'react';
import { useQuery, keepPreviousData } from '@tanstack/react-query';
import { History, AlertTriangle, ChevronLeft, ChevronRight, KeyRound } from 'lucide-react';
import { api, extractFastApiErrorMessage } from '../api/client';
import type { ActiveTab } from '../components/Navigation';

interface Props {
  activeExperimentId: string | null;
  onSelectExperiment: (id: string, tab?: ActiveTab) => void;
  onNavigateConfigure: () => void;
  isAuthenticated: boolean;
  onRequestAuth: () => void;
}

function statusBadge(status: string) {
  switch (status) {
    case 'COMPLETED': return 'text-emerald-300 bg-emerald-900/30 border-emerald-700/50';
    case 'FAILED': return 'text-red-300 bg-red-900/30 border-red-700/50';
    case 'PARTIAL_FAILURE': return 'text-amber-300 bg-amber-900/30 border-amber-700/50';
    case 'RUNNING': case 'QUEUED': case 'VALIDATING': case 'CANCELLING': return 'text-amber-300 bg-amber-900/30 border-amber-700/50';
    case 'CANCELLED': return 'text-slate-400 bg-slate-800/50 border-slate-700';
    default: return 'text-slate-400 bg-slate-800/50 border-slate-700';
  }
}

function fmtDate(iso: string) {
  return new Date(iso).toLocaleString('en-GB', {
    day: '2-digit', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}

function fmtDuration(s: number | null | undefined) {
  if (s == null) return '—';
  if (s < 60) return `${s.toFixed(0)}s`;
  return `${Math.floor(s / 60)}m ${(s % 60).toFixed(0)}s`;
}

const PAGE_SIZE = 15;

export const ExperimentsHistoryView: React.FC<Props> = ({
  activeExperimentId,
  onSelectExperiment,
  onNavigateConfigure,
  isAuthenticated,
  onRequestAuth,
}) => {
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState('');

  const { data, isLoading, error } = useQuery({
    queryKey: ['experimentHistory', offset, search],
    queryFn: () => api.getExperimentHistory({
      limit: PAGE_SIZE,
      offset,
      search: search || undefined,
      sort_by: 'created_at_utc',
      sort_dir: 'desc',
    }),
    enabled: isAuthenticated,
    placeholderData: keepPreviousData,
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

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const hasMore = data?.has_more ?? false;

  return (
    <div className="max-w-6xl mx-auto py-8 px-4 space-y-5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <History className="w-5 h-5 text-blue-400" />
          <h1 className="text-lg font-bold text-white">Experiment History</h1>
          {total > 0 && <span className="text-xs text-slate-500 font-mono">({total} total)</span>}
        </div>
        <button
          onClick={onNavigateConfigure}
          className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium transition-colors"
        >
          + New Experiment
        </button>
      </div>

      {/* Search */}
      <input
        type="text"
        placeholder="Search experiments…"
        value={search}
        onChange={(e) => { setSearch(e.target.value); setOffset(0); }}
        className="w-full max-w-sm px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-sm text-slate-200 focus:outline-none focus:border-blue-500 placeholder:text-slate-600"
      />

      {error ? (
        <div className="rounded-xl border border-red-800/40 bg-red-950/20 p-4 flex items-center gap-2 text-sm text-red-300">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          {extractFastApiErrorMessage(error)}
        </div>
      ) : (
        <div className="rounded-xl border border-slate-800 bg-slate-900 overflow-hidden">
          {isLoading ? (
            <div className="p-8 space-y-3">
              {[0,1,2,3,4].map(i => (
                <div key={i} className="h-10 rounded bg-slate-800 animate-pulse" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <div className="p-12 text-center space-y-3">
              <div className="text-slate-500 text-sm">
                {search ? `No results for "${search}"` : 'No experiments yet.'}
              </div>
              {!search && (
                <button
                  onClick={onNavigateConfigure}
                  className="text-blue-400 hover:text-blue-300 text-sm underline"
                >
                  Run your first experiment →
                </button>
              )}
            </div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-800 text-xs text-slate-500 font-mono uppercase">
                      <th className="text-left px-4 py-2.5">Name</th>
                      <th className="text-left px-4 py-2.5">Status</th>
                      <th className="text-left px-4 py-2.5 hidden sm:table-cell">Created</th>
                      <th className="text-right px-4 py-2.5 hidden md:table-cell">Duration</th>
                      <th className="text-right px-4 py-2.5 hidden lg:table-cell">RSI</th>
                      <th className="text-right px-4 py-2.5">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((exp, i) => (
                      <tr key={exp.experiment_id} className={`border-b border-slate-800/50 ${exp.experiment_id === activeExperimentId ? 'bg-blue-950/20 border-l-2 border-l-blue-500' : i % 2 ? 'bg-slate-950/30' : ''}`}>
                        <td className="px-4 py-3">
                          <span className="text-slate-200 truncate max-w-xs block" title={exp.name}>
                            {exp.name}
                          </span>
                          {exp.research_question && (
                            <span className="text-xs text-slate-500 italic truncate max-w-xs block" title={exp.research_question}>
                              {exp.research_question}
                            </span>
                          )}
                          <span className="text-xs text-slate-600 font-mono">
                            {exp.experiment_id.slice(0, 8)}
                            {exp.execution_mode === 'synthetic' && <span className="ml-1 text-amber-500/60">· synthetic</span>}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-mono border ${statusBadge(exp.status)}`}>
                            {exp.status}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-400 font-mono hidden sm:table-cell">
                          {fmtDate(exp.created_at_utc)}
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-400 font-mono text-right hidden md:table-cell">
                          {fmtDuration(exp.duration_seconds)}
                        </td>
                        <td className="px-4 py-3 text-xs font-mono text-right hidden lg:table-cell">
                          <span className={exp.rsi_score != null ? 'text-blue-400' : 'text-slate-600'}>
                            {exp.rsi_score?.toFixed(4) ?? '—'}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right">
                          {(exp.status === 'COMPLETED' || exp.status === 'PARTIAL_FAILURE' ||
                            (exp.status === 'FAILED' && exp.is_partial_scientific_failure)) && (
                            <button
                              onClick={() => onSelectExperiment(exp.experiment_id, 'stability')}
                              className="text-xs text-blue-400 hover:text-blue-300 font-mono"
                            >
                              {exp.status === 'FAILED' ? 'Partial →' : 'Results →'}
                            </button>
                          )}
                          {['RUNNING', 'QUEUED', 'VALIDATING', 'CANCELLING'].includes(exp.status) && (
                            <button
                              onClick={() => onSelectExperiment(exp.experiment_id, 'monitor')}
                              className="text-xs text-amber-400 hover:text-amber-300 font-mono"
                            >
                              Monitor →
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Pagination */}
              {total > PAGE_SIZE && (
                <div className="px-4 py-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400 font-mono">
                  <span>{offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}</span>
                  <div className="flex gap-2">
                    <button
                      onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                      disabled={offset === 0}
                      className="p-1 rounded hover:bg-slate-800 disabled:opacity-30"
                    >
                      <ChevronLeft className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => setOffset(offset + PAGE_SIZE)}
                      disabled={!hasMore}
                      className="p-1 rounded hover:bg-slate-800 disabled:opacity-30"
                    >
                      <ChevronRight className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
};
