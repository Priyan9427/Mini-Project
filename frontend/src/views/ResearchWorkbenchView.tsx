import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  Compass,
  Download,
  Eye,
  FileText,
  Layers,
  Play,
  RefreshCw,
  ShieldCheck,
  Sliders,
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type ControlledInvestigation,
  type ControlledInvestigationRun,
  type DatasetInfo,
  type GenerationProtocolSummary,
  type InvestigationReplayVerification,
  type MultidimensionalStabilityProfile,
  type RegisteredEvidenceConfig,
} from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';
import { useQueryScope } from '../api/queryScope';

const ACTIVE_INV = new Set(['CREATED', 'VALIDATING', 'QUEUED', 'RUNNING', 'CANCELLING']);

const LEVEL_STYLES: Record<string, string> = {
  HIGH: 'border-emerald-600/60 bg-emerald-950/30 text-emerald-300',
  MEDIUM: 'border-amber-600/60 bg-amber-950/30 text-amber-300',
  LOW: 'border-rose-600/60 bg-rose-950/30 text-rose-300',
  INCONCLUSIVE: 'border-purple-600/60 bg-purple-950/30 text-purple-300',
  UNSUPPORTED: 'border-orange-600/60 bg-orange-950/30 text-orange-300',
  NOT_ASSESSED: 'border-slate-700 bg-slate-900/60 text-slate-400',
};

interface ResearchWorkbenchViewProps {
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
}

