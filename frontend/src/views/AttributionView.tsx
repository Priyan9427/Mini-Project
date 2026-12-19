import React from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Sliders,
  AlertTriangle,
  RefreshCw,
  ShieldAlert,
  ArrowUpRight,
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ExperimentResults,
  type ExperimentSummary,
  type RepresentationCapabilities,
} from '../api/client';
import { useQueryScope } from '../api/queryScope';
import { WorkflowStepBanner } from '../components/WorkflowStepBanner';
import { RsiSourceLabel } from '../components/RsiSourceLabel';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import type { WorkflowStep } from '../components/navigationState';

interface AttributionViewProps {
  experimentId: string | null;
  recentExperiments: ExperimentSummary[];
  onSelectExperiment: (id: string) => void;
  activeStep?: WorkflowStep | null;
  onNavigateStep?: (step: WorkflowStep) => void;
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

const UNSUPPORTED_DIMENSIONS: ReadonlyArray<{ id: string; label: string; note: string }> = [
  { id: 'multi_sensor_satellite', label: 'Multi-Sensor Satellite Fusion', note: 'UNSUPPORTED — Single NOAA OISST AVHRR-only product active.' },
  { id: 'in_situ_argo', label: 'In-Situ ARGO Profiling Floats', note: 'UNSUPPORTED — Deferred to Phase 4B multisource integration.' },
  { id: 'depth_representation', label: 'Subsurface Depth / OHC', note: 'UNSUPPORTED — Surface bulk SST (~0.2m) only.' },
];

export const AttributionView: React.FC<AttributionViewProps> = ({
  experimentId,
  recentExperiments,
  onSelectExperiment,
  activeStep = null,
  onNavigateStep,
  capabilities = null,
  capabilitiesLoading = false,
  capabilitiesError = null,
}) => {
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
          context="attribution"
          variant="compact"
        />
        <div className="max-w-4xl mx-auto py-6 text-center space-y-4">
          <Sliders className="w-12 h-12 text-slate-600 mx-auto" />
          <h2 className="text-lg font-semibold text-slate-200">No Experiment Selected</h2>
          <p className="text-xs text-slate-400">Select an experiment to inspect multidimensional point-estimate attribution.</p>
          {recentExperiments.length > 0 && (
            <div className="pt-4 flex flex-wrap justify-center gap-2">
              {recentExperiments.slice(0, 6).map((exp) => (
                <button
                  key={exp.experiment_id}
                  type="button"
                  onClick={() => onSelectExperiment(exp.experiment_id)}
                  className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-mono text-slate-200"
                >
                  {exp.name} ({exp.status})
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
          context="attribution"
          variant="compact"
        />
        <div className="flex flex-col items-center justify-center min-h-[360px] space-y-3">
          <RefreshCw className="w-7 h-7 text-purple-400 animate-spin" />
          <p className="text-xs font-mono text-slate-400">Loading multidimensional attribution...</p>
        </div>
      </div>
    );
  }

  if (error || !results) {
    return (
      <div className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 space-y-6">
        <WorkflowStepBanner activeStep={activeStep} onNavigateStep={onNavigateStep} />
        <div className="max-w-5xl mx-auto">
          <div role="alert" className="p-5 rounded-xl border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono space-y-3">
            <p>Failed loading attribution: {extractFastApiErrorMessage(error)}</p>
            <button
              type="button"
              onClick={() => void refetch()}
              className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Retry Attribution Loading</span>
            </button>
          </div>
        </div>
      </div>
    );
  }

  const attr = results.multidimensional_attribution;
  const comparisons = Object.values(results.comparisons);
  const rsiWeights = results.rsi?.dimension_weights_in_rsi || {};

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      <WorkflowStepBanner activeStep={activeStep} onNavigateStep={onNavigateStep} />
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-purple-400">
            <Sliders className="w-4 h-4" />
            <span>MULTIDIMENSIONAL ATTRIBUTION &amp; FACTOR ISOLATION</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">Multidimensional Sensitivity Attribution</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            One-factor-at-a-time point-estimate sensitivity (mean |&Delta;trend|) across evaluated spatial, temporal, and sampling scales.
          </p>
        </div>

        {recentExperiments.length > 1 && (
          <select
            value={experimentId}
            onChange={(e) => onSelectExperiment(e.target.value)}
            aria-label="Select attribution experiment"
            className="px-3 py-1.5 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200"
          >
            {experimentId && !recentExperiments.some((exp) => exp.experiment_id === experimentId) && (
              <option value={experimentId}>{experimentId} (current)</option>
            )}
            {recentExperiments.map((exp) => (
              <option key={exp.experiment_id} value={exp.experiment_id}>{exp.name}</option>
            ))}
          </select>
        )}
      </div>

      <ScientificScopeDisclosure
        capabilities={capabilities}
        capabilitiesLoading={capabilitiesLoading}
        capabilitiesError={capabilitiesError}
        context="attribution"
        variant="compact"
      />

      {/* OAT Non-Interaction & Non-Causality Notice */}
      <div className="p-4 rounded-xl border border-amber-700/50 bg-amber-950/20 text-amber-200 text-xs space-y-1.5">
        <div className="flex items-center space-x-2 font-semibold text-amber-300">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>One-Factor-at-a-Time Design Scope &amp; Interpretive Boundaries</span>
        </div>
        <p className="leading-relaxed text-[11px] text-amber-100/90">
          OceanX attributes representation sensitivity strictly from one-factor perturbations anchored to <code className="font-mono">REP_0</code>.
          Simultaneous cross-factor interactions (<code className="font-mono">spatial &times; temporal &times; sampling</code>) are <strong>not modeled or measured</strong> in this experiment design, and attribution does not establish physical causality. Percentages are shares of observed differences; they are not meaningful when the differences are below the equivalence margin. Point-estimate shifts (<code className="font-mono">|&Delta;trend|</code>) are reported separately from inference uncertainty (<code className="font-mono">Effective SE</code>) and TOST classification.
        </p>
      </div>

      {attr ? (
        <>
          <div
            className={`rounded-xl border bg-slate-900/50 p-5 space-y-4 ${
              activeStep === 9 ? 'border-blue-500/70 ring-2 ring-blue-500/40' : 'border-purple-700/40'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-100">Dimensional Point-Estimate Impact (I_d &amp; Relative Share W_d)</h2>
              <span className="px-2.5 py-1 rounded text-xs font-mono font-bold uppercase bg-purple-500/20 text-purple-300 border border-purple-500/40">
                Largest among cadence, grid and sampling: {attr.dominant_dimension}
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
              <div className="p-4 rounded-lg border border-slate-800 bg-slate-950/60 space-y-1.5">
                <div className="flex justify-between font-mono text-[11px] text-slate-400">
                  <span>TEMPORAL IMPACT</span>
                  <span className="text-blue-400 font-bold">
                    {attr.weight_temporal != null ? `${(attr.weight_temporal * 100).toFixed(1)}%` : 'Not evaluated'}
                  </span>
                </div>
                <div className="text-lg font-mono font-bold text-slate-100">
                  {attr.temporal_impact != null ? `${attr.temporal_impact.toFixed(6)} °C/yr` : 'Not evaluated'}
                </div>
                <div className="text-[11px] font-mono text-slate-400">
                  Evaluated: {attr.temporal_reps_evaluated.length > 0 ? attr.temporal_reps_evaluated.join(', ') : 'None'}
                  {rsiWeights.temporal_resolution != null ? ` • RSI Weight: ${(rsiWeights.temporal_resolution * 100).toFixed(1)}%` : ''}
                </div>
              </div>

              <div className="p-4 rounded-lg border border-slate-800 bg-slate-950/60 space-y-1.5">
                <div className="flex justify-between font-mono text-[11px] text-slate-400">
                  <span>SPATIAL IMPACT</span>
                  <span className="text-purple-400 font-bold">
                    {attr.weight_spatial != null ? `${(attr.weight_spatial * 100).toFixed(1)}%` : 'Not evaluated'}
                  </span>
                </div>
                <div className="text-lg font-mono font-bold text-slate-100">
                  {attr.spatial_impact != null ? `${attr.spatial_impact.toFixed(6)} °C/yr` : 'Not evaluated'}
                </div>
                <div className="text-[11px] font-mono text-slate-400">
                  Evaluated: {attr.spatial_reps_evaluated.length > 0 ? attr.spatial_reps_evaluated.join(', ') : 'None'}
                  {rsiWeights.spatial_resolution != null ? ` • RSI Weight: ${(rsiWeights.spatial_resolution * 100).toFixed(1)}%` : ''}
                </div>
              </div>

              <div className="p-4 rounded-lg border border-slate-800 bg-slate-950/60 space-y-1.5">
                <div className="flex justify-between font-mono text-[11px] text-slate-400">
                  <span>SAMPLING IMPACT</span>
                  <span className="text-cyan-400 font-bold">
                    {attr.weight_sampling != null ? `${(attr.weight_sampling * 100).toFixed(1)}%` : 'Not evaluated'}
                  </span>
                </div>
                <div className="text-lg font-mono font-bold text-slate-100">
                  {attr.sampling_impact != null ? `${attr.sampling_impact.toFixed(6)} °C/yr` : 'Not evaluated'}
                </div>
                <div className="text-[11px] font-mono text-slate-400">
                  Evaluated: {attr.sampling_reps_evaluated.length > 0 ? attr.sampling_reps_evaluated.join(', ') : 'None'}
                  {rsiWeights.sampling_density != null ? ` • RSI Weight: ${(rsiWeights.sampling_density * 100).toFixed(1)}%` : ''}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 border-t border-slate-800 pt-2 text-[10px] text-slate-400">
              <span>
                Displayed RSI weights belong to this experiment&apos;s report RSI, not to the
                canonical governance RSI.
              </span>
              <RsiSourceLabel
                value={results.rsi?.rsi_final}
                source="experiment_comparisons"
                precision={4}
              />
            </div>

            <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/70 space-y-1.5 text-xs">
              <div className="font-mono text-[11px] text-slate-400">
                Max Point-Estimate Discrepancy:{' '}
                <span className="text-slate-100 font-bold">
                  {attr.max_discrepancy_rep || 'Not available'}{' '}
                  {attr.max_discrepancy_delta != null ? `(|Δtrend| = ${attr.max_discrepancy_delta.toFixed(6)} °C/yr)` : ''}
                </span>
              </div>
              <p className="text-slate-200 leading-relaxed">{attr.attribution_statement}</p>
              <p className="text-[11px] font-mono text-amber-300/90 italic">{attr.limitations}</p>
            </div>
          </div>

          {/* All-7-dimension impact summary */}
          {attr.dimension_impacts && Object.keys(attr.dimension_impacts).length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-2">
              <h3 className="text-sm font-semibold text-slate-200">Mean |Δtrend| Across All 7 Dimensions</h3>
              <p className="text-[11px] text-slate-400">
                All evaluated dimensions, not just the RSI sub-index buckets.
                Shares cover only temporal, spatial-resolution and sampling (three RSI dimensions).
                Temporal window, subdomain, depth and source are shown below as context only.
              </p>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs font-mono">
                {Object.entries(attr.dimension_impacts)
                  .sort(([, a], [, b]) => (b as number) - (a as number))
                  .map(([dim, impact]) => (
                    <div key={dim} className="rounded border border-slate-800 bg-slate-950/60 p-2 space-y-0.5">
                      <div className="text-[10px] text-slate-400 uppercase">{dim.replace(/_/g, ' ')}</div>
                      <div className="text-slate-100 font-bold">{(impact as number).toFixed(5)} °C/yr</div>
                    </div>
                  ))}
              </div>
            </div>
          )}

          {/* Interaction effects (Case C pattern) */}
          {attr.interaction_effects && attr.interaction_effects.length > 0 && (
            <div className="rounded-xl border border-amber-700/60 bg-amber-950/20 p-4 space-y-2">
              <h3 className="text-sm font-semibold text-amber-200">
                Joint Interaction Effects Detected
              </h3>
              {attr.interaction_effects.map((ie: Record<string, unknown>) => (
                <div key={String(ie.combined_rep_id)} className="text-xs text-amber-100 space-y-1 border-t border-amber-800/40 pt-2">
                  <div className="font-mono font-bold">{String(ie.combined_rep_id)}: {String(ie.interaction_type)}</div>
                  <p>{String(ie.description)}</p>
                </div>
              ))}
            </div>
          )}

          {/* Explicit Separation: Point-Estimate Shift vs Uncertainty vs Classification */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden">
            <div className="p-4 border-b border-slate-800 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-200">
                Decomposition: Point-Estimate Shift vs. Inference Uncertainty vs. Classification
              </h3>
              <span className="text-[11px] font-mono text-slate-400">No interaction terms implied</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs font-mono">
                <thead className="bg-slate-950/60 text-slate-400 uppercase text-[10px] border-b border-slate-800">
                  <tr>
                    <th className="py-2.5 px-4">Alternative</th>
                    <th className="py-2.5 px-4">Dimension Changed</th>
                    <th className="py-2.5 px-4">Point Shift |&Delta;trend|</th>
                    <th className="py-2.5 px-4">Uncertainty (Effective SE)</th>
                    <th className="py-2.5 px-4">Method</th>
                    <th className="py-2.5 px-4">TOST Classification</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60 text-slate-300">
                  {comparisons.map((c) => {
                    const effSe = c.effective_se ?? c.tost_result?.se ?? c.paired_se;
                    const method = c.se_method ?? c.tost_result?.se_method ?? 'Not available';
                    return (
                      <tr key={c.comparison_id} className="hover:bg-slate-800/20">
                        <td className="py-2.5 px-4 font-bold text-slate-100">{c.alternative_id}</td>
                        <td className="py-2.5 px-4 text-blue-300">{c.changed_dimension}</td>
                        <td className="py-2.5 px-4">
                          {c.delta_trend != null ? `${Math.abs(c.delta_trend).toFixed(6)} °C/yr` : 'Not available'}
                        </td>
                        <td className="py-2.5 px-4">
                          {effSe != null ? `${effSe.toFixed(6)} °C/yr` : 'Not available'}
                        </td>
                        <td className="py-2.5 px-4 text-cyan-300">{method}</td>
                        <td className="py-2.5 px-4 font-bold">{c.stability_status || c.status}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : (
        <div className="p-6 rounded-xl border border-slate-800 bg-slate-900/40 text-xs text-slate-400">
          Multidimensional attribution is unavailable until comparisons complete.
        </div>
      )}

      {/* Unsupported Dimensions Card */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-3">
        <div className="flex items-center space-x-2 text-sm font-semibold text-slate-200">
          <ShieldAlert className="w-4 h-4 text-slate-400" />
          <span>Unsupported Dimensions (Excluded from Attribution)</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          {UNSUPPORTED_DIMENSIONS.map((u) => (
            <div key={u.id} className="p-3 rounded-lg border border-slate-800 bg-slate-950/50 space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-200">{u.label}</span>
                <ArrowUpRight className="w-3.5 h-3.5 text-slate-500" />
              </div>
              <p className="text-[11px] font-mono text-slate-400">{u.note}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
