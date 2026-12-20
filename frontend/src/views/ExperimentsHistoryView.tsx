import React, { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  History,
  Search,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Clock,
  GitCompare,
  ChevronLeft,
  ChevronRight,
  Layers,
  RefreshCw,
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ExperimentSummary,
  type PaginatedExperimentHistory,
  type RepresentationCapabilities,
} from '../api/client';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import { StatusBadge } from '../components/StatusBadge';
import { useQueryScope } from '../api/queryScope';

interface ExperimentsHistoryViewProps {
  activeExperimentId: string | null;
  onSelectExperiment: (id: string, tab?: 'monitor' | 'representations' | 'stability' | 'attribution' | 'provenance' | 'reports') => void;
  onNavigateConfigure: () => void;
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

function bboxKey(bbox?: Record<string, number> | null): string {
  if (!bbox) return 'unknown';
  return `${bbox.lat_min},${bbox.lat_max},${bbox.lon_min},${bbox.lon_max}`;
}


export const ExperimentsHistoryView: React.FC<ExperimentsHistoryViewProps> = ({
  activeExperimentId,
  onSelectExperiment,
  onNavigateConfigure,
  isAuthenticated = true,
  onRequestAuth,
  capabilities = null,
  capabilitiesLoading = false,
  capabilitiesError = null,
}) => {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [stabilityFilter, setStabilityFilter] = useState('ALL');
  const [modeFilter, setModeFilter] = useState<'ALL' | 'empirical' | 'synthetic'>('ALL');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [sortBy, setSortBy] = useState<'created_at_utc' | 'name' | 'status' | 'duration_seconds'>('created_at_utc');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [groupBy, setGroupBy] = useState<'none' | 'dataset_mode' | 'stability'>('none');
  const [pageOffset, setPageOffset] = useState(0);
  const pageLimit = 15;
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const queryScope = useQueryScope();

  const { data, isLoading, error, refetch } = useQuery<PaginatedExperimentHistory>({
    queryKey: [
      'experimentHistory',
      {
        limit: pageLimit,
        offset: pageOffset,
        search,
        status: statusFilter,
        stability: stabilityFilter,
        dataset_mode: modeFilter,
        date_from: dateFrom,
        date_to: dateTo,
        sort_by: sortBy,
        sort_dir: sortDir,
      },
      queryScope,
    ],
    queryFn: () =>
      api.getExperimentHistory({
        limit: pageLimit,
        offset: pageOffset,
        search: search.trim() || undefined,
        status: statusFilter !== 'ALL' ? statusFilter : undefined,
        stability: stabilityFilter !== 'ALL' ? stabilityFilter : undefined,
        dataset_mode: modeFilter !== 'ALL' ? modeFilter : undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
      }),
    enabled: isAuthenticated,
  });

  const items = useMemo(() => data?.items || [], [data]);
  const selectedForCompare = useMemo(
    () => items.filter((e) => compareIds.includes(e.experiment_id)),
    [items, compareIds]
  );

  const compatibilityWarnings = useMemo(() => {
    if (selectedForCompare.length < 2) return [];
    const warnings: string[] = [];
    const modes = new Set(selectedForCompare.map((e) => (e.execution_mode === 'synthetic' ? 'synthetic' : 'empirical')));
    if (modes.size > 1) {
      warnings.push('Incompatible evidence basis: comparing empirical NOAA observations against synthetic benchmark runs.');
    }
    const ranges = new Set(selectedForCompare.map((e) => `${e.start_date ?? '?'}..${e.end_date ?? '?'}`));
    if (ranges.size > 1) {
      warnings.push(`Different study periods selected (${Array.from(ranges).join(' vs ')}). Trend rates are not time-aligned.`);
    }
    const domains = new Set(selectedForCompare.map((e) => bboxKey(e.bounding_box)));
    if (domains.size > 1) {
      warnings.push('Different spatial bounding boxes selected. Regional averages reflect distinct geographic supports.');
    }
    const prots = new Set(selectedForCompare.map((e) => (e.prot_threshold != null ? e.prot_threshold.toFixed(4) : '?')));
    if (prots.size > 1) {
      warnings.push(`Different equivalence margins (PROT = ${Array.from(prots).join(' vs ')} °C/yr) alter TOST classifications.`);
    }
    return warnings;
  }, [selectedForCompare]);

  const groupedItems = useMemo(() => {
    if (groupBy === 'none') {
      return [['All Matching Experiments', items] as [string, ExperimentSummary[]]];
    }
    const groups = new Map<string, ExperimentSummary[]>();
    for (const item of items) {
      const statusLabel = typeof item.status === 'string' && item.status.trim() ? item.status.trim() : 'UNKNOWN';
      const key =
        groupBy === 'dataset_mode'
          ? item.execution_mode === 'synthetic'
            ? 'Synthetic Benchmark Runs'
            : 'Empirical NOAA OISST Runs'
          : item.overall_stability || `${statusLabel} (No Classification)`;
      const list = groups.get(key) || [];
      list.push(item);
      groups.set(key, list);
    }
    return Array.from(groups.entries());
  }, [items, groupBy]);

  const toggleCompare = (expId: string) => {
    setCompareIds((prev) =>
      prev.includes(expId) ? prev.filter((x) => x !== expId) : prev.length < 3 ? [...prev, expId] : [...prev.slice(1), expId]
    );
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      {!isAuthenticated && (
        <div role="alert" className="rounded-xl border border-amber-700/60 bg-amber-950/30 p-4 flex items-center justify-between text-xs font-mono text-amber-200">
          <span>Authenticate with an API key to view tenant-scoped experiment history.</span>
          {onRequestAuth && (
            <button
              type="button"
              onClick={onRequestAuth}
              className="px-3 py-1 rounded bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/40 text-amber-100"
            >
              Configure Auth
            </button>
          )}
        </div>
      )}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-blue-400">
            <History className="w-4 h-4" />
            <span>HISTORICAL EXPERIMENT ARCHIVE &amp; COMPARISON</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">Experiment History &amp; Cross-Run Comparison</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Search, filter, group, and compare persisted SQLite experiments with strict methodological compatibility warnings.
          </p>
        </div>
        <button
          type="button"
          onClick={onNavigateConfigure}
          className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium transition self-start sm:self-auto"
        >
          Configure New Experiment
        </button>
      </div>

      <ScientificScopeDisclosure
        capabilities={capabilities}
        capabilitiesLoading={capabilitiesLoading}
        capabilitiesError={capabilitiesError}
        context="history"
        variant="compact"
      />

      {/* Filters & Grouping Controls */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 space-y-3 text-xs">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
          <div className="lg:col-span-2 relative">
            <label htmlFor="history-search" className="sr-only">Search experiments</label>
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-2.5" />
            <input
              id="history-search"
              type="text"
              placeholder="Search name, ID, or manifest hash..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPageOffset(0);
              }}
              className="w-full pl-8 pr-3 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100 font-mono"
            />
          </div>

          <select
            aria-label="Filter by lifecycle status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPageOffset(0);
            }}
            className="px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-200 font-mono"
          >
            <option value="ALL">Status: All</option>
            <option value="COMPLETED">COMPLETED</option>
            <option value="RUNNING">RUNNING</option>
            <option value="QUEUED">QUEUED</option>
            <option value="VALIDATING">VALIDATING</option>
            <option value="CREATED">CREATED</option>
            <option value="CANCELLING">CANCELLING</option>
            <option value="PARTIAL_FAILURE">PARTIAL_FAILURE</option>
            <option value="FAILED">FAILED</option>
            <option value="CANCELLED">CANCELLED</option>
          </select>

          <select
            aria-label="Filter by stability classification"
            value={stabilityFilter}
            onChange={(e) => {
              setStabilityFilter(e.target.value);
              setPageOffset(0);
            }}
            className="px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-200 font-mono"
          >
            <option value="ALL">Classification: All</option>
            <option value="STABLE">STABLE</option>
            <option value="INCONCLUSIVE">INCONCLUSIVE</option>
            <option value="UNSTABLE">UNSTABLE</option>
            <option value="DIRECTIONAL_REVERSAL">DIRECTIONAL_REVERSAL</option>
          </select>

          <select
            aria-label="Filter by dataset mode"
            value={modeFilter}
            onChange={(e) => {
              setModeFilter(e.target.value as 'ALL' | 'empirical' | 'synthetic');
              setPageOffset(0);
            }}
            className="px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-200 font-mono"
          >
            <option value="ALL">Evidence: All</option>
            <option value="empirical">Empirical NOAA</option>
            <option value="synthetic">Synthetic Benchmark</option>
          </select>

          <select
            aria-label="Group results by"
            value={groupBy}
            onChange={(e) => setGroupBy(e.target.value as 'none' | 'dataset_mode' | 'stability')}
            className="px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-200 font-mono"
          >
            <option value="none">Group: None</option>
            <option value="dataset_mode">Group: Dataset Mode</option>
            <option value="stability">Group: Classification</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1 font-mono text-[11px] text-slate-400">
          <div className="flex flex-wrap items-center gap-2">
            <span>Created From:</span>
            <input
              aria-label="Created from date"
              type="date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                setPageOffset(0);
              }}
              className="px-2 py-1 rounded bg-slate-950 border border-slate-800 text-slate-200"
            />
            <span>To:</span>
            <input
              aria-label="Created to date"
              type="date"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value);
                setPageOffset(0);
              }}
              className="px-2 py-1 rounded bg-slate-950 border border-slate-800 text-slate-200"
            />
          </div>

          <div className="flex items-center gap-2">
            <span>Sort:</span>
            <select
              aria-label="Sort experiments by"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as 'created_at_utc' | 'name' | 'status' | 'duration_seconds')}
              className="px-2 py-1 rounded bg-slate-950 border border-slate-800 text-slate-200"
            >
              <option value="created_at_utc">Created Time</option>
              <option value="name">Name</option>
              <option value="status">Status</option>
              <option value="duration_seconds">Duration</option>
            </select>
            <button
              type="button"
              onClick={() => setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))}
              className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-slate-200"
            >
              {sortDir.toUpperCase()}
            </button>
          </div>
        </div>
      </div>

      {/* Side-by-Side Comparison Matrix */}
      {selectedForCompare.length >= 2 && (
        <div
          data-testid="experiment-comparison-panel"
          className="rounded-xl border border-blue-800/50 bg-slate-900/60 p-5 space-y-4"
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2 text-sm font-semibold text-slate-100">
              <GitCompare className="w-4 h-4 text-blue-400" />
              <span>Side-by-Side Experiment Comparison ({selectedForCompare.length} runs)</span>
            </div>
            <button
              type="button"
              onClick={() => setCompareIds([])}
              className="text-xs font-mono text-slate-400 hover:text-slate-200"
            >
              Clear Selection
            </button>
          </div>

          {compatibilityWarnings.length > 0 && (
            <div
              data-testid="compatibility-warning-banner"
              className="p-3 rounded-lg border border-amber-700/60 bg-amber-950/30 text-amber-200 text-xs space-y-1"
            >
              <div className="flex items-center space-x-2 font-bold">
                <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                <span>Compatibility Warnings — Experiments Differ Across Methodological Dimensions</span>
              </div>
              {compatibilityWarnings.map((w, idx) => (
                <div key={idx} className="font-mono text-[11px]">&bull; {w}</div>
              ))}
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono" aria-label="Experiment comparison metrics">
              <thead className="bg-slate-950/70 text-slate-400 uppercase text-[10px] border-b border-slate-800">
                <tr>
                  <th scope="col" className="py-2 px-3">Metric</th>
                  {selectedForCompare.map((e) => (
                    <th scope="col" key={e.experiment_id} className="py-2 px-3 text-slate-200">{e.name}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-300">
                <tr>
                  <td className="py-2 px-3 text-slate-400">Evidence Mode</td>
                  {selectedForCompare.map((e) => (
                    <td key={e.experiment_id} className="py-2 px-3">
                      {e.execution_mode === 'synthetic' ? 'SYNTHETIC' : 'EMPIRICAL NOAA'}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="py-2 px-3 text-slate-400">Study Period</td>
                  {selectedForCompare.map((e) => (
                    <td key={e.experiment_id} className="py-2 px-3">{e.start_date ?? 'N/A'} .. {e.end_date ?? 'N/A'}</td>
                  ))}
                </tr>
                <tr>
                  <td className="py-2 px-3 text-slate-400">Baseline Trend (REP_0)</td>
                  {selectedForCompare.map((e) => (
                    <td key={e.experiment_id} className="py-2 px-3">
                      {e.baseline_trend != null ? `${e.baseline_trend > 0 ? '+' : ''}${e.baseline_trend.toFixed(5)} °C/yr` : 'Not available'}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="py-2 px-3 text-slate-400">PROT Margin</td>
                  {selectedForCompare.map((e) => (
                    <td key={e.experiment_id} className="py-2 px-3">
                      {e.prot_threshold != null ? `±${e.prot_threshold.toFixed(3)} °C/yr` : 'Not available'}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="py-2 px-3 text-slate-400">Stability / persisted RSI</td>
                  {selectedForCompare.map((e) => (
                    <td key={e.experiment_id} className="py-2 px-3">
                      {e.overall_stability ?? 'Not available'} ({e.rsi_score != null ? `Persisted RSI ${e.rsi_score.toFixed(3)}` : 'Persisted RSI N/A'})
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="py-2 px-3 text-slate-400">Largest among cadence, grid and sampling</td>
                  {selectedForCompare.map((e) => (
                    <td key={e.experiment_id} className="py-2 px-3">{e.dominant_dimension ?? 'Not available'}</td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Paginated History Listing */}
      {isLoading ? (
        <div
          className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden"
          role="status"
          aria-label="Loading experiment history"
        >
          {/* Table header skeleton */}
          <div className="bg-slate-950/60 border-b border-slate-800 px-3 py-2.5 grid grid-cols-8 gap-2">
            {[12, 16, 32, 20, 20, 24, 16, 12].map((w, i) => (
              <div key={i} className={`skeleton h-2.5 w-${w} rounded`} />
            ))}
          </div>
          {/* Row skeletons */}
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div
              key={i}
              className="px-3 py-3 border-b border-slate-800/60 grid grid-cols-8 gap-2 items-center"
            >
              <div className="skeleton h-3 w-5 rounded" />
              <div className="skeleton h-5 w-20 rounded-full" />
              <div className="space-y-1">
                <div className="skeleton h-3 w-28 rounded" />
                <div className="skeleton h-2.5 w-20 rounded" />
              </div>
              <div className="skeleton h-3 w-24 rounded" />
              <div className="skeleton h-5 w-20 rounded-full" />
              <div className="skeleton h-3 w-24 rounded" />
              <div className="skeleton h-5 w-14 rounded" />
              <div className="skeleton h-6 w-16 rounded" />
            </div>
          ))}
          <span className="sr-only">Loading experiment history…</span>
        </div>
      ) : error ? (
        <div role="alert" className="p-4 rounded-xl border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono flex flex-wrap items-center justify-between gap-3">
          <span>Failed loading history: {extractFastApiErrorMessage(error)}</span>
          <button
            type="button"
            onClick={() => void refetch()}
            className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700 shrink-0"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry History Loading</span>
          </button>
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-10 text-center space-y-2 text-xs text-slate-400">
          <Layers className="w-8 h-8 text-slate-600 mx-auto" />
          <p>No experiments match the current filters.</p>
        </div>
      ) : (
        <div className="space-y-4">
          {groupedItems.map(([groupTitle, groupRows]) => (
            <div key={groupTitle} className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden">
              {groupBy !== 'none' && (
                <div className="px-4 py-2 bg-slate-950/80 border-b border-slate-800 text-xs font-mono font-bold text-slate-300">
                  {groupTitle} ({groupRows.length})
                </div>
              )}
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs" aria-label="Experiment history records">
                  <thead className="bg-slate-950/60 text-slate-400 font-mono uppercase text-[10px] border-b border-slate-800">
                    <tr>
                      <th scope="col" className="py-2.5 px-3">Compare</th>
                      <th scope="col" className="py-2.5 px-3">Lifecycle</th>
                      <th scope="col" className="py-2.5 px-3">Experiment &amp; Basis</th>
                      <th scope="col" className="py-2.5 px-3">Horizon</th>
                      <th scope="col" className="py-2.5 px-3">Classification</th>
                      <th scope="col" className="py-2.5 px-3">Persisted RSI / Largest among cadence, grid and sampling</th>
                      <th scope="col" className="py-2.5 px-3">Replay</th>
                      <th scope="col" className="py-2.5 px-3 text-right">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 text-slate-300 font-mono">
                    {groupRows.map((exp) => {
                      const isSelected = exp.experiment_id === activeExperimentId;
                      const checked = compareIds.includes(exp.experiment_id);
                      const isSyn = exp.execution_mode === 'synthetic';
                      return (
                        <tr
                          key={exp.experiment_id}
                          className={`hover:bg-slate-800/30 transition ${
                            isSelected
                              ? 'bg-blue-950/20'
                              : exp.overall_stability === 'STABLE'
                              ? 'border-l-2 border-l-emerald-600/60 bg-emerald-950/10'
                              : exp.overall_stability === 'UNSTABLE' || exp.overall_stability === 'DIRECTIONAL_REVERSAL'
                              ? 'border-l-2 border-l-rose-600/60 bg-rose-950/10'
                              : exp.overall_stability === 'INCONCLUSIVE'
                              ? 'border-l-2 border-l-amber-600/60 bg-amber-950/10'
                              : ''
                          }`}
                        >
                          <td className="py-2.5 px-3">
                            <input
                              type="checkbox"
                              aria-label={`Select ${exp.name} for comparison`}
                              checked={checked}
                              onChange={() => toggleCompare(exp.experiment_id)}
                              className="rounded border-slate-700 bg-slate-900 text-blue-600"
                            />
                          </td>
                          <td className="py-2.5 px-3 whitespace-nowrap">
                            {(() => {
                              const statusLabel =
                                typeof exp.status === 'string' && exp.status.trim() ? exp.status.trim() : 'UNKNOWN';
                              return (
                                <span className="inline-flex items-center space-x-1 text-[11px]">
                                  {statusLabel === 'COMPLETED' ? (
                                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                                  ) : statusLabel === 'FAILED' ? (
                                    <XCircle className="w-3.5 h-3.5 text-rose-400" />
                                  ) : (
                                    <Clock className="w-3.5 h-3.5 text-amber-400" />
                                  )}
                                  <span>{statusLabel}</span>
                                </span>
                              );
                            })()}
                          </td>
                          <td className="py-2.5 px-3 font-sans">
                            <div className="font-semibold text-slate-100">{exp.name}</div>
                            <div className="text-[10px] font-mono text-slate-400 flex items-center space-x-2">
                              <span>{exp.experiment_id.slice(0, 14)}...</span>
                              <span className={isSyn ? 'text-amber-300' : 'text-emerald-300'}>
                                {isSyn ? 'SYNTHETIC' : 'EMPIRICAL NOAA'}
                              </span>
                            </div>
                          </td>
                          <td className="py-2.5 px-3 text-[11px] text-slate-400 whitespace-nowrap">
                            {exp.start_date && exp.end_date ? `${exp.start_date}..${exp.end_date}` : '—'}
                          </td>
                          <td className="py-2.5 px-3">
                            {exp.overall_stability
                              ? <StatusBadge status={exp.overall_stability} />
                              : <span className="text-slate-500">—</span>}
                          </td>
                          <td className="py-2.5 px-3 text-[11px]">
                            <div>{exp.rsi_score != null ? `Persisted RSI ${exp.rsi_score.toFixed(3)}` : 'Persisted RSI —'}</div>
                            <div className="text-[10px] text-slate-400">{exp.dominant_dimension ?? ''}</div>
                          </td>
                          <td className="py-2.5 px-3 text-[11px]">
                            {exp.latest_replay_status || 'Not run'}
                          </td>
                          <td className="py-2.5 px-3 text-right whitespace-nowrap space-x-1.5">
                            <button
                              type="button"
                              onClick={() => onSelectExperiment(exp.experiment_id, 'stability')}
                              className="px-2 py-1 rounded bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-blue-300 text-[10px]"
                            >
                              Open
                            </button>
                            <button
                              type="button"
                              onClick={() => onSelectExperiment(exp.experiment_id, 'reports')}
                              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-[10px]"
                            >
                              Report
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          ))}

          {/* Pagination Controls */}
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span>
              Showing {pageOffset + 1}–{pageOffset + items.length} of {data?.total ?? items.length}
            </span>
            <div className="flex items-center space-x-2">
              <button
                type="button"
                disabled={pageOffset === 0}
                onClick={() => setPageOffset((o) => Math.max(0, o - pageLimit))}
                className="inline-flex items-center space-x-1 px-3 py-1 rounded bg-slate-900 border border-slate-700 text-slate-200 disabled:opacity-40"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                <span>Previous</span>
              </button>
              <button
                type="button"
                disabled={!data?.has_more}
                onClick={() => setPageOffset((o) => o + pageLimit)}
                className="inline-flex items-center space-x-1 px-3 py-1 rounded bg-slate-900 border border-slate-700 text-slate-200 disabled:opacity-40"
              >
                <span>Next</span>
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
