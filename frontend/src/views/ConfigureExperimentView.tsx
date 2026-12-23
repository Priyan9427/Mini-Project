import React, { useState } from 'react';
import { Play, KeyRound, AlertTriangle, ChevronDown, ChevronRight } from 'lucide-react';
import { api, extractFastApiErrorMessage } from '../api/client';
import { useMutation, useQueryClient } from '@tanstack/react-query';

interface Props {
  onExperimentCreated: (id: string) => void;
  isAuthenticated: boolean;
  onRequestAuth: () => void;
}

type ModelSpec = 'model_a' | 'model_b';

interface FormState {
  name: string;
  research_question: string;
  start_date: string;
  end_date: string;
  lat_min: string;
  lat_max: string;
  lon_min: string;
  lon_max: string;
  use_fast_synthetic: boolean;
  temporal_resolutions: Array<'weekly' | 'monthly'>;
  spatial_resolutions: number[];
  model_specification: ModelSpec;
  bootstrap_replications: number;
  prot_threshold: number;
}

const DEFAULT: FormState = {
  name: 'Bay of Bengal Pilot',
  research_question: '',
  start_date: '2021-01-01',
  end_date: '2025-12-31',
  lat_min: '5',
  lat_max: '15',
  lon_min: '80',
  lon_max: '90',
  use_fast_synthetic: false,
  temporal_resolutions: ['weekly', 'monthly'],
  spatial_resolutions: [0.5, 1.0],
  model_specification: 'model_a',
  bootstrap_replications: 200,
  prot_threshold: 0.010,
};

