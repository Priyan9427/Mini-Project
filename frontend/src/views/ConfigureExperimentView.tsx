import React, { useState, useRef } from 'react';
import {
  Sliders,
  Play,
  ShieldAlert,
  Info,
  Lock,
  Settings2,
  Calendar,
  Layers,
  Activity
} from 'lucide-react';
import { api, extractFastApiErrorMessage, type ExperimentCreatePayload, type RepresentationCapabilities } from '../api/client';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import {
  METHOD_B_CLAUSES,
  METHOD_PURPOSE,
  SAMPLING_DEFAULTS,
  documentedCapabilitySummary,
  summarizeCapabilities,
} from '../utils/scientificGovernance';
import {
  CONFIGURED_DEFAULT_REPRESENTATION_COUNT,
  DEFAULT_CONFIG_DRAFT,
  STANDARD_OAT_REPRESENTATION_COUNT,
  countAlternativeRepresentations,
  countConfiguredRepresentations,
  validateExperimentDraft,
  validateSpatialSubdomain,
  type ExperimentConfigDraft,
  type SamplingStrategyOption,
  type SpatialSubdomainDraft,
} from './experimentConfig';

const TEMPORAL_OPTIONS: ReadonlyArray<{ value: 'weekly' | 'monthly'; repId: string; label: string; desc: string }> = [
  { value: 'weekly', repId: 'REP_1', label: 'Weekly (0.25°)', desc: 'ISO Monday–Sunday boxcar mean with >=50% calendar days' },
  { value: 'monthly', repId: 'REP_2', label: 'Monthly (0.25°)', desc: 'Calendar-month aggregation preserving missingness' },
];

const SPATIAL_OPTIONS: ReadonlyArray<{ value: 0.50 | 1.00; repId: string; label: string; desc: string }> = [
  { value: 0.50, repId: 'REP_3', label: '0.50° Daily', desc: '2×2 spherical quadrangle area-weighted coarsening' },
  { value: 1.00, repId: 'REP_4', label: '1.00° Daily', desc: '4×4 spherical quadrangle area-weighted coarsening' },
];

const SAMPLING_PRESETS: ReadonlyArray<{ value: number; repId: string; label: string }> = [
  { value: 0.75, repId: 'REP_SAMP_75', label: '75% Retained' },
  { value: 0.50, repId: 'REP_SAMP_50', label: '50% Retained' },
  { value: 0.25, repId: 'REP_SAMP_25', label: '25% Retained' },
];

const CAPABILITY_BADGE_TONE: Record<string, string> = {
  IMPLEMENTED_AND_EXECUTABLE: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
  PARTIALLY_IMPLEMENTED: 'bg-amber-500/10 text-amber-300 border-amber-500/30',
  UNSUPPORTED: 'bg-orange-500/10 text-orange-300 border-orange-500/30',
  SCHEMA_ONLY: 'bg-slate-500/10 text-slate-300 border-slate-500/30',
  NOT_REPORTED: 'bg-slate-500/10 text-slate-400 border-slate-600/30',
};

