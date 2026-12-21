import React, { useState } from 'react';
import { Play, KeyRound, AlertTriangle } from 'lucide-react';
import { api, extractFastApiErrorMessage } from '../api/client';
import { useMutation, useQueryClient } from '@tanstack/react-query';

interface Props {
  onExperimentCreated: (id: string) => void;
  isAuthenticated: boolean;
  onRequestAuth: () => void;
}

const DEFAULT = {
  name: 'Bay of Bengal Pilot',
  research_question: '',
  start_date: '2021-01-01',
  end_date: '2025-12-31',
  lat_min: '5',
  lat_max: '15',
  lon_min: '80',
  lon_max: '90',
  use_fast_synthetic: false,
};

export const ConfigureExperimentView: React.FC<Props> = ({
  onExperimentCreated,
  isAuthenticated,
  onRequestAuth,
}) => {
  const [form, setForm] = useState(DEFAULT);
  const client = useQueryClient();

  // Client-side validation before sending to the server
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
        analysis_spec: {
          harmonic_period_days: 365.25,
          min_observations: 30,
          bootstrap_replications: 200,
          prot_threshold: 0.010,
          operational_phase_cutoff: 0.05,
        },
        global_seed: 42,
      }),
    onSuccess: (data) => {
      client.invalidateQueries({ queryKey: ['experimentsList'] });
      onExperimentCreated(data.experiment_id);
    },
  });

  const set = (k: keyof typeof form, v: string | boolean) =>
    setForm((f) => ({ ...f, [k]: v }));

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
      <div>
        <h1 className="text-xl font-bold text-white">Run Experiment</h1>
        <p className="text-sm text-slate-400 mt-1">
          Configure and launch a representation stability experiment.
        </p>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900 p-6 space-y-5">
        {/* Name */}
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

        {/* Research question */}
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

        {/* Date range */}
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

        {/* Spatial domain */}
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

        {/* Fast synthetic */}
        <label className="flex items-center gap-3 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={form.use_fast_synthetic}
            onChange={(e) => set('use_fast_synthetic', e.target.checked)}
            className="w-4 h-4 rounded border-slate-600 bg-slate-950 text-blue-500 focus:ring-blue-500 focus:ring-offset-slate-900"
          />
          <div>
            <div className="text-sm text-slate-200 font-medium">Use Fast Synthetic Dataset</div>
            <div className="text-xs text-slate-500">Runs in seconds with synthetic data for testing</div>
          </div>
        </label>

        {/* Client-side validation error */}
        {clientError && (
          <div className="flex items-start gap-2 p-3 rounded-lg bg-amber-950/30 border border-amber-700/50 text-sm text-amber-300">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{clientError}</span>
          </div>
        )}

        {/* Server error */}
        {mutation.error && (
          <div className="flex items-start gap-2 p-3 rounded-lg bg-red-950/40 border border-red-800/50 text-sm text-red-300">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{extractFastApiErrorMessage(mutation.error)}</span>
          </div>
        )}

        {/* Submit */}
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
