import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Scale,
  ArrowRight,
  ChevronDown,
  ChevronUp,
  RefreshCw,
  AlertTriangle,
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ExperimentSummary,
  type ReportPreview,
  type RepresentationCapabilities,
} from '../api/client';
import { RsiSourceLabel } from '../components/RsiSourceLabel';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import { getRSITextColor } from '../utils/rsiPresentation';
import { formatPValue } from '../utils/formatters';
import { useQueryScope } from '../api/queryScope';
import type { ActiveTab } from '../components/Navigation';

/** Shape of a row in section_6_representation_configurations from the JSON report. */
interface RepConfigRow {
  rep_id?: string;
  name?: string;
  cadence?: string;
  resolution_deg?: number | null;
  sampling?: string;
  trend?: number | null;
  hac_se?: number | null;
  n_obs?: number | null;
  n_observations?: number | null;
  delta_trend?: number | null;
}

/** Shape of a row in section_7 comparisons from the JSON report. */
interface ComparisonRow {
  rep_id?: string;
  name?: string;
  trend?: number | null;
  hac_se?: number | null;
  n_obs?: number | null;
  delta_trend?: number | null;
  stability_status?: string;
  se_method?: string;
  dimension?: string;
  role?: string;
}

/** Shape of a TOST comparison entry from the JSON report. */
interface TostCompRow {
  comparison_id?: string;
  status?: string;
  effective_se?: number | null;
  ci_90_lower?: number | null;
  ci_90_upper?: number | null;
  se_method?: string;
}

interface InterpretationViewProps {
  experimentId: string | null;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string) => void;
  onNavigate: (tab: ActiveTab) => void;
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

