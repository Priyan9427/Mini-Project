import React, { useState } from 'react';
import { useQuery, useMutation } from '@tanstack/react-query';
import { Shield, AlertTriangle, Trash2, CheckCircle } from 'lucide-react';
import { apiClient } from '../api/client';

interface CacheStats {
  caches: Record<string, number>;
  total_entries: number;
  cache_hits: number;
  cache_misses: number;
  hit_rate_pct: number;
}

interface SystemInfo {
  uptime_seconds: number;
  python_version: string;
  platform: string;
  db_path_safe: string;
  db_size_bytes: number;
  artifact_count: number;
  process_id: number;
}

interface ExperimentsSummary {
  total: number;
  by_status: Array<{ status: string; count: number }>;
}

interface Props {
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function formatUptime(seconds: number): string {
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const parts: string[] = [];
  if (days > 0) parts.push(`${days}d`);
  if (hours > 0) parts.push(`${hours}h`);
  parts.push(`${mins}m`);
  return parts.join(' ');
}

export const AdminView: React.FC<Props> = ({ isAuthenticated = true, onRequestAuth }) => {
  const [clearSuccess, setClearSuccess] = useState(false);
  const [clearError, setClearError] = useState<string | null>(null);

  const {
    data: cacheStats,
    isLoading: cacheLoading,
    error: cacheError,
    refetch: refetchCache,
  } = useQuery<CacheStats>({
    queryKey: ['adminCacheStats'],
    queryFn: async () => {
      const res = await apiClient.get('/admin/cache-stats');
      return res.data as CacheStats;
    },
    enabled: isAuthenticated,
    staleTime: 15000,
  });

  const {
    data: systemInfo,
    isLoading: sysLoading,
    error: sysError,
  } = useQuery<SystemInfo>({
    queryKey: ['adminSystemInfo'],
    queryFn: async () => {
      const res = await apiClient.get('/admin/system-info');
      return res.data as SystemInfo;
    },
    enabled: isAuthenticated,
    staleTime: 15000,
  });

  const {
    data: expSummary,
    isLoading: expLoading,
    error: expError,
  } = useQuery<ExperimentsSummary>({
    queryKey: ['adminExperimentsSummary'],
    queryFn: async () => {
      const res = await apiClient.get('/admin/experiments-summary');
      return res.data as ExperimentsSummary;
    },
    enabled: isAuthenticated,
    staleTime: 15000,
  });

  const clearMutation = useMutation({
    mutationFn: async () => {
      const res = await apiClient.post('/admin/cache/clear');
      return res.data;
    },
    onSuccess: () => {
      setClearSuccess(true);
      setClearError(null);
      void refetchCache();
      setTimeout(() => setClearSuccess(false), 3000);
    },
    onError: (err: unknown) => {
      const msg = err instanceof Error ? err.message : String(err);
      setClearError(msg);
    },
  });

  // Check for 403 from any of the admin endpoints
  const is403 =
    (cacheError && (cacheError as { statusCode?: number }).statusCode === 403) ||
    (sysError && (sysError as { statusCode?: number }).statusCode === 403) ||
    (expError && (expError as { statusCode?: number }).statusCode === 403);

  if (!isAuthenticated) {
    return (
      <div className="max-w-2xl mx-auto py-24 px-4 text-center space-y-4">
        <Shield className="w-8 h-8 text-blue-400 mx-auto" />
        <p className="text-slate-400 text-sm">Authentication required to view admin panel.</p>
        {onRequestAuth && (
          <button
            onClick={onRequestAuth}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium"
          >
            Configure API Key
          </button>
        )}
      </div>
    );
  }

  if (is403) {
    return (
      <div className="max-w-2xl mx-auto py-24 px-4 text-center space-y-4">
        <Shield className="w-8 h-8 text-red-400 mx-auto" />
        <p className="text-slate-200 text-base font-semibold">Admin role required</p>
        <p className="text-slate-400 text-sm font-mono">
          Your current credentials do not have admin access (HTTP 403).
        </p>
      </div>
    );
  }

  const isLoading = cacheLoading || sysLoading || expLoading;

  return (
    <div className="max-w-6xl mx-auto py-6 px-4 space-y-5">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Shield className="w-5 h-5 text-blue-400" />
        <h1 className="text-lg font-semibold text-slate-100 font-mono">Admin Panel</h1>
      </div>

      {isLoading && (
        <div className="rounded-lg border border-slate-800 bg-slate-900 p-6 text-center space-y-2">
          <div className="inline-block w-5 h-5 rounded-full border-2 border-blue-500 border-t-transparent animate-spin" />
          <div className="text-sm text-slate-400 font-mono">Loading admin data…</div>
        </div>
      )}

      {/* Stat tiles */}
      {!isLoading && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {/* Uptime */}
          <div className="rounded-lg border border-slate-800 bg-slate-900 p-4 space-y-1">
            <div className="text-[10px] text-slate-500 uppercase font-mono tracking-wider">Uptime</div>
            <div className="text-xl font-bold font-mono text-slate-100">
              {systemInfo ? formatUptime(systemInfo.uptime_seconds) : '—'}
            </div>
            <div className="text-[11px] text-slate-500 font-mono">
              {systemInfo ? `${systemInfo.uptime_seconds.toFixed(0)}s` : '—'}
            </div>
          </div>

          {/* DB Size */}
          <div className="rounded-lg border border-slate-800 bg-slate-900 p-4 space-y-1">
            <div className="text-[10px] text-slate-500 uppercase font-mono tracking-wider">DB Size</div>
            <div className="text-xl font-bold font-mono text-slate-100">
              {systemInfo ? formatBytes(systemInfo.db_size_bytes) : '—'}
            </div>
            <div className="text-[11px] text-slate-500 font-mono">
              {systemInfo ? `${systemInfo.artifact_count} artifacts` : '—'}
            </div>
          </div>

          {/* Total Requests (hits + misses) */}
          <div className="rounded-lg border border-slate-800 bg-slate-900 p-4 space-y-1">
            <div className="text-[10px] text-slate-500 uppercase font-mono tracking-wider">Total Requests</div>
            <div className="text-xl font-bold font-mono text-slate-100">
              {cacheStats != null ? (cacheStats.cache_hits + cacheStats.cache_misses).toLocaleString() : '—'}
            </div>
            <div className="text-[11px] text-slate-500 font-mono">
              {cacheStats != null ? `${cacheStats.cache_hits.toLocaleString()} hits` : '—'}
            </div>
          </div>

          {/* Cache Hit Rate */}
          <div className="rounded-lg border border-slate-800 bg-slate-900 p-4 space-y-1">
            <div className="text-[10px] text-slate-500 uppercase font-mono tracking-wider">Cache Hit Rate</div>
            <div className="text-xl font-bold font-mono text-emerald-300">
              {cacheStats != null ? `${cacheStats.hit_rate_pct.toFixed(1)}%` : '—'}
            </div>
            <div className="text-[11px] text-slate-500 font-mono">
              {cacheStats != null ? `${cacheStats.total_entries} entries` : '—'}
            </div>
          </div>
        </div>
      )}

      {/* Experiments by Status */}
      {!isLoading && expSummary && (
        <div className="rounded-lg border border-slate-800 bg-slate-900 overflow-hidden">
          <div className="px-4 py-2.5 border-b border-slate-800 text-sm font-semibold text-slate-200">
            Experiments by Status
            <span className="ml-2 text-[10px] font-mono font-normal text-slate-500">
              total: {expSummary.total}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] text-slate-500 font-mono uppercase tracking-wide">
                  <th className="text-left px-4 py-2">Status</th>
                  <th className="text-right px-4 py-2">Count</th>
                </tr>
              </thead>
              <tbody>
                {expSummary.by_status.map((row, i) => (
                  <tr
                    key={row.status}
                    className={`border-b border-slate-800/50 ${i % 2 !== 0 ? 'bg-slate-950/40' : ''}`}
                  >
                    <td className="px-4 py-2 font-mono text-slate-300 text-xs">{row.status}</td>
                    <td className="px-4 py-2 text-right font-mono text-slate-200 text-xs">{row.count}</td>
                  </tr>
                ))}
                {expSummary.by_status.length === 0 && (
                  <tr>
                    <td colSpan={2} className="px-4 py-4 text-center text-slate-500 text-xs font-mono">
                      No experiments
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Cache Entries */}
      {!isLoading && cacheStats && (
        <div className="rounded-lg border border-slate-800 bg-slate-900 overflow-hidden">
          <div className="px-4 py-2.5 border-b border-slate-800 flex items-center gap-2 text-sm font-semibold text-slate-200">
            Cache Entries
            <span className="ml-auto flex items-center gap-2">
              {clearSuccess && (
                <span className="text-xs font-mono text-emerald-400 flex items-center gap-1">
                  <CheckCircle className="w-3 h-3" />
                  Cache cleared
                </span>
              )}
              {clearError && (
                <span className="text-xs font-mono text-red-400 flex items-center gap-1">
                  <AlertTriangle className="w-3 h-3" />
                  {clearError}
                </span>
              )}
              <button
                onClick={() => clearMutation.mutate()}
                disabled={clearMutation.isPending}
                className="flex items-center gap-1.5 px-3 py-1 rounded border border-red-700/50 text-xs font-mono text-red-400 hover:text-red-200 hover:border-red-500 transition-colors disabled:opacity-50"
              >
                <Trash2 className="w-3 h-3" />
                {clearMutation.isPending ? 'Clearing…' : 'Clear Cache'}
              </button>
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] text-slate-500 font-mono uppercase tracking-wide">
                  <th className="text-left px-4 py-2">Cache Name</th>
                  <th className="text-right px-4 py-2">Size (entries)</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(cacheStats.caches).map(([name, size], i) => (
                  <tr
                    key={name}
                    className={`border-b border-slate-800/50 ${i % 2 !== 0 ? 'bg-slate-950/40' : ''}`}
                  >
                    <td className="px-4 py-2 font-mono text-slate-300 text-xs">{name}</td>
                    <td className="px-4 py-2 text-right font-mono text-slate-200 text-xs">{size}</td>
                  </tr>
                ))}
                {Object.keys(cacheStats.caches).length === 0 && (
                  <tr>
                    <td colSpan={2} className="px-4 py-4 text-center text-slate-500 text-xs font-mono">
                      No cache data
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* System Info */}
      {!isLoading && systemInfo && (
        <div className="rounded-lg border border-slate-800 bg-slate-900 overflow-hidden">
          <div className="px-4 py-2.5 border-b border-slate-800 text-sm font-semibold text-slate-200">
            System Info
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <tbody className="font-mono">
                {[
                  ['Python Version', systemInfo.python_version],
                  ['Platform', systemInfo.platform],
                  ['Process ID', systemInfo.process_id.toString()],
                  ['DB Path', systemInfo.db_path_safe],
                ].map(([label, value], i) => (
                  <tr
                    key={label}
                    className={`border-b border-slate-800/50 ${i % 2 !== 0 ? 'bg-slate-950/40' : ''}`}
                  >
                    <td className="px-4 py-1.5 text-slate-500 text-xs w-48">{label}</td>
                    <td className="px-4 py-1.5 text-slate-200 text-xs break-all">{value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
