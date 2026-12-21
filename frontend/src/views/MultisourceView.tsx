import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Anchor,
  Compass,
  Download,
  GitCompare,
  Layers,
  MapPin,
  ShieldAlert,
  ShieldCheck,
  Waves,
} from 'lucide-react';
import type { Data } from 'plotly.js';
import {
  api,
  extractFastApiErrorMessage,
  type SourceCatalogEntry,
  type SourceDatasetRecord,
  type RepresentationCapabilities,
} from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';
import { DataStatePanel } from '../components/DataStatePanel';
import { classifyRequestFailure } from '../utils/dataState';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import {
  DEPTH_CAPABILITY,
  MULTISOURCE_DISCLOSURE,
} from '../utils/scientificGovernance';
import { useQueryScope } from '../api/queryScope';
import { isValidIsoCalendarDate } from '../utils/dateValidation';
import { WorkflowStepBanner } from '../components/WorkflowStepBanner';
import type { WorkflowStep } from '../components/navigationState';

const COMPAT_BADGE_MAP: Record<string, string> = {
  COMPATIBLE: 'bg-emerald-950/60 border-emerald-700/60 text-emerald-300',
  COMPATIBLE_WITH_LIMITATIONS: 'bg-amber-950/60 border-amber-700/60 text-amber-300',
  NOT_COMPATIBLE: 'bg-rose-950/60 border-rose-700/60 text-rose-300',
  INSUFFICIENT_METADATA: 'bg-slate-800 border-slate-600 text-slate-300',
};

interface MultisourceViewProps {
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
  activeStep?: WorkflowStep | null;
  onNavigateStep?: (step: WorkflowStep) => void;
  capabilities?: RepresentationCapabilities | null;
  capabilitiesLoading?: boolean;
  capabilitiesError?: unknown;
}