export const InterpretationView: React.FC<InterpretationViewProps> = ({
  experimentId,
  recentExperiments,
  onSelectExperiment,
  onNavigate,
  capabilities = null,
  capabilitiesLoading = false,
  capabilitiesError = null,
}) => {
  const [expandedCard, setExpandedCard] = useState<string | null>(null);
  const queryScope = useQueryScope();

  const { data: report, isLoading, error, refetch } = useQuery<ReportPreview>({
    queryKey: ['experimentReport', experimentId, queryScope],
    queryFn: () => api.getExperimentReportPreview(experimentId!),
    enabled: Boolean(experimentId),
  });

  const toggleExpand = (cardId: string) => {
    setExpandedCard((curr) => (curr === cardId ? null : cardId));
  };

  if (!experimentId) {
    return (
      <div className="max-w-4xl mx-auto py-8 px-4 space-y-6">
        <ScientificScopeDisclosure
          capabilities={capabilities}
          capabilitiesLoading={capabilitiesLoading}
          capabilitiesError={capabilitiesError}
          context="interpretation"
          variant="compact"
        />
        <div className="py-4 text-center space-y-4">
          <Scale className="w-12 h-12 text-slate-600 mx-auto" />
          <h2 className="text-lg font-semibold text-slate-200">No Experiment Selected</h2>
          <p className="text-xs text-slate-400">Select an experiment to inspect the in-depth researcher interpretation.</p>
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
          context="interpretation"
          variant="compact"
        />
        <div className="flex flex-col items-center justify-center min-h-[300px] space-y-3">
          <RefreshCw className="w-7 h-7 text-blue-400 animate-spin" />
          <p className="text-xs font-mono text-slate-400">Loading researcher interpretation synthesis...</p>
        </div>
      </div>
    );
  }

  if (error || !report) {
    return (
      <div role="alert" className="max-w-4xl mx-auto py-8 px-4 text-center space-y-3">
        <AlertTriangle className="w-8 h-8 text-rose-400 mx-auto" />
        <h2 className="text-base font-semibold text-rose-200">Failed Loading Interpretation</h2>
        <p className="text-xs text-slate-400 font-mono">{extractFastApiErrorMessage(error)}</p>
        <button
          type="button"
          onClick={() => void refetch()}
          className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700 text-xs font-mono text-rose-100"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Retry Interpretation</span>
        </button>
      </div>
    );
  }

  const jsonRep = (report.json_report || {}) as Record<string, any>;
  const sec1 = jsonRep.section_1_project_and_research_question || {};
  const sec2 = jsonRep.section_2_study_region_and_period || {};
  const sec3 = jsonRep.section_3_noaa_dataset_provenance || {};
  const sec4 = jsonRep.section_4_dataset_coverage_and_quality || {};
  const sec5 = jsonRep.section_5_baseline_scientific_result || {};
  const sec6 = Array.isArray(jsonRep.section_6_representation_configurations)
    ? jsonRep.section_6_representation_configurations
    : [];
  const sec7 = jsonRep.section_7_stability_results || {};
  const sec8 = jsonRep.section_8_rsi_and_attribution || {};
  const sec9 = jsonRep.section_9_argo_ingestion_and_vertical_profile || {};
  const sec10 = jsonRep.section_10_noaa_argo_descriptive_diagnostic || {};
  const sec11 = jsonRep.section_11_rama_evidence_and_limitations || {};
  const sec12 = jsonRep.section_12_boboa_evidence_and_limitations || {};
  const sec16 = jsonRep.section_16_replay_verification_status || {};
  const sec17 = Array.isArray(jsonRep.section_17_scientific_limitations) ? jsonRep.section_17_scientific_limitations : [];
  const isSynthetic = report.execution_mode === 'synthetic';

  const compRows: ComparisonRow[] = Array.isArray(sec7?.comparisons) ? sec7.comparisons : [];
  const compById: Record<string, ComparisonRow> = {};
  for (const row of compRows) {
    if (row?.rep_id) compById[row.rep_id] = row;
  }

  const mergedReps =
    sec6.length > 0
      ? sec6.map((cfg: RepConfigRow) => {
          const c: ComparisonRow = compById[cfg.rep_id ?? ''] ?? {};
          return {
            rep_id: cfg.rep_id,
            label:
              cfg.cadence
                ? `${cfg.cadence}${cfg.resolution_deg != null ? ` · ${Number(cfg.resolution_deg).toFixed(2)}°` : ''}`
                : cfg.name ?? c.name ?? cfg.rep_id,
            n_observations: cfg.n_obs ?? cfg.n_observations ?? c.n_obs ?? null,
            trend: cfg.trend ?? c.trend ?? null,
            hac_se: cfg.hac_se ?? c.hac_se ?? null,
            delta_trend:
              cfg.rep_id === 'REP_0'
                ? 0
                : (c.delta_trend ??
                    (cfg.trend != null && sec5?.trend != null ? Number(cfg.trend) - Number(sec5.trend) : null)),
          };
        })
      : compRows.map((c: ComparisonRow) => ({
          rep_id: c.rep_id,
          label: c.name ?? c.rep_id,
          n_observations: c.n_obs ?? null,
          trend: c.trend ?? null,
          hac_se: c.hac_se ?? null,
          delta_trend: c.rep_id === 'REP_0' ? 0 : (c.delta_trend ?? null),
        }));

  const tostComps: TostCompRow[] = Array.isArray(sec7?.tost_evaluations?.comparisons)
    ? sec7.tost_evaluations.comparisons
    : [];
  const protVal: number | null =
    typeof sec7?.tost_evaluations?.prot_threshold === 'number' ? sec7.tost_evaluations.prot_threshold : null;
  const protStr = protVal != null ? `±${protVal.toFixed(3)} °C/yr` : 'Not available';

  const baselineTrendNum: number | null = typeof sec5?.trend === 'number' ? sec5.trend : null;
  const baselineHacSeNum: number | null = typeof sec5?.hac_se === 'number' ? sec5.hac_se : null;
  const baselinePValNum: number | null = typeof sec5?.p_value === 'number' ? sec5.p_value : null;
  const baselineTStatNum: number | null = typeof sec5?.t_stat === 'number' ? sec5.t_stat : null;

  const baselineTrendStr =
    baselineTrendNum != null
      ? `${baselineTrendNum >= 0 ? '+' : ''}${baselineTrendNum.toFixed(5)} °C/yr`
      : 'Not available';
  const baselineHacSeStr = baselineHacSeNum != null ? baselineHacSeNum.toFixed(5) : 'Not available';

  const validTrends = mergedReps.map((r) => r.trend).filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  const minTrendVal = validTrends.length > 0 ? Math.min(...validTrends) : null;
  const maxTrendVal = validTrends.length > 0 ? Math.max(...validTrends) : null;
  const nonZeroDeltas = mergedReps
    .filter((r) => r.rep_id !== 'REP_0' && typeof r.delta_trend === 'number' && Number.isFinite(r.delta_trend))
    .map((r) => Math.abs(r.delta_trend as number));
  const maxAbsDelta = nonZeroDeltas.length > 0 ? Math.max(...nonZeroDeltas) : null;
  const pctShiftStr =
    maxAbsDelta != null && baselineTrendNum != null && Math.abs(baselineTrendNum) > 0
      ? `${((maxAbsDelta / Math.abs(baselineTrendNum)) * 100).toFixed(2)}% max shift vs REP_0`
      : 'Relative shift not available';

  const spatialCompRows = compRows.filter((c) => String(c.dimension || '').toLowerCase() === 'spatial' || c.rep_id === 'REP_3' || c.rep_id === 'REP_4');
  const spatialStableCnt = spatialCompRows.filter((c) => c.stability_status === 'STABLE').length;
  const temporalCompRows = compRows.filter((c) => String(c.dimension || '').toLowerCase() === 'temporal' || c.rep_id === 'REP_1' || c.rep_id === 'REP_2');
  const temporalStatusSet = Array.from(new Set(temporalCompRows.map((c) => c.stability_status).filter(Boolean)));

  const spatialTostRows = tostComps.filter((c) => c.se_method === 'paired' && (c.comparison_id?.includes('REP_3') || c.comparison_id?.includes('REP_4')));
  const temporalTostRows = tostComps.filter((c) => c.se_method === 'independent' || c.comparison_id?.includes('REP_1') || c.comparison_id?.includes('REP_2'));

  const attr = sec8?.attribution || {};
  const dominantDimStr = attr?.dominant_dimension || 'Not available';
  const wTempPct =
    attr?.weight_temporal != null
      ? Number(attr.weight_temporal) * 100
      : (attr?.weight_temporal_pct != null ? Number(attr.weight_temporal_pct) : null);
  const wSpatPct =
    attr?.weight_spatial != null
      ? Number(attr.weight_spatial) * 100
      : (attr?.weight_spatial_pct != null ? Number(attr.weight_spatial_pct) : null);
  const wSampPct =
    attr?.weight_sampling != null
      ? Number(attr.weight_sampling) * 100
      : (attr?.weight_sampling_pct != null ? Number(attr.weight_sampling_pct) : null);
  const rsiCatStr = sec8?.rsi_qualitative || 'Not available';

  let durationYears: number | null = null;
  if (typeof sec2?.period === 'string' && sec2.period.includes(' to ')) {
    const [d0, d1] = sec2.period.split(' to ').map((s: string) => s.trim());
    const t0 = Date.parse(d0);
    const t1 = Date.parse(d1);
    if (Number.isFinite(t0) && Number.isFinite(t1) && t1 > t0) {
      durationYears = (t1 - t0) / (365.25 * 24 * 3600 * 1000);
    }
  }
  const cumWarmingStr =
    baselineTrendNum != null && durationYears != null
      ? `${baselineTrendNum * durationYears >= 0 ? '+' : ''}${(baselineTrendNum * durationYears).toFixed(3)} °C`
      : 'Not available';

  const bboxText =
    sec2?.bounding_box && typeof sec2.bounding_box === 'object' && sec2.bounding_box.lat_min != null
      ? `${sec2.bounding_box.lat_min}°N–${sec2.bounding_box.lat_max}°N, ${sec2.bounding_box.lon_min}°E–${sec2.bounding_box.lon_max}°E`
      : 'Not available';

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      {/* Header and Controls */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-purple-400">
            <Scale className="w-4 h-4" />
            <span>IN-DEPTH RESEARCHER INTERPRETATION</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
            Scientific Interpretation: {report.experiment_name || experimentId}
          </h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Structured synthesis across Sections A through H grounded dynamically in persisted experiment and catalog records.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full">
          {recentExperiments.length > 1 && (
            <select
              value={experimentId}
              onChange={(e) => onSelectExperiment(e.target.value)}
              aria-label="Select interpretation experiment"
              className="min-w-0 max-w-full w-full sm:w-auto px-3 py-1.5 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200"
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

          <button
            type="button"
            onClick={() => onNavigate('reports')}
            className="inline-flex w-full sm:w-auto items-center justify-center space-x-1.5 px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-xs font-mono text-white transition"
          >
            <span>View Publication Report</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <ScientificScopeDisclosure
        capabilities={capabilities}
        capabilitiesLoading={capabilitiesLoading}
        capabilitiesError={capabilitiesError}
        context="interpretation"
        variant="compact"
      />

      {isSynthetic && (
        <div className="p-3.5 rounded-xl border border-amber-700/60 bg-amber-950/30 text-amber-200 text-xs font-mono flex items-center space-x-2">
          <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
          <span>Note: Currently viewing synthetic benchmark run. Select an empirical NOAA run for observational evidence.</span>
        </div>
      )}

      {/* Synthesis Badges Banner */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 font-mono text-xs">
        <div className="p-3 rounded-lg bg-slate-900/60 border border-slate-800">
          <div className="text-slate-400 text-[10px]">BASELINE FINDING</div>
          <div className="text-sm font-bold text-blue-300 mt-0.5">{baselineTrendStr}</div>
          <div className="text-[10px] text-slate-500">
            SE {baselineHacSeStr} (HAC{baselinePValNum != null ? `, ${formatPValue(baselinePValNum)}` : ''})
          </div>
        </div>

        <div className="p-3 rounded-lg bg-slate-900/60 border border-slate-800">
          <div className="text-slate-400 text-[10px]">MAX |&Delta;TREND|</div>
          <div className="text-sm font-bold text-emerald-300 mt-0.5">
            {maxAbsDelta != null ? `${maxAbsDelta.toFixed(5)} °C/yr` : 'Not available'}
          </div>
          <div className="text-[10px] text-slate-500">{pctShiftStr}</div>
        </div>

        <div className="p-3 rounded-lg bg-slate-900/60 border border-slate-800">
          <div className="text-slate-400 text-[10px]">SPATIAL STABILITY</div>
          <div className="text-sm font-bold text-emerald-400 mt-0.5">
            {spatialCompRows.length > 0 ? `${spatialStableCnt}/${spatialCompRows.length} STABLE` : 'Not available'}
          </div>
          <div className="text-[10px] text-slate-500">Paired Moving Block Bootstrap</div>
        </div>

        <div className="p-3 rounded-lg bg-slate-900/60 border border-slate-800">
          <div className="text-slate-400 text-[10px]">TEMPORAL STABILITY</div>
          <div className="text-sm font-bold text-amber-300 mt-0.5">
            {temporalStatusSet.length > 0 ? temporalStatusSet.join(' / ') : 'Not available'}
          </div>
          <div className="text-[10px] text-slate-500">Method A independent SE</div>
        </div>

        <div className="p-3 rounded-lg bg-slate-900/60 border border-slate-800">
          <div className="text-slate-400 text-[10px]">SHARE OF OBSERVED DIFFERENCES</div>
          <div className="text-sm font-bold text-purple-300 mt-0.5">
            {wTempPct != null ? `Temporal ${wTempPct.toFixed(1)}%` : dominantDimStr}
          </div>
          <div className="text-[10px] text-slate-500">
            {[
              wSpatPct != null ? `Spatial ${wSpatPct.toFixed(1)}%` : null,
              wSampPct != null && wSampPct > 0 ? `Sampling ${wSampPct.toFixed(1)}%` : null,
            ]
              .filter(Boolean)
              .join(' • ') || 'Spatial share unavailable'}
          </div>
        </div>

        <div className="p-3 rounded-lg bg-slate-900/60 border border-slate-800">
          <div className="text-slate-400 text-[10px]">REVERSALS / TOST</div>
          <div className="text-sm font-bold text-slate-100 mt-0.5">
            {sec7?.directional_reversals_count != null ? `${sec7.directional_reversals_count} Reversals` : 'Not available'}
          </div>
          <div className="text-[10px] text-amber-400">Cross-Sensor UNSUPPORTED</div>
        </div>
      </div>

      {/* 8 Structured Cards (A through H) */}
      <div className="space-y-4">
        {/* CARD A: FINDING */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <span className="w-6 h-6 rounded-full bg-blue-500/20 text-blue-400 flex items-center justify-center font-bold text-xs">
                A
              </span>
              <h2 className="text-sm font-semibold text-slate-100">
                Observational Scientific Finding Formulation
              </h2>
            </div>
            <button
              onClick={() => toggleExpand('cardA')}
              className="text-xs font-mono text-slate-400 hover:text-slate-200 flex items-center space-x-1"
            >
              <span>{expandedCard === 'cardA' ? 'Show Less' : 'Details'}</span>
              {expandedCard === 'cardA' ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>
          <p className="text-xs text-slate-300 leading-relaxed">
            In {sec2?.region_name || 'the target ocean domain'} ({bboxText}), baseline representation <code className="font-mono">REP_0</code> estimates a linear SST trend of{' '}
            <strong className="text-blue-300">{baselineTrendStr}</strong> (Newey-West HAC SE {baselineHacSeStr} &deg;C/yr
            {baselinePValNum != null ? `, ${formatPValue(baselinePValNum)}` : ''}) over{' '}
            {sec2?.period || 'the configured study period'} (net linear span shift: <strong className="text-slate-100">{cumWarmingStr}</strong>; dataset: {sec3?.dataset_name || 'NOAA OISST v2.1'}).
          </p>
          {expandedCard === 'cardA' && (
            <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800 text-xs font-mono space-y-1.5 text-slate-300 mt-2">
              <div>Research Question: {sec1?.research_question || 'Representation-Aware Stability Analysis'}</div>
              <div>
                Domain Mask: {sec2?.region_name || 'Domain'} ({bboxText};{' '}
                {sec2?.valid_ocean_cells != null && sec2?.total_grid_cells != null
                  ? `${sec2.valid_ocean_cells} ocean / ${sec2.total_grid_cells} total cells (${sec2.land_cells_excluded ?? 0} land excluded)`
                  : 'Mask cell counts not available'})
              </div>
              <div>
                Temporal Coverage:{' '}
                {sec4?.available_observations != null || sec4?.expected_daily_files != null
                  ? `${sec4?.verified_cache_files ?? sec4?.available_observations ?? 'N/A'} / ${sec4?.expected_daily_files ?? 'N/A'} days (${sec4?.temporal_completeness_pct ?? 'N/A'}%, ${sec4?.missing_files ?? 'N/A'} missing)`
                  : 'Coverage telemetry not available'}
              </div>
              <div>HAC Variance Estimator: Bartlett kernel with a rule-based bandwidth (8 days for the five-year daily record)</div>
              <div>HAC bandwidth sensitivity — Model A (annual-only) vs Model B (annual + semiannual):</div>
              <div className="mt-1 text-[10px] font-mono grid grid-cols-5 gap-x-3 gap-y-0.5 bg-slate-800/50 rounded p-2">
                <span className="text-slate-400">m (lags)</span>
                <span className="text-rose-300">Model A SE</span>
                <span className="text-rose-300">Model A p</span>
                <span className="text-emerald-300">Model B SE</span>
                <span className="text-emerald-300">Model B p</span>
                <span>8</span><span>0.02540</span><span className="font-bold">0.0015 ✓</span><span>0.01314</span><span className="font-bold">1.3×10⁻⁵ ✓</span>
                <span>30</span><span>0.04351</span><span className="text-amber-400">0.0637 ✗</span><span>0.02036</span><span className="font-bold">0.00482 ✓</span>
                <span>60</span><span>0.05207</span><span className="text-amber-400">0.121 ✗</span><span>0.02354</span><span className="font-bold">0.01472 ✓</span>
                <span>90</span><span>0.05098</span><span className="text-amber-400">0.113 ✗</span><span>0.02556</span><span className="font-bold">0.02468 ✓</span>
              </div>
              <div className="mt-1 text-[10px] text-slate-400">Model B R² = 0.818 (vs 0.441 for Model A). Source: docs/evidence/trend_robustness/results.json.</div>
              <div>
                Statistical Significance:{' '}
                {baselineTStatNum != null && baselinePValNum != null
                  ? `t-stat = ${baselineTStatNum.toFixed(4)}, p-value = ${baselinePValNum.toFixed(6)}`
                  : (baselinePValNum != null ? `p-value = ${baselinePValNum.toFixed(6)}` : 't-stat / p-value not available')}
              </div>
            </div>
          )}
        </div>

        {/* CARD B: REPRESENTATION SENSITIVITY */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <span className="w-6 h-6 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center font-bold text-xs">
                B
              </span>
              <h2 className="text-sm font-semibold text-slate-100">
                Representation Sensitivity Across Alternative Representations
              </h2>
            </div>
            <button
              onClick={() => toggleExpand('cardB')}
              className="text-xs font-mono text-slate-400 hover:text-slate-200 flex items-center space-x-1"
            >
              <span>{expandedCard === 'cardB' ? 'Show Less' : 'Details'}</span>
              {expandedCard === 'cardB' ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>
          <p className="text-xs text-slate-300 leading-relaxed">
            {minTrendVal != null && maxTrendVal != null ? (
              <>
                Across evaluated representations, estimated slopes span{' '}
                <strong className="text-emerald-300">
                  {minTrendVal >= 0 ? '+' : ''}
                  {minTrendVal.toFixed(5)} to {maxTrendVal >= 0 ? '+' : ''}
                  {maxTrendVal.toFixed(5)} &deg;C/yr
                </strong>{' '}
                (maximum |&Delta;trend| ={' '}
                {maxAbsDelta != null ? `${maxAbsDelta.toFixed(5)} °C/yr` : 'Not available'}; {pctShiftStr}).
              </>
            ) : (
              'Cross-representation trend envelope is not available for the current experiment record.'
            )}
          </p>

          <div className="overflow-x-auto">
            <table className="w-full text-[11px] font-mono border-collapse text-slate-300">
              <thead>
                <tr className="border-b border-slate-800 text-slate-500 text-left">
                  <th className="py-1 px-2">REP</th>
                  <th className="py-1 px-2">CONFIGURATION</th>
                  <th className="py-1 px-2">OBSERVATIONS</th>
                  <th className="py-1 px-2">TREND (°C/YR)</th>
                  <th className="py-1 px-2">HAC SE</th>
                  <th className="py-1 px-2">SHIFT (&Delta;TREND)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {mergedReps.length > 0 ? (
                  mergedReps.map((r) => (
                    <tr key={r.rep_id}>
                      <td className="py-1.5 px-2 font-bold text-blue-400">{r.rep_id}</td>
                      <td className="py-1.5 px-2">{r.label}</td>
                      <td className="py-1.5 px-2">{r.n_observations ?? 'Not available'}</td>
                      <td className="py-1.5 px-2 text-slate-100 font-bold">
                        {typeof r.trend === 'number' ? `${r.trend >= 0 ? '+' : ''}${r.trend.toFixed(5)}` : 'Not available'}
                      </td>
                      <td className="py-1.5 px-2">{typeof r.hac_se === 'number' ? r.hac_se.toFixed(5) : 'Not available'}</td>
                      <td className="py-1.5 px-2 text-emerald-300">
                        {r.rep_id === 'REP_0'
                          ? '0.00000 (Ref)'
                          : (typeof r.delta_trend === 'number'
                              ? `${r.delta_trend >= 0 ? '+' : ''}${r.delta_trend.toFixed(5)}`
                              : 'Not available')}
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={6} className="py-3 px-2 text-center text-slate-500">
                      Persisted representation comparison rows not available for this report payload.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          {expandedCard === 'cardB' && (
            <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800 text-xs font-mono text-slate-300">
              Temporal aggregation follows SDR-003 calendar resampling (Weekly W-MON, Monthly MS) with &ge;50% temporal completeness gating and strict non-imputation of missing SST pixels.
            </div>
          )}
        </div>

        {/* CARD C: STABILITY ASSESSMENT */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <span className="w-6 h-6 rounded-full bg-amber-500/20 text-amber-400 flex items-center justify-center font-bold text-xs">
                C
              </span>
              <h2 className="text-sm font-semibold text-slate-100">
                Stability Assessment (TOST Equivalence &amp; Boundary Conditions)
              </h2>
            </div>
            <button
              onClick={() => toggleExpand('cardC')}
              className="text-xs font-mono text-slate-400 hover:text-slate-200 flex items-center space-x-1"
            >
              <span>{expandedCard === 'cardC' ? 'Show Less' : 'Details'}</span>
              {expandedCard === 'cardC' ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>
          <p className="text-xs text-slate-300 leading-relaxed">
            When formal Two One-Sided Tests (TOST) equivalence testing is evaluated against <strong className="text-slate-100">PROT = {protStr}</strong> (90% CI), same-cadence and cross-cadence comparisons use different uncertainty estimates:
          </p>
          <ul className="list-disc pl-5 text-xs text-slate-300 space-y-1.5">
            <li>
              <strong className="text-emerald-400">Same-Cadence / Spatial Comparisons ({spatialCompRows.map((c) => c.rep_id).join(', ') || 'Spatial'}):</strong>{' '}
              {spatialTostRows.length > 0
                ? spatialTostRows
                    .map((t) =>
                      `${t.comparison_id}: ${t.status} (paired SE=${typeof t.effective_se === 'number' ? t.effective_se.toFixed(6) : 'N/A'}, 90% CI [${t.ci_90_lower?.toFixed(6) ?? 'N/A'}, ${t.ci_90_upper?.toFixed(6) ?? 'N/A'}])`
                    )
                    .join('; ')
                : 'Paired Moving Block Bootstrap preserves positive estimator covariance when timestamps match exactly.'}
            </li>
            <li>
              <strong className="text-amber-300">Cross-Cadence Temporal Aggregations ({temporalCompRows.map((c) => c.rep_id).join(', ') || 'Temporal'}):</strong>{' '}
              {temporalTostRows.length > 0
                ? temporalTostRows
                    .map((t) =>
                      `${t.comparison_id}: ${t.status} (${t.se_method || 'independent'} SE=${typeof t.effective_se === 'number' ? t.effective_se.toFixed(6) : 'N/A'}, 90% CI [${t.ci_90_lower?.toFixed(6) ?? 'N/A'}, ${t.ci_90_upper?.toFixed(6) ?? 'N/A'}])`
                    )
                    .join('; ')
                : 'Uses approved Method A independent standard errors sqrt(Var(beta_0) + Var(beta_k)).'}
            </li>
            <li>
              <strong className="text-slate-100">
                Directional Reversals: {sec7?.directional_reversals_count ?? 'Not available'}.
              </strong>{' '}
              Counts statistically opposing slope sign reversals relative to baseline REP_0.
            </li>
          </ul>
          {expandedCard === 'cardC' && (
            <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800 text-xs font-mono text-slate-300 space-y-1">
              <div>Paired Moving Block Bootstrap operates strictly on 1D regional-mean series overlapping timesteps (never unaggregated 2D pixel pairs).</div>
              <div>Any quantile-aligned paired_se logged on cross-cadence rows is strictly diagnostic; production TOST uses Method A independent SE.</div>
            </div>
          )}
        </div>

        {/* CARD D: ATTRIBUTION & RSI */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <span className="w-6 h-6 rounded-full bg-purple-500/20 text-purple-400 flex items-center justify-center font-bold text-xs">
                D
              </span>
              <h2 className="text-sm font-semibold text-slate-100">
                Multidimensional Attribution &amp; Representation Sensitivity Index (RSI)
              </h2>
            </div>
            <button
              onClick={() => toggleExpand('cardD')}
              className="text-xs font-mono text-slate-400 hover:text-slate-200 flex items-center space-x-1"
            >
              <span>{expandedCard === 'cardD' ? 'Show Less' : 'Details'}</span>
              {expandedCard === 'cardD' ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>
          <p className="text-xs text-slate-300 leading-relaxed">
            One-factor-at-a-time (OAT) point-estimate sensitivity decomposition relative to <code className="font-mono">REP_0</code> (simultaneous cross-factor interactions remain unmodeled):
          </p>
          <div
            className={`grid grid-cols-1 md:grid-cols-2 ${
              wSampPct != null || attr?.sampling_impact != null ? 'lg:grid-cols-4' : 'lg:grid-cols-3'
            } gap-3 font-mono text-xs pt-1`}
          >
            <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">TEMPORAL AGGREGATION</div>
              <div className="text-base font-bold text-purple-300">
                {wTempPct != null ? `${wTempPct.toFixed(1)}%` : 'Not available'}
              </div>
              <div className="text-[10px] text-slate-500">
                {attr?.temporal_impact != null ? `I_temp = ${Number(attr.temporal_impact).toFixed(6)}` : 'I_temp not available'}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">SPATIAL AGGREGATION</div>
              <div className="text-base font-bold text-blue-300">
                {wSpatPct != null ? `${wSpatPct.toFixed(1)}%` : 'Not available'}
              </div>
              <div className="text-[10px] text-slate-500">
                {attr?.spatial_impact != null ? `I_spat = ${Number(attr.spatial_impact).toFixed(6)}` : 'I_spat not available'}
              </div>
            </div>
            {(wSampPct != null || attr?.sampling_impact != null) && (
              <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800">
                <div className="text-slate-400 text-[10px]">SAMPLING SUBSET</div>
                <div className="text-base font-bold text-cyan-300">
                  {wSampPct != null ? `${wSampPct.toFixed(1)}%` : 'Not available'}
                </div>
                <div className="text-[10px] text-slate-500">
                  {attr?.sampling_impact != null ? `I_samp = ${Number(attr.sampling_impact).toFixed(6)}` : 'I_samp not available'}
                </div>
              </div>
            )}
            <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800">
              <div className="text-slate-400 text-[10px]">EXPERIMENT REPORT RSI (SDR-008 OPTION A)</div>
              <RsiSourceLabel
                value={typeof sec8?.rsi_final === 'number' ? sec8.rsi_final : null}
                source="experiment_comparisons"
                precision={4}
                className="mt-0.5"
              />
              <div className="text-[9px] text-slate-500 mt-0.5">
                Report value for this experiment — not the canonical governance RSI.
              </div>
              <div
                data-testid="interpretation-rsi-category"
                className={`text-[10px] font-semibold ${getRSITextColor(typeof sec8?.rsi_final === 'number' ? sec8.rsi_final : null)}`}
                title="Qualitative category bands follow DOC-SPEC-RSI Section 3 provisional descriptive guidance; not ratified SDR thresholds."
              >
                {rsiCatStr} (Provisional guidance)
              </div>
            </div>
          </div>
          <div className="p-3 rounded-lg bg-slate-950/60 border border-slate-800/80 text-[11px] font-mono text-slate-300 space-y-1">
            <div className="text-cyan-300 font-bold">SDR-008 Option A Piecewise Per-Representation Score s_k:</div>
            <div>
              Ratio r_k = |&Delta;_k| / PROT &bull; 90% interval width W_90,k = max(|L_90,k|, |U_90,k|) &bull; STABLE: 1 &minus; 0.40&middot;min(r_k, 1) &bull; INCONCLUSIVE: 0.50&middot;max(0.40, min(1, PROT / W_90,k)) &bull; UNSTABLE: 0.20 / max(r_k, 1) &bull; REVERSAL: 0
            </div>
            <div className="text-amber-300/90">
              Qualitative band labels (e.g., 0.40–0.59 Representation-Sensitive) are provisional descriptive guidance per DOC-SPEC-RSI Section 3, not formally ratified SDR thresholds.
            </div>
          </div>
          {expandedCard === 'cardD' && attr?.limitations && (
            <p className="text-xs font-mono text-slate-400">{attr.limitations}</p>
          )}
        </div>

        {/* CARD E: MULTISOURCE EVIDENCE */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <span className="w-6 h-6 rounded-full bg-cyan-500/20 text-cyan-400 flex items-center justify-center font-bold text-xs">
                E
              </span>
              <h2 className="text-sm font-semibold text-slate-100">
                Empirical Multisource Evidence: Source Inventory and One Descriptive ARGO&ndash;OISST Comparison
              </h2>
            </div>
            <button
              onClick={() => toggleExpand('cardE')}
              className="text-xs font-mono text-slate-400 hover:text-slate-200 flex items-center space-x-1"
            >
              <span>{expandedCard === 'cardE' ? 'Show Less' : 'Details'}</span>
              {expandedCard === 'cardE' ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>
          <p className="text-xs text-slate-300 leading-relaxed">
            In-situ records held in the workspace. They are an inventory, not validation: no trend or stability result in this application uses them, and OISST already uses ARGO data in its bias correction.
          </p>
          <ul className="list-disc pl-5 text-xs text-slate-300 space-y-1.5">
            <li>
              <strong className="text-cyan-300">Bay of Bengal ARGO Float Profiles ({sec9?.period ?? 'Catalog status unavailable'}):</strong>{' '}
              {sec9?.active_floats != null
                ? `${sec9.active_floats} active floats, ${sec9?.profiles_collected ?? 'N/A'} profiles, and ${sec9?.accepted_levels ?? sec9?.qc_accepted_levels ?? 'N/A'} QC-passed temperature measurements across ${Array.isArray(sec9?.vertical_bins) ? sec9.vertical_bins.length : 7} depth strata ([0,5) to [500,2000] m${sec9?.unbinned_gt_2000m_levels ? `; plus ${sec9.unbinned_gt_2000m_levels} levels >2000 m` : ''}).`
                : 'ARGO float catalog record unavailable for the current workspace.'}
            </li>
            <li>
              <strong className="text-amber-300">PMEL BOBOA Mooring ({sec12?.period ?? '15.0°N, 90.0°E'}):</strong>{' '}
              {sec12?.valid_observations != null
                ? `${sec12.valid_observations} valid observation(s), ${sec12?.telemetry_nan_rejected ?? 'N/A'} telemetry missing/NaN measurements transparently recorded in QC accounting.`
                : 'PMEL BOBOA mooring record unavailable.'}
            </li>
            <li>
              <strong className="text-slate-300">PMEL RAMA Mooring ({sec11?.location ?? 'Indian Ocean'}):</strong>{' '}
              {sec11?.accepted_records != null
                ? `${sec11.accepted_records} valid observations across ${sec11?.depth_levels ?? 'N/A'} depths. ${sec11?.geographic_limitation ?? 'Explicitly documented as outside the Bay of Bengal domain (8°S, 65°E).'}`
                : 'PMEL RAMA mooring record unavailable.'}
            </li>
          </ul>
        </div>

        {/* CARD F: COMPATIBILITY & COLOCATION */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <span className="w-6 h-6 rounded-full bg-teal-500/20 text-teal-400 flex items-center justify-center font-bold text-xs">
                F
              </span>
              <h2 className="text-sm font-semibold text-slate-100">
                Compatibility Assessment &amp; Descriptive Colocation Diagnostic
              </h2>
            </div>
            <button
              onClick={() => toggleExpand('cardF')}
              className="text-xs font-mono text-slate-400 hover:text-slate-200 flex items-center space-x-1"
            >
              <span>{expandedCard === 'cardF' ? 'Show Less' : 'Details'}</span>
              {expandedCard === 'cardF' ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>
          <p className="text-xs text-slate-300 leading-relaxed">
            Non-inferential nearest-cell point-to-grid colocation between satellite NOAA OISST and ARGO near-surface (0–5m) measurements:
          </p>
          {(() => {
            const pairs = sec10?.colocated_pairs ?? 0;
            const dates = sec10?.noaa_observation_dates ?? 0;
            const bias = sec10?.mean_bias_degC ?? sec10?.mean_bias_deg_c;
            const rmse = sec10?.rmse_degC ?? sec10?.rmse_deg_c;
            const minDiff = sec10?.min_diff_degC;
            const maxDiff = sec10?.max_diff_degC;
            const hasColoc = pairs > 0 && bias != null;
            return (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 font-mono text-xs pt-1">
                <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
                  <span className="text-slate-500 text-[10px] block">COLOCATED PAIRS</span>
                  <span className="font-bold text-slate-100">{pairs} pairs ({dates} dates)</span>
                </div>
                <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
                  <span className="text-slate-500 text-[10px] block">MEAN BIAS ({sec10?.bias_convention ?? 'ARGO - NOAA'})</span>
                  <span className={hasColoc ? 'font-bold text-emerald-300' : 'font-bold text-amber-300'}>
                    {hasColoc ? `${bias >= 0 ? '+' : ''}${Number(bias).toFixed(4)} °C` : 'Unavailable'}
                  </span>
                </div>
                <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
                  <span className="text-slate-500 text-[10px] block">RMSE</span>
                  <span className="font-bold text-blue-300">
                    {hasColoc && rmse != null ? `${Number(rmse).toFixed(4)} °C` : 'Unavailable'}
                  </span>
                </div>
                <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
                  <span className="text-slate-500 text-[10px] block">RANGE</span>
                  <span className="font-bold text-slate-200">
                    {hasColoc && minDiff != null && maxDiff != null
                      ? `${Number(minDiff).toFixed(3)} to ${Number(maxDiff) >= 0 ? '+' : ''}${Number(maxDiff).toFixed(3)} °C`
                      : 'Unavailable'}
                  </span>
                </div>
              </div>
            );
          })()}
          <div className="p-3 rounded-lg border border-amber-800/80 bg-amber-950/30 text-amber-200 text-xs font-mono">
            <strong>UNSUPPORTED INFERENCE DISCLOSURE:</strong> Formal cross-sensor TOST equivalence between satellite grids and in-situ point profiles is strictly UNSUPPORTED. Sampling geometry differences, skin-bulk physics, and depth strata prevent inferential equivalence testing.
          </div>
        </div>

        {/* CARD G: LIMITATIONS */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <span className="w-6 h-6 rounded-full bg-rose-500/20 text-rose-400 flex items-center justify-center font-bold text-xs">
                G
              </span>
              <h2 className="text-sm font-semibold text-slate-100">
                Scientific Limitations &amp; Methodological Boundaries
              </h2>
            </div>
            <button
              onClick={() => toggleExpand('cardG')}
              className="text-xs font-mono text-slate-400 hover:text-slate-200 flex items-center space-x-1"
            >
              <span>{expandedCard === 'cardG' ? 'Show Less' : 'Details'}</span>
              {expandedCard === 'cardG' ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>
          <ul className="list-disc pl-5 text-xs text-slate-300 space-y-1">
            {sec17.length > 0 ? (
              sec17.map((item: string, idx: number) => <li key={idx}>{item}</li>)
            ) : (
              <>
                <li>Satellite SST measures foundation temperature (~0.2m); it cannot quantify ocean heat content (OHC) in the water column.</li>
                <li>Cloud cover and monsoon-driven aerosol optical depth affect satellite infrared sensor retrievals.</li>
                <li>Weekly and monthly equivalence at the &plusmn;0.010 &deg;C/yr margin is not testable with five years of data: the independent standard error is too large for a STABLE result.</li>
                <li>Mooring telemetry constraints (BOBOA) prevent continuous multi-year subsurface validation.</li>
                <li>The configured PROT = {protStr} equivalence threshold represents an oceanographic choice; tighter or wider thresholds shift TOST classifications.</li>
              </>
            )}
          </ul>
        </div>

        {/* CARD H: REPRODUCIBILITY & PROVENANCE REPLAY */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <span className="w-6 h-6 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center font-bold text-xs">
                H
              </span>
              <h2 className="text-sm font-semibold text-slate-100">
                Independent Reproducibility &amp; Provenance Replay
              </h2>
            </div>
            <button
              onClick={() => toggleExpand('cardH')}
              className="text-xs font-mono text-slate-400 hover:text-slate-200 flex items-center space-x-1"
            >
              <span>{expandedCard === 'cardH' ? 'Show Less' : 'Details'}</span>
              {expandedCard === 'cardH' ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
          </div>
          {(() => {
            const replayStatus = String(sec16?.status ?? 'NOT_RUN').toUpperCase();
            const statusClass =
              replayStatus === 'PASSED' || replayStatus === 'VERIFIED'
                ? 'text-emerald-400 font-bold'
                : replayStatus === 'FAILED' || replayStatus === 'ERROR' || replayStatus === 'UNKNOWN'
                  ? 'text-rose-400 font-bold'
                  : 'text-amber-300 font-bold';
            const hashText =
              sec16?.manifest_canonical_hash_match === true
                ? 'Canonical match verified'
                : sec16?.manifest_canonical_hash_match === false
                  ? 'Hash MISMATCH'
                  : 'Not verified';
            const deltaText =
              typeof sec16?.numerical_discrepancy === 'number'
                ? `${sec16.numerical_discrepancy.toExponential(3)} (${sec16?.tolerance_label ?? '< 1e-12'})`
                : `Not available (tolerance ${sec16?.tolerance_label ?? '< 1e-12'})`;
            return (
              <>
                <p className="text-xs text-slate-300 leading-relaxed">
                  {sec16?.status_summary ||
                    'Independent provenance replay verification status is derived strictly from persisted replay_verifications records.'}
                </p>
                <div
                  data-testid="interpretation-replay-card"
                  className="p-3 rounded-lg bg-slate-950/70 border border-slate-800 text-xs font-mono space-y-1 text-slate-300"
                >
                  <div>
                    Replay Status: <span className={statusClass}>{replayStatus}</span>
                    {sec16?.raw_replay_status && sec16.raw_replay_status !== replayStatus && (
                      <span className="text-slate-400 ml-2">({sec16.raw_replay_status})</span>
                    )}
                  </div>
                  <div>Replay ID: <code>{sec16?.replay_id ?? 'None recorded'}</code></div>
                  <div>Executed At (UTC): <code>{sec16?.executed_at_utc ?? 'Not run'}</code></div>
                  <div>Specification SHA256 Match: <code>{hashText}</code></div>
                  <div>Max Numerical Delta: <code>{deltaText}</code></div>
                  {sec16?.failure_details && (
                    <div className="text-rose-300 pt-1">Failure Detail: {sec16.failure_details}</div>
                  )}
                </div>
              </>
            );
          })()}
        </div>
      </div>
    </div>
  );
};
