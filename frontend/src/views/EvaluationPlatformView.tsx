import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { BarChart3, CheckCircle2, Database, FlaskConical, RefreshCw, ShieldAlert } from 'lucide-react';
import { api, extractFastApiErrorMessage, type PlatformEvaluationSummary } from '../api/client';
import { useQueryScope } from '../api/queryScope';

interface EvaluationPlatformViewProps {
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
}

export const EvaluationPlatformView: React.FC<EvaluationPlatformViewProps> = ({
  isAuthenticated = true,
  onRequestAuth,
}) => {
  const queryScope = useQueryScope();
  const { data, isLoading, error, refetch } = useQuery<PlatformEvaluationSummary>({
    queryKey: ['platformEvaluationSummary', queryScope],
    queryFn: () => api.getPlatformEvaluationSummary(),
    enabled: isAuthenticated,
  });

  if (!isAuthenticated) {
    return (
      <div className="max-w-5xl mx-auto py-8 px-4">
        <div className="rounded-xl border border-amber-700/60 bg-amber-950/25 p-5 text-xs text-amber-200 flex items-center justify-between gap-3">
          <span>Session authentication is required to query evaluation metrics and empirical archive telemetry.</span>
          {onRequestAuth && (
            <button
              type="button"
              onClick={onRequestAuth}
              className="px-3 py-1.5 rounded bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/40 text-amber-100 font-mono shrink-0"
            >
              Authenticate API
            </button>
          )}
        </div>
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 space-y-6" role="status" aria-label="Loading evaluation metrics">
        {/* Header skeleton */}
        <div className="border-b border-slate-800 pb-4 space-y-2">
          <div className="skeleton h-3 w-48 rounded" />
          <div className="skeleton h-7 w-80 rounded" />
        </div>
        {/* Banner skeleton */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
          <div className="skeleton h-4 w-full rounded" />
        </div>
        {/* Two-column card skeletons */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {[0, 1].map((i) => (
            <div key={i} className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
              <div className="skeleton h-5 w-56 rounded" />
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                {[0, 1, 2, 3, 4, 5].map((j) => (
                  <div key={j} className="rounded bg-slate-950/70 border border-slate-800 p-2.5 space-y-1.5">
                    <div className="skeleton h-2.5 w-20 rounded" />
                    <div className="skeleton h-6 w-16 rounded" />
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
        <span className="sr-only">Loading evaluation metrics…</span>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="max-w-5xl mx-auto py-8 px-4">
        <div role="alert" className="p-4 rounded-xl border border-rose-800 bg-rose-950/20 text-rose-200 text-xs font-mono space-y-3">
          <p>Failed to load evaluation summary: {extractFastApiErrorMessage(error)}</p>
          <button
            type="button"
            onClick={() => void refetch()}
            className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry Evaluation Loading</span>
          </button>
        </div>
      </div>
    );
  }

  const syn = data.synthetic_benchmark as {
    n_scenarios?: number;
    stability_classification_accuracy?: number;
    instability_detection_sensitivity?: number;
    false_stable_rate?: number;
    false_instability_rate?: number;
    attribution_precision?: number;
    attribution_recall?: number;
    interaction_detection_rate?: number;
    scenarios?: Array<{
      scenario_id: string;
      description: string;
      expected_status: string;
      observed_status: string;
      passed: boolean;
    }>;
  };
  const real = data.real_data_summary as {
    total_empirical_investigations?: number;
    completed_count?: number;
    partial_failure_count?: number;
    failed_count?: number;
    cancelled_count?: number;
    mean_duration_seconds?: number | null;
    synthetic_investigations_count?: number;
  };

  return (
    <div className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 space-y-6">
      <div className="border-b border-slate-800 pb-4">
        <div className="flex items-center space-x-2 text-xs font-mono text-purple-400">
          <BarChart3 className="w-4 h-4" />
          <span>SYNTHETIC BENCHMARK &amp; EVALUATION PLATFORM</span>
        </div>
        <h1 className="text-xl sm:text-2xl font-bold text-white mt-0.5">
          Synthetic Benchmark Evaluation vs. Empirical Investigation Telemetry
        </h1>
      </div>

      {/* Explicit Scientific Separation Notice */}
      <div
        data-testid="evaluation-separation-banner"
        className="rounded-xl border border-amber-700/60 bg-amber-950/25 p-4 text-xs text-amber-200 flex items-start space-x-2"
      >
        <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        <span>{data.evidence_separation_note}</span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Synthetic Benchmarks Card */}
        <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white flex items-center space-x-2">
              <FlaskConical className="w-4 h-4 text-amber-400" />
              <span>Controlled Synthetic Benchmarks ({syn.n_scenarios ?? 0} Scenarios)</span>
            </h2>
            <span className="px-2 py-0.5 rounded bg-amber-950/60 border border-amber-700/60 text-amber-300 text-[10px] font-mono">
              SYNTHETIC GROUND TRUTH
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs font-mono">
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">CLASSIFICATION ACC</div>
              <div className="text-emerald-300 font-bold text-base">
                {((syn.stability_classification_accuracy ?? 0) * 100).toFixed(1)}%
              </div>
            </div>
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">INSTABILITY SENSITIVITY</div>
              <div className="text-emerald-300 font-bold text-base">
                {((syn.instability_detection_sensitivity ?? 0) * 100).toFixed(1)}%
              </div>
            </div>
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">FALSE-STABLE RATE</div>
              <div className="text-cyan-300 font-bold text-base">
                {((syn.false_stable_rate ?? 0) * 100).toFixed(1)}%
              </div>
            </div>
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">FALSE-INSTAB RATE</div>
              <div className="text-cyan-300 font-bold text-base">
                {((syn.false_instability_rate ?? 0) * 100).toFixed(1)}%
              </div>
            </div>
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">ATTR PREC / RECALL</div>
              <div className="text-white font-bold text-base">
                {((syn.attribution_precision ?? 0) * 100).toFixed(0)}% / {((syn.attribution_recall ?? 0) * 100).toFixed(0)}%
              </div>
            </div>
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">INTERACTION DETECT</div>
              <div className="text-emerald-300 font-bold text-base">
                {((syn.interaction_detection_rate ?? 0) * 100).toFixed(1)}%
              </div>
            </div>
          </div>

          <div className="space-y-1.5 text-xs font-mono">
            {(syn.scenarios || []).map((s) => (
              <div key={s.scenario_id} className="p-2 rounded bg-slate-950/50 border border-slate-800 flex items-center justify-between gap-2">
                <span className="text-slate-300">{s.scenario_id}: {s.expected_status} → {s.observed_status}</span>
                <CheckCircle2 className={`w-4 h-4 shrink-0 ${s.passed ? 'text-emerald-400' : 'text-rose-400'}`} />
              </div>
            ))}
          </div>
        </section>

        {/* Empirical Real-Data Integration Metrics */}
        <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white flex items-center space-x-2">
              <Database className="w-4 h-4 text-emerald-400" />
              <span>Real-Data Observational Execution Telemetry</span>
            </h2>
            <span className="px-2 py-0.5 rounded bg-emerald-950/60 border border-emerald-700/60 text-emerald-300 text-[10px] font-mono">
              EMPIRICAL ARCHIVE
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs font-mono">
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">EMPIRICAL RUNS</div>
              <div className="text-white font-bold text-base">{real.total_empirical_investigations ?? 0}</div>
            </div>
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">COMPLETED</div>
              <div className="text-emerald-300 font-bold text-base">{real.completed_count ?? 0}</div>
            </div>
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">PARTIAL / FAILED</div>
              <div className="text-amber-300 font-bold text-base">
                {real.partial_failure_count ?? 0} / {real.failed_count ?? 0}
              </div>
            </div>
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">MEAN RUNTIME</div>
              <div className="text-cyan-300 font-bold text-base">
                {real.mean_duration_seconds != null ? `${real.mean_duration_seconds}s` : 'N/A'}
              </div>
            </div>
            <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">SYNTHETIC RUNS</div>
              <div className="text-slate-300 font-bold text-base">{real.synthetic_investigations_count ?? 0}</div>
            </div>
          </div>

          <div className="pt-2 border-t border-slate-800 space-y-2">
            <h3 className="text-xs font-mono text-slate-400 uppercase">
              Conventional Single-Run Workflow vs. OceanX Platform
            </h3>
            <div className="overflow-x-auto max-w-full">
              <table className="w-full text-left text-xs">
                <thead className="text-[10px] font-mono text-slate-400 uppercase border-b border-slate-800">
                  <tr>
                    <th className="py-1.5 px-2">Dimension</th>
                    <th className="py-1.5 px-2">Conventional Single-Run</th>
                    <th className="py-1.5 px-2">OceanX Stability Platform</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 text-slate-300">
                  {data.workflow_comparison.map((row, idx) => (
                    <tr key={idx}>
                      <td className="py-2 px-2 font-semibold text-white">{row.capability}</td>
                      <td className="py-2 px-2 text-slate-400">{row.conventional_single_run}</td>
                      <td className="py-2 px-2 text-cyan-200">{row.oceanx_platform}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
};