export const MultisourceView: React.FC<MultisourceViewProps> = ({
  isAuthenticated = false,
  onRequestAuth,
  activeStep = null,
  onNavigateStep,
  capabilities = null,
  capabilitiesLoading = false,
  capabilitiesError = null,
}) => {
  const qc = useQueryClient();
  const queryScope = useQueryScope();

  const [argoStart, setArgoStart] = useState('2024-01-01');
  const [argoEnd, setArgoEnd] = useState('2024-01-15');
  const [argoDepthPreset, setArgoDepthPreset] = useState<'all' | 'surface' | 'subsurface'>('all');

  const [ramaFeed, setRamaFeed] = useState<'pmel_boboa' | 'pmel_rama_hourly'>('pmel_boboa');
  const [ramaStart, setRamaStart] = useState('2021-01-01');
  const [ramaEnd, setRamaEnd] = useState('2021-04-04');

  const [selectedDatasetId, setSelectedDatasetId] = useState<string>('noaa_oisst_v21_bob');
  const [compareDatasetId, setCompareDatasetId] = useState<string>('');
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  // Session boundary: a tenant-ingested dataset selection and the one-shot
  // ingestion/action messages from a previous authentication context must not
  // survive an account switch. Every source query is separately partitioned by
  // queryScope, so only records fetched for the current session can render.
  const [scopedAuthScope, setScopedAuthScope] = useState(queryScope);
  if (scopedAuthScope !== queryScope) {
    setScopedAuthScope(queryScope);
    setSelectedDatasetId('noaa_oisst_v21_bob');
    setCompareDatasetId('');
    setActionMsg(null);
    setActionErr(null);
  }

  const catalogQ = useQuery({
    queryKey: ['source-catalog', queryScope],
    queryFn: api.getSourceCatalog,
    enabled: isAuthenticated,
  });

  const datasetsQ = useQuery({
    queryKey: ['source-datasets', queryScope],
    queryFn: api.listSourceDatasets,
    enabled: isAuthenticated,
  });

  const gridQ = useQuery({
    queryKey: ['spatial-grid-sample-multisource', queryScope],
    queryFn: () => api.getSpatialGridSample({ lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 }),
    enabled: isAuthenticated,
  });

  const datasets: SourceDatasetRecord[] = isAuthenticated ? (datasetsQ.data?.datasets ?? []) : [];
  const activeDataset = datasets.find((d) => d.source_dataset_id === selectedDatasetId) ?? datasets[0] ?? null;
  const activeId = activeDataset?.source_dataset_id ?? 'noaa_oisst_v21_bob';
  const datasetsLoaded = Boolean(isAuthenticated && datasetsQ.data);
  const gridHasData = Boolean(
    gridQ.data &&
      Array.isArray(gridQ.data.lats) &&
      gridQ.data.lats.length > 0 &&
      Array.isArray(gridQ.data.lons) &&
      gridQ.data.lons.length > 0 &&
      Array.isArray(gridQ.data.sst_available && gridQ.data.sample_sst ? gridQ.data.sample_sst : gridQ.data.ocean_mask)
  );

  const obsQ = useQuery({
    queryKey: ['source-observations', activeId, queryScope],
    queryFn: () => api.getSourceObservations(activeId, { limit: 1500 }),
    enabled: isAuthenticated && Boolean(activeDataset && activeDataset.source_system !== 'noaa_oisst'),
  });

  const nonNoaaDatasets = datasets.filter((d) => d.source_system !== 'noaa_oisst');
  const catalogSources: SourceCatalogEntry[] = catalogQ.data?.sources ?? [];
  const effectiveCompareId = compareDatasetId || nonNoaaDatasets[0]?.source_dataset_id || '';

  const compatQ = useQuery({
    queryKey: ['source-compatibility', effectiveCompareId, queryScope],
    queryFn: () =>
      api.evaluateSourceCompatibility({
        baseline_dataset_id: 'noaa_oisst_v21_bob',
        comparison_dataset_id: effectiveCompareId,
        near_surface_max_depth_m: 5.0,
      }),
    enabled: isAuthenticated && Boolean(effectiveCompareId),
  });

  const compositionStatusQ = useQuery({
    queryKey: ['source-composition-status', queryScope],
    queryFn: () => api.getSourceCompositionStatus(),
    enabled: isAuthenticated,
    staleTime: 60000,
  });

  const depthFeasibilityQ = useQuery({
    queryKey: ['depth-comparison-feasibility', queryScope],
    queryFn: () => api.getDepthComparisonFeasibility(),
    enabled: isAuthenticated,
    staleTime: 60000,
  });

  const ingestArgoMut = useMutation({
    onMutate: () => {
      setActionErr(null);
      setActionMsg(null);
      return { scope: queryScope };
    },
    mutationFn: async () => {
      if (!isAuthenticated) {
        onRequestAuth?.();
        throw new Error('API key required for source ingestion.');
      }
      if (!isValidIsoCalendarDate(argoStart) || !isValidIsoCalendarDate(argoEnd)) {
        throw new Error('ARGO start and end dates must be valid YYYY-MM-DD calendar dates.');
      }
      if (argoStart > argoEnd) {
        throw new Error('ARGO start date must be on or before end date.');
      }
      const depthOpts =
        argoDepthPreset === 'surface'
          ? { depth_min_m: 0, depth_max_m: 5, dataset_label: `ARGO Surface 0-5m (${argoStart}..${argoEnd})` }
          : argoDepthPreset === 'subsurface'
            ? { depth_min_m: 50, depth_max_m: 200, dataset_label: `ARGO Subsurface 50-200m (${argoStart}..${argoEnd})` }
            : { dataset_label: `ARGO Full Profile (${argoStart}..${argoEnd})` };
      return api.ingestArgo({
        mode: 'ifremer',
        start_date: argoStart,
        end_date: argoEnd,
        lat_min: 5.0,
        lat_max: 15.0,
        lon_min: 80.0,
        lon_max: 90.0,
        ...depthOpts,
      });
    },
    onSuccess: (rec, _vars, context) => {
      if (!context || context.scope !== queryScope) return;
      setActionErr(null);
      setActionMsg(`Ingested ${rec.dataset_label} (${rec.qc_accounting.accepted_measurements} QC-valid measurements).`);
      setSelectedDatasetId(rec.source_dataset_id);
      setCompareDatasetId(rec.source_dataset_id);
      qc.invalidateQueries({ queryKey: ['source-datasets', context.scope] });
    },
    onError: (err, _vars, context) => {
      if (!context || context.scope !== queryScope) return;
      setActionErr(extractFastApiErrorMessage(err));
    },
  });

  const ingestRamaMut = useMutation({
    onMutate: () => {
      setActionErr(null);
      setActionMsg(null);
      return { scope: queryScope };
    },
    mutationFn: async () => {
      if (!isAuthenticated) {
        onRequestAuth?.();
        throw new Error('API key required for source ingestion.');
      }
      if (!isValidIsoCalendarDate(ramaStart) || !isValidIsoCalendarDate(ramaEnd)) {
        throw new Error('Mooring start and end dates must be valid YYYY-MM-DD calendar dates.');
      }
      if (ramaStart > ramaEnd) {
        throw new Error('Mooring start date must be on or before end date.');
      }
      return api.ingestRama({
        feed: ramaFeed,
        start_date: ramaStart,
        end_date: ramaEnd,
        lat_min: 5.0,
        lat_max: 15.0,
        lon_min: 80.0,
        lon_max: 90.0,
      });
    },
    onSuccess: (rec, _vars, context) => {
      if (!context || context.scope !== queryScope) return;
      setActionErr(null);
      setActionMsg(`Ingested ${rec.dataset_label} (${rec.qc_accounting.accepted_measurements} QC-valid measurements).`);
      setSelectedDatasetId(rec.source_dataset_id);
      setCompareDatasetId(rec.source_dataset_id);
      qc.invalidateQueries({ queryKey: ['source-datasets', context.scope] });
    },
    onError: (err, _vars, context) => {
      if (!context || context.scope !== queryScope) return;
      setActionErr(extractFastApiErrorMessage(err));
    },
  });

  // Build map traces: NOAA OISST base + ARGO / RAMA overlay markers
  const mapTraces: Data[] = [];
  if (gridQ.data) {
    const g = gridQ.data;
    const zVals = g.sst_available && g.sample_sst ? g.sample_sst : g.ocean_mask;
    mapTraces.push({
      type: 'heatmap',
      x: g.lons,
      y: g.lats,
      z: zVals,
      colorscale: g.sst_available ? 'Thermal' : [[0, '#0f172a'], [1, '#1d4ed8']],
      opacity: 0.78,
      name: g.sst_available ? `NOAA OISST (${g.sample_date || 'sample'})` : 'NOAA Ocean Mask',
      colorbar: { title: { text: g.sst_available ? '°C' : 'Mask' }, thickness: 12 },
    } as Data);
  }

  const insituPoints = obsQ.data?.observations ?? [];
  if (insituPoints.length > 0 && activeDataset) {
    const uniquePointsMap = new Map<string, { lat: number; lon: number; temp: number; label: string }>();
    for (const p of insituPoints) {
      const k = `${p.platform_or_station_id}:${p.cycle_number ?? 'fixed'}`;
      if (!uniquePointsMap.has(k)) {
        uniquePointsMap.set(k, {
          lat: p.latitude,
          lon: p.longitude,
          temp: p.value,
          label: `${p.platform_or_station_id}${p.cycle_number != null ? ` #${p.cycle_number}` : ''} (${p.value}°C @ ${p.depth_m ?? '?'}m)`,
        });
      }
    }
    const pts = Array.from(uniquePointsMap.values());
    mapTraces.push({
      type: 'scatter',
      mode: 'markers',
      x: pts.map((p) => p.lon),
      y: pts.map((p) => p.lat),
      text: pts.map((p) => p.label),
      name: activeDataset.source_system === 'argo' ? 'ARGO Float Profiles' : 'RAMA / BOBOA Moorings',
      marker: {
        size: activeDataset.source_system === 'argo' ? 9 : 13,
        symbol: activeDataset.source_system === 'argo' ? 'circle' : 'diamond',
        color: activeDataset.source_system === 'argo' ? '#38bdf8' : '#fbbf24',
        line: { width: 1.5, color: '#020617' },
      },
    } as Data);
  }

  // Build vertical depth profile plot if bins exist
  const validBins = (activeDataset?.vertical_bins ?? []).filter((b) => b.valid_measurement_count > 0);
  const depthTraces: Data[] =
    validBins.length > 0
      ? [
          {
            type: 'scatter',
            mode: 'lines+markers',
            x: validBins.map((b) => b.mean_value ?? null),
            y: validBins.map((b) => 0.5 * (b.min_depth_m + b.max_depth_m)),
            text: validBins.map((b) => `${b.label}: mean=${b.mean_value}°C (n=${b.valid_measurement_count})`),
            name: 'Depth-Bin Mean Temp (°C)',
            line: { color: '#38bdf8', width: 2 },
            marker: { size: 8, color: '#a855f7' },
          } as Data,
        ]
      : [];

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      <WorkflowStepBanner activeStep={activeStep} onNavigateStep={onNavigateStep} />
      <div className="border-b border-slate-800 pb-4 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-cyan-400">
            <Waves className="w-4 h-4" />
            <span>PHASE 4B &bull; MULTISOURCE OBSERVING NETWORKS</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">
            Multisource Evidence, Depth Structure &amp; Compatibility Workspace
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Compare gridded NOAA OISST v2.1 against ARGO floats, RAMA/BOBOA moorings, and depth-resolved profiles without merging incompatible sensor arrays.
          </p>
        </div>
      </div>

      <ScientificScopeDisclosure
        capabilities={capabilities}
        capabilitiesLoading={capabilitiesLoading}
        capabilitiesError={capabilitiesError}
        context="multisource"
        variant="full"
      />

      {(actionMsg || actionErr) && (
        <div
          role={actionErr ? 'alert' : 'status'}
          className={`rounded-lg border px-4 py-3 text-xs font-mono ${
            actionErr
              ? 'border-rose-700 bg-rose-950/40 text-rose-200'
              : 'border-emerald-700 bg-emerald-950/40 text-emerald-200'
          }`}
        >
          {actionErr || actionMsg}
        </div>
      )}

      {!isAuthenticated && (
        <DataStatePanel
          state="AUTH_REQUIRED"
          title="Multisource inspection requires a tenant-authenticated session."
          description="The source catalogue, tenant-ingested ARGO/RAMA/BOBOA records, geographic overlay, depth bins, and compatibility diagnostics are all tenant-scoped. This build exposes no public catalogue endpoint, so nothing about private datasets is implied or shown while signed out."
          onRequestAuth={onRequestAuth}
          authLabel="Authenticate API"
          testId="multisource-auth"
        />
      )}

      {/* 1. Tenant-scoped source catalog */}
      <section
        className={`space-y-3 rounded-xl ${
          activeStep === 10 ? 'ring-2 ring-blue-500/50 p-1' : ''
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-white">TENANT SOURCE CATALOGUE</h2>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded border border-slate-700 bg-slate-900 text-slate-400">
            Tenant-authenticated endpoint
          </span>
        </div>
        <p className="text-[11px] text-slate-500">
          Catalogue entries describe platform capabilities only. They are served by a tenant-scoped API in
          this build, not a public catalogue, and are never presented as evidence that a private ARGO,
          RAMA, or BOBOA dataset has been ingested.
        </p>
        {!isAuthenticated ? (
          <DataStatePanel
            compact
            state="AUTH_REQUIRED"
            title="The source catalogue is tenant-scoped."
            description="No catalogue rows, platform locations, or availability claims are shown while signed out."
            onRequestAuth={onRequestAuth}
            testId="multisource-catalog-auth"
          />
        ) : catalogQ.isLoading ? (
          <DataStatePanel
            compact
            state="LOADING"
            title="Loading the tenant source catalogue…"
            testId="multisource-catalog-loading"
          />
        ) : catalogQ.error ? (
          <DataStatePanel
            compact
            state={classifyRequestFailure(catalogQ.error)}
            title="The tenant source catalogue could not be loaded."
            detail={extractFastApiErrorMessage(catalogQ.error)}
            onRetry={() => void catalogQ.refetch()}
            testId="multisource-catalog-error"
          />
        ) : catalogSources.length === 0 ? (
          <DataStatePanel
            compact
            state="EMPTY"
            title="No source catalogue entries were returned for this tenant."
            testId="multisource-catalog-empty"
          />
        ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {catalogSources.map((src: SourceCatalogEntry) => (
          <div key={src.source_system} className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-semibold text-white flex items-center gap-1.5">
                {src.source_system === 'rama' ? (
                  <Anchor className="w-4 h-4 text-amber-400" />
                ) : src.source_system === 'argo' ? (
                  <Compass className="w-4 h-4 text-cyan-400" />
                ) : (
                  <Layers className="w-4 h-4 text-blue-400" />
                )}
                <span>{src.display_name}</span>
              </span>
              <span
                className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
                  src.availability_status === 'ACTIVE'
                    ? 'bg-emerald-950/60 border-emerald-700 text-emerald-300'
                    : 'bg-amber-950/60 border-amber-700 text-amber-300'
                }`}
              >
                {src.availability_status}
              </span>
            </div>
            <p className="text-[11px] text-slate-400">{src.depth_capability}</p>
            <p className="text-[11px] font-mono text-slate-300">{src.spatial_coverage_note}</p>
            <ul className="text-[10px] text-amber-300/90 space-y-1 pt-1 list-disc list-inside">
              {src.known_limitations.map((lim, i) => (
                <li key={i}>{lim}</li>
              ))}
            </ul>
          </div>
        ))}
        </div>
        )}
      </section>

      {/* 2. Official Source Ingestion Forms (authenticated only) */}
      {isAuthenticated && (
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-cyan-300 flex items-center gap-2">
              <Download className="w-4 h-4" />
              <span>Ingest Official ARGO Profiles (Ifremer ERDDAP)</span>
            </h2>
            <span className="text-[10px] font-mono text-slate-400">Bay of Bengal (5°–15°N, 80°–90°E)</span>
          </div>
          <div className="grid grid-cols-3 gap-3 text-xs font-mono">
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Start Date</label>
              <input
                type="date"
                value={argoStart}
                onChange={(e) => setArgoStart(e.target.value)}
                className="w-full px-2 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">End Date</label>
              <input
                type="date"
                value={argoEnd}
                onChange={(e) => setArgoEnd(e.target.value)}
                className="w-full px-2 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Depth Slice</label>
              <select
                value={argoDepthPreset}
                onChange={(e) => setArgoDepthPreset(e.target.value as 'all' | 'surface' | 'subsurface')}
                className="w-full px-2 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100 font-sans"
              >
                <option value="all">Full Profile (0–2000 m)</option>
                <option value="surface">Near-Surface (0–5 m)</option>
                <option value="subsurface">Subsurface (50–200 m)</option>
              </select>
            </div>
          </div>
          <button
            type="button"
            disabled={ingestArgoMut.isPending}
            onClick={() => ingestArgoMut.mutate()}
            className="px-3 py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white text-xs font-semibold"
          >
            {ingestArgoMut.isPending ? 'Downloading & Validating ARGO...' : 'Ingest ARGO Profiles'}
          </button>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-amber-300 flex items-center gap-2">
              <Anchor className="w-4 h-4" />
              <span>Ingest Official PMEL RAMA / BOBOA Moorings</span>
            </h2>
            <span className="text-[10px] font-mono text-slate-400">data.pmel.noaa.gov</span>
          </div>
          <div className="grid grid-cols-3 gap-3 text-xs font-mono">
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Official Feed</label>
              <select
                value={ramaFeed}
                onChange={(e) => {
                  const val = e.target.value as 'pmel_boboa' | 'pmel_rama_hourly';
                  setRamaFeed(val);
                  if (val === 'pmel_boboa') {
                    setRamaStart('2021-01-01');
                    setRamaEnd('2021-04-04');
                  } else {
                    setRamaStart('2024-01-01');
                    setRamaEnd('2024-01-10');
                  }
                }}
                className="w-full px-2 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100 font-sans"
              >
                <option value="pmel_boboa">PMEL BOBOA (15°N, 90°E BoB)</option>
                <option value="pmel_rama_hourly">PMEL RAMA Hourly (Indian Ocean)</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">Start Date</label>
              <input
                type="date"
                value={ramaStart}
                onChange={(e) => setRamaStart(e.target.value)}
                className="w-full px-2 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
              />
            </div>
            <div>
              <label className="text-[11px] text-slate-400 block mb-1">End Date</label>
              <input
                type="date"
                value={ramaEnd}
                onChange={(e) => setRamaEnd(e.target.value)}
                className="w-full px-2 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
              />
            </div>
          </div>
          <button
            type="button"
            disabled={ingestRamaMut.isPending}
            onClick={() => ingestRamaMut.mutate()}
            className="px-3 py-1.5 rounded bg-amber-600 hover:bg-amber-500 disabled:opacity-50 text-white text-xs font-semibold"
          >
            {ingestRamaMut.isPending ? 'Downloading & Validating Mooring...' : 'Ingest Mooring Dataset'}
          </button>
        </div>
      </div>
      )}

      {/* 3. Spatial Coverage Overlay + Vertical Depth Profile */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <MapPin className="w-4 h-4 text-cyan-400" />
              <span>Geographic Sensor &amp; Grid Overlay</span>
            </h2>
            {datasets.length > 0 && (
            <select
              aria-label="Select overlay dataset"
              value={activeId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
              className="min-w-0 max-w-full px-2 py-1 rounded bg-slate-950 border border-slate-700 text-xs text-slate-200"
            >
              {datasets.map((d) => (
                <option key={d.source_dataset_id} value={d.source_dataset_id}>
                  {d.dataset_label}
                </option>
              ))}
            </select>
            )}
          </div>
          <p className="text-[10px] font-mono text-slate-500">
            {datasetsQ.data
              ? `Source datasets returned: ${datasets.length} (${nonNoaaDatasets.length} tenant-ingested in-situ; the NOAA baseline is listed separately). These records are separate from the platform catalogue.`
              : 'Source datasets returned: not loaded.'}
          </p>
          {isAuthenticated && (datasetsQ.isLoading || gridQ.isLoading) ? (
            <DataStatePanel
              compact
              state="LOADING"
              title="Loading the NOAA grid overlay and tenant-ingested datasets…"
              testId="multisource-map-loading"
            />
          ) : isAuthenticated && (datasetsQ.error || gridQ.error) ? (
            <DataStatePanel
              compact
              state={classifyRequestFailure(datasetsQ.error || gridQ.error)}
              title="The geographic overlay could not be loaded."
              detail={extractFastApiErrorMessage(datasetsQ.error || gridQ.error)}
              onRetry={() => {
                void datasetsQ.refetch();
                void gridQ.refetch();
              }}
              testId="multisource-map-error"
            />
          ) : !isAuthenticated ? (
            <DataStatePanel
              compact
              state="AUTH_REQUIRED"
              title="Geographic overlay requires an authenticated session."
              description="No map frame, coordinates, or platform markers are rendered while signed out."
              onRequestAuth={onRequestAuth}
              testId="multisource-map-auth"
            />
          ) : !gridHasData ? (
            <DataStatePanel
              compact
              state="EMPTY"
              title="No NOAA grid cells were returned for the overlay domain."
              description="No axes, coordinates, or markers are fabricated for an empty grid."
              testId="multisource-map-empty"
            />
          ) : (
            <>
              {datasetsLoaded && datasets.length === 0 && (
                <DataStatePanel
                  compact
                  state="EMPTY"
                  title="No tenant-ingested ARGO or RAMA/BOBOA datasets were returned."
                  description="Only the authenticated NOAA grid is shown. The source catalogue does not imply that any private dataset was ingested."
                  testId="multisource-datasets-empty"
                />
              )}
              {obsQ.error && (
                <DataStatePanel
                  compact
                  state={classifyRequestFailure(obsQ.error)}
                  title="Observational overlay markers could not be loaded."
                  detail={extractFastApiErrorMessage(obsQ.error)}
                  onRetry={() => void obsQ.refetch()}
                  testId="multisource-observations-error"
                />
              )}
              <PlotlyChart
                data={mapTraces}
                layout={{
                  height: 330,
                  margin: { l: 48, r: 20, t: 20, b: 42 },
                  paper_bgcolor: 'rgba(15,23,42,0.0)',
                  plot_bgcolor: '#020617',
                  font: { color: '#cbd5e1', size: 11 },
                  xaxis: { title: { text: 'Longitude (°E)' }, gridcolor: '#1e293b', linecolor: '#334155', tickcolor: '#475569' },
                  yaxis: { title: { text: 'Latitude (°N)' }, gridcolor: '#1e293b', linecolor: '#334155', tickcolor: '#475569' },
                  legend: { orientation: 'h', y: -0.22 },
                }}
              />
            </>
          )}
          {activeDataset && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px] font-mono pt-1">
              <div className="p-2 rounded bg-slate-950/70 border border-slate-800">
                <div className="text-slate-400 text-[10px]">GEOMETRY</div>
                <div className="text-slate-100">{activeDataset.observation_geometry}</div>
              </div>
              <div className="p-2 rounded bg-slate-950/70 border border-slate-800">
                <div className="text-slate-400 text-[10px]">DEPTH SCOPE</div>
                <div className="text-slate-100">{activeDataset.depth_range.depth_scope}</div>
              </div>
              <div className="p-2 rounded bg-slate-950/70 border border-slate-800">
                <div className="text-slate-400 text-[10px]">QC VALID</div>
                <div className="text-emerald-300">
                  {activeDataset.qc_accounting.accepted_measurements} ({Math.round(activeDataset.qc_accounting.valid_fraction * 100)}%)
                </div>
              </div>
              <div className="p-2 rounded bg-slate-950/70 border border-slate-800">
                <div className="text-slate-400 text-[10px]">PLATFORMS</div>
                <div className="text-slate-100">{activeDataset.platform_or_station_count}</div>
              </div>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-3">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Layers className="w-4 h-4 text-purple-400" />
            <span>Vertical Depth Structure (Non-Interpolated Bins)</span>
          </h2>
          <p
            data-testid="multisource-depth-disclosure"
            className="text-[10px] text-amber-200/90 leading-relaxed"
          >
            Descriptive inspection only. {DEPTH_CAPABILITY.disclosure}
          </p>
          {!isAuthenticated ? (
            <DataStatePanel
              compact
              state="AUTH_REQUIRED"
              title="Depth structure requires an authenticated session."
              description="No depth bins, temperatures, platforms, or location claims are shown while signed out."
              onRequestAuth={onRequestAuth}
              testId="multisource-depth-auth"
            />
          ) : datasetsQ.isLoading ? (
            <DataStatePanel
              compact
              state="LOADING"
              title="Loading tenant-ingested depth datasets…"
              testId="multisource-depth-loading"
            />
          ) : datasetsQ.error ? (
            <DataStatePanel
              compact
              state={classifyRequestFailure(datasetsQ.error)}
              title="Depth dataset records could not be loaded."
              detail={extractFastApiErrorMessage(datasetsQ.error)}
              onRetry={() => void datasetsQ.refetch()}
              testId="multisource-depth-error"
            />
          ) : depthTraces.length === 0 ? (
            <DataStatePanel
              compact
              state="EMPTY"
              title="No valid depth bins are available to plot."
              description={
                activeDataset
                  ? `Dataset ${activeDataset.dataset_label} reports no vertical bins with valid measurements. No placeholder profile is drawn.`
                  : 'No tenant-ingested ARGO or depth-resolved RAMA dataset is available. Ingest or select a depth-resolved dataset to inspect discrete bins.'
              }
              testId="multisource-depth-empty"
            />
          ) : (
            <>
              <PlotlyChart
                data={depthTraces}
                layout={{
                  height: 330,
                  margin: { l: 58, r: 20, t: 20, b: 42 },
                  paper_bgcolor: 'rgba(15,23,42,0.0)',
                  plot_bgcolor: '#020617',
                  font: { color: '#cbd5e1', size: 11 },
                  xaxis: { title: { text: 'Mean Temperature (°C)' }, gridcolor: '#1e293b', linecolor: '#334155', tickcolor: '#475569' },
                  yaxis: { title: { text: 'Depth (m)' }, autorange: 'reversed', gridcolor: '#1e293b', linecolor: '#334155', tickcolor: '#475569' },
                }}
              />
              {activeDataset && (() => {
                const binned = activeDataset.vertical_bins.reduce((s, b) => s + b.valid_measurement_count, 0);
                const acc = activeDataset.qc_accounting.accepted_measurements;
                return acc > binned ? (
                  <p className="text-[11px] font-mono text-slate-400">
                    Binned strata [0,5) to [500,2000] m contain {binned} levels; {acc - binned} deeper accepted levels (&gt;2000 m) make up {acc} total QC-accepted levels.
                  </p>
                ) : null;
              })()}
            </>
          )}
        </div>
      </div>

      {/* 4. Compatibility Assessment & Honest Scientific Boundaries */}
      <div
        className={`rounded-xl border bg-slate-900/40 p-5 space-y-4 ${
          activeStep === 11 ? 'border-blue-500/70 ring-2 ring-blue-500/40' : 'border-slate-800'
        }`}
      >
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <GitCompare className="w-4 h-4 text-purple-400" />
            <span>Multisource Compatibility &amp; Inference Eligibility Assessment</span>
          </h2>
          {nonNoaaDatasets.length > 0 && (
            <select
              aria-label="Select comparison dataset"
              value={effectiveCompareId}
              onChange={(e) => setCompareDatasetId(e.target.value)}
              className="px-2.5 py-1 rounded bg-slate-950 border border-slate-700 text-xs text-slate-200"
            >
              {nonNoaaDatasets.map((d) => (
                <option key={d.source_dataset_id} value={d.source_dataset_id}>
                  Compare NOAA OISST vs {d.dataset_label}
                </option>
              ))}
            </select>
          )}
        </div>

        {!isAuthenticated ? (
          <DataStatePanel
            compact
            state="AUTH_REQUIRED"
            title="Compatibility evaluation requires an authenticated session."
            description="No compatibility status, dimension result, or colocation statistic is inferred while signed out."
            onRequestAuth={onRequestAuth}
            testId="multisource-compatibility-auth"
          />
        ) : datasetsQ.isLoading ? (
          <DataStatePanel
            compact
            state="LOADING"
            title="Loading tenant source datasets for compatibility evaluation…"
            testId="multisource-compatibility-datasets-loading"
          />
        ) : datasetsQ.error ? (
          <DataStatePanel
            compact
            state={classifyRequestFailure(datasetsQ.error)}
            title="Source dataset records could not be loaded for compatibility evaluation."
            detail={extractFastApiErrorMessage(datasetsQ.error)}
            onRetry={() => void datasetsQ.refetch()}
            testId="multisource-compatibility-datasets-error"
          />
        ) : nonNoaaDatasets.length === 0 ? (
          <DataStatePanel
            compact
            state="EMPTY"
            title="No tenant-ingested ARGO or RAMA/BOBOA dataset is available to compare."
            description="The source dataset request succeeded. Ingest a dataset above to run compatibility diagnostics against NOAA OISST v2.1."
            testId="multisource-compatibility-empty"
          />
        ) : compatQ.isLoading ? (
          <DataStatePanel
            compact
            state="LOADING"
            title="Evaluating cross-source compatibility…"
            testId="multisource-compatibility-loading"
          />
        ) : compatQ.error ? (
          <DataStatePanel
            compact
            state={classifyRequestFailure(compatQ.error)}
            title="Compatibility evaluation failed."
            detail={extractFastApiErrorMessage(compatQ.error)}
            onRetry={() => void compatQ.refetch()}
            testId="multisource-compatibility-error"
          />
        ) : !compatQ.data ? (
          <DataStatePanel
            compact
            state="EMPTY"
            title="No compatibility report was returned."
            testId="multisource-compatibility-no-report"
          />
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              <span
                className={`text-xs font-mono px-2.5 py-1 rounded border ${
                  COMPAT_BADGE_MAP[compatQ.data.report.overall_status] || COMPAT_BADGE_MAP.INSUFFICIENT_METADATA
                }`}
              >
                OVERALL COMPATIBILITY: {compatQ.data.report.overall_status}
              </span>
              <span className="text-xs font-mono px-2.5 py-1 rounded border bg-rose-950/50 border-rose-700/60 text-rose-300 flex items-center gap-1.5">
                <ShieldAlert className="w-3.5 h-3.5" />
                <span>CROSS-SENSOR STATISTICAL INFERENCE: {compatQ.data.report.inference_policy_status}</span>
              </span>
            </div>

            {compatQ.data.report.unsupported_reason && (
              <div className="p-3 rounded-lg border border-amber-700/60 bg-amber-950/20 text-xs text-amber-200">
                <strong>Methodological Guardrail:</strong> {compatQ.data.report.unsupported_reason}
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {compatQ.data.report.dimensions.map((dim) => (
                <div key={dim.dimension} className="p-3 rounded-lg border border-slate-800 bg-slate-950/60 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-mono text-slate-300">{dim.dimension}</span>
                    <span className={`text-[10px] font-mono px-1.5 py-0.5 rounded border ${COMPAT_BADGE_MAP[dim.status] || ''}`}>
                      {dim.status}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400">{dim.summary}</p>
                </div>
              ))}
            </div>

            {compatQ.data.colocated_diagnostic && (
              <div className="p-3 rounded-lg border border-slate-700 bg-slate-950/70 space-y-2 text-xs">
                <div className="flex items-center gap-2 font-semibold text-cyan-300">
                  <ShieldCheck className="w-4 h-4" />
                  <span>Descriptive Point-vs-NOAA Colocation Diagnostic ({compatQ.data.colocated_diagnostic.status})</span>
                </div>
                {compatQ.data.colocated_diagnostic.colocated_pairs > 0 ? (
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 font-mono text-[11px]">
                    <div>Pairs: <strong>{compatQ.data.colocated_diagnostic.colocated_pairs}</strong></div>
                    <div>Mean Bias (ARGO/In-situ − NOAA): <strong>{compatQ.data.colocated_diagnostic.mean_diff_insitu_minus_noaa_degC} °C</strong></div>
                    <div>RMSE: <strong>{compatQ.data.colocated_diagnostic.rmse_degC} °C</strong></div>
                    <div>Cutoff: <strong>&le; {compatQ.data.colocated_diagnostic.near_surface_cutoff_m} m</strong></div>
                  </div>
                ) : (
                  <p className="text-slate-400">{compatQ.data.colocated_diagnostic.note}</p>
                )}
                <p
                  data-testid="multisource-argo-foundation-sst-note"
                  className="text-[10px] text-amber-200/90 leading-relaxed"
                >
                  {MULTISOURCE_DISCLOSURE.argoFoundationSst}
                </p>
              </div>
            )}
          </div>
        )}
      </div>

      {/* 5. Source Composition & Depth Feasibility */}
      {isAuthenticated && (compositionStatusQ.data || depthFeasibilityQ.data) && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 space-y-4">
          <h2 className="text-sm font-semibold text-white">
            Source Composition &amp; Depth Comparison Feasibility
          </h2>

          {compositionStatusQ.data && (
            <div className="space-y-2">
              <div className="text-xs font-semibold text-slate-300">Source Composition</div>
              <div className={`rounded-lg border p-3 text-xs font-mono space-y-1 ${
                (compositionStatusQ.data as Record<string, unknown>).status === 'UNSUPPORTED_INSUFFICIENT_DATA'
                  ? 'border-amber-700/50 bg-amber-950/20 text-amber-200'
                  : 'border-slate-700 text-slate-300'
              }`}>
                <div className="font-bold">
                  {String((compositionStatusQ.data as Record<string, unknown>).status ?? 'UNKNOWN')}
                </div>
                <div className="text-slate-400 font-sans">
                  {String((compositionStatusQ.data as Record<string, unknown>).summary ?? '')}
                </div>
              </div>
            </div>
          )}

          {depthFeasibilityQ.data && (
            <div className="space-y-2">
              <div className="text-xs font-semibold text-slate-300">Depth Comparison</div>
              <div className="rounded-lg border border-amber-700/50 bg-amber-950/20 p-3 text-xs font-mono space-y-1">
                <div className="font-bold text-amber-200">
                  UNSUPPORTED_INSUFFICIENT_DATA
                </div>
                <div className="text-slate-400 font-sans">
                  Minimum {String((depthFeasibilityQ.data as Record<string, unknown>).estimand_requirement_days ?? 365)} days
                  per depth layer required. Current in-situ archive is insufficient.
                  Depth comparison compares two layers from the same in-situ source; different depths are
                  different physical estimands (not same-estimand stability).
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