interface ConfigureExperimentViewProps {
  draft?: ExperimentConfigDraft;
  onDraftChange?: (next: ExperimentConfigDraft) => void;
  onExperimentCreated: (experimentId: string) => void;
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

export const ConfigureExperimentView: React.FC<ConfigureExperimentViewProps> = ({
  draft,
  onDraftChange,
  onExperimentCreated,
  isAuthenticated = true,
  onRequestAuth,
  capabilities = null,
  capabilitiesLoading = false,
  capabilitiesError = null,
}) => {
  const [localDraft, setLocalDraft] = useState<ExperimentConfigDraft>(draft ?? DEFAULT_CONFIG_DRAFT);
  const current = draft ?? localDraft;
  const selectedAlternativeCount = countAlternativeRepresentations(current);
  const selectedRepresentationCount = countConfiguredRepresentations(current);
  const canonicalCapabilitySummary = summarizeCapabilities(
    capabilities?.canonical_dimensions,
    capabilities?.dimensions,
  );
  const capabilitySummary = canonicalCapabilitySummary ?? documentedCapabilitySummary();
  const capabilityBadge = (dimensionId: string) => {
    const dimension = capabilitySummary.dimensions.find((item) => item.id === dimensionId);
    const executionCapability = dimension?.executionCapability ?? 'NOT_REPORTED';
    const canonicalLabel = dimension?.capabilityLabel ?? 'Not reported';
    return {
      executionCapability,
      label: canonicalCapabilitySummary
        ? canonicalLabel
        : capabilitiesLoading
          ? 'Capability loading…'
          : `Documented: ${canonicalLabel}`,
    };
  };
  const temporalCapability = capabilityBadge('temporal_resolution');
  const spatialCapability = capabilityBadge('spatial_resolution');
  const samplingCapability = capabilityBadge('sampling_density');
  const subdomainCapability = capabilityBadge('spatial_subdomain');
  const capabilitySource = canonicalCapabilitySummary ? 'canonical_api' : 'documented_profile';
  const [subdomainForm, setSubdomainForm] = useState<SpatialSubdomainDraft>({
    latMin: 6.0,
    latMax: 12.0,
    lonMin: 82.0,
    lonMax: 88.0,
  });

  const updateField = <K extends keyof ExperimentConfigDraft>(key: K, val: ExperimentConfigDraft[K]) => {
    const next = { ...current, [key]: val };
    setLocalDraft(next);
    onDraftChange?.(next);
  };

  const subdomainFormErrors = validateSpatialSubdomain(subdomainForm, current);
  const subdomainFormIsDuplicate = current.spatialSubdomains.some(
    (sub) =>
      Math.abs(sub.latMin - subdomainForm.latMin) < 1e-9 &&
      Math.abs(sub.latMax - subdomainForm.latMax) < 1e-9 &&
      Math.abs(sub.lonMin - subdomainForm.lonMin) < 1e-9 &&
      Math.abs(sub.lonMax - subdomainForm.lonMax) < 1e-9,
  );

  const updateSubdomainForm = (key: keyof SpatialSubdomainDraft, val: number) => {
    setSubdomainForm((prev) => ({ ...prev, [key]: val }));
  };

  const addSubdomain = () => {
    if (subdomainFormErrors.length > 0) {
      return;
    }
    const duplicate = current.spatialSubdomains.some(
      (sub) =>
        Math.abs(sub.latMin - subdomainForm.latMin) < 1e-9 &&
        Math.abs(sub.latMax - subdomainForm.latMax) < 1e-9 &&
        Math.abs(sub.lonMin - subdomainForm.lonMin) < 1e-9 &&
        Math.abs(sub.lonMax - subdomainForm.lonMax) < 1e-9,
    );
    if (duplicate) {
      return;
    }
    updateField('spatialSubdomains', [...current.spatialSubdomains, { ...subdomainForm }]);
  };

  const removeSubdomain = (index: number) => {
    updateField(
      'spatialSubdomains',
      current.spatialSubdomains.filter((_, i) => i !== index),
    );
  };

  const toggleTemporal = (val: 'weekly' | 'monthly') => {
    const exists = current.temporalResolutions.includes(val);
    const next = exists
      ? current.temporalResolutions.filter((v) => v !== val)
      : [...current.temporalResolutions, val];
    updateField('temporalResolutions', next);
  };

  const toggleSpatial = (val: number) => {
    const exists = current.spatialResolutions.some((s) => Math.abs(s - val) < 1e-6);
    const next = exists
      ? current.spatialResolutions.filter((s) => Math.abs(s - val) >= 1e-6)
      : [...current.spatialResolutions, val].sort((a, b) => a - b);
    updateField('spatialResolutions', next);
  };

  const toggleSampling = (val: number) => {
    const exists = current.samplingDensities.some((d) => Math.abs(d - val) < 1e-6);
    const next = exists
      ? current.samplingDensities.filter((d) => Math.abs(d - val) >= 1e-6)
      : [...current.samplingDensities, val].sort((a, b) => b - a);
    updateField('samplingDensities', next);
  };

  const handleResetDefaults = () => {
    setLocalDraft(DEFAULT_CONFIG_DRAFT);
    onDraftChange?.(DEFAULT_CONFIG_DRAFT);
    setError(null);
  };

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submitInFlightRef = useRef(false);
  const lastSubmittedAtRef = useRef(0);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitInFlightRef.current || isSubmitting || Date.now() - lastSubmittedAtRef.current < 500) {
      return;
    }

    const validationErrors = validateExperimentDraft(current);
    if (validationErrors.length > 0) {
      setError(validationErrors.join(' '));
      return;
    }

    if (!isAuthenticated) {
      setError('Authentication required: enter an API key before launching an experiment.');
      onRequestAuth?.();
      return;
    }

    submitInFlightRef.current = true;
    setIsSubmitting(true);
    setError(null);

    const payload: ExperimentCreatePayload = {
      name: current.name.trim(),
      description: current.description.trim() || undefined,
      research_question: current.researchQuestion.trim() || undefined,
      start_date: current.startDate,
      end_date: current.endDate,
      lat_min: current.latMin,
      lat_max: current.latMax,
      lon_min: current.lonMin,
      lon_max: current.lonMax,
      analysis_spec: {
        harmonic_period_days: 365.25,
        min_observations: current.minObservations,
        bootstrap_replications: current.bootstrapReps,
        prot_threshold: current.protThreshold,
        operational_phase_cutoff: 0.05,
        evaluate_seasonal_diagnostic: current.evaluateSeasonalDiagnostic,
        seasonal_diagnostic_alpha: current.seasonalDiagnosticAlpha,
        seasonal_diagnostic_bootstraps: current.seasonalDiagnosticBootstraps,
        seasonal_diagnostic_seed: current.seasonalDiagnosticSeed,
        model_specification: current.modelSpecification ?? 'model_a',
      },
      global_seed: current.globalSeed,
      use_fast_synthetic: current.useFastSynthetic,
      temporal_resolutions: current.temporalResolutions,
      spatial_resolutions: current.spatialResolutions,
      spatial_subdomains: current.spatialSubdomains.map((sub) => ({
        lat_min: sub.latMin,
        lat_max: sub.latMax,
        lon_min: sub.lonMin,
        lon_max: sub.lonMax,
      })),
      sampling_densities: current.samplingDensities,
      sampling_strategy: current.samplingStrategy,
      sampling_seed: current.samplingSeed,
      seasonal_selections: (current.seasonalSelections ?? []).map((s) =>
        s === 'JJAS' ? [6, 7, 8, 9] :
        s === 'DJF'  ? [12, 1, 2]   :
        s === 'MAM'  ? [3, 4, 5]    :
        s === 'OND'  ? [10, 11, 12] : []
      ).filter((arr) => arr.length > 0),
    };

