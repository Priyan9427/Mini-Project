import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Layers,
  TrendingUp,
  Sun,
  RefreshCw,
  Table,
  Activity,
  AlertTriangle,
  GitCompare
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ExperimentResults,
  type ExperimentSummary,
  type SeasonalDiagnostic,
  type RepresentationCapabilities,
} from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';
import { RepresentationCapabilityGuide } from '../components/RepresentationCapabilityGuide';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import { useQueryScope } from '../api/queryScope';
import { WorkflowStepBanner } from '../components/WorkflowStepBanner';
import type { WorkflowStep } from '../components/navigationState';
import {
  CONFIGURED_DEFAULT_REPRESENTATION_COUNT,
  STANDARD_OAT_REPRESENTATION_COUNT,
} from './experimentConfig';

interface RepresentationsViewProps {
  experimentId: string | null;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string) => void;
  activeStep?: WorkflowStep | null;
  onNavigateStep?: (step: WorkflowStep) => void;
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

function getDiagnosticBadgeClass(status: string): string {
  switch (status) {
    case 'PASSED':
      return 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30';
    case 'POTENTIAL_MISSPECIFICATION_DETECTED':
      return 'bg-rose-500/10 text-rose-300 border-rose-500/30';
    case 'NOT_EVALUATED':
      return 'bg-slate-800 text-slate-300 border-slate-700';
    default:
      return 'bg-amber-500/10 text-amber-300 border-amber-500/30';
  }
}