export const ConfigureExperimentView: React.FC<Props> = ({
  onExperimentCreated,
  isAuthenticated,
  onRequestAuth,
}) => {
  const [form, setForm] = useState<FormState>(DEFAULT);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const client = useQueryClient();

  const clientError = (() => {
    if (!form.name.trim()) return 'Experiment name is required.';
    if (form.start_date && form.end_date && form.start_date >= form.end_date)
      return 'End date must be after start date.';
    const latMin = parseFloat(form.lat_min);
    const latMax = parseFloat(form.lat_max);
    const lonMin = parseFloat(form.lon_min);
    const lonMax = parseFloat(form.lon_max);
    if (!isFinite(latMin) || !isFinite(latMax) || !isFinite(lonMin) || !isFinite(lonMax))
      return 'All coordinate fields must be valid numbers.';
    if (latMin >= latMax) return 'Lat Max must be greater than Lat Min.';
    if (lonMin >= lonMax) return 'Lon Max must be greater than Lon Min.';
    if (form.temporal_resolutions.length === 0) return 'Select at least one temporal resolution.';
    if (form.spatial_resolutions.length === 0) return 'Select at least one spatial resolution.';
    return null;
  })();

  const mutation = useMutation({
    mutationFn: () =>
      api.createExperiment({
        name: form.name.trim() || DEFAULT.name,
        research_question: form.research_question.trim() || undefined,
        start_date: form.start_date,
        end_date: form.end_date,
        lat_min: parseFloat(form.lat_min),
        lat_max: parseFloat(form.lat_max),
        lon_min: parseFloat(form.lon_min),
        lon_max: parseFloat(form.lon_max),
        use_fast_synthetic: form.use_fast_synthetic,
        temporal_resolutions: form.temporal_resolutions,
        spatial_resolutions: form.spatial_resolutions,
        analysis_spec: {
          harmonic_period_days: 365.25,
          min_observations: 30,
          bootstrap_replications: form.bootstrap_replications,
          prot_threshold: form.prot_threshold,
          operational_phase_cutoff: 0.05,
          model_specification: form.model_specification,
        },
        global_seed: 42,
      }),
    onSuccess: (data) => {
      client.invalidateQueries({ queryKey: ['experimentsList'] });
      onExperimentCreated(data.experiment_id);
    },
  });

  const set = <K extends keyof FormState>(k: K, v: FormState[K]) =>
    setForm((f) => ({ ...f, [k]: v }));

  function toggleTemporalRes(res: 'weekly' | 'monthly') {
    setForm((f) => {
      const has = f.temporal_resolutions.includes(res);
      return {
        ...f,
        temporal_resolutions: has
          ? f.temporal_resolutions.filter((r) => r !== res)
          : [...f.temporal_resolutions, res],
      };
    });
  }

  function toggleSpatialRes(res: number) {
    setForm((f) => {
      const has = f.spatial_resolutions.includes(res);
      return {
        ...f,
        spatial_resolutions: has
          ? f.spatial_resolutions.filter((r) => r !== res)
          : [...f.spatial_resolutions, res],
      };
    });
  }

  if (!isAuthenticated) {
    return (
      <div className="max-w-2xl mx-auto py-24 px-4 text-center space-y-4">
        <KeyRound className="w-8 h-8 text-blue-400 mx-auto" />
        <p className="text-slate-400">You need to be authenticated to run experiments.</p>
        <button
          onClick={onRequestAuth}
          className="inline-flex items-center gap-2 px-6 py-3 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-medium"
        >
          <KeyRound className="w-4 h-4" />
          Configure API Key
        </button>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto py-8 px-4 space-y-6">
      {/* Section 1: Header */}
      <div>
        <h1 className="text-xl font-bold text-white">Run Experiment</h1>
        <p className="text-sm text-slate-400 mt-1">
          Configure and launch a representation-aware stability test on sea-surface temperature
          trends. The engine coarsens the input data across the selected temporal and spatial
          dimensions, then compares OLS/HAC trend estimates using TOST equivalence testing.
        </p>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900 p-6 space-y-5">

        {/* Section 2: Basic fields */}
        <div className="space-y-1.5">
          <label className="block text-xs font-mono text-slate-400 uppercase tracking-wide">
            Experiment Name
          </label>
          <input
            type="text"
            value={form.name}
            onChange={(e) => set('name', e.target.value)}
            maxLength={120}
            className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm focus:outline-none focus:border-blue-500"
          />
        </div>

        <div className="space-y-1.5">
          <label className="block text-xs font-mono text-slate-400 uppercase tracking-wide">
            Research Question <span className="text-slate-600 normal-case">(optional)</span>
          </label>
          <input
            type="text"
            value={form.research_question}
            onChange={(e) => set('research_question', e.target.value)}
            maxLength={500}
            placeholder="e.g. Is the Bay of Bengal SST warming trend robust across representations?"
            className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm focus:outline-none focus:border-blue-500 placeholder:text-slate-600"
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <label className="block text-xs font-mono text-slate-400 uppercase tracking-wide">Start Date</label>
            <input
              type="date"
              value={form.start_date}
              onChange={(e) => set('start_date', e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm focus:outline-none focus:border-blue-500"
            />
          </div>
          <div className="space-y-1.5">
            <label className="block text-xs font-mono text-slate-400 uppercase tracking-wide">End Date</label>
            <input
              type="date"
              value={form.end_date}
              onChange={(e) => set('end_date', e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm focus:outline-none focus:border-blue-500"
            />
          </div>
        </div>

        <div className="space-y-2">
          <label className="block text-xs font-mono text-slate-400 uppercase tracking-wide">
            Spatial Domain
          </label>
          <div className="grid grid-cols-2 gap-3">
            {(['lat_min', 'lat_max', 'lon_min', 'lon_max'] as const).map((k) => (
              <div key={k} className="space-y-1">
                <div className="text-xs text-slate-500 font-mono">
                  {k === 'lat_min' ? 'Lat Min' : k === 'lat_max' ? 'Lat Max' : k === 'lon_min' ? 'Lon Min' : 'Lon Max'}
                </div>
                <input
                  type="number"
                  value={form[k]}
                  onChange={(e) => set(k, e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm focus:outline-none focus:border-blue-500"
                />
              </div>
            ))}
          </div>
          <p className="text-xs text-slate-500 font-mono">Default: Bay of Bengal (5°–15°N, 80°–90°E)</p>
        </div>

        {/* Section 3: Dataset toggle */}
        <div className="border-t border-slate-800 pt-4">
          <div className="text-xs font-mono text-slate-500 uppercase tracking-wide mb-3">Dataset</div>
          <label className="flex items-center gap-3 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={form.use_fast_synthetic}
              onChange={(e) => set('use_fast_synthetic', e.target.checked)}
              className="w-4 h-4 rounded border-slate-600 bg-slate-950 text-blue-500 focus:ring-blue-500 focus:ring-offset-slate-900"
            />
            <div>
              <div className="text-sm text-slate-200 font-medium">Use Fast Synthetic Dataset</div>
              <div className="text-xs text-slate-500">Runs in seconds with synthetic data for testing. Real NOAA data requires 2021–2025 archive.</div>
            </div>
          </label>
        </div>

        {/* Section 4: Analysis Configuration (collapsed) */}
        <div className="border-t border-slate-800 pt-4">
          <button
            type="button"
            onClick={() => setAdvancedOpen((v) => !v)}
            className="flex items-center gap-2 text-xs font-mono text-slate-400 hover:text-slate-200 uppercase tracking-wide transition-colors"
          >
            {advancedOpen ? (
              <ChevronDown className="w-3.5 h-3.5" />
            ) : (
              <ChevronRight className="w-3.5 h-3.5" />
            )}
            Analysis Configuration
            <span className="text-slate-600 normal-case ml-1">(optional — defaults shown)</span>
          </button>

          {advancedOpen && (
            <div className="mt-4 space-y-5">

              {/* Temporal Coarsening */}
              <div className="space-y-2">
                <div className="text-xs font-mono text-slate-400 uppercase tracking-wide">Temporal Coarsening</div>
                <div className="flex gap-4">
                  {(['weekly', 'monthly'] as const).map((res) => (
                    <label key={res} className="flex items-center gap-2 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={form.temporal_resolutions.includes(res)}
                        onChange={() => toggleTemporalRes(res)}
                        className="w-4 h-4 rounded border-slate-600 bg-slate-950 text-blue-500 focus:ring-blue-500 focus:ring-offset-slate-900"
                      />
                      <span className="text-sm text-slate-300 font-mono">{res}</span>
                    </label>
                  ))}
                </div>
                <p className="text-xs text-slate-600 font-mono">Daily baseline is always included.</p>
              </div>

              {/* Spatial Coarsening */}
              <div className="space-y-2">
                <div className="text-xs font-mono text-slate-400 uppercase tracking-wide">Spatial Coarsening (°)</div>
                <div className="flex gap-4">
                  {[0.5, 1.0].map((res) => (
                    <label key={res} className="flex items-center gap-2 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={form.spatial_resolutions.includes(res)}
                        onChange={() => toggleSpatialRes(res)}
                        className="w-4 h-4 rounded border-slate-600 bg-slate-950 text-blue-500 focus:ring-blue-500 focus:ring-offset-slate-900"
                      />
                      <span className="text-sm text-slate-300 font-mono">{res.toFixed(1)}°</span>
                    </label>
                  ))}
                </div>
                <p className="text-xs text-slate-600 font-mono">0.25° native resolution is always included as baseline.</p>
              </div>

              {/* Harmonic Model */}
              <div className="space-y-2">
                <div className="text-xs font-mono text-slate-400 uppercase tracking-wide">Harmonic Model</div>
                <div className="space-y-2">
                  <label className="flex items-start gap-3 cursor-pointer select-none">
                    <input
                      type="radio"
                      name="model_specification"
                      value="model_a"
                      checked={form.model_specification === 'model_a'}
                      onChange={() => set('model_specification', 'model_a')}
                      className="mt-0.5 w-4 h-4 border-slate-600 bg-slate-950 text-blue-500 focus:ring-blue-500 focus:ring-offset-slate-900"
                    />
                    <div>
                      <div className="text-sm text-slate-200 font-mono">model_a</div>
                      <div className="text-xs text-slate-500">Annual harmonic only — default (SDR-010)</div>
                    </div>
                  </label>
                  <label className="flex items-start gap-3 cursor-pointer select-none">
                    <input
                      type="radio"
                      name="model_specification"
                      value="model_b"
                      checked={form.model_specification === 'model_b'}
                      onChange={() => set('model_specification', 'model_b')}
                      className="mt-0.5 w-4 h-4 border-slate-600 bg-slate-950 text-blue-500 focus:ring-blue-500 focus:ring-offset-slate-900"
                    />
                    <div>
                      <div className="text-sm text-slate-200 font-mono">model_b</div>
                      <div className="text-xs text-slate-500">Annual + semiannual harmonics (SDR-012, exploratory)</div>
                    </div>
                  </label>
                </div>
              </div>

              {/* Bootstrap B */}
              <div className="space-y-1.5">
                <label className="block text-xs font-mono text-slate-400 uppercase tracking-wide">
                  Bootstrap B
                </label>
                <input
                  type="number"
                  value={form.bootstrap_replications}
                  min={50}
                  max={1000}
                  step={50}
                  onChange={(e) => set('bootstrap_replications', Math.max(50, Math.min(1000, parseInt(e.target.value, 10) || 200)))}
                  className="w-40 px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm font-mono focus:outline-none focus:border-blue-500"
                />
                <p className="text-xs text-slate-600 font-mono">Range: 50–1000, step 50. Default: 200.</p>
              </div>

              {/* PROT Threshold */}
              <div className="space-y-1.5">
                <label className="block text-xs font-mono text-slate-400 uppercase tracking-wide">
                  PROT Threshold (°C/yr)
                </label>
                <input
                  type="number"
                  value={form.prot_threshold}
                  min={0.001}
                  max={0.050}
                  step={0.001}
                  onChange={(e) => {
                    const v = parseFloat(e.target.value);
                    if (isFinite(v)) set('prot_threshold', Math.max(0.001, Math.min(0.050, v)));
                  }}
                  className="w-40 px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-slate-100 text-sm font-mono focus:outline-none focus:border-blue-500"
                />
                <p className="text-xs text-slate-600 font-mono">
                  TOST equivalence margin. Range: 0.001–0.050. Default: 0.010 (SDR-011, exploratory).
                </p>
              </div>

            </div>
          )}
        </div>

        {/* Section 5: Validation error + submit */}
        {clientError && (
          <div className="flex items-start gap-2 p-3 rounded-lg bg-amber-950/30 border border-amber-700/50 text-sm text-amber-300">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{clientError}</span>
          </div>
        )}

        {mutation.error && (
          <div className="flex items-start gap-2 p-3 rounded-lg bg-red-950/40 border border-red-800/50 text-sm text-red-300">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{extractFastApiErrorMessage(mutation.error)}</span>
          </div>
        )}

        <button
          onClick={() => { if (!clientError) mutation.mutate(); }}
          disabled={mutation.isPending || Boolean(clientError)}
          className="w-full flex items-center justify-center gap-2 px-6 py-3 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-60 text-white font-semibold transition-colors"
        >
          <Play className="w-4 h-4" />
          {mutation.isPending ? 'Launching…' : 'Launch Experiment'}
        </button>
      </div>
    </div>
  );
};
