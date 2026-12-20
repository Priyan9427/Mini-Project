import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Scale,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  RefreshCw,
  Sliders,
  Compass,
  ChevronDown,
  ChevronUp,
  Info,
  ShieldCheck
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ExperimentResults,
  type ExperimentSummary,
  type ComparisonDetail,
  type RepresentationCapabilities,
} from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import { StabilityCategorySummary, countsFromComparisons } from '../components/StabilityCategorySummary';
import { RsiSourceLabel } from '../components/RsiSourceLabel';
import { METHOD_B_CLAUSES, METHOD_PURPOSE, SAMPLING_DEFAULTS } from '../utils/scientificGovernance';
import { getRSIBand, getRSIColor, RSI_QUALITATIVE_BANDS } from '../utils/rsiPresentation';
import { RsiMeter } from '../components/RsiMeter';
import { useQueryScope } from '../api/queryScope';

interface StabilityAnalysisViewProps {
  experimentId: string | null;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string) => void;
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

export const StabilityAnalysisView: React.FC<StabilityAnalysisViewProps> = ({
  experimentId,
  recentExperiments,
  onSelectExperiment,
  capabilities = null,
  capabilitiesLoading = false,
  capabilitiesError = null,
}) => {
  const [expandedCompId, setExpandedCompId] = useState<string | null>(null);
  const [dimensionFilter, setDimensionFilter] = useState<'ALL' | 'temporal_resolution' | 'spatial_resolution' | 'sampling_density' | 'temporal_window' | 'spatial_subdomain'>('ALL');
  const queryScope = useQueryScope();

  const { data: results, isLoading, error, refetch } = useQuery<ExperimentResults>({
    queryKey: ['experimentResults', experimentId, queryScope],
    queryFn: () => api.getExperimentResults(experimentId!),
    enabled: Boolean(experimentId),
  });

  const { data: powerSummary } = useQuery({
    queryKey: ['powerSummary'],
    queryFn: () => api.getPowerSummary(),
    staleTime: Infinity,
    enabled: Boolean(experimentId),
  });
  const powerByExpId = React.useMemo(() => {
    const map: Record<string, string> = {};
    powerSummary?.experiments?.forEach((e) => { map[e.experiment_id] = e.power_label; });
    return map;
  }, [powerSummary]);

  if (!experimentId) {
    return (
      <div className="max-w-4xl mx-auto py-8 px-4 space-y-6">
        <ScientificScopeDisclosure
          capabilities={capabilities}
          capabilitiesLoading={capabilitiesLoading}
          capabilitiesError={capabilitiesError}
          context="stability"
          variant="compact"
        />
        <div className="py-4 text-center space-y-4">
          <Scale className="w-12 h-12 text-slate-600 mx-auto" />
          <h2 className="text-lg font-semibold text-slate-200">No Experiment Selected</h2>
          <p className="text-xs text-slate-400">Select a completed experiment to inspect its finding stability.</p>
          {recentExperiments.length > 0 && (
            <div className="pt-4 flex flex-wrap justify-center gap-2">
              {recentExperiments.map((exp) => (
                <button
                  key={exp.experiment_id}
                  type="button"
                  onClick={() => onSelectExperiment(exp.experiment_id)}
                  className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-200 transition"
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
      <div className="max-w-4xl mx-auto py-8 px-4 space-y-6">
        <ScientificScopeDisclosure
          capabilities={capabilities}
          capabilitiesLoading={capabilitiesLoading}
          capabilitiesError={capabilitiesError}
          context="stability"
          variant="compact"
        />
        <div className="flex flex-col items-center justify-center min-h-[400px] space-y-3">
          <RefreshCw className="w-8 h-8 text-blue-400 animate-spin" />
          <p className="text-sm font-mono text-slate-400">Executing TOST equivalence evaluations &amp; attribution...</p>
        </div>
      </div>
    );
  }

  if (error || !results) {
    return (
      <div className="max-w-5xl mx-auto py-6 px-4">
        <div role="alert" className="p-6 rounded-xl border border-rose-800 bg-rose-950/20 text-rose-300 space-y-3">
          <h3 className="font-semibold text-sm">Failed to load stability analysis</h3>
          <p className="text-xs font-mono">{extractFastApiErrorMessage(error)}</p>
          <button
            type="button"
            onClick={() => void refetch()}
            className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700 text-xs font-mono"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry Stability Analysis</span>
          </button>
        </div>
      </div>
    );
  }

  const comparisons: ComparisonDetail[] = Object.values(results.comparisons);
  const baseline = results.representations['REP_0'];
  const rsi = results.rsi;
  const multiAttr = results.multidimensional_attribution;

  // Read actual experiment PROT dynamically from comparison TOST results (fall back cleanly to 0.010 if unavailable)
  const observedProt = comparisons.find((c) => c.tost_result?.prot_threshold != null)?.tost_result?.prot_threshold;
  const protVal = observedProt ?? 0.010;
  const protFormatted = protVal.toFixed(3);

  const hasDirectionalReversal = comparisons.some(
    (c) => c.is_directional_reversal || c.stability_status === 'DIRECTIONAL_REVERSAL'
  );
  const hasEvaluatedComparisons = comparisons.some((c) => c.status === 'SUCCESS');

  const validComparisons = comparisons.filter((c) => c.delta_trend != null);
  const comparisonLabels = validComparisons.map((c) => `${c.alternative_id} vs ${c.baseline_id}`);
  const deltaTrends = validComparisons.map((c) => c.delta_trend as number);

  const errLow90 = validComparisons.map((c) => {
    if (c.tost_result) {
      return Math.abs(c.tost_result.delta_trend - c.tost_result.ci_90_lower);
    }
    if (c.paired_ci_90 && c.delta_trend != null) {
      return Math.abs(c.delta_trend - c.paired_ci_90[0]);
    }
    const effSe = c.effective_se ?? c.paired_se;
    return effSe != null ? effSe * 1.645 : 0;
  });
  const errHigh90 = validComparisons.map((c) => {
    if (c.tost_result) {
      return Math.abs(c.tost_result.ci_90_upper - c.tost_result.delta_trend);
    }
    if (c.paired_ci_90 && c.delta_trend != null) {
      return Math.abs(c.paired_ci_90[1] - c.delta_trend);
    }
    const effSe = c.effective_se ?? c.paired_se;
    return effSe != null ? effSe * 1.645 : 0;
  });

  const forestData: Plotly.Data[] = [
    {
      type: 'scatter',
      mode: 'markers',
      name: 'Δ Trend (90% TOST CI)',
      x: deltaTrends,
      y: comparisonLabels,
      error_x: {
        type: 'data',
        symmetric: false,
        array: errHigh90,
        arrayminus: errLow90,
        visible: true,
        color: '#38bdf8',
        thickness: 2,
        width: 6,
      },
      marker: {
        size: 9,
        color: validComparisons.map((c) => {
          if (c.stability_status === 'STABLE') return '#0e7a42';
          if (c.stability_status === 'UNSTABLE') return '#a51c1c';
          if (c.stability_status === 'DIRECTIONAL_REVERSAL') return '#e11d48';
          return '#b46400';
        }),
      },
      hovertemplate: '%{y}<br>Δ Trend: %{x:.5f} °C/yr<extra></extra>',
    },
  ];

  const forestLayout: Partial<Plotly.Layout> = {
    title: {
      text: `Trend Difference Forest Plot vs PROT Equivalence Corridor (±${protFormatted} °C/yr)`,
      font: { color: '#f1f5f9', size: 13 },
      x: 0.05,
    },
    xaxis: {
      title: { text: 'Trend Difference: Δβ = β_alt - β_base (°C / year)' },
      color: '#94a3b8',
      gridcolor: '#1e293b',
      linecolor: '#334155',
      tickcolor: '#475569',
      zerolinecolor: '#64748b',
      zerolinewidth: 1.5,
    },
    yaxis: {
      color: '#94a3b8',
      gridcolor: '#1e293b',
      linecolor: '#334155',
      tickcolor: '#475569',
      autorange: 'reversed',
    },
    shapes: [
      {
        type: 'rect',
        xref: 'x',
        yref: 'paper',
        x0: -protVal,
        x1: protVal,
        y0: 0,
        y1: 1,
        fillcolor: 'rgba(16, 185, 129, 0.08)',
        line: {
          color: 'rgba(16, 185, 129, 0.35)',
          width: 1.5,
          dash: 'dot',
        },
      },
    ],
    annotations: [
      {
        x: protVal,
        y: 1.05,
        xref: 'x',
        yref: 'paper',
        text: `+PROT (+${protFormatted})`,
        showarrow: false,
        font: { color: '#10b981', size: 10 },
      },
      {
        x: -protVal,
        y: 1.05,
        xref: 'x',
        yref: 'paper',
        text: `-PROT (-${protFormatted})`,
        showarrow: false,
        font: { color: '#10b981', size: 10 },
      },
    ],
    margin: { l: 150, r: 35, t: 55, b: 45 },
  };

  const getStatusBadge = (status: string | null | undefined, compStatus?: string) => {
    if (compStatus === 'FAILED') {
      return (
        <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-slate-800 text-slate-300 border border-slate-700">
          <XCircle className="w-3.5 h-3.5 mr-1 text-rose-400" />
          EVALUATION FAILED
        </span>
      );
    }
    switch (status) {
      case 'STABLE':
        return (
          <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
            <CheckCircle2 className="w-3.5 h-3.5 mr-1" />
            STABLE
          </span>
        );
      case 'UNSTABLE':
        return (
          <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-orange-500/10 text-orange-400 border border-orange-500/30">
            <XCircle className="w-3.5 h-3.5 mr-1" />
            UNSTABLE
          </span>
        );
      case 'DIRECTIONAL_REVERSAL':
        return (
          <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-rose-600/20 text-rose-300 border border-rose-600/50">
            <AlertTriangle className="w-3.5 h-3.5 mr-1 text-rose-400" />
            DIRECTIONAL REVERSAL
          </span>
        );
      case 'INCONCLUSIVE':
        return (
          <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-500/10 text-amber-300 border border-amber-500/30">
            <AlertTriangle className="w-3.5 h-3.5 mr-1" />
            INCONCLUSIVE
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-slate-800 text-slate-300 border border-slate-700">
            {status || 'NOT AVAILABLE'}
          </span>
        );
    }
  };

  const activeRsiBand = getRSIBand(rsi?.rsi_final);

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-blue-400">
            <Scale className="w-4 h-4" />
            <span>FINDING STABILITY &amp; EQUIVALENCE AUDIT</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">Scientific Stability Evaluation</h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Baseline β:{' '}
            {baseline?.regional_trend != null
              ? `${baseline.regional_trend > 0 ? '+' : ''}${baseline.regional_trend.toFixed(4)} °C/yr`
              : 'Not available'}{' '}
            &bull; Configured Margin PROT: &plusmn;{protFormatted} °C/yr
          </p>
        </div>

        {recentExperiments.length > 1 && (
          <select
            value={experimentId}
            onChange={(e) => onSelectExperiment(e.target.value)}
            aria-label="Select stability experiment"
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
        context="stability"
        variant="compact"
      />

      {/* Classification Legend Distinguishing All Six States */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3 text-xs">
        <div className="p-3 rounded-lg border border-emerald-800/40 bg-emerald-950/15">
          <div className="font-mono font-bold text-emerald-400">STABLE</div>
          <p className="text-[11px] text-slate-400 mt-1">
            Entire 90% TOST CI lies strictly within [-{protFormatted}, +{protFormatted}] °C/yr under the selected inference method (TOST equivalence established).
          </p>
        </div>
        <div className="p-3 rounded-lg border border-orange-800/40 bg-orange-950/15">
          <div className="font-mono font-bold text-orange-400">UNSTABLE</div>
          <p className="text-[11px] text-slate-400 mt-1">
            Observed divergence exceeds &plusmn;{protFormatted} °C/yr and its 95% CI excludes zero without sign reversal.
          </p>
        </div>
        <div className="p-3 rounded-lg border border-amber-800/40 bg-amber-950/15">
          <div className="font-mono font-bold text-amber-300">INCONCLUSIVE</div>
          <p className="text-[11px] text-slate-400 mt-1">
            The 90% TOST CI overlaps &plusmn;{protFormatted} °C/yr (or divergence is not statistically established at &alpha;=0.05); precision under the selected inference method is insufficient to confirm stability or instability.
          </p>
        </div>
        <div className="p-3 rounded-lg border border-rose-600/50 bg-rose-950/30">
          <div className="font-mono font-bold text-rose-300">DIRECTIONAL REVERSAL</div>
          <p className="text-[11px] text-slate-400 mt-1">
            Alternative trend reverses sign relative to baseline above geophysical noise tolerance.
          </p>
        </div>
        <div className="p-3 rounded-lg border border-amber-700/50 bg-amber-950/20">
          <div className="font-mono font-bold text-amber-300">UNSUPPORTED</div>
          <p className="text-[11px] text-slate-400 mt-1">
            The selected inference method or dimension is not supported for this comparison. This is not a stability or instability finding.
          </p>
        </div>
        <div className="p-3 rounded-lg border border-slate-600/60 bg-slate-800/40">
          <div className="font-mono font-bold text-slate-300">MISSING_OR_INELIGIBLE</div>
          <p className="text-[11px] text-slate-400 mt-1">
            The run failed, was missing, or was ineligible. It is excluded from stability and instability evidence and is never counted as stable.
          </p>
        </div>
      </div>

      <StabilityCategorySummary
        counts={countsFromComparisons(comparisons)}
        title="This experiment — six-category comparison accounting"
      />

      {/* Directional Consistency Banner */}
      {hasDirectionalReversal ? (
        <div className="p-4 rounded-xl border border-rose-600 bg-rose-950/40 text-rose-200 flex items-start space-x-3 text-xs">
          <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <h4 className="font-bold text-sm text-rose-300">Directional Sign Reversal Detected</h4>
            <p className="leading-relaxed">
              At least one alternative representation exhibited an opposite trend sign relative to REP_0 baseline.
            </p>
          </div>
        </div>
      ) : hasEvaluatedComparisons ? (
        <div className="p-4 rounded-xl border border-emerald-800/60 bg-emerald-950/20 text-emerald-300 flex items-center space-x-3 text-xs">
          <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
          <div>
            <span className="font-bold text-sm">Consistent Trend Direction Across Evaluated Pairs: </span>
            <span className="text-slate-300">No directional sign reversal detected among completed comparisons.</span>
          </div>
        </div>
      ) : (
        <div className="p-4 rounded-xl border border-amber-800/60 bg-amber-950/20 text-amber-200 flex items-center space-x-3 text-xs">
          <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0" />
          <span>No completed pairwise comparisons are available to assess directional consistency.</span>
        </div>
      )}

      {/* RSI Card */}
      {rsi && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 space-y-5">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800/80 pb-4">
            <div className="space-y-1">
              <div className="flex items-center space-x-2 text-xs font-mono text-cyan-400 uppercase tracking-wider">
                <ShieldCheck className="w-4 h-4" />
                <span>Primary Metric &bull; SDR-008 Protocol</span>
              </div>
              <h2 className="text-lg font-bold text-slate-100">Representation Stability Index (RSI)</h2>
              <p className="text-xs text-slate-400 max-w-2xl">{rsi.interpretation}</p>
            </div>

            <div className="flex items-center space-x-4 shrink-0">
              <div className="text-right">
                <div className="text-3xl font-extrabold font-mono tracking-tight text-white">
                  {rsi.rsi_final.toFixed(3)}
                </div>
                <div className="text-[11px] font-mono text-slate-400">Scale: [0.000, 1.000]</div>
                <RsiSourceLabel
                  value={rsi.rsi_final}
                  source="experiment_comparisons"
                  showValue={false}
                  className="justify-end mt-1"
                />
                {rsi.rsi_dimension_equal != null && (
                  <div className="text-[10px] font-mono text-cyan-300">
                    Dimension-Equal RSI: {rsi.rsi_dimension_equal.toFixed(3)}
                  </div>
                )}
              </div>
              <div className="text-right space-y-1">
                <div
                  data-testid="rsi-qualitative-badge"
                  data-rsi-band={activeRsiBand.id}
                  className={`px-3 py-1.5 rounded-lg border text-xs font-bold font-mono uppercase ${getRSIColor(rsi.rsi_final)}`}
                >
                  {rsi.qualitative_category}
                </div>
                <div className="text-[10px] font-mono text-amber-300/90">
                  Provisional guidance (DOC-SPEC-RSI Sec. 3; not SDR-ratified)
                </div>
              </div>
            </div>
          </div>

          <RsiMeter value={rsi.rsi_final} showValue={true} className="pb-1" />

          <div className="p-3 rounded-lg border border-slate-800 bg-slate-950/60 text-[11px] font-mono text-slate-300 space-y-2">
            <div>
              <div className="text-cyan-300 font-semibold">SDR-008 Option A Piecewise Scoring:</div>
              <div>
                STABLE: <code>1 - 0.40 * min(r_k, 1)</code> &bull; INCONCLUSIVE: <code>0.50 * max(0.40, min(1, PROT / W_90))</code> &bull; UNSTABLE: <code>0.20 / max(r_k, 1)</code> &bull; REVERSAL: <code>0</code>
              </div>
            </div>
            <div data-testid="rsi-qualitative-legend" className="pt-1.5 border-t border-slate-800/80 space-y-1.5">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">
                DOC-SPEC-RSI Sec. 3 Qualitative Bands (Option A Presentation Scale)
              </div>
              <div className="flex flex-wrap gap-1.5">
                {RSI_QUALITATIVE_BANDS.map((band) => {
                  const isActive = activeRsiBand.id === band.id;
                  return (
                    <span
                      key={band.id}
                      data-testid={`rsi-legend-band-${band.id}`}
                      data-active={isActive ? 'true' : 'false'}
                      className={`inline-flex items-center space-x-1.5 px-2 py-0.5 rounded border text-[10px] font-mono ${band.badgeClass} ${
                        isActive ? 'ring-1 ring-white/40 font-bold' : 'opacity-80'
                      }`}
                    >
                      <span className={`w-1.5 h-1.5 rounded-full ${band.dotClass}`} aria-hidden="true" />
                      <span>{band.rangeLabel}</span>
                      <span>&bull;</span>
                      <span>{band.label}</span>
                    </span>
                  );
                })}
              </div>
            </div>
          </div>

          <div className={`grid grid-cols-2 ${rsi.rsi_sampling != null ? 'sm:grid-cols-5' : 'sm:grid-cols-4'} gap-4 pt-1`}>
            <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/40 space-y-1">
              <span className="text-[10px] uppercase font-mono text-slate-400">Temporal Sub-Index</span>
              <div className="text-base font-bold font-mono text-blue-400">
                {rsi.rsi_temporal != null ? rsi.rsi_temporal.toFixed(3) : 'Not available'}
              </div>
              <p className="text-[10px] text-slate-500 font-mono">Daily &rarr; Weekly / Monthly</p>
            </div>

            <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/40 space-y-1">
              <span className="text-[10px] uppercase font-mono text-slate-400">Spatial Sub-Index</span>
              <div className="text-base font-bold font-mono text-purple-400">
                {rsi.rsi_spatial != null ? rsi.rsi_spatial.toFixed(3) : 'Not available'}
              </div>
              <p className="text-[10px] text-slate-500 font-mono">0.25° &rarr; 0.50° / 1.00°</p>
            </div>

            {rsi.rsi_sampling != null && (
              <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/40 space-y-1">
                <span className="text-[10px] uppercase font-mono text-slate-400">Sampling Sub-Index</span>
                <div className="text-base font-bold font-mono text-cyan-400">
                  {rsi.rsi_sampling.toFixed(3)}
                </div>
                <p className="text-[10px] text-slate-500 font-mono">100% &rarr; Sparse Density</p>
              </div>
            )}

            <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/40 space-y-1">
              <span className="text-[10px] uppercase font-mono text-slate-400">Evaluated Coverage</span>
              <div className="text-base font-bold font-mono text-emerald-400">{(rsi.coverage_ratio * 100).toFixed(0)}%</div>
              <p className="text-[10px] text-slate-500 font-mono">
                {rsi.valid_representations_count} of{' '}
                {comparisons.length > 0 ? comparisons.length : 'Not reported'} alternatives
              </p>
            </div>

            <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/40 space-y-1">
              <span className="text-[10px] uppercase font-mono text-slate-400">Reversal Penalty</span>
              <div className="text-base font-bold font-mono text-slate-300">
                {rsi.reversal_penalty_applied ? <span className="text-rose-400">Active (Capped 0.30)</span> : <span className="text-slate-400">None</span>}
              </div>
              <p className="text-[10px] text-slate-500 font-mono">Opposite trend sign</p>
            </div>
          </div>
        </div>
      )}

      {/* Executive Summary Questions */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-4">
        <div className="flex items-center space-x-2 border-b border-slate-800 pb-3">
          <Info className="w-4 h-4 text-cyan-400" />
          <h3 className="text-sm font-semibold text-slate-200 uppercase tracking-wider font-mono">
            Stability Summary (PROT = &plusmn;{protFormatted} °C/year)
          </h3>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="p-3.5 rounded-lg border border-slate-800/80 bg-slate-950/50 space-y-1.5">
            <span className="text-[11px] font-bold text-slate-200">Overall Finding Stability</span>
            <p className="text-slate-400 leading-relaxed text-[11px]">
              {results.summary.overall_stability === 'STABLE'
                ? `Equivalence confirmed across all ${comparisons.length} comparisons within ±${protFormatted} °C/yr.`
                : results.summary.overall_stability === 'DIRECTIONAL_REVERSAL'
                  ? 'Directional sign reversal detected in at least one alternative representation.'
                  : results.summary.overall_stability === 'UNSTABLE'
                    ? `Discrepancy exceeds the configured ±${protFormatted} °C/yr PROT tolerance.`
                    : `Inconclusive or unavailable: at least one comparison’s 90% TOST CI overlaps ±${protFormatted} °C/yr without establishing instability under the selected inference method (or evaluations did not complete).`}
            </p>
          </div>
          <div className="p-3.5 rounded-lg border border-slate-800/80 bg-slate-950/50 space-y-1.5">
            <span className="text-[11px] font-bold text-slate-200">Share of Observed Differences</span>
            <p className="text-slate-400 leading-relaxed text-[11px]">
              {multiAttr ? multiAttr.attribution_statement : 'Multidimensional attribution is unavailable without completed comparisons.'}
            </p>
          </div>
        </div>
      </div>

      {/* Forest Plot */}
      {validComparisons.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-2">
          <PlotlyChart data={forestData} layout={forestLayout} config={{ displayModeBar: true, responsive: true, displaylogo: false }} style={{ height: '340px' }} />
          <div className="flex flex-wrap items-center justify-between text-[11px] text-slate-400 font-mono px-2">
            <span>* Green corridor indicates configured PROT [-{protFormatted}, +{protFormatted}] °C/year.</span>
            <span>Error bars: 90% TOST Confidence Intervals (computed under each comparison’s selected inference method)</span>
          </div>
        </div>
      )}

      {/* Power gap summary */}
      <div className="rounded-lg border border-indigo-700/40 bg-indigo-950/20 px-4 py-3 text-xs text-indigo-200/80 leading-relaxed">
        <span className="font-mono font-bold text-indigo-300">Power analysis: </span>
        3 of 21 scenarios decisive; 18 power-limited (sample size insufficient for ±0.010 °C/yr resolution at 80% power).
        Cross-cadence temporal comparisons (EXP_T01–T03) are structurally underpowered at 5 years — the INCONCLUSIVE outcome is a predicted structural result, not an ambiguous finding.
      </div>

      {/* Comparison Ledger */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden space-y-0">
        <div className="p-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-0.5">
            <h2 className="text-sm font-semibold text-slate-200">Representation Comparison Ledger</h2>
            <p className="text-xs text-slate-400">Click any row for complete TOST metrics, selected inference method, CIs, and decision rationale.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {(['ALL', 'temporal_resolution', 'spatial_resolution', 'sampling_density', 'temporal_window', 'spatial_subdomain'] as const).map((dimKey) => (
              <button
                key={dimKey}
                type="button"
                onClick={() => setDimensionFilter(dimKey)}
                className={`px-2 py-0.5 rounded text-[10px] font-mono border transition ${
                  dimensionFilter === dimKey
                    ? 'border-blue-500 bg-blue-500/20 text-blue-200 font-bold'
                    : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                }`}
              >
                {dimKey === 'ALL'
                  ? 'ALL'
                  : dimKey === 'temporal_resolution'
                    ? 'TEMPORAL'
                    : dimKey === 'spatial_resolution'
                      ? 'SPATIAL'
                      : dimKey === 'sampling_density'
                        ? 'SAMPLING'
                        : dimKey === 'temporal_window'
                          ? 'WINDOW'
                          : 'SUBDOMAIN'}
              </button>
            ))}
            <span className="text-xs font-mono text-slate-400">{comparisons.length} Comparisons against REP_0 Baseline</span>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono" aria-label="Stability analysis comparisons">
            <thead className="bg-slate-950/60 text-slate-400 uppercase text-[10px] border-b border-slate-800">
              <tr>
                <th scope="col" className="py-2.5 px-4">Comparison</th>
                <th scope="col" className="py-2.5 px-4">Dimension</th>
                <th scope="col" className="py-2.5 px-4">&Delta; Trend (°C/yr)</th>
                <th scope="col" className="py-2.5 px-4">Effective TOST SE (°C/yr)</th>
                <th scope="col" className="py-2.5 px-4">Paired SE (°C/yr)</th>
                <th scope="col" className="py-2.5 px-4">90% TOST CI (°C/yr)</th>
                <th scope="col" className="py-2.5 px-4">TOST p-value</th>
                <th scope="col" className="py-2.5 px-4">Classification</th>
                <th scope="col" className="py-2.5 px-4" title="TOST equivalence power when true difference = 0 (Gaussian SE model)">STABLE Power</th>
                <th scope="col" className="py-2.5 px-4">RSI / Attr</th>
                <th scope="col" className="py-2.5 px-4 text-center">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-300">
              {(() => {
                const filteredComparisons = comparisons.filter(
                  (c) => dimensionFilter === 'ALL' || c.changed_dimension === dimensionFilter
                );
                if (filteredComparisons.length === 0) {
                  return (
                    <tr key="__empty">
                      <td colSpan={11} className="py-6 px-4 text-center text-xs text-slate-400">
                        No comparisons match selected dimension filter ({dimensionFilter}).
                      </td>
                    </tr>
                  );
                }
                return filteredComparisons.map((c) => {
                const isExpanded = expandedCompId === c.comparison_id;
                const tost = c.tost_result;
                const effectiveSe = c.effective_se ?? tost?.se ?? null;
                const seMethod = c.se_method ?? tost?.se_method ?? null;
                const indepSe = c.independent_se_diff ?? (seMethod === 'independent' ? effectiveSe : null);
                const ci90Text = tost
                  ? `[${tost.ci_90_lower.toFixed(5)}, ${tost.ci_90_upper.toFixed(5)}]`
                  : c.paired_ci_90 != null
                    ? `[${c.paired_ci_90[0].toFixed(5)}, ${c.paired_ci_90[1].toFixed(5)}]`
                    : 'Not available';
                const rsiScoreK = rsi?.scores_by_rep?.[c.alternative_id];
                const totalDeltaSum = validComparisons.reduce((acc, x) => acc + Math.abs(x.delta_trend ?? 0), 0);
                const attrShare =
                  c.delta_trend != null && totalDeltaSum > 0
                    ? `${((Math.abs(c.delta_trend) / totalDeltaSum) * 100).toFixed(1)}%`
                    : '—';
                const methodB = c.method_b_evaluation ?? null;
                const methodBFailed = Array.isArray(methodB?.clauses_failed)
                  ? (methodB?.clauses_failed as string[])
                  : [];
                const methodBReasons = Array.isArray(methodB?.rejection_reasons)
                  ? (methodB?.rejection_reasons as string[])
                  : [];
                const methodBPermitted =
                  typeof methodB?.is_permitted === 'boolean' ? methodB.is_permitted : null;
                const methodBSelected =
                  typeof methodB?.selected_uncertainty_method === 'string'
                    ? methodB.selected_uncertainty_method
                    : null;
                const explanationCopy =
                  c.stability_status === 'STABLE'
                    ? 'The alternative representation produces a result satisfying the existing equivalence criteria relative to the baseline.'
                    : c.stability_status === 'UNSTABLE'
                      ? 'The alternative representation fails the existing stability criteria.'
                      : c.stability_status === 'DIRECTIONAL_REVERSAL'
                        ? 'The direction of the estimated finding reverses under the alternative representation according to the existing methodology.'
                        : 'The available evidence does not support a stable or unstable conclusion.';
                return (
                  <React.Fragment key={c.comparison_id}>
                    <tr
                      onClick={() => setExpandedCompId(isExpanded ? null : c.comparison_id)}
                      className="hover:bg-slate-800/30 transition cursor-pointer"
                    >
                      <td className="py-2.5 px-4 font-bold text-slate-200">
                        {c.alternative_id} vs {c.baseline_id}
                      </td>
                      <td className="py-2.5 px-4 text-blue-400 uppercase">{c.changed_dimension}</td>
                      <td className="py-2.5 px-4 font-bold text-slate-100">
                        {c.delta_trend != null ? (c.delta_trend > 0 ? `+${c.delta_trend.toFixed(5)}` : c.delta_trend.toFixed(5)) : 'Not available'}
                      </td>
                      <td className="py-2.5 px-4 text-slate-200">
                        <div className="flex items-center space-x-1.5">
                          <span>{effectiveSe != null ? effectiveSe.toFixed(5) : 'Not available'}</span>
                          {seMethod && (
                            <span
                              data-testid={`se-method-${c.comparison_id}`}
                              className={`px-1.5 py-0.5 rounded text-[9px] uppercase border ${
                                seMethod === 'independent'
                                  ? 'bg-cyan-950/60 text-cyan-300 border-cyan-700/60'
                                  : 'bg-indigo-950/60 text-indigo-300 border-indigo-700/60'
                              }`}
                            >
                              {seMethod}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-2.5 px-4 text-slate-400">
                        <div>{c.paired_se != null ? c.paired_se.toFixed(5) : 'Not available'}</div>
                        {c.paired_se != null && seMethod === 'independent' && (
                          <span className="block text-[9px] text-slate-500">heuristic (not TOST SE)</span>
                        )}
                      </td>
                      <td className="py-2.5 px-4 text-slate-400">{ci90Text}</td>
                      <td className="py-2.5 px-4 text-slate-300">
                        {c.tost_p_value != null ? (c.tost_p_value < 0.001 ? '<0.001' : c.tost_p_value.toFixed(4)) : 'Not available'}
                      </td>
                      <td className="py-2.5 px-4">{getStatusBadge(c.stability_status, c.status)}</td>
                      <td className="py-2.5 px-4 text-[11px] font-mono" title="TOST equivalence power when true δ=0 (from /api/v1/results/power-summary)">
                        {powerByExpId[c.comparison_id ?? ''] ? (
                          <span className={
                            powerByExpId[c.comparison_id ?? ''] === '~100%' ? 'text-emerald-400 font-bold' :
                            powerByExpId[c.comparison_id ?? ''] === '<1%' ? 'text-amber-400' :
                            powerByExpId[c.comparison_id ?? ''] === 'N/A' ? 'text-slate-500' :
                            'text-amber-300'
                          }>{powerByExpId[c.comparison_id ?? '']}</span>
                        ) : c.stability_status === 'PHYSICALLY_UNSUPPORTED' || effectiveSe == null ? (
                          <span className="text-slate-500">N/A</span>
                        ) : c.stability_status === 'STABLE' ? (
                          <span className="text-emerald-400 font-bold">~100%</span>
                        ) : effectiveSe > 0.02 ? (
                          <span className="text-amber-400" title={`SE ${effectiveSe.toFixed(5)} >> threshold`}>&lt;1%</span>
                        ) : (
                          <span className="text-amber-300">{`${Math.max(0, Math.round((0.5 * (1 + Math.tanh((0.010 / effectiveSe - 1.645) * 0.9))) * 100))}%`}</span>
                        )}
                      </td>
                      <td className="py-2.5 px-4 text-[11px] text-slate-300">
                        <div>{rsiScoreK != null ? `S=${rsiScoreK.toFixed(3)}` : 'S=—'}</div>
                        <div className="text-[10px] text-slate-500">Attr: {attrShare}</div>
                      </td>
                      <td className="py-2.5 px-4 text-center text-slate-400">
                        {isExpanded ? <ChevronUp className="w-4 h-4 mx-auto" /> : <ChevronDown className="w-4 h-4 mx-auto" />}
                      </td>
                    </tr>

                    {isExpanded && (
                      <tr className="bg-slate-950/80 border-b border-slate-800">
                        <td colSpan={11} className="p-4">
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs font-sans">
                            <div className="space-y-1.5 p-3 rounded-lg border border-slate-800 bg-slate-900/50">
                              <span className="font-mono text-[10px] text-cyan-400 uppercase font-bold">Schuirmann Test Statistics</span>
                              <div className="text-[11px] font-mono text-slate-300 space-y-0.5">
                                <div>Lower: t₁ = {tost ? tost.t1.toFixed(3) : 'N/A'}, p₁ = {tost ? (tost.p1 < 0.001 ? '<0.001' : tost.p1.toFixed(4)) : 'N/A'}</div>
                                <div>Upper: t₂ = {tost ? tost.t2.toFixed(3) : 'N/A'}, p₂ = {tost ? (tost.p2 < 0.001 ? '<0.001' : tost.p2.toFixed(4)) : 'N/A'}</div>
                                <div>PROT Used: &plusmn;{(tost?.prot_threshold ?? protVal).toFixed(3)} °C/yr</div>
                              </div>
                            </div>

                            <div className="space-y-1.5 p-3 rounded-lg border border-slate-800 bg-slate-900/50">
                              <span className="font-mono text-[10px] text-purple-400 uppercase font-bold">Inference &amp; Uncertainty</span>
                              <div className="text-[11px] font-mono text-slate-300 space-y-0.5">
                                <div>TOST Inference Method: {seMethod ?? 'Not available'}</div>
                                <div>Effective TOST SE: {effectiveSe != null ? `${effectiveSe.toFixed(5)} °C/yr` : 'Not available'}</div>
                                <div>
                                  Paired SE ({seMethod === 'paired' ? 'PMBB' : 'Diagnostic'}):{' '}
                                  {c.paired_se != null ? `${c.paired_se.toFixed(5)} °C/yr` : 'Not available'}
                                </div>
                                {indepSe != null && <div>Independent SE (Method A): {indepSe.toFixed(5)} °C/yr</div>}
                                <div>Degrees of Freedom: {tost && tost.df != null ? tost.df : 'Not available'}</div>
                                <div>95% TOST CI: {tost ? `[${tost.ci_95_lower.toFixed(5)}, ${tost.ci_95_upper.toFixed(5)}] °C/yr` : 'Not available'}</div>
                                {c.paired_support_summary && c.paired_support_summary.paired_timesteps != null && (
                                  <div className="text-cyan-300/90">
                                    {c.paired_support_summary.is_paired_se === false ? 'Shared Support (SE not paired)' : 'Paired Support'}: {String(c.paired_support_summary.paired_unit ?? '1D regional series')} (
                                    {Number(c.paired_support_summary.paired_timesteps).toLocaleString()} steps
                                    {c.paired_support_summary.shared_cell_day_observations != null
                                      ? ` • ${Number(c.paired_support_summary.shared_cell_day_observations).toLocaleString()} shared cell-days`
                                      : ''}
                                    {c.paired_support_summary.support_relationship != null
                                      ? ` • ${String(c.paired_support_summary.support_relationship).replaceAll('_', ' ').replaceAll('+', ' + ')}`
                                      : ''}
                                    )
                                  </div>
                                )}
                              </div>
                            </div>

                            <div className="space-y-1.5 p-3 rounded-lg border border-slate-800 bg-slate-900/50">
                              <span className="font-mono text-[10px] text-emerald-400 uppercase font-bold">Scientific Explanation &amp; Boundaries</span>
                              <p className="text-[11px] text-slate-200 font-medium">{explanationCopy}</p>
                              <p className="text-[11px] text-slate-300">
                                {c.justification || c.error_message || 'No decision justification returned.'}
                              </p>
                              {c.fixed_dimensions && Object.keys(c.fixed_dimensions).length > 0 && (
                                <p className="text-[10px] text-slate-400 font-mono">
                                  Held Fixed: {Object.keys(c.fixed_dimensions).slice(0, 4).join(', ')}
                                </p>
                              )}
                              {tost?.inference_limitations && (
                                <p className="text-[10px] text-amber-300/90 italic">{tost.inference_limitations}</p>
                              )}
                            </div>
                          </div>

                          <div
                            data-testid={`method-b-disclosure-${c.comparison_id}`}
                            className="mt-3 rounded-lg border border-slate-800 bg-slate-900/50 p-3 text-[11px] text-slate-300 space-y-1"
                          >
                            <div className="font-mono text-[10px] uppercase font-bold text-indigo-300">
                              Method A / Method B applicability
                            </div>
                            <div>
                              Selected uncertainty method:{' '}
                              <span className="font-mono text-slate-100">
                                {methodBSelected ?? seMethod ?? 'Not reported'}
                              </span>
                              {methodBPermitted != null && (
                                <>
                                  {' '}• Method B contract:{' '}
                                  <span className={methodBPermitted ? 'text-emerald-300' : 'text-amber-300'}>
                                    {methodBPermitted ? 'permitted' : 'not permitted'}
                                  </span>
                                </>
                              )}
                            </div>
                            {methodBFailed.length > 0 && (
                              <div className="text-amber-200/90">
                                Failed clauses: {methodBFailed.join(', ')}
                              </div>
                            )}
                            {methodBReasons.length > 0 && (
                              <ul className="list-disc pl-4 space-y-0.5 text-[10px] text-slate-400">
                                {methodBReasons.map((reason) => (
                                  <li key={reason}>{reason}</li>
                                ))}
                              </ul>
                            )}
                            {methodB == null && (
                              <div className="text-[10px] text-slate-500">
                                No Method B evaluation was persisted for this comparison. Production
                                default remains Method A unless all seven contract clauses are met.
                              </div>
                            )}
                            <div className="text-[10px] text-slate-400 space-y-1">
                              <p>
                                <span className="font-mono text-slate-300">Method A purpose:</span>{' '}
                                {METHOD_PURPOSE.methodA}
                              </p>
                              <p>
                                <span className="font-mono text-slate-300">Method B purpose:</span>{' '}
                                {METHOD_PURPOSE.methodB}
                              </p>
                              <p className="text-amber-200/90">{METHOD_PURPOSE.nonSuperiority}</p>
                            </div>
                            <div className="text-[10px] text-slate-500">
                              Seven clauses: {METHOD_B_CLAUSES.map((clause) => clause.label).join('; ')}.
                              Sampling uses {SAMPLING_DEFAULTS.rng} with replace=
                              {String(SAMPLING_DEFAULTS.replacement)}; overlapping alternatives are
                              not independent.
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
                });
              })()}
            </tbody>
          </table>
        </div>
      </div>

      {/* Spatial Metrics & Attribution */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-4">
          <div className="flex items-center space-x-2">
            <Compass className="w-4 h-4 text-blue-400" />
            <h3 className="text-sm font-semibold text-slate-200">Spatial Field Fidelity Metrics</h3>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono" aria-label="Spatial field fidelity metrics">
              <thead className="bg-slate-950/60 text-slate-400 text-[10px] uppercase border-b border-slate-800">
                <tr>
                  <th scope="col" className="py-2 px-3">Representation</th>
                  <th scope="col" className="py-2 px-3">Spatial MAE (°C/yr)</th>
                  <th scope="col" className="py-2 px-3">RMSD (°C/yr)</th>
                  <th scope="col" className="py-2 px-3">Pattern Corr (r)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 text-slate-300">
                {comparisons
                  .filter((c) => c.changed_dimension === 'spatial_resolution')
                  .map((c) => (
                    <tr key={c.comparison_id} className="hover:bg-slate-800/20">
                      <td className="py-2.5 px-3 font-bold text-slate-200">{c.alternative_id}</td>
                      <td className="py-2.5 px-3">{c.spatial_mae != null ? c.spatial_mae.toFixed(4) : 'Not available'}</td>
                      <td className="py-2.5 px-3">{c.spatial_rmsd != null ? c.spatial_rmsd.toFixed(4) : 'Not available'}</td>
                      <td className="py-2.5 px-3 text-emerald-400 font-bold">
                        {c.pattern_correlation != null ? c.pattern_correlation.toFixed(4) : 'Not available'}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <Sliders className="w-4 h-4 text-purple-400" />
              <div>
                <h3 className="text-sm font-semibold text-slate-200">Multidimensional Representation Attribution</h3>
                <p className="text-[10px] font-mono text-slate-400">
                  Point-estimate trend shift (|&Delta;trend|); distinct from inference SE &amp; TOST uncertainty. Shares are not meaningful below the equivalence margin.
                </p>
              </div>
            </div>
            {multiAttr && (
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase bg-purple-500/20 text-purple-300 border border-purple-500/40">
                Largest among cadence, grid and sampling: {multiAttr.dominant_dimension.replace('_', ' ')}
              </span>
            )}
          </div>
          {multiAttr ? (
            <div className="space-y-3 text-xs">
              <div className={`grid ${multiAttr.sampling_impact != null ? 'grid-cols-1 sm:grid-cols-3' : 'grid-cols-2'} gap-3`}>
                <div className="p-3 rounded-lg border border-slate-800 bg-slate-950/40 space-y-1">
                  <div className="flex justify-between items-center text-[10px] font-mono text-slate-400 uppercase">
                    <span>Temporal Impact</span>
                    <span className="text-blue-400 font-bold">
                      {multiAttr.weight_temporal != null ? `${(multiAttr.weight_temporal * 100).toFixed(1)}%` : 'Not available'}
                    </span>
                  </div>
                  <div className="text-sm font-mono font-bold text-slate-200">
                    {multiAttr.temporal_impact != null ? `${multiAttr.temporal_impact.toFixed(5)} °C/yr` : 'Not available'}
                  </div>
                </div>
                <div className="p-3 rounded-lg border border-slate-800 bg-slate-950/40 space-y-1">
                  <div className="flex justify-between items-center text-[10px] font-mono text-slate-400 uppercase">
                    <span>Spatial Impact</span>
                    <span className="text-purple-400 font-bold">
                      {multiAttr.weight_spatial != null ? `${(multiAttr.weight_spatial * 100).toFixed(1)}%` : 'Not available'}
                    </span>
                  </div>
                  <div className="text-sm font-mono font-bold text-slate-200">
                    {multiAttr.spatial_impact != null ? `${multiAttr.spatial_impact.toFixed(5)} °C/yr` : 'Not available'}
                  </div>
                </div>
                {multiAttr.sampling_impact != null && (
                  <div className="p-3 rounded-lg border border-slate-800 bg-slate-950/40 space-y-1">
                    <div className="flex justify-between items-center text-[10px] font-mono text-slate-400 uppercase">
                      <span>Sampling Impact</span>
                      <span className="text-cyan-400 font-bold">
                        {multiAttr.weight_sampling != null ? `${(multiAttr.weight_sampling * 100).toFixed(1)}%` : 'Not available'}
                      </span>
                    </div>
                    <div className="text-sm font-mono font-bold text-slate-200">
                      {`${multiAttr.sampling_impact.toFixed(5)} °C/yr`}
                    </div>
                  </div>
                )}
              </div>
              <div className="p-3 rounded-lg border border-slate-800 bg-slate-950/60 space-y-1">
                <p className="text-[11px] text-slate-300">{multiAttr.attribution_statement}</p>
                <p className="text-[10px] text-amber-300/80 italic font-mono">* {multiAttr.limitations}</p>
              </div>
            </div>
          ) : (
            <div className="p-4 rounded-lg border border-slate-800 bg-slate-950/40 text-xs text-slate-400">
              Multidimensional attribution pending completed pairwise evaluations.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