    try {
      const res = await api.createExperiment(payload);
      lastSubmittedAtRef.current = Date.now();
      onExperimentCreated(res.experiment_id);
    } catch (err: unknown) {
      setError(extractFastApiErrorMessage(err));
    } finally {
      submitInFlightRef.current = false;
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-6 max-w-5xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      <div className="border-b border-slate-800 pb-4">
        <div className="flex items-center space-x-2 text-xs font-mono text-blue-400">
          <Sliders className="w-4 h-4" />
          <span>EXPERIMENT SPECIFICATION</span>
        </div>
        <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
          Configure Controlled Representation Experiment
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Specify geographic support, temporal horizon, and statistical inference thresholds matching backend contracts.
        </p>
      </div>

      <ScientificScopeDisclosure
        capabilities={capabilities}
        capabilitiesLoading={capabilitiesLoading}
        capabilitiesError={capabilitiesError}
        context="configure"
        variant="compact"
      />

      {error && (
        <div
          role="alert"
          className="p-4 rounded-lg border border-rose-800 bg-rose-950/30 text-rose-300 flex items-start space-x-3 text-xs"
        >
          <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold">Validation / Submission Error: </span>
            <span className="font-mono">{error}</span>
          </div>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="space-y-6">
        {/* Experiment Identity */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-200 flex items-center space-x-2">
            <Settings2 className="w-4 h-4 text-blue-400" />
            <span>Experiment Metadata &amp; Data Source Mode</span>
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <div className="md:col-span-2 space-y-1.5">
              <label htmlFor="exp-name" className="text-slate-300 font-medium">
                Experiment Name
              </label>
              <input
                id="exp-name"
                type="text"
                value={current.name}
                onChange={(e) => updateField('name', e.target.value)}
                required
                minLength={3}
                maxLength={120}
                className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 focus:border-blue-500 focus:outline-none text-slate-100 font-sans"
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="exp-seed" className="text-slate-300 font-medium">
                PRNG Global Seed
              </label>
              <input
                id="exp-seed"
                type="number"
                min={0}
                step={1}
                value={Number.isNaN(current.globalSeed) ? '' : current.globalSeed}
                onChange={(e) => updateField('globalSeed', parseInt(e.target.value, 10))}
                className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 focus:border-blue-500 focus:outline-none text-slate-100 font-mono"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            <div className="space-y-1.5">
              <label htmlFor="exp-research-question" className="text-slate-300 font-medium">
                Scientific Research Question (Optional)
              </label>
              <input
                id="exp-research-question"
                type="text"
                maxLength={500}
                placeholder="e.g. Does Bay of Bengal warming hold across coarsening and 25% sampling?"
                value={current.researchQuestion}
                onChange={(e) => updateField('researchQuestion', e.target.value)}
                className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 focus:border-blue-500 focus:outline-none text-slate-100 font-sans"
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="exp-description" className="text-slate-300 font-medium">
                Experiment Description / Notes (Optional)
              </label>
              <input
                id="exp-description"
                type="text"
                maxLength={1000}
                placeholder="Notes on hypothesis, period, or observational justification"
                value={current.description}
                onChange={(e) => updateField('description', e.target.value)}
                className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 focus:border-blue-500 focus:outline-none text-slate-100 font-sans"
              />
            </div>
          </div>

          <div className="pt-2">
            <label className="flex items-start space-x-3 p-3 rounded-lg border border-slate-800 bg-slate-950/60 cursor-pointer">
              <input
                id="exp-synthetic-toggle"
                type="checkbox"
                checked={current.useFastSynthetic}
                onChange={(e) => updateField('useFastSynthetic', e.target.checked)}
                className="rounded border-slate-700 text-blue-600 focus:ring-blue-500 bg-slate-900 w-4 h-4 mt-0.5"
              />
              <div className="text-xs">
                <span className="font-semibold text-slate-200">
                  Use Synthetic Demonstration Mode (Optional — Off by default; Real NOAA OISST v2.1 is default)
                </span>
                <p className="text-slate-400 text-[11px] mt-0.5">
                  When unchecked (recommended for scientific evaluation), experiments assemble genuine NOAA OISST v2.1 observations and never fall back silently to synthetic fields.
                </p>
              </div>
            </label>
          </div>
        </div>

        {/* Spatial & Temporal Constraints */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-200 flex items-center space-x-2">
            <Calendar className="w-4 h-4 text-emerald-400" />
            <span>Spatiotemporal Bounds</span>
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-xs font-mono">
            <div className="space-y-1.5">
              <label htmlFor="exp-start-date" className="text-slate-300 font-medium font-sans">
                Start Date
              </label>
              <input
                id="exp-start-date"
                type="date"
                value={current.startDate}
                onChange={(e) => updateField('startDate', e.target.value)}
                className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 text-slate-100"
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="exp-end-date" className="text-slate-300 font-medium font-sans">
                End Date
              </label>
              <input
                id="exp-end-date"
                type="date"
                value={current.endDate}
                onChange={(e) => updateField('endDate', e.target.value)}
                className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 text-slate-100"
              />
            </div>
            <div className="space-y-1.5">
              <span className="text-slate-300 font-medium font-sans block">Latitude Min / Max (°N)</span>
              <div className="flex space-x-2">
                <input
                  aria-label="Latitude Min"
                  type="number"
                  step="0.25"
                  min={-90}
                  max={90}
                  value={Number.isNaN(current.latMin) ? '' : current.latMin}
                  onChange={(e) => updateField('latMin', parseFloat(e.target.value))}
                  className="w-1/2 px-2 py-2 rounded bg-slate-950 border border-slate-800 text-slate-100"
                />
                <input
                  aria-label="Latitude Max"
                  type="number"
                  step="0.25"
                  min={-90}
                  max={90}
                  value={Number.isNaN(current.latMax) ? '' : current.latMax}
                  onChange={(e) => updateField('latMax', parseFloat(e.target.value))}
                  className="w-1/2 px-2 py-2 rounded bg-slate-950 border border-slate-800 text-slate-100"
                />
              </div>
            </div>
            <div className="space-y-1.5">
              <span className="text-slate-300 font-medium font-sans block">Longitude Min / Max (°E)</span>
              <div className="flex space-x-2">
                <input
                  aria-label="Longitude Min"
                  type="number"
                  step="0.25"
                  min={-180}
                  max={360}
                  value={Number.isNaN(current.lonMin) ? '' : current.lonMin}
                  onChange={(e) => updateField('lonMin', parseFloat(e.target.value))}
                  className="w-1/2 px-2 py-2 rounded bg-slate-950 border border-slate-800 text-slate-100"
                />
                <input
                  aria-label="Longitude Max"
                  type="number"
                  step="0.25"
                  min={-180}
                  max={360}
                  value={Number.isNaN(current.lonMax) ? '' : current.lonMax}
                  onChange={(e) => updateField('lonMax', parseFloat(e.target.value))}
                  className="w-1/2 px-2 py-2 rounded bg-slate-950 border border-slate-800 text-slate-100"
                />
              </div>
            </div>
          </div>
          <p className="text-[11px] text-slate-500 font-mono">
            Note: Subdomains targeting 1.00° spatial coarsening (REP_4) require 0.25° cell counts divisible by 4 (e.g., whole-degree spans).
          </p>
        </div>

        {/* Statistical Equivalence & Inference Spec */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-200 flex items-center space-x-2">
            <Sliders className="w-4 h-4 text-purple-400" />
            <span>Statistical Inference &amp; Stability Thresholds</span>
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs font-mono">
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label htmlFor="exp-prot" className="text-slate-300 font-medium font-sans">
                  Equivalence Margin (PROT)
                </label>
                <span className="text-[10px] text-blue-400 font-mono">
                  &plusmn;{Number.isFinite(current.protThreshold) ? current.protThreshold : '--'} °C/yr
                </span>
              </div>
              <input
                id="exp-prot"
                type="number"
                step="0.001"
                min="0.001"
                max="0.100"
                value={Number.isNaN(current.protThreshold) ? '' : current.protThreshold}
                onChange={(e) => updateField('protThreshold', parseFloat(e.target.value))}
                className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 text-slate-100 font-mono"
              />
              <span className="text-[10px] text-slate-500 font-sans block">
                Approved range [0.001, 0.100] °C/yr; default 0.010 °C/yr.
              </span>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="exp-bootstraps" className="text-slate-300 font-medium font-sans">
                Bootstrap Replications (B)
              </label>
              <input
                id="exp-bootstraps"
                type="number"
                min="10"
                max="1000"
                step="10"
                value={Number.isNaN(current.bootstrapReps) ? '' : current.bootstrapReps}
                onChange={(e) => updateField('bootstrapReps', parseInt(e.target.value, 10))}
                className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 text-slate-100 font-mono"
              />
              <span className="text-[10px] text-slate-500 font-sans block">
                Validated backend bounds: 10–1,000 circular block bootstrap resamples.
              </span>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="exp-min-obs" className="text-slate-300 font-medium font-sans">
                Min Observations per Cell (N_min)
              </label>
              <input
                id="exp-min-obs"
                type="number"
                min="4"
                max="1000"
                value={Number.isNaN(current.minObservations) ? '' : current.minObservations}
                onChange={(e) => updateField('minObservations', parseInt(e.target.value, 10))}
                className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 text-slate-100 font-mono"
              />
              <span className="text-[10px] text-slate-500 font-sans block">
                Backend range: 4–1,000 valid timestamps for harmonic fit.
              </span>
            </div>
          </div>

          {/* Harmonic regression model specification (SDR-012 / MODEL-B-UI) */}
          <div className="pt-3 border-t border-slate-800/80 space-y-2">
            <div className="text-xs font-semibold text-slate-200">Harmonic Regression Model</div>
            <div className="flex items-start gap-6 text-xs font-mono">
              {(['model_a', 'model_b'] as const).map((m) => (
                <label key={m} className="flex items-start gap-2 cursor-pointer">
                  <input
                    type="radio"
                    name="modelSpecification"
                    value={m}
                    checked={(current.modelSpecification ?? 'model_a') === m}
                    onChange={() => updateField('modelSpecification', m)}
                    className="mt-0.5 text-blue-600"
                  />
                  <span className="text-slate-200">
                    {m === 'model_a' ? (
                      <>
                        <span className="font-bold">model_a</span>
                        <span className="text-slate-400 ml-1">(annual cycle · default · SDR-015)</span>
                      </>
                    ) : (
                      <>
                        <span className="font-bold">model_b</span>
                        <span className="text-slate-400 ml-1">(annual + semiannual · SDR-012 primary estimate · similar warming direction to Model A; bandwidth-robust significance)</span>
                      </>
                    )}
                  </span>
                </label>
              ))}
            </div>
            {(current.modelSpecification ?? 'model_a') === 'model_b' && (
              <p className="text-[10px] text-amber-400 font-sans">
                Model B: trend +0.057467 °C/yr (annual + semiannual harmonic). Established as
                significantly different from zero at all tested HAC bandwidths (p = 0.025 at m = 90 lags).
                R² = 0.818 vs 0.441 for Model A; held-out RMSE 30–52% lower every year 2021–2025.
                Preferred for bandwidth-robust inference. Model A remains the production default for
                reproducibility of stored experiments (SDR-012).
              </p>
            )}
          </div>

          {/* Supported Seasonal Diagnostic Configuration */}
          <div className="pt-3 border-t border-slate-800/80 space-y-3">
            <div className="flex items-center justify-between">
              <label className="flex items-center space-x-2 text-xs text-slate-200 cursor-pointer">
                <input
                  id="exp-seasonal-diag-toggle"
                  type="checkbox"
                  checked={current.evaluateSeasonalDiagnostic}
                  onChange={(e) => updateField('evaluateSeasonalDiagnostic', e.target.checked)}
                  className="rounded border-slate-700 bg-slate-900 text-blue-600"
                />
                <Activity className="w-3.5 h-3.5 text-cyan-400" />
                <span className="font-semibold">Evaluate Null-Imposed Sieve Bootstrap Seasonal Diagnostic</span>
              </label>
              <span className="text-[10px] font-mono text-slate-400">0.05 °C reference remains exploratory &amp; non-gating</span>
            </div>

            {current.evaluateSeasonalDiagnostic && (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs font-mono">
                <div className="space-y-1">
                  <label htmlFor="exp-diag-alpha" className="text-slate-300 font-sans font-medium">
                    Diagnostic Alpha (&alpha;)
                  </label>
                  <input
                    id="exp-diag-alpha"
                    type="number"
                    step="0.005"
                    min="0.001"
                    max="0.10"
                    value={Number.isNaN(current.seasonalDiagnosticAlpha) ? '' : current.seasonalDiagnosticAlpha}
                    onChange={(e) => updateField('seasonalDiagnosticAlpha', parseFloat(e.target.value))}
                    className="w-full px-3 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="exp-diag-bootstraps" className="text-slate-300 font-sans font-medium">
                    Sieve Bootstraps (B_diag)
                  </label>
                  <input
                    id="exp-diag-bootstraps"
                    type="number"
                    min="99"
                    max="20000"
                    step="100"
                    value={
                      Number.isNaN(current.seasonalDiagnosticBootstraps)
                        ? ''
                        : current.seasonalDiagnosticBootstraps
                    }
                    onChange={(e) => updateField('seasonalDiagnosticBootstraps', parseInt(e.target.value, 10))}
                    className="w-full px-3 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor="exp-diag-seed" className="text-slate-300 font-sans font-medium">
                    Diagnostic RNG Seed
                  </label>
                  <input
                    id="exp-diag-seed"
                    type="number"
                    min="0"
                    step={1}
                    value={Number.isNaN(current.seasonalDiagnosticSeed) ? '' : current.seasonalDiagnosticSeed}
                    onChange={(e) => updateField('seasonalDiagnosticSeed', parseInt(e.target.value, 10))}
                    className="w-full px-3 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
                  />
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Configurable Multi-Dimension Representation Suite */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-200 flex items-center space-x-2">
              <Layers className="w-4 h-4 text-blue-400" />
              <span>Multi-Dimension Representation Suite (Spatial, Temporal &amp; Sampling)</span>
            </h2>
            <span className="inline-flex items-center space-x-1.5 text-[11px] text-blue-300 font-mono">
              <Lock className="w-3 h-3" />
              <span>
                1 Baseline (REP_0) + {selectedAlternativeCount} Alternative(s) &bull; {selectedAlternativeCount} Comparison(s)
              </span>
            </span>
          </div>

          <p className="text-[11px] text-slate-400">
            REP_0 (0.25° daily, 100% valid observations) is always anchored as the baseline finding. Method A
            (<code className="font-mono text-slate-300">se_choice=&quot;auto&quot;</code>) is the authoritative default and
            evaluates equivalence within &plusmn;{current.protThreshold.toFixed(3)} °C/yr. Method B is permitted only when all
            seven applicability clauses pass; sampling-density alternatives fail the identical-daily-observations clause.
          </p>

          <div
            data-testid="configure-capability-note"
            className="text-[10px] text-slate-500 leading-relaxed"
          >
            Capability badges are derived from the canonical capability metadata. “Documented:” means the
            capability API was unavailable and the documented fallback profile is shown; visible configuration
            controls do not establish execution capability.
          </div>

          <div
            data-testid="configure-representation-counts"
            className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-[11px] text-slate-300 space-y-1"
          >
            <div className="font-mono text-[10px] uppercase text-slate-400">Representation counts</div>
            <div>
              Standard OAT suite:{' '}
              <strong className="text-slate-100">{STANDARD_OAT_REPRESENTATION_COUNT} representations</strong> (REP_0 +{' '}
              {STANDARD_OAT_REPRESENTATION_COUNT - 1} standard alternatives). Configured defaults:{' '}
              <strong className="text-slate-100">{CONFIGURED_DEFAULT_REPRESENTATION_COUNT} representations</strong>{' '}
              (REP_0 + {DEFAULT_CONFIG_DRAFT.temporalResolutions.length} temporal +{' '}
              {DEFAULT_CONFIG_DRAFT.spatialResolutions.length} spatial +{' '}
              {DEFAULT_CONFIG_DRAFT.samplingDensities.length} sampling alternatives, where applicable).
            </div>
            <div>
              Currently selected:{' '}
              <strong className="text-slate-100">{selectedRepresentationCount}</strong> representation(s) = REP_0 +{' '}
              {selectedAlternativeCount} alternative(s). Configured, selected and executed counts differ when optional
              dimensions are left unselected, rejected during validation, or fail execution.
            </div>
          </div>

          <div
            data-testid="configure-method-sampling-disclosure"
            className="rounded-lg border border-indigo-900/60 bg-indigo-950/20 p-3 text-[11px] text-slate-300 space-y-2"
          >
            <div className="font-mono text-[10px] uppercase font-bold text-indigo-300">
              Method A / Method B and sampling reproducibility
            </div>
            <p>
              Method A remains authoritative under <code className="font-mono">se_choice=&quot;auto&quot;</code> until
              SDR-009 ratification. Method B (common-calendar Moving Block Bootstrap) is not claimed as applied merely
              because it is configured or considered. Its seven binding clauses are:
            </p>
            <ul className="list-disc pl-4 space-y-0.5 text-[10px] text-slate-400">
              {METHOD_B_CLAUSES.map((clause) => (
                <li key={clause.id}>{clause.label}</li>
              ))}
            </ul>
            <p className="text-[10px] text-slate-400">
              <span className="font-mono text-slate-300">Method A purpose:</span> {METHOD_PURPOSE.methodA}{' '}
              <span className="font-mono text-slate-300">Method B purpose:</span> {METHOD_PURPOSE.methodB}
            </p>
            <p className="text-[10px] text-amber-200/90">{METHOD_PURPOSE.nonSuperiority}</p>
            <p>
              Sampling uses <strong>{SAMPLING_DEFAULTS.rng}</strong> with <code className="font-mono">replace=False</code>,
              seed {SAMPLING_DEFAULTS.samplingSeed}. {SAMPLING_DEFAULTS.independenceNote} Canonical analysis defaults:
              PROT {SAMPLING_DEFAULTS.protThreshold}, bootstrap replications {SAMPLING_DEFAULTS.bootstrapReplications},
              minimum observations {SAMPLING_DEFAULTS.minObservations}, diagnostic alpha {SAMPLING_DEFAULTS.diagnosticAlpha},
              sieve bootstraps {SAMPLING_DEFAULTS.sieveBootstraps}, diagnostic seed {SAMPLING_DEFAULTS.diagnosticSeed}.
            </p>
            <p className="text-[10px] text-amber-200/90">
              These are methodological settings and exploratory diagnostics; they are not accepted calibration or
              empirical validation.
            </p>
          </div>

          {/* Mandatory Baseline */}
          <div className="p-3 rounded-lg border border-blue-500/60 bg-blue-950/30 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div>
              <div className="font-mono font-bold text-slate-100">REP_0 &bull; Baseline Daily 0.25° (100% Observations)</div>
              <div className="text-[11px] text-slate-400">Mandatory empirical anchor held invariant during comparisons.</div>
            </div>
            <span
              title="Mandatory empirical anchor; this badge is not a capability claim."
              className="text-[10px] font-mono px-2 py-0.5 rounded bg-blue-500/20 text-blue-300 border border-blue-500/40 font-bold"
            >
              BASELINE • ANCHORED
            </span>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
            {/* Temporal Scale */}
            <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/50 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-200">Temporal Scale Alternatives</span>
                <span
                  data-testid="configure-capability-temporal_resolution"
                  data-capability={temporalCapability.executionCapability}
                  data-capability-source={capabilitySource}
                  className={`text-[10px] font-mono px-1.5 py-0.5 rounded border ${
                    CAPABILITY_BADGE_TONE[temporalCapability.executionCapability] ??
                    CAPABILITY_BADGE_TONE.NOT_REPORTED
                  }`}
                >
                  {temporalCapability.label}
                </span>
              </div>
              <div className="space-y-2">
                {TEMPORAL_OPTIONS.map((opt) => {
                  const checked = current.temporalResolutions.includes(opt.value);
                  return (
                    <label
                      key={opt.repId}
                      className="flex items-start space-x-2.5 p-2 rounded border border-slate-800/80 bg-slate-900/40 cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        aria-label={`Temporal ${opt.label}`}
                        checked={checked}
                        onChange={() => toggleTemporal(opt.value)}
                        className="mt-0.5 rounded border-slate-700 bg-slate-900 text-blue-600"
                      />
                      <div>
                        <div className="font-mono font-bold text-slate-200">
                          {opt.repId} &bull; {opt.label}
                        </div>
                        <div className="text-[10px] text-slate-400">{opt.desc}</div>
                      </div>
                    </label>
                  );
                })}
              </div>
            </div>

            {/* Temporal Window — Seasonal Selections */}
            <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/50 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-200">Temporal Window — Seasonal Selections</span>
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded border border-blue-700 text-blue-400 bg-blue-900/30">
                  EXECUTABLE
                </span>
              </div>
              <p className="text-[10px] text-slate-400">
                Select one or more seasons to compare against the full-year baseline (temporal_window dimension).
                Each season is a separate alternative. Daily cadence only; ≥365.25-day span required.
                INCONCLUSIVE is expected with 5 years of data (insufficient SE for ±0.010 °C/yr margin).
              </p>
              <div className="grid grid-cols-2 gap-2">
                {(['JJAS', 'DJF', 'MAM', 'OND'] as const).map((s) => {
                  const months: Record<string, string> = {
                    JJAS: 'Jun–Sep', DJF: 'Dec–Feb', MAM: 'Mar–May', OND: 'Oct–Dec',
                  };
                  const checked = (current.seasonalSelections ?? []).includes(s);
                  return (
                    <label
                      key={s}
                      className="flex items-center space-x-2 p-2 rounded border border-slate-800/80 bg-slate-900/40 cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        aria-label={`Season ${s}`}
                        checked={checked}
                        onChange={() => {
                          const cur = current.seasonalSelections ?? [];
                          updateField(
                            'seasonalSelections',
                            checked ? cur.filter((x) => x !== s) : [...cur, s]
                          );
                        }}
                        className="rounded border-slate-700 bg-slate-900 text-blue-600"
                      />
                      <div>
                        <div className="font-mono font-bold text-slate-200 text-xs">{s}</div>
                        <div className="text-[10px] text-slate-400">{months[s]}</div>
                      </div>
                    </label>
                  );
                })}
              </div>
            </div>

            {/* Spatial Scale */}
            <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/50 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-200">Spatial Scale Alternatives</span>
                <span
                  data-testid="configure-capability-spatial_resolution"
                  data-capability={spatialCapability.executionCapability}
                  data-capability-source={capabilitySource}
                  className={`text-[10px] font-mono px-1.5 py-0.5 rounded border ${
                    CAPABILITY_BADGE_TONE[spatialCapability.executionCapability] ??
                    CAPABILITY_BADGE_TONE.NOT_REPORTED
                  }`}
                >
                  {spatialCapability.label}
                </span>
              </div>
              <div className="space-y-2">
                {SPATIAL_OPTIONS.map((opt) => {
                  const checked = current.spatialResolutions.some((s) => Math.abs(s - opt.value) < 1e-6);
                  return (
                    <label
                      key={opt.repId}
                      className="flex items-start space-x-2.5 p-2 rounded border border-slate-800/80 bg-slate-900/40 cursor-pointer"
                    >
                      <input
                        type="checkbox"
                        aria-label={`Spatial ${opt.label}`}
                        checked={checked}
                        onChange={() => toggleSpatial(opt.value)}
                        className="mt-0.5 rounded border-slate-700 bg-slate-900 text-purple-600"
                      />
                      <div>
                        <div className="font-mono font-bold text-slate-200">
                          {opt.repId} &bull; {opt.label}
                        </div>
                        <div className="text-[10px] text-slate-400">{opt.desc}</div>
                      </div>
                    </label>
                  );
                })}
              </div>
            </div>

            {/* Sampling Density */}
            <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/50 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-200">Sampling Density Alternatives</span>
                <span
                  data-testid="configure-capability-sampling_density"
                  data-capability={samplingCapability.executionCapability}
                  data-capability-source={capabilitySource}
                  className={`text-[10px] font-mono px-1.5 py-0.5 rounded border ${
                    CAPABILITY_BADGE_TONE[samplingCapability.executionCapability] ??
                    CAPABILITY_BADGE_TONE.NOT_REPORTED
                  }`}
                >
                  {samplingCapability.label}
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {SAMPLING_PRESETS.map((opt) => {
                  const checked = current.samplingDensities.some((d) => Math.abs(d - opt.value) < 1e-6);
                  return (
                    <label
                      key={opt.repId}
                      className={`inline-flex items-center space-x-1.5 px-2.5 py-1.5 rounded border text-[11px] font-mono cursor-pointer ${
                        checked
                          ? 'border-cyan-500/60 bg-cyan-950/40 text-cyan-200'
                          : 'border-slate-800 bg-slate-900/40 text-slate-400'
                      }`}
                    >
                      <input
                        type="checkbox"
                        aria-label={`Sampling ${opt.label}`}
                        checked={checked}
                        onChange={() => toggleSampling(opt.value)}
                        className="rounded border-slate-700 bg-slate-900 text-cyan-600"
                      />
                      <span>{opt.label}</span>
                    </label>
                  );
                })}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1 font-mono text-[11px]">
                <div className="space-y-1">
                  <label htmlFor="exp-sampling-strategy" className="text-slate-300 font-sans block">
                    Sampling Strategy
                  </label>
                  <select
                    id="exp-sampling-strategy"
                    value={current.samplingStrategy}
                    onChange={(e) => updateField('samplingStrategy', e.target.value as SamplingStrategyOption)}
                    className="w-full px-2 py-1.5 rounded bg-slate-900 border border-slate-800 text-slate-100"
                  >
                    <option value="stratified_observation">Stratified Daily Cell-Obs (Recommended)</option>
                    <option value="spatial_pixel">Spatial Pixel Subset</option>
                    <option value="temporal_random">Temporal Date Subset</option>
                  </select>
                </div>
                <div className="space-y-1">
                  <label htmlFor="exp-sampling-seed" className="text-slate-300 font-sans block">
                    Sampling PRNG Seed
                  </label>
                  <input
                    id="exp-sampling-seed"
                    type="number"
                    min={0}
                    step={1}
                    value={Number.isNaN(current.samplingSeed) ? '' : current.samplingSeed}
                    onChange={(e) => updateField('samplingSeed', parseInt(e.target.value, 10))}
                    className="w-full px-2 py-1.5 rounded bg-slate-900 border border-slate-800 text-slate-100"
                  />
                </div>
              </div>
              <p className="text-[10px] text-slate-500">
                Uses genuine observations only (no interpolation/zero-filling); same-cadence PMBB on common daily support, Method B disallowed.
              </p>
            </div>
          </div>

          {/* Nested Spatial Subdomains */}
          <div className="p-3.5 rounded-lg border border-slate-800 bg-slate-950/50 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="font-semibold text-slate-200">Nested Spatial Subdomains</span>
                <p className="text-[10px] text-slate-400 mt-0.5">
                  Daily 0.25° restrictions of the same evidence, strictly nested and grid-aligned. The
                  estimand is the area-weighted subdomain mean, so each comparison is a controlled
                  geographic-sensitivity test rather than an identical-support replicate.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-300 border border-amber-500/30">
                  CONTROLLED
                </span>
                <span
                  data-testid="configure-capability-spatial_subdomain"
                  data-capability={subdomainCapability.executionCapability}
                  data-capability-source={capabilitySource}
                  className={`text-[10px] font-mono px-1.5 py-0.5 rounded border ${
                    CAPABILITY_BADGE_TONE[subdomainCapability.executionCapability] ??
                    CAPABILITY_BADGE_TONE.NOT_REPORTED
                  }`}
                >
                  {subdomainCapability.label}
                </span>
              </div>
            </div>

            {current.spatialSubdomains.length > 0 ? (
              <ul className="flex flex-wrap gap-2" aria-label="Selected spatial subdomains">
                {current.spatialSubdomains.map((sub, idx) => (
                  <li
                    key={`${sub.latMin}-${sub.latMax}-${sub.lonMin}-${sub.lonMax}`}
                    className="inline-flex items-center space-x-2 px-2.5 py-1.5 rounded border border-amber-500/40 bg-amber-950/20 text-[11px] font-mono text-amber-200"
                  >
                    <span>
                      {sub.latMin}–{sub.latMax}°N, {sub.lonMin}–{sub.lonMax}°E
                    </span>
                    <button
                      type="button"
                      aria-label={`Remove subdomain ${sub.latMin}-${sub.latMax}N ${sub.lonMin}-${sub.lonMax}E`}
                      onClick={() => removeSubdomain(idx)}
                      className="text-amber-300/80 hover:text-amber-100 font-bold"
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-[11px] text-slate-500">
                No subdomains selected. Add one below to run a geographic-sensitivity alternative.
              </p>
            )}

            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 font-mono text-[11px]">
              <div className="space-y-1">
                <label htmlFor="exp-subdomain-lat-min" className="text-slate-300 font-sans block">
                  Subdomain Lat Min (°N)
                </label>
                <input
                  id="exp-subdomain-lat-min"
                  type="number"
                  step="0.25"
                  min={-90}
                  max={90}
                  value={Number.isNaN(subdomainForm.latMin) ? '' : subdomainForm.latMin}
                  onChange={(e) => updateSubdomainForm('latMin', parseFloat(e.target.value))}
                  className="w-full px-2 py-1.5 rounded bg-slate-900 border border-slate-800 text-slate-100"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="exp-subdomain-lat-max" className="text-slate-300 font-sans block">
                  Subdomain Lat Max (°N)
                </label>
                <input
                  id="exp-subdomain-lat-max"
                  type="number"
                  step="0.25"
                  min={-90}
                  max={90}
                  value={Number.isNaN(subdomainForm.latMax) ? '' : subdomainForm.latMax}
                  onChange={(e) => updateSubdomainForm('latMax', parseFloat(e.target.value))}
                  className="w-full px-2 py-1.5 rounded bg-slate-900 border border-slate-800 text-slate-100"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="exp-subdomain-lon-min" className="text-slate-300 font-sans block">
                  Subdomain Lon Min (°E)
                </label>
                <input
                  id="exp-subdomain-lon-min"
                  type="number"
                  step="0.25"
                  min={-180}
                  max={360}
                  value={Number.isNaN(subdomainForm.lonMin) ? '' : subdomainForm.lonMin}
                  onChange={(e) => updateSubdomainForm('lonMin', parseFloat(e.target.value))}
                  className="w-full px-2 py-1.5 rounded bg-slate-900 border border-slate-800 text-slate-100"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="exp-subdomain-lon-max" className="text-slate-300 font-sans block">
                  Subdomain Lon Max (°E)
                </label>
                <input
                  id="exp-subdomain-lon-max"
                  type="number"
                  step="0.25"
                  min={-180}
                  max={360}
                  value={Number.isNaN(subdomainForm.lonMax) ? '' : subdomainForm.lonMax}
                  onChange={(e) => updateSubdomainForm('lonMax', parseFloat(e.target.value))}
                  className="w-full px-2 py-1.5 rounded bg-slate-900 border border-slate-800 text-slate-100"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[10px] text-slate-500">
                Requires 0.25°-aligned edges inside the baseline bounds and at least one cell per axis.
              </span>
              <button
                type="button"
                onClick={addSubdomain}
                disabled={subdomainFormErrors.length > 0 || subdomainFormIsDuplicate}
                className="px-3 py-1.5 rounded border border-amber-600/60 bg-amber-600/10 text-amber-200 text-[11px] font-medium hover:bg-amber-600/20 transition disabled:opacity-40 disabled:cursor-not-allowed"
              >
                Add Subdomain
              </button>
            </div>
            {subdomainFormErrors.length > 0 && (
              <p role="status" className="text-[10px] text-rose-400">
                {subdomainFormErrors.join(' ')}
              </p>
            )}
            {subdomainFormErrors.length === 0 && subdomainFormIsDuplicate && (
              <p role="status" className="text-[10px] text-rose-400">
                This subdomain is already selected.
              </p>
            )}
          </div>

          {/* Explicit Multisource Capability & Inferential Scope Boundaries */}
          <div
            data-testid="configure-scope-boundaries"
            className="pt-2 border-t border-slate-800/80 flex flex-wrap items-center gap-2 text-[10px] font-mono"
          >
            <span className="text-slate-400">Multisource &amp; Inferential Scope:</span>
            <span className="px-2 py-0.5 rounded bg-cyan-950/40 border border-cyan-800/60 text-cyan-300">
              ARGO / RAMA Ingestion, Depth Inspection &amp; Colocation: AVAILABLE (Phase 4B Multisource Diagnostic Only)
            </span>
            <span className="px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-slate-400">
              Cross-Sensor / Subsurface Depth TOST Inference: UNSUPPORTED
            </span>
            <span className="px-2 py-0.5 rounded bg-slate-950 border border-slate-800 text-slate-400">
              Multi-Sensor Satellite Fusion: UNSUPPORTED
            </span>
          </div>
        </div>

        {/* Submit Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
          <div className="flex items-center space-x-2 text-xs text-slate-400">
            <Info className="w-4 h-4 text-blue-400" />
            <span>All run parameters are canonicalized into an RFC 8785 manifest hash for auditability.</span>
          </div>
          <div className="flex items-center space-x-3">
            <button
              type="button"
              onClick={handleResetDefaults}
              disabled={isSubmitting}
              className="px-4 py-2.5 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 text-slate-200 font-medium text-sm transition disabled:opacity-50"
            >
              Reset Defaults
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="inline-flex items-center space-x-2 px-6 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 active:bg-blue-700 text-white font-medium text-sm shadow-md transition disabled:opacity-50"
            >
              <Play className="w-4 h-4 fill-current" />
              <span>{isSubmitting ? 'Launching Process Worker...' : 'Launch Experiment'}</span>
            </button>
          </div>
        </div>
      </form>
    </div>
  );
};