export const ResearchWorkbenchView: React.FC<ResearchWorkbenchViewProps> = ({
  isAuthenticated = false,
  onRequestAuth,
}) => {
  const qc = useQueryClient();
  const queryScope = useQueryScope();

  // Phase 2 — Baseline Investigation Inputs
  const [invName, setInvName] = useState('Bay of Bengal Multidimensional Warming Study');
  const [researchQuestion, setResearchQuestion] = useState(
    'Does Bay of Bengal SST warming trend persist across observational representations?'
  );
  const [startDate, setStartDate] = useState('2021-01-01');
  const [endDate, setEndDate] = useState('2025-12-31');
  const [latMin, setLatMin] = useState(5.0);
  const [latMax, setLatMax] = useState(15.0);
  const [lonMin, setLonMin] = useState(80.0);
  const [lonMax, setLonMax] = useState(90.0);
  const [isSynthetic, setIsSynthetic] = useState(false);

  // Phase 3 — Representation Generation Protocol Controls
  const [spatialResChoices, setSpatialResChoices] = useState<number[]>([0.5, 0.1]);
  const [temporalChoices, setTemporalChoices] = useState<string[]>(['weekly']);
  const [seasonChoices, setSeasonChoices] = useState<string[]>([]);
  const [samplingChoices, setSamplingChoices] = useState<number[]>([0.5]);
  const [testDepthOnOisst, setTestDepthOnOisst] = useState(false);
  const [include2D, setInclude2D] = useState(true);

  // Phase 4 — Scheduling & Active Inspection
  const [execMode, setExecMode] = useState<'sequential' | 'parallel'>('parallel');
  const [maxWorkers, setMaxWorkers] = useState(2);
  const [activeBaselineId, setActiveBaselineId] = useState<string | null>(null);
  const [selectedAltIds, setSelectedAltIds] = useState<string[]>([]);
  const [genSummary, setGenSummary] = useState<GenerationProtocolSummary | null>(null);
  const [activeInvId, setActiveInvId] = useState<string | null>(null);
  const [inspectedRun, setInspectedRun] = useState<ControlledInvestigationRun | null>(null);
  const [replayRes, setReplayRes] = useState<InvestigationReplayVerification | null>(null);
  const [exportNotice, setExportNotice] = useState<string | null>(null);

  const { data: datasetInfo } = useQuery<DatasetInfo>({
    queryKey: ['datasetInfo', latMin, latMax, lonMin, lonMax],
    queryFn: () => api.getDatasetInfo({ lat_min: latMin, lat_max: latMax, lon_min: lonMin, lon_max: lonMax }),
    enabled: isAuthenticated,
  });

  const { data: registeredConfigs = [] } = useQuery<RegisteredEvidenceConfig[]>({
    queryKey: ['registeredEvidenceConfigs', queryScope],
    queryFn: () => api.listEvidenceConfigurations({ limit: 100 }),
    enabled: isAuthenticated,
  });

  const { data: investigations = [] } = useQuery<ControlledInvestigation[]>({
    queryKey: ['controlledInvestigations', queryScope],
    queryFn: () => api.listControlledInvestigations(25),
    enabled: isAuthenticated,
    refetchInterval: (q) => {
      if (q.state.error) return false;
      return (q.state.data || []).some((i) => ACTIVE_INV.has(i.status)) ? 1500 : false;
    },
  });

  const effectiveInvId = activeInvId || investigations[0]?.investigation_id || null;

  const { data: activeInv } = useQuery<ControlledInvestigation>({
    queryKey: ['controlledInvestigationDetail', effectiveInvId, queryScope],
    queryFn: () => api.getControlledInvestigation(effectiveInvId!),
    enabled: isAuthenticated && Boolean(effectiveInvId),
    refetchInterval: (q) => {
      if (q.state.error) return false;
      return q.state.data && ACTIVE_INV.has(q.state.data.status) ? 1500 : false;
    },
  });

  const isInvTerminal = Boolean(activeInv && !ACTIVE_INV.has(activeInv.status));

  const { data: stabilityProfile, error: stabilityProfileError } = useQuery<MultidimensionalStabilityProfile>({
    queryKey: ['stabilityProfile', effectiveInvId, activeInv?.status, queryScope],
    queryFn: () => api.getControlledInvestigationStabilityProfile(effectiveInvId!),
    enabled: isAuthenticated && Boolean(effectiveInvId && isInvTerminal && activeInv?.baseline_finding),
  });

  const { data: reportPreview, error: reportPreviewError } = useQuery({
    queryKey: ['controlledInvestigationReport', effectiveInvId, activeInv?.status, queryScope],
    queryFn: () => api.getControlledInvestigationReport(effectiveInvId!),
    enabled: isAuthenticated && Boolean(effectiveInvId && isInvTerminal && activeInv?.baseline_finding),
  });

  const { data: replayHistory = [] } = useQuery<InvestigationReplayVerification[]>({
    queryKey: ['controlledInvestigationReplays', effectiveInvId, queryScope],
    queryFn: () =>
      typeof api.listControlledInvestigationReplays === 'function'
        ? api.listControlledInvestigationReplays(effectiveInvId!)
        : Promise.resolve([]),
    enabled: isAuthenticated && Boolean(effectiveInvId && isInvTerminal),
  });

  const baselineMutation = useMutation({
    mutationFn: () =>
      api.defineBaselineInvestigation({
        name: invName.trim(),
        research_question: researchQuestion.trim(),
        start_date: startDate,
        end_date: endDate,
        lat_min: latMin,
        lat_max: latMax,
        lon_min: lonMin,
        lon_max: lonMax,
        is_synthetic: isSynthetic,
      }),
    onSuccess: (created) => {
      setActiveBaselineId(created.config_id);
      qc.invalidateQueries({ queryKey: ['registeredEvidenceConfigs'] });
    },
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      api.generateRepresentations({
        baseline_config_id: effectiveBaselineId!,
        protocol: {
          spatial_resolutions: spatialResChoices,
          temporal_resolutions: temporalChoices,
          // Each ticked season is a separate alternative representation.
          seasonal_selections: seasonChoices.map((s) => [s]),
          sampling_densities: samplingChoices,
          depth_bins: testDepthOnOisst ? ['BIN_50_100'] : [],
          sampling_strategy: 'stratified_observation',
          sampling_seed: 42,
          include_2d_combinations: include2D,
          max_generated: 12,
        },
        is_synthetic: isSynthetic,
        register_accepted: true,
      }),
    onSuccess: (summary) => {
      setGenSummary(summary);
      const ids = summary.accepted
        .map((a) => (a.config as { config_id?: string } | undefined)?.config_id)
        .filter((x): x is string => Boolean(x));
      setSelectedAltIds(ids);
      qc.invalidateQueries({ queryKey: ['registeredEvidenceConfigs'] });
    },
  });

  const launchMutation = useMutation({
    mutationFn: () =>
      api.startControlledInvestigation({
        name: invName.trim(),
        baseline_config_id: effectiveBaselineId!,
        alternative_config_ids: selectedAltIds,
        execution_mode: execMode,
        max_workers: maxWorkers,
        max_retries: 1,
        use_fast_synthetic: isSynthetic,
      }),
    onSuccess: (created) => {
      setActiveInvId(created.investigation_id);
      setReplayRes(null);
      setInspectedRun(null);
      qc.invalidateQueries({ queryKey: ['controlledInvestigations'] });
      qc.invalidateQueries({ queryKey: ['controlledInvestigationDetail', created.investigation_id] });
    },
  });

  const replayMutation = useMutation({
    mutationFn: (id: string) => api.replayControlledInvestigation(id),
    onSuccess: (rep) => {
      setReplayRes(rep);
      qc.invalidateQueries({ queryKey: ['controlledInvestigationReplays', effectiveInvId] });
      qc.invalidateQueries({ queryKey: ['controlledInvestigationReport', effectiveInvId] });
    },
  });

  const baselineConfigs = registeredConfigs.filter((c) => c.role === 'baseline');
  const effectiveBaselineId = activeBaselineId || baselineConfigs[0]?.config_id || null;

  const toggleNumber = (list: number[], val: number, setFn: (v: number[]) => void) =>
    setFn(list.includes(val) ? list.filter((x) => x !== val) : [...list, val]);
  const toggleStr = (list: string[], val: string, setFn: (v: string[]) => void) =>
    setFn(list.includes(val) ? list.filter((x) => x !== val) : [...list, val]);

  const effectChartData = useMemo(() => {
    if (!activeInv || activeInv.runs.length === 0) return null;
    const validRuns = activeInv.runs.filter((r) => r.effect_estimate != null);
    if (validRuns.length === 0) return null;
    return [
      {
        type: 'bar' as const,
        x: validRuns.map((r) => r.rep_id),
        y: validRuns.map((r) => Number(r.effect_estimate)),
        name: 'Effect Estimate (°C/yr)',
        marker: {
          color: validRuns.map((r) =>
            r.role === 'baseline'
              ? '#38bdf8'
              : r.stability_status === 'STABLE'
                ? '#10b981'
                : r.stability_status === 'INCONCLUSIVE'
                  ? '#a855f7'
                  : '#f43f5e'
          ),
        },
      },
    ];
  }, [activeInv]);

  const handleExport = async (fmt: 'json' | 'csv' | 'markdown') => {
    if (!effectiveInvId) return;
    setExportNotice(null);
    try {
      const fn = await api.exportControlledInvestigation(effectiveInvId, fmt);
      setExportNotice(`Exported ${fn}`);
    } catch (err) {
      setExportNotice(`Export failed: ${extractFastApiErrorMessage(err)}`);
    }
  };

  return (
    <div className="max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 space-y-6">
      {/* Header */}
      <div className="border-b border-slate-800 pb-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-cyan-400">
            <Compass className="w-4 h-4" />
            <span>RESEARCHER INVESTIGATION WORKBENCH (END-TO-END WORKFLOW)</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white mt-0.5">
            Evidence Configuration, Repeated Analysis, Attribution &amp; Replay
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Inspectable scientific workflow preserving Model A, Method A PMBB, Schuirmann TOST, and RSI Option A.
          </p>
        </div>
        {investigations.length > 0 && (
          <select
            aria-label="Select investigation in workbench"
            value={effectiveInvId || ''}
            onChange={(e) => {
              setActiveInvId(e.target.value || null);
              setReplayRes(null);
              setInspectedRun(null);
            }}
            className="px-3 py-1.5 rounded bg-slate-900 border border-slate-700 text-xs font-mono text-slate-200"
          >
            {investigations.map((i) => (
              <option key={i.investigation_id} value={i.investigation_id}>
                {i.name} [{i.status}] ({i.is_synthetic ? 'SYNTHETIC' : 'EMPIRICAL'})
              </option>
            ))}
          </select>
        )}
      </div>

      <div
        data-testid="calibration-status-banner"
        role="status"
        className="rounded-xl border border-amber-700/60 bg-amber-950/25 p-3 text-xs text-amber-200 flex items-start gap-2"
      >
        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold font-mono">Method status: CALIBRATION_NOT_ACCEPTED.</span>{' '}
          The seasonal diagnostic conditional type-I error gate remains unresolved (MA(1) &theta;=+0.40
          holdout: 60/3982 = 1.51%; Wilson 95% CI 1.17%&ndash;1.93%). Results produced here are not
          presented as fully calibrated or authoritatively validated.
        </div>
      </div>

      {/* Step 1 & 2: Investigation Setup & Dataset Metadata */}
      {!isAuthenticated && (
        <div className="rounded-xl border border-amber-700/60 bg-amber-950/25 p-4 text-xs text-amber-200 flex items-center justify-between gap-3">
          <span>Session authentication is required to register configurations, generate representations, or run investigations.</span>
          {onRequestAuth && (
            <button
              type="button"
              onClick={onRequestAuth}
              className="px-3 py-1 rounded bg-amber-600/20 hover:bg-amber-600/30 border border-amber-500/40 text-amber-100 font-mono shrink-0"
            >
              Authenticate API
            </button>
          )}
        </div>
      )}

      <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-white flex items-center space-x-2">
            <Sliders className="w-4 h-4 text-cyan-400" />
            <span>1. Research Question, Dataset Selection &amp; Baseline Configuration</span>
          </h2>
          <span
            className={`px-2 py-0.5 rounded text-[11px] font-mono border ${
              isSynthetic
                ? 'border-amber-600/60 bg-amber-950/40 text-amber-300'
                : 'border-emerald-600/60 bg-emerald-950/40 text-emerald-300'
            }`}
          >
            {isSynthetic ? 'SYNTHETIC BENCHMARK MODE' : 'REAL NOAA OISST v2.1 EMPIRICAL'}
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="md:col-span-2 space-y-1">
            <label className="font-mono text-slate-400">Research Question</label>
            <input
              type="text"
              value={researchQuestion}
              onChange={(e) => setResearchQuestion(e.target.value)}
              className="w-full px-3 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100"
            />
          </div>
          <div className="space-y-1">
            <label className="font-mono text-slate-400">Investigation Title</label>
            <input
              type="text"
              value={invName}
              onChange={(e) => setInvName(e.target.value)}
              className="w-full px-3 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100"
            />
          </div>
          <div className="space-y-1">
            <label className="font-mono text-slate-400">Date Range (Empirical &gt;= 365d)</label>
            <div className="flex gap-2">
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="flex-1 px-2 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100 font-mono"
              />
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="flex-1 px-2 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100 font-mono"
              />
            </div>
          </div>
          <div className="space-y-1">
            <label className="font-mono text-slate-400">Bounding Box (Lat/Lon °)</label>
            <div className="grid grid-cols-4 gap-1 font-mono">
              <input type="number" step="0.5" value={latMin} onChange={(e) => setLatMin(Number(e.target.value))} className="px-1.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100" title="lat_min" />
              <input type="number" step="0.5" value={latMax} onChange={(e) => setLatMax(Number(e.target.value))} className="px-1.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100" title="lat_max" />
              <input type="number" step="0.5" value={lonMin} onChange={(e) => setLonMin(Number(e.target.value))} className="px-1.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100" title="lon_min" />
              <input type="number" step="0.5" value={lonMax} onChange={(e) => setLonMax(Number(e.target.value))} className="px-1.5 py-1.5 rounded bg-slate-950 border border-slate-700 text-slate-100" title="lon_max" />
            </div>
          </div>
          <div className="flex flex-col justify-end gap-2">
            <label className="inline-flex items-center space-x-2 font-mono text-slate-300">
              <input type="checkbox" checked={isSynthetic} onChange={(e) => setIsSynthetic(e.target.checked)} />
              <span>Use Synthetic Benchmark Dataset</span>
            </label>
            <button
              type="button"
              onClick={() => baselineMutation.mutate()}
              disabled={baselineMutation.isPending}
              className="px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-white font-medium transition disabled:opacity-40"
            >
              {baselineMutation.isPending ? 'Registering Baseline...' : 'Validate & Register Baseline'}
            </button>
          </div>
        </div>

        {datasetInfo && (
          <div className="text-[11px] font-mono text-slate-400 bg-slate-950/70 p-3 rounded border border-slate-800 space-y-1">
            <div>
              Dataset: <strong className="text-slate-200">{datasetInfo.dataset_name}</strong> | Grid: {datasetInfo.spatial_resolution}° | Ocean Area:{' '}
              {datasetInfo.effective_ocean_area_km2.toFixed(0)} km² ({datasetInfo.admitted_ocean_cells} ocean cells)
            </div>
            <div className="text-amber-300/90">
              Unsupported Note: {datasetInfo.observation_level_note}
            </div>
          </div>
        )}

        {baselineMutation.isError && (
          <div role="alert" className="p-2.5 rounded border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
            {extractFastApiErrorMessage(baselineMutation.error)}
          </div>
        )}
      </section>

      {/* Step 3: Representation Configuration Interface */}
      <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-white flex items-center space-x-2">
            <Layers className="w-4 h-4 text-cyan-400" />
            <span>2. Multidimensional Representation Generator &amp; Validation Gate</span>
          </h2>
          <span className="text-xs font-mono text-slate-400">
            Baseline: <strong className="text-cyan-300">{effectiveBaselineId || 'Register baseline first'}</strong>
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs font-mono">
          <div className="p-3 rounded bg-slate-950/70 border border-slate-800 space-y-1.5">
            <div className="text-slate-400 uppercase text-[10px]">Spatial Scales</div>
            {[0.5, 1.0, 0.1].map((res) => (
              <label key={res} className="flex items-center space-x-2 text-slate-200">
                <input
                  type="checkbox"
                  checked={spatialResChoices.includes(res)}
                  onChange={() => toggleNumber(spatialResChoices, res, setSpatialResChoices)}
                />
                <span>{res.toFixed(2)}° {res < 0.25 ? '(Invalid Upsample)' : ''}</span>
              </label>
            ))}
          </div>

          <div className="p-3 rounded bg-slate-950/70 border border-slate-800 space-y-1.5">
            <div className="text-slate-400 uppercase text-[10px]">Temporal Scales</div>
            {['weekly', 'monthly'].map((cad) => (
              <label key={cad} className="flex items-center space-x-2 text-slate-200">
                <input
                  type="checkbox"
                  checked={temporalChoices.includes(cad)}
                  onChange={() => toggleStr(temporalChoices, cad, setTemporalChoices)}
                />
                <span>{cad}</span>
              </label>
            ))}
          </div>

          <div className="p-3 rounded bg-slate-950/70 border border-slate-800 space-y-1.5">
            <div className="text-slate-400 uppercase text-[10px]">Seasonal Windows</div>
            {['JJAS', 'DJF'].map((s) => (
              <label key={s} className="flex items-center space-x-2 text-slate-200">
                <input
                  type="checkbox"
                  checked={seasonChoices.includes(s)}
                  onChange={() => toggleStr(seasonChoices, s, setSeasonChoices)}
                />
                <span>{s}</span>
              </label>
            ))}
          </div>

          <div className="p-3 rounded bg-slate-950/70 border border-slate-800 space-y-1.5">
            <div className="text-slate-400 uppercase text-[10px]">Sampling Density</div>
            {[0.5, 0.25].map((d) => (
              <label key={d} className="flex items-center space-x-2 text-slate-200">
                <input
                  type="checkbox"
                  checked={samplingChoices.includes(d)}
                  onChange={() => toggleNumber(samplingChoices, d, setSamplingChoices)}
                />
                <span>{Math.round(d * 100)}% seeded</span>
              </label>
            ))}
          </div>

          <div className="p-3 rounded bg-slate-950/70 border border-slate-800 space-y-2 flex flex-col justify-between">
            <div className="space-y-1.5">
              <div className="text-slate-400 uppercase text-[10px]">Options &amp; Guardrails</div>
              <label className="flex items-center space-x-2 text-slate-200">
                <input type="checkbox" checked={include2D} onChange={(e) => setInclude2D(e.target.checked)} />
                <span>2D Interactions</span>
              </label>
              <label className="flex items-center space-x-2 text-amber-300">
                <input type="checkbox" checked={testDepthOnOisst} onChange={(e) => setTestDepthOnOisst(e.target.checked)} />
                <span>Test Depth Guard</span>
              </label>
            </div>
            <button
              type="button"
              disabled={!effectiveBaselineId || generateMutation.isPending}
              onClick={() => generateMutation.mutate()}
              className="px-3 py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 text-white font-sans font-medium transition disabled:opacity-40"
            >
              {generateMutation.isPending ? 'Generating...' : 'Generate & Validate'}
            </button>
          </div>
        </div>

        {genSummary && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs font-mono">
            <div className="p-3 rounded border border-emerald-800/60 bg-emerald-950/20 space-y-1">
              <div className="text-emerald-300 font-semibold">
                Accepted Configurations ({genSummary.accepted_count})
              </div>
              {genSummary.accepted.map((a, idx) => {
                const cfg = a.config as { config_id?: string; name?: string } | undefined;
                return (
                  <div key={idx} className="text-slate-300">
                    • {cfg?.name || cfg?.config_id} ({String((a.changed_dimensions as string[] | undefined)?.join('+') || '')})
                  </div>
                );
              })}
            </div>
            <div className="p-3 rounded border border-rose-800/60 bg-rose-950/20 space-y-1">
              <div className="text-rose-300 font-semibold">
                Rejected / Unsupported Configurations ({genSummary.rejected_count})
              </div>
              {genSummary.rejected.map((r, idx) => {
                const val = r.validation as { overall_outcome?: string; primary_reason?: string } | undefined;
                return (
                  <div key={idx} className="text-rose-200/90">
                    • [{val?.overall_outcome}] {val?.primary_reason}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Step 4 Launch Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-800 text-xs font-mono">
          <div className="flex flex-wrap items-center gap-3 text-slate-300">
            <span>Selected Executable Alternatives (pending launch): <strong>{selectedAltIds.length}</strong></span>
            <select
              value={execMode}
              onChange={(e) => setExecMode(e.target.value as 'sequential' | 'parallel')}
              className="px-2 py-1 rounded bg-slate-950 border border-slate-700"
            >
              <option value="sequential">sequential</option>
              <option value="parallel">parallel</option>
            </select>
            <label className="flex items-center space-x-1">
              <span>Workers:</span>
              <input
                type="number"
                min={1}
                max={4}
                value={maxWorkers}
                onChange={(e) => setMaxWorkers(Math.max(1, Math.min(4, Number(e.target.value) || 1)))}
                className="w-12 px-1.5 py-0.5 rounded bg-slate-950 border border-slate-700"
              />
            </label>
          </div>
          <button
            type="button"
            disabled={!effectiveBaselineId || selectedAltIds.length === 0 || launchMutation.isPending}
            onClick={() => launchMutation.mutate()}
            className="inline-flex items-center space-x-1.5 px-4 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-white font-sans font-medium transition disabled:opacity-40"
          >
            <Play className="w-3.5 h-3.5" />
            <span>{launchMutation.isPending ? 'Launching...' : 'Execute Controlled Investigation'}</span>
          </button>
        </div>

        {(generateMutation.isError || launchMutation.isError) && (
          <div role="alert" className="p-2.5 rounded border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
            {extractFastApiErrorMessage(generateMutation.error || launchMutation.error)}
          </div>
        )}
      </section>

      {/* Step 4, 5, 6, 7, 8: Active Investigation Results, Stability Matrix, Evidence Inspector, Replay & Export */}
      {activeInv && (
        <div className="space-y-6">
          {/* Execution Progress KPIs */}
          <div className="grid grid-cols-2 sm:grid-cols-6 gap-3 text-xs font-mono">
            <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
              <div className="text-slate-400">STATUS</div>
              <div className="text-white font-bold mt-1">{activeInv.status}</div>
            </div>
            <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
              <div className="text-slate-400">COMPLETED / TOTAL</div>
              <div className="text-cyan-300 font-bold mt-1">
                {activeInv.progress.completed_runs} / {activeInv.progress.total_runs}
              </div>
            </div>
            <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
              <div className="text-slate-400">DECISIVE / INCONC</div>
              <div className="text-emerald-300 font-bold mt-1">
                {activeInv.progress.succeeded_runs} / {activeInv.progress.inconclusive_runs}
              </div>
            </div>
            <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
              <div className="text-slate-400">FAILED / UNSUPP</div>
              <div className="text-rose-300 font-bold mt-1">
                {activeInv.progress.failed_runs + activeInv.progress.invalid_config_runs} / {activeInv.progress.unsupported_runs}
              </div>
            </div>
            <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
              <div className="text-slate-400">OVERALL STABILITY</div>
              <div className="text-white font-bold mt-1">
                {stabilityProfile?.overall_finding_status || activeInv.overall_stability || 'UNAVAILABLE'}
              </div>
            </div>
            <div className="p-3 rounded-lg border border-slate-800 bg-slate-900/40">
              <div className="text-slate-400">RUNTIME</div>
              <div className="text-slate-200 font-bold mt-1">
                {activeInv.duration_seconds != null ? `${activeInv.duration_seconds.toFixed(2)}s` : `${activeInv.progress.total_duration_ms.toFixed(0)}ms`}
              </div>
            </div>
          </div>

          {/* Multidimensional Stability Matrix + Attribution */}
          {stabilityProfile && (
            <section data-testid="workbench-stability-profile" className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
              <h2 className="text-sm font-semibold text-white">3. Multidimensional Stability Profile &amp; Non-Causal Attribution</h2>
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 text-xs font-mono">
                {Object.values(stabilityProfile.dimension_profiles).map((dp) => (
                  <div key={dp.dimension} className={`p-3 rounded-lg border ${LEVEL_STYLES[dp.rating] || LEVEL_STYLES.NOT_ASSESSED}`}>
                    <div className="text-[10px] opacity-80">{dp.display_label}</div>
                    <div className="font-bold text-sm mt-1">{dp.rating}</div>
                    <div className="text-[10px] opacity-75 mt-1">n={dp.valid_count}/{dp.tested_count}</div>
                  </div>
                ))}
              </div>
              <div className="p-3 rounded border border-slate-800 bg-slate-950/70 text-xs space-y-1">
                <div className="font-mono text-cyan-300">
                  Attribution Mode: {stabilityProfile.attribution.attribution_mode} | Interaction Detected:{' '}
                  {stabilityProfile.interaction_detected ? 'YES' : 'NO'}
                </div>
                <p className="text-slate-200">{stabilityProfile.attribution.overall_statement}</p>
                <p className="text-[11px] text-slate-400 italic">{stabilityProfile.attribution.causal_caveat}</p>
              </div>
            </section>
          )}

          {/* Effect-Size Plotly Chart + Inspectable Run Comparison Table */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            {effectChartData && (
              <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                <h3 className="text-xs font-mono text-slate-400 uppercase mb-2">Effect Size Across Configurations</h3>
                <PlotlyChart
                  data={effectChartData}
                  layout={{
                    height: 260,
                    yaxis: { title: { text: 'Trend (°C/yr)' }, gridcolor: '#1e293b' },
                    xaxis: { gridcolor: '#1e293b' },
                  }}
                />
              </div>
            )}

            <div className={`${effectChartData ? 'lg:col-span-2' : 'lg:col-span-3'} rounded-xl border border-slate-800 bg-slate-900/50 p-4 space-y-3`}>
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-mono text-slate-400 uppercase">Repeated Analysis Runs &amp; Evidence Inspector</h3>
                <span className="text-[11px] font-mono text-slate-500">Click Inspect to view provenance</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="bg-slate-950/80 text-slate-400 text-[10px] uppercase border-b border-slate-800">
                    <tr>
                      <th className="py-2 px-2">Rep</th>
                      <th className="py-2 px-2">Outcome</th>
                      <th className="py-2 px-2">Stability</th>
                      <th className="py-2 px-2">Effect</th>
                      <th className="py-2 px-2">Delta</th>
                      <th className="py-2 px-2">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 text-slate-300">
                    {activeInv.runs.map((r) => (
                      <tr key={r.run_id} className="hover:bg-slate-800/20">
                        <td className="py-2 px-2">{r.rep_id}</td>
                        <td className="py-2 px-2">{r.outcome_status}</td>
                        <td className="py-2 px-2">{r.stability_status || '—'}</td>
                        <td className="py-2 px-2">{r.effect_estimate != null ? r.effect_estimate.toFixed(4) : '—'}</td>
                        <td className="py-2 px-2">{r.delta_trend != null ? r.delta_trend.toFixed(4) : '—'}</td>
                        <td className="py-2 px-2">
                          <button
                            type="button"
                            onClick={() => setInspectedRun(r)}
                            className="inline-flex items-center space-x-1 px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-cyan-300"
                          >
                            <Eye className="w-3 h-3" />
                            <span>Inspect</span>
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Phase 6: Deep Evidence Inspection Drawer */}
          {inspectedRun && (
            <section data-testid="evidence-inspector-panel" className="rounded-xl border border-cyan-800/60 bg-slate-900/70 p-4 space-y-2 text-xs font-mono">
              <div className="flex items-center justify-between">
                <span className="text-cyan-300 font-semibold">
                  Evidence Inspector — {inspectedRun.rep_id} ({inspectedRun.config_id} v{inspectedRun.config_version})
                </span>
                <button type="button" onClick={() => setInspectedRun(null)} className="text-slate-400 hover:text-white">
                  Close
                </button>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-slate-300">
                <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
                  <div>Outcome: {inspectedRun.outcome_status}</div>
                  <div>Stability: {inspectedRun.stability_status || 'N/A'}</div>
                  <div>Worker: {inspectedRun.worker_id} (Attempts: {inspectedRun.attempt_count})</div>
                </div>
                <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
                  <div>Config Hash: {inspectedRun.config_hash.slice(0, 16)}...</div>
                  <div>Transformation: {inspectedRun.transformation_id || 'baseline_native'}</div>
                  <div>Sample Size: {inspectedRun.sample_size ?? 'N/A'}</div>
                </div>
                <div className="p-2.5 rounded bg-slate-950/70 border border-slate-800">
                  <div>Analysis Lock: {activeInv.analysis_lock.analysis_method}</div>
                  <div>Uncertainty SE: {inspectedRun.uncertainty_se?.toFixed(5) ?? 'N/A'}</div>
                  <div>Paired SE / TOST p: {inspectedRun.paired_se?.toFixed(5) ?? 'N/A'} / {inspectedRun.tost_p_value?.toFixed(4) ?? 'N/A'}</div>
                </div>
              </div>
              {inspectedRun.error_message && (
                <div className="text-rose-300 flex items-center space-x-1.5">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  <span>{inspectedRun.error_message}</span>
                </div>
              )}
            </section>
          )}

          {/* Phase 7 & 8: Replay Verification & Multi-Format Research Report Export */}
          <section className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-sm font-semibold text-white flex items-center space-x-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
                <span>4. Investigation Replay &amp; Research Report Export</span>
              </h2>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <button
                  type="button"
                  disabled={!isInvTerminal || replayMutation.isPending}
                  onClick={() => replayMutation.mutate(activeInv.investigation_id)}
                  className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 disabled:opacity-40"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  <span>{replayMutation.isPending ? 'Replaying...' : 'Verify Deterministic Replay'}</span>
                </button>
                <button
                  type="button"
                  disabled={!isInvTerminal}
                  onClick={() => void handleExport('json')}
                  className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded bg-blue-950/60 hover:bg-blue-900/60 border border-blue-800 text-blue-200 disabled:opacity-40"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Export JSON</span>
                </button>
                <button
                  type="button"
                  disabled={!isInvTerminal}
                  onClick={() => void handleExport('csv')}
                  className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded bg-blue-950/60 hover:bg-blue-900/60 border border-blue-800 text-blue-200 disabled:opacity-40"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Export CSV</span>
                </button>
                <button
                  type="button"
                  disabled={!isInvTerminal}
                  onClick={() => void handleExport('markdown')}
                  className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded bg-blue-950/60 hover:bg-blue-900/60 border border-blue-800 text-blue-200 disabled:opacity-40"
                >
                  <FileText className="w-3.5 h-3.5" />
                  <span>Export Markdown</span>
                </button>
              </div>
            </div>

            {replayRes && (
              <div
                data-testid="replay-tier-banner"
                className={`p-3 rounded border text-xs font-mono flex items-center space-x-2 ${
                  replayRes.replay_tier === 'EXACT_REPLAY'
                    ? 'border-emerald-700/60 bg-emerald-950/25 text-emerald-200'
                    : replayRes.replay_tier === 'COMPATIBLE_REPLAY'
                      ? 'border-amber-700/60 bg-amber-950/25 text-amber-200'
                      : 'border-rose-700/60 bg-rose-950/25 text-rose-200'
                }`}
              >
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                <span>
                  Replay Tier: <strong>{replayRes.replay_tier}</strong> | max_abs_diff={replayRes.max_abs_diff} |
                  baseline={String(replayRes.baseline_parity_verified)} | runs={String(replayRes.run_parity_verified)} |
                  lineage={String(replayRes.lineage_hash_verified)}
                  {replayRes.unavailability_reason ? ` | Reason: ${replayRes.unavailability_reason}` : ''}
                </span>
              </div>
            )}

            {replayMutation.isError && (
              <div role="alert" className="p-2.5 rounded border border-rose-800 bg-rose-950/30 text-rose-200 text-xs font-mono">
                Replay failed: {extractFastApiErrorMessage(replayMutation.error)}
              </div>
            )}

            {replayHistory.length > 0 && (
              <div
                data-testid="workbench-replay-history"
                className="p-3 rounded border border-slate-800 bg-slate-950/60 space-y-1.5 text-xs font-mono"
              >
                <div className="text-slate-400 text-[10px] uppercase">
                  Persisted Replay Verification History ({replayHistory.length})
                </div>
                <div className="space-y-1">
                  {replayHistory.map((item, idx) => (
                    <div
                      key={`${item.verified_at_utc}-${idx}`}
                      className="flex flex-wrap items-center justify-between gap-2 text-slate-300 border-t border-slate-800/60 pt-1 first:border-t-0 first:pt-0"
                    >
                      <span>
                        <strong className={item.replay_verified ? 'text-emerald-300' : 'text-amber-300'}>
                          {item.replay_tier}
                        </strong>{' '}
                        | verified={String(item.replay_verified)} | max_abs_diff={item.max_abs_diff}
                      </span>
                      <span className="text-slate-500 text-[10px]">{item.verified_at_utc}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {(stabilityProfileError || reportPreviewError) && (
              <div role="alert" className="p-2.5 rounded border border-amber-800 bg-amber-950/30 text-amber-200 text-xs font-mono">
                {extractFastApiErrorMessage(stabilityProfileError || reportPreviewError)}
              </div>
            )}

            {exportNotice && (
              <div className="text-xs font-mono text-cyan-300">{exportNotice}</div>
            )}

            {reportPreview && (
              <pre className="p-3 rounded bg-slate-950/80 border border-slate-800 text-[11px] font-mono text-slate-300 overflow-x-auto max-h-64 whitespace-pre-wrap">
                {reportPreview.markdown}
              </pre>
            )}
          </section>
        </div>
      )}
    </div>
  );
};