export const RepresentationsView: React.FC<RepresentationsViewProps> = ({
  experimentId,
  recentExperiments,
  onSelectExperiment,
  activeStep = null,
  onNavigateStep,
  capabilities = null,
  capabilitiesLoading = false,
  capabilitiesError = null,
}) => {
  const [dimFilter, setDimFilter] = useState<'ALL' | 'temporal_resolution' | 'spatial_resolution' | 'sampling_density'>('ALL');
  const [selectedCompareRepId, setSelectedCompareRepId] = useState<string | null>(null);
  const queryScope = useQueryScope();

  const { data: results, isLoading, error, refetch } = useQuery<ExperimentResults>({
    queryKey: ['experimentResults', experimentId, queryScope],
    queryFn: () => api.getExperimentResults(experimentId!),
    enabled: Boolean(experimentId),
  });

  if (!experimentId) {
    return (
      <div className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 space-y-6">
        <WorkflowStepBanner activeStep={activeStep} onNavigateStep={onNavigateStep} />
        <ScientificScopeDisclosure
          capabilities={capabilities}
          capabilitiesLoading={capabilitiesLoading}
          capabilitiesError={capabilitiesError}
          context="representations"
          variant="compact"
        />
        <div className="max-w-4xl mx-auto py-6 text-center space-y-4">
          <Layers className="w-12 h-12 text-slate-600 mx-auto" />
          <h2 className="text-lg font-semibold text-slate-200">No Experiment Selected</h2>
          <p className="text-xs text-slate-400">Select a completed experiment to inspect its representations and seasonal diagnostics.</p>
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

  if (isLoading) {
    return (
      <div className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 space-y-6">
        <WorkflowStepBanner activeStep={activeStep} onNavigateStep={onNavigateStep} />
        <ScientificScopeDisclosure
          capabilities={capabilities}
          capabilitiesLoading={capabilitiesLoading}
          capabilitiesError={capabilitiesError}
          context="representations"
          variant="compact"
        />
        <div className="flex flex-col items-center justify-center min-h-[400px] space-y-3">
          <RefreshCw className="w-8 h-8 text-blue-400 animate-spin" />
          <p className="text-sm font-mono text-slate-400">Retrieving representation metrics &amp; harmonic fits...</p>
        </div>
      </div>
    );
  }

  if (error || !results) {
    return (
      <div className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 space-y-6">
        <WorkflowStepBanner activeStep={activeStep} onNavigateStep={onNavigateStep} />
        <div className="max-w-5xl mx-auto">
          <div role="alert" className="p-6 rounded-xl border border-rose-800 bg-rose-950/20 text-rose-300 space-y-3">
            <h3 className="font-semibold text-sm">Failed to load representation results</h3>
            <p className="text-xs font-mono">{extractFastApiErrorMessage(error)}</p>
            <button
              type="button"
              onClick={() => void refetch()}
              className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700 text-xs font-mono"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Retry Representation Results</span>
            </button>
          </div>
        </div>
      </div>
    );
  }

  const reps = Object.values(results.representations);
  const comparisonList = Object.values(results.comparisons);
  const comparisonCount = comparisonList.length;
  const completedComparisonCount = comparisonList.filter((c) => c.status === 'SUCCESS').length;
  const executedRepCount = reps.length;
  const selectedAlternativeCount = comparisonCount > 0 ? comparisonCount : null;

  const repIds = reps.map((r) => r.rep_id);
  const repTrends = reps.map((r) => (r.regional_trend != null ? r.regional_trend : null));
  const repHacErrors = reps.map((r) => {
    if (r.regional_trend == null) return 0;
    if (r.ci_95_upper != null && r.ci_95_lower != null) {
      return (r.ci_95_upper - r.ci_95_lower) / 2.0;
    }
    return r.hac_se != null ? r.hac_se * 1.96 : 0;
  });

  const chartData: Plotly.Data[] = [
    {
      type: 'bar',
      x: repIds,
      y: repTrends,
      error_y: {
        type: 'data',
        array: repHacErrors,
        visible: true,
        color: '#93c5fd',
        thickness: 1.5,
        width: 6,
      },
      marker: {
        color: reps.map((r) => (r.rep_id === 'REP_0' ? '#2563eb' : '#0284c7')),
      },
      hovertemplate: '%{x}<br>Trend: %{y:.4f} °C/yr<br>&plusmn;95% HAC CI: %{error_y.array:.4f}<extra></extra>',
    },
  ];

  const chartLayout: Partial<Plotly.Layout> = {
    title: {
      text: 'Regional Warming Rate by Representation with 95% HAC Confidence Bounds',
      font: { color: '#f1f5f9', size: 13 },
      x: 0.05,
    },
    xaxis: {
      title: { text: 'Representation Specification' },
      color: '#94a3b8',
      gridcolor: '#1e293b',
      linecolor: '#334155',
      tickcolor: '#475569',
    },
    yaxis: {
      title: { text: 'SST Warming Rate (°C / year)' },
      color: '#94a3b8',
      gridcolor: '#1e293b',
      linecolor: '#334155',
      tickcolor: '#475569',
      zerolinecolor: '#475569',
      zerolinewidth: 1,
    },
    margin: { l: 55, r: 25, t: 40, b: 45 },
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      <WorkflowStepBanner activeStep={activeStep} onNavigateStep={onNavigateStep} />
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-blue-400">
            <Layers className="w-4 h-4" />
            <span>SCIENTIFIC REPRESENTATION METRICS</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
            Independent Representation Estimates
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Manifest: {results.manifest_hash.slice(0, 16)}...
          </p>
        </div>

        {recentExperiments.length > 1 && (
          <select
            value={experimentId}
            onChange={(e) => onSelectExperiment(e.target.value)}
            aria-label="Select representations experiment"
            className="px-3 py-1.5 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200 focus:outline-none"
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
      </div>

      <ScientificScopeDisclosure
        capabilities={capabilities}
        capabilitiesLoading={capabilitiesLoading}
        capabilitiesError={capabilitiesError}
        context="representations"
        variant="compact"
      />

      <RepresentationCapabilityGuide
        capabilities={capabilities}
        isLoading={capabilitiesLoading}
        error={capabilitiesError}
      />

      <div
        data-testid="representation-count-strip"
        className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 space-y-1 text-[11px] text-slate-300"
      >
        <div className="font-mono text-[10px] uppercase text-slate-400">
          Representation and comparison counts
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 font-mono">
          <span>
            Standard OAT suite (documented):{' '}
            <strong className="text-slate-100">{STANDARD_OAT_REPRESENTATION_COUNT}</strong> = REP_0 +{' '}
            {STANDARD_OAT_REPRESENTATION_COUNT - 1}
          </span>
          <span>
            Configured defaults (documented):{' '}
            <strong className="text-slate-100">{CONFIGURED_DEFAULT_REPRESENTATION_COUNT}</strong> = REP_0 +{' '}
            {CONFIGURED_DEFAULT_REPRESENTATION_COUNT - 1}
          </span>
          <span>
            Alternatives in selected experiment:{' '}
            <strong className="text-slate-100">{selectedAlternativeCount ?? 'Not reported'}</strong>
          </span>
          <span>
            Executed representations:{' '}
            <strong className="text-slate-100">{executedRepCount}</strong>
            {executedRepCount > 0 ? ` (REP_0 + ${Math.max(executedRepCount - 1, 0)} alternatives)` : ''}
          </span>
          <span>
            Completed comparisons:{' '}
            <strong className="text-slate-100">{completedComparisonCount}</strong>
            {comparisonCount > 0 ? ` of ${comparisonCount}` : ''}
          </span>
        </div>
        <p className="text-[10px] text-slate-500">
          These counts describe different populations. A representation that was configured, selected,
          executed or compared is not thereby a stable finding, and the documented suite counts are
          reference values rather than results from the selected experiment.
        </p>
      </div>

      {/* Comparative Chart */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-2">
        <PlotlyChart data={chartData} layout={chartLayout} config={{ displayModeBar: true, responsive: true, displaylogo: false }} style={{ height: '320px' }} />
        <p className="text-[11px] text-slate-500 font-mono">
          * Error bars represent 95% Newey-West HAC Student-t confidence intervals (falling back to &plusmn;1.96 &bull; SE_HAC when degrees of freedom are unavailable).
        </p>
      </div>

      {/* Dimension Filter Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-mono text-slate-400">Filter by Dimension:</span>
          {([
            { id: 'ALL', label: 'All' },
            { id: 'spatial_resolution', label: 'Spatial' },
            { id: 'temporal_resolution', label: 'Temporal' },
            { id: 'sampling_density', label: 'Sampling' },
          ] as const).map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setDimFilter(f.id)}
              className={`px-3 py-1 rounded text-xs font-mono border transition ${
                dimFilter === f.id
                  ? 'border-blue-500 bg-blue-500/20 text-blue-200 font-bold'
                  : 'border-slate-800 bg-slate-900/60 text-slate-400 hover:text-slate-200'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
        <span className="text-xs font-mono text-slate-500">
          Baseline REP_0 always anchored for side-by-side comparison
        </span>
      </div>

      {/* Representation Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {reps
          .filter((rep) => {
            if (dimFilter === 'ALL' || rep.rep_id === 'REP_0') return true;
            const covDiag = rep.coverage_diagnostics as Record<string, unknown> | undefined;
            const role =
              rep.dimension_role ??
              (covDiag?.dimension_role as string | undefined) ??
              (rep.rep_id === 'REP_1' || rep.rep_id === 'REP_2'
                ? 'temporal_resolution'
                : rep.rep_id === 'REP_3' || rep.rep_id === 'REP_4'
                  ? 'spatial_resolution'
                  : rep.sampling_density != null && rep.sampling_density < 1.0
                    ? 'sampling_density'
                    : 'baseline');
            return role === dimFilter;
          })
          .map((rep) => {
          const isBaseline = rep.rep_id === 'REP_0';
          const covDiag = rep.coverage_diagnostics as Record<string, unknown> | undefined;
          const diag: SeasonalDiagnostic | null | undefined =
            rep.seasonal_diagnostic ?? (covDiag?.seasonal_diagnostic as SeasonalDiagnostic | undefined);
          const role =
            rep.dimension_role ??
            (covDiag?.dimension_role as string | undefined) ??
            (isBaseline
              ? 'baseline'
              : rep.rep_id === 'REP_1' || rep.rep_id === 'REP_2'
                ? 'temporal_resolution'
                : rep.rep_id === 'REP_3' || rep.rep_id === 'REP_4'
                  ? 'spatial_resolution'
                  : rep.rep_id.includes('SAMP')
                    ? 'sampling_density'
                    : 'alternative');
          const badgeLabel =
            role === 'baseline'
              ? 'BASELINE'
              : role === 'temporal_resolution'
                ? 'TEMPORAL'
                : role === 'spatial_resolution'
                  ? 'SPATIAL'
                  : role === 'sampling_density'
                    ? 'SAMPLING'
                    : 'ALTERNATIVE';
          const sampDensity = rep.sampling_density ?? (covDiag?.sampling_density as number | undefined);
          const sampStrategy = rep.sampling_strategy ?? (covDiag?.sampling_strategy as string | undefined);
          const sampSeed = rep.sampling_seed ?? (covDiag?.sampling_seed as number | undefined);
          const retainedObs = covDiag?.retained_observation_count as number | undefined;
          const origObs = covDiag?.original_observation_count as number | undefined;
          const contribObs = covDiag?.contributing_daily_observations_total as number | undefined;
          const srcShape = covDiag?.source_grid_shape as number[] | undefined;
          const dstShape = covDiag?.resulting_grid_shape as number[] | undefined;
          const covThreshMet = covDiag?.is_coverage_threshold_met as boolean | undefined;
          const dailyCov =
            rep.daily_spatial_coverage ??
            (covDiag?.daily_spatial_coverage as number | undefined) ??
            (rep.mean_coverage_percentage != null ? rep.mean_coverage_percentage / 100.0 : undefined);
          const unionCov =
            rep.pixel_union_spatial_coverage ??
            (covDiag?.pixel_union_spatial_coverage as number | undefined) ??
            rep.spatial_coverage ??
            (covDiag?.spatial_coverage as number | undefined);

          return (
            <div
              key={rep.rep_id}
              className={`rounded-xl border p-4 space-y-3 transition ${
                (isBaseline && activeStep === 4) || (!isBaseline && activeStep === 5)
                  ? 'ring-2 ring-blue-500/60'
                  : ''
              } ${
                isBaseline
                  ? 'border-blue-500/60 bg-blue-950/20'
                  : rep.status === 'FAILED'
                    ? 'border-rose-700/60 bg-rose-950/20'
                    : 'border-slate-800 bg-slate-900/40'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-mono font-bold text-slate-200">{rep.rep_id}</span>
                <div className="flex items-center space-x-1.5">
                  {rep.status === 'FAILED' && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded font-mono font-bold bg-rose-500/20 text-rose-300 border border-rose-500/40">
                      FAILED
                    </span>
                  )}
                  <span
                    className={`text-[10px] px-1.5 py-0.5 rounded font-mono font-bold ${
                      isBaseline
                        ? 'bg-blue-500/20 text-blue-300 border border-blue-500/40'
                        : badgeLabel === 'SAMPLING'
                          ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
                          : 'bg-slate-800 text-slate-300'
                    }`}
                  >
                    {badgeLabel}
                  </span>
                </div>
              </div>

              <div>
                <h3 className="text-xs font-bold text-slate-100">{rep.name}</h3>
                <p className="text-[11px] text-slate-400 font-mono uppercase">
                  {rep.temporal_resolution} &bull; {rep.spatial_resolution}°
                  {sampDensity != null && sampDensity < 1.0 ? ` • ${(sampDensity * 100).toFixed(0)}% SAMPLED` : ''}
                </p>
              </div>

              <div className="p-2.5 rounded bg-slate-950/60 border border-slate-800/80 space-y-1">
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span className="flex items-center space-x-1">
                    <TrendingUp className="w-3 h-3 text-blue-400" />
                    <span>Regional Trend</span>
                  </span>
                  <span className="font-mono text-[10px] text-slate-500">&plusmn;95% HAC</span>
                </div>
                <div className="text-sm font-mono font-bold text-blue-300">
                  {rep.regional_trend != null ? `${rep.regional_trend > 0 ? '+' : ''}${rep.regional_trend.toFixed(4)}` : 'Not available'}{' '}
                  <span className="text-xs text-slate-400 font-normal">°C/yr</span>
                </div>
                <div className="text-[10px] text-slate-400 font-mono">
                  HAC SE: {rep.hac_se != null ? rep.hac_se.toFixed(4) : 'Not available'}
                </div>
              </div>

              <div className="p-2.5 rounded bg-slate-950/60 border border-slate-800/80 space-y-1 text-xs">
                <div className="flex items-center space-x-1 text-[11px] text-slate-400">
                  <Sun className="w-3 h-3 text-amber-400" />
                  <span>Harmonic Cycle</span>
                </div>
                <div className="text-[11px] text-slate-300 font-mono">
                  Amp (A):{' '}
                  <span className="font-bold text-amber-300">
                    {rep.seasonal_amplitude != null ? `${rep.seasonal_amplitude.toFixed(2)} °C` : 'Not available'}
                  </span>
                </div>
                <div className="text-[11px] text-slate-400 font-mono">
                  Phase (&phi;):{' '}
                  {rep.seasonal_phase_rad != null ? `${rep.seasonal_phase_rad.toFixed(2)} rad` : 'Not available'}
                </div>
              </div>

              {diag && (
                <div className="pt-1">
                  <span
                    className={`inline-block w-full text-center px-2 py-1 rounded border text-[10px] font-mono font-semibold truncate ${getDiagnosticBadgeClass(diag.status)}`}
                    title={diag.status}
                  >
                    Diag: {diag.status}
                  </span>
                </div>
              )}

              <div className="text-[11px] text-slate-400 font-mono space-y-0.5">
                <div>
                  Bootstrap SE:{' '}
                  <span className="text-slate-300">
                    {rep.bootstrap_trend_se != null ? rep.bootstrap_trend_se.toFixed(4) : 'Not available'}
                  </span>
                </div>
                <div>
                  Area:{' '}
                  <span className="text-slate-300">
                    {rep.effective_ocean_area_km2 != null ? `${rep.effective_ocean_area_km2.toLocaleString()} km²` : 'Not available'}
                  </span>
                </div>
                {rep.valid_pixel_count != null && (
                  <div>
                    Valid Pixels:{' '}
                    <span className={covThreshMet === false ? 'text-rose-300 font-bold' : 'text-slate-300'}>
                      {rep.valid_pixel_count} / {rep.eligible_ocean_cells ?? rep.valid_pixel_count}
                      {covThreshMet === false ? ' (<50% gate)' : ''}
                    </span>
                  </div>
                )}
                {dailyCov != null && (
                  <div>
                    Daily Spatial Cov (C_t):{' '}
                    <span className="text-slate-300">{(dailyCov * 100).toFixed(1)}%</span>
                  </div>
                )}
                {unionCov != null && (
                  <div>
                    Pixel-Trend Union (C_union):{' '}
                    <span className={covThreshMet === false ? 'text-rose-300 font-bold' : 'text-slate-300'}>
                      {(unionCov * 100).toFixed(1)}%
                    </span>
                  </div>
                )}
                {sampDensity != null && sampDensity < 1.0 && (
                  <div>
                    Sampling:{' '}
                    <span className="text-cyan-300">
                      {sampStrategy ?? 'stratified'} (seed {sampSeed ?? 'auto'})
                      {retainedObs != null && origObs != null ? ` • ${retainedObs.toLocaleString()}/${origObs.toLocaleString()} obs` : ''}
                    </span>
                  </div>
                )}
                {contribObs != null && (
                  <div>
                    Daily Obs Used:{' '}
                    <span className="text-slate-300">{contribObs.toLocaleString()}</span>
                  </div>
                )}
                {srcShape && dstShape && (srcShape[0] !== dstShape[0] || srcShape[1] !== dstShape[1]) && (
                  <div>
                    Grid Coarsening:{' '}
                    <span className="text-slate-300">
                      {srcShape[0]}×{srcShape[1]} &rarr; {dstShape[0]}×{dstShape[1]}
                    </span>
                  </div>
                )}
                {rep.warnings && rep.warnings.length > 0 && (
                  <div className="p-1.5 rounded border border-amber-700/50 bg-amber-950/30 text-[10px] text-amber-200 space-y-0.5 mt-1">
                    {rep.warnings.map((w, i) => (
                      <div key={i}>{w}</div>
                    ))}
                  </div>
                )}
                {!isBaseline && results.comparisons[`REP_0_vs_${rep.rep_id}`] && (() => {
                  const cmp = results.comparisons[`REP_0_vs_${rep.rep_id}`];
                  return (
                    <div className="pt-2 mt-2 border-t border-slate-800/80 space-y-1.5">
                      <div className="flex items-center justify-between text-[10px]">
                        <span className="text-slate-400">TOST Classification:</span>
                        <span className="font-bold text-slate-100">{cmp.stability_status || cmp.status}</span>
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          setSelectedCompareRepId(selectedCompareRepId === rep.rep_id ? null : rep.rep_id)
                        }
                        className="w-full inline-flex items-center justify-center space-x-1 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-blue-300 text-[10px]"
                      >
                        <GitCompare className="w-3 h-3" />
                        <span>{selectedCompareRepId === rep.rep_id ? 'Hide Baseline Comparison' : 'Inspect vs REP_0'}</span>
                      </button>
                    </div>
                  );
                })()}
                {rep.error_message && (
                  <div className="text-[10px] text-rose-300 pt-1">{rep.error_message}</div>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Selected Baseline vs Alternative Side-by-Side Comparison Inspector */}
      {selectedCompareRepId && results.comparisons[`REP_0_vs_${selectedCompareRepId}`] && (() => {
        const baseRep = results.representations['REP_0'];
        const altRep = results.representations[selectedCompareRepId];
        const cmp = results.comparisons[`REP_0_vs_${selectedCompareRepId}`];
        const tost = cmp.tost_result;
        const effSe = cmp.effective_se ?? tost?.se ?? cmp.paired_se;
        const seMethod = cmp.se_method ?? tost?.se_method;
        return (
          <div
            data-testid="rep-comparison-drawer"
            className="rounded-xl border border-blue-700/60 bg-slate-900/70 p-5 space-y-3 text-xs"
          >
            <div className="flex items-center justify-between border-b border-slate-800 pb-2">
              <div className="flex items-center space-x-2 font-semibold text-slate-100">
                <GitCompare className="w-4 h-4 text-blue-400" />
                <span>Baseline vs. Alternative Support Audit: REP_0 vs {selectedCompareRepId}</span>
              </div>
              <button
                type="button"
                onClick={() => setSelectedCompareRepId(null)}
                className="text-xs font-mono text-slate-400 hover:text-slate-200"
              >
                Close
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 font-mono text-[11px]">
              <div className="p-3 rounded bg-slate-950/60 border border-slate-800 space-y-1">
                <div className="text-blue-400 font-bold">Baseline (REP_0)</div>
                <div>Trend: {baseRep?.regional_trend != null ? `${baseRep.regional_trend.toFixed(5)} °C/yr` : 'Not available'}</div>
                <div>HAC SE: {baseRep?.hac_se != null ? `${baseRep.hac_se.toFixed(5)} °C/yr` : 'Not available'}</div>
                <div>Observations N: {baseRep?.n_observations ?? 'Not available'}</div>
              </div>
              <div className="p-3 rounded bg-slate-950/60 border border-slate-800 space-y-1">
                <div className="text-cyan-400 font-bold">Alternative ({selectedCompareRepId})</div>
                <div>Trend: {altRep?.regional_trend != null ? `${altRep.regional_trend.toFixed(5)} °C/yr` : 'Not available'}</div>
                <div>HAC SE: {altRep?.hac_se != null ? `${altRep.hac_se.toFixed(5)} °C/yr` : 'Not available'}</div>
                <div>Observations N: {altRep?.n_observations ?? 'Not available'}</div>
              </div>
              <div className="p-3 rounded bg-slate-950/60 border border-slate-800 space-y-1">
                <div className="text-purple-400 font-bold">TOST Outcome ({cmp.stability_status || cmp.status})</div>
                <div>&Delta; Trend: {cmp.delta_trend != null ? `${cmp.delta_trend.toFixed(5)} °C/yr` : 'Not available'}</div>
                <div>Effective SE: {effSe != null ? `${effSe.toFixed(5)} °C/yr (${seMethod ?? 'N/A'})` : 'Not available'}</div>
                <div>
                  90% CI:{' '}
                  {tost ? `[${tost.ci_90_lower.toFixed(5)}, ${tost.ci_90_upper.toFixed(5)}] °C/yr` : 'Not available'}
                </div>
                {cmp.paired_support_summary?.paired_timesteps != null && (
                  <div>{cmp.paired_support_summary.is_paired_se === false ? 'Shared Support (SE not paired)' : 'Paired Support'}: {String(cmp.paired_support_summary.paired_timesteps)} steps ({String(cmp.paired_support_summary.paired_unit || '1D series')})</div>
                )}
              </div>
            </div>
          </div>
        );
      })()}

      {/* Seasonal Misspecification Diagnostic Section */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-800 pb-3">
          <div className="flex items-center space-x-2">
            <Activity className="w-4 h-4 text-cyan-400" />
            <h2 className="text-sm font-semibold text-slate-200">
              Seasonal Misspecification Diagnostic (Null-Imposed Autoregressive Sieve Bootstrap)
            </h2>
          </div>
          <span className="px-2.5 py-0.5 rounded bg-amber-950/50 border border-amber-800/60 text-amber-300 text-[10px] font-mono">
            0.05 °C Amplitude Reference: EXPLORATORY / NON-GATING ONLY
          </span>
        </div>

        <p className="text-xs text-slate-400">
          Statistical test of residual semiannual power. The 0.05 °C semiannual amplitude quantity is displayed strictly as an unapproved exploratory reference and never overrides decision threshold <code className="font-mono text-slate-300">p &lt; &alpha;</code>.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {reps.map((rep) => {
            const diag: SeasonalDiagnostic | null | undefined =
              rep.seasonal_diagnostic ?? (rep.coverage_diagnostics?.seasonal_diagnostic as SeasonalDiagnostic | undefined);
            const pVal = diag ? diag.p_value ?? diag.hac_p_value : null;
            const mcSe = diag?.mc_p_value_se;
            const reasonText =
              diag?.inconclusive_reason ||
              diag?.warning ||
              (diag?.failure_reasons && diag.failure_reasons.length > 0 ? diag.failure_reasons.join('; ') : null);

            return (
              <div
                key={`diag-${rep.rep_id}`}
                data-testid={`seasonal-diagnostic-${rep.rep_id}`}
                className="p-4 rounded-lg border border-slate-800 bg-slate-950/60 space-y-2.5 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-bold text-slate-100">
                    {rep.rep_id} ({rep.temporal_resolution}, {rep.spatial_resolution}°)
                  </span>
                  {diag ? (
                    <span className={`px-2 py-0.5 rounded border text-[10px] font-mono font-bold ${getDiagnosticBadgeClass(diag.status)}`}>
                      {diag.status}
                    </span>
                  ) : (
                    <span className="text-[11px] font-mono text-slate-500">Not available</span>
                  )}
                </div>

                {diag ? (
                  <>
                    <div className="grid grid-cols-2 gap-2 font-mono text-[11px] text-slate-300">
                      <div>
                        Method:{' '}
                        <span className="text-cyan-300">
                          {diag.method_name || 'Not available'}
                          {diag.method_version ? ` v${diag.method_version}` : ''}
                        </span>
                      </div>
                      <div>
                        Bootstrap B:{' '}
                        <span className="text-slate-100">
                          {diag.bootstrap_replications != null ? diag.bootstrap_replications : 'Not available'}
                        </span>
                      </div>
                      <div>
                        p-value:{' '}
                        <span className="text-slate-100">
                          {pVal != null ? pVal.toFixed(4) : 'Not available'}
                        </span>
                      </div>
                      <div>
                        MC Uncertainty (SE):{' '}
                        <span className="text-slate-100">
                          {mcSe != null ? mcSe.toFixed(5) : 'Not available'}
                        </span>
                      </div>
                      <div>
                        Dependence AR(p):{' '}
                        <span className="text-slate-100">
                          {diag.estimated_ar_order != null ? `AR(${diag.estimated_ar_order})` : 'Not available'}
                        </span>
                      </div>
                      <div>
                        Spectral Radius / &phi;:{' '}
                        <span className="text-slate-100">
                          {diag.spectral_radius != null
                            ? diag.spectral_radius.toFixed(3)
                            : diag.ar1_phi != null
                              ? diag.ar1_phi.toFixed(3)
                              : 'Not available'}
                        </span>
                      </div>
                      <div>
                        Adj. Amplitude:{' '}
                        <span className="text-slate-100">
                          {diag.noise_floor_adjusted_amplitude != null
                            ? `${diag.noise_floor_adjusted_amplitude.toFixed(4)} °C`
                            : 'Not available'}
                        </span>
                      </div>
                      <div>
                        Exploratory Ref (non-gating):{' '}
                        <span className="text-amber-300">
                          {diag.exploratory_amplitude_threshold != null
                            ? `${diag.exploratory_amplitude_threshold.toFixed(2)} °C`
                            : 'Not available'}
                        </span>
                      </div>
                    </div>

                    {reasonText && (
                      <div className="p-2 rounded border border-amber-800/50 bg-amber-950/20 text-amber-200 text-[11px] flex items-start space-x-2">
                        <AlertTriangle className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                        <span>{reasonText}</span>
                      </div>
                    )}

                    {rep.warnings && rep.warnings.length > 0 && (
                      <div className="text-[11px] text-amber-300/90 font-mono space-y-0.5">
                        {rep.warnings.map((w, idx) => (
                          <div key={idx}>Supported-domain warning: {w}</div>
                        ))}
                      </div>
                    )}
                  </>
                ) : (
                  <p className="text-[11px] font-mono text-slate-500">
                    Seasonal diagnostic payload not returned for this representation.
                  </p>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Comparative Summary Table */}
      <div
        className={`rounded-xl border bg-slate-900/40 overflow-hidden space-y-0 ${
          activeStep === 6 ? 'border-blue-500/70 ring-2 ring-blue-500/40' : 'border-slate-800'
        }`}
      >
        <div className="p-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Table className="w-4 h-4 text-blue-400" />
            <h2 className="text-sm font-semibold text-slate-200">Side-by-Side Representation Ledger</h2>
          </div>
          <span className="text-xs font-mono text-slate-400">{reps.length} Representations</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-950/60 text-slate-400 uppercase text-[10px] border-b border-slate-800">
              <tr>
                <th className="py-2.5 px-4">Representation</th>
                <th className="py-2.5 px-4">Time Res</th>
                <th className="py-2.5 px-4">Space Res</th>
                <th className="py-2.5 px-4">Trend (°C/yr)</th>
                <th className="py-2.5 px-4">HAC SE</th>
                <th className="py-2.5 px-4">95% CI</th>
                <th className="py-2.5 px-4">Amplitude (°C)</th>
                <th className="py-2.5 px-4">Bootstrap SE</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-300">
              {reps.map((r) => (
                <tr key={r.rep_id} className="hover:bg-slate-800/20 transition">
                  <td className="py-2.5 px-4 font-bold text-slate-200 flex items-center space-x-2">
                    <span>{r.rep_id}</span>
                    <span className="text-[11px] font-sans text-slate-400 font-normal">({r.name})</span>
                  </td>
                  <td className="py-2.5 px-4 uppercase text-slate-400">{r.temporal_resolution}</td>
                  <td className="py-2.5 px-4 text-slate-400">{r.spatial_resolution}°</td>
                  <td className="py-2.5 px-4 text-blue-400 font-bold">
                    {r.regional_trend != null ? (r.regional_trend > 0 ? `+${r.regional_trend.toFixed(4)}` : r.regional_trend.toFixed(4)) : 'Not available'}
                  </td>
                  <td className="py-2.5 px-4 text-slate-400">{r.hac_se != null ? r.hac_se.toFixed(4) : 'Not available'}</td>
                  <td className="py-2.5 px-4 text-slate-400">
                    {r.ci_95_lower != null && r.ci_95_upper != null
                      ? `[${r.ci_95_lower.toFixed(4)}, ${r.ci_95_upper.toFixed(4)}]`
                      : 'Not available'}
                  </td>
                  <td className="py-2.5 px-4 text-amber-300">{r.seasonal_amplitude != null ? r.seasonal_amplitude.toFixed(2) : 'Not available'}</td>
                  <td className="py-2.5 px-4 text-slate-400">{r.bootstrap_trend_se != null ? r.bootstrap_trend_se.toFixed(4) : 'Not available'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
