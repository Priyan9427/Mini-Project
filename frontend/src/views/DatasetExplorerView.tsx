import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Database,
  Calendar,
  Table,
  RefreshCw,
  Compass,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  FileCheck,
  MapPin,
  ShieldCheck
} from 'lucide-react';
import {
  api,
  extractFastApiErrorMessage,
  type DatasetInfo,
  type DatasetCoverage,
  type SpatialGridSample,
} from '../api/client';
import { PlotlyChart } from '../components/PlotlyChart';

const DOMAIN_PRESETS = [
  { label: 'Default Bay of Bengal (5°–15°N, 80°–90°E)', latMin: 5.0, latMax: 15.0, lonMin: 80.0, lonMax: 90.0 },
  { label: 'Central BoB Subdomain (7°–12°N, 82°–88°E)', latMin: 7.0, latMax: 12.0, lonMin: 82.0, lonMax: 88.0 },
  { label: 'Northern BoB Shelf (10°–15°N, 82°–90°E)', latMin: 10.0, latMax: 15.0, lonMin: 82.0, lonMax: 90.0 },
] as const;

interface DatasetExplorerViewProps {
  isAuthenticated?: boolean;
  onRequestAuth?: () => void;
}

export const DatasetExplorerView: React.FC<DatasetExplorerViewProps> = ({
  isAuthenticated = false,
  onRequestAuth,
}) => {
  const [viewMode, setViewMode] = useState<'sst' | 'mask'>('sst');
  const [showArchiveAudit, setShowArchiveAudit] = useState<boolean>(false);

  // Filter inputs & applied query state
  const [startDateInput, setStartDateInput] = useState('2021-01-01');
  const [endDateInput, setEndDateInput] = useState('2025-12-31');
  const [latMinInput, setLatMinInput] = useState(5.0);
  const [latMaxInput, setLatMaxInput] = useState(15.0);
  const [lonMinInput, setLonMinInput] = useState(80.0);
  const [lonMaxInput, setLonMaxInput] = useState(90.0);
  const [filterError, setFilterError] = useState<string | null>(null);

  const [appliedQuery, setAppliedQuery] = useState({
    start_date: '2021-01-01',
    end_date: '2025-12-31',
    lat_min: 5.0,
    lat_max: 15.0,
    lon_min: 80.0,
    lon_max: 90.0,
  });

  const domainParams = {
    lat_min: appliedQuery.lat_min,
    lat_max: appliedQuery.lat_max,
    lon_min: appliedQuery.lon_min,
    lon_max: appliedQuery.lon_max,
  };

  const isValidCalendarDate = (value: string): boolean => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const [yStr, mStr, dStr] = value.split('-');
    const y = Number(yStr);
    const m = Number(mStr);
    const d = Number(dStr);
    const dt = new Date(Date.UTC(y, m - 1, d));
    return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
  };

  const handleApplyFilters = (e: React.FormEvent) => {
    e.preventDefault();
    setFilterError(null);
    if (!isValidCalendarDate(startDateInput) || !isValidCalendarDate(endDateInput)) {
      setFilterError('Start date and end date must be valid YYYY-MM-DD calendar dates.');
      return;
    }
    if (endDateInput <= startDateInput) {
      setFilterError('End date must be strictly after start date.');
      return;
    }
    if (
      !Number.isFinite(latMinInput) ||
      !Number.isFinite(latMaxInput) ||
      latMinInput < -90 ||
      latMaxInput > 90 ||
      latMaxInput - latMinInput < 0.25
    ) {
      setFilterError('Latitude bounds must satisfy -90 <= lat_min < lat_max <= 90 with >= 0.25° span.');
      return;
    }
    if (
      !Number.isFinite(lonMinInput) ||
      !Number.isFinite(lonMaxInput) ||
      lonMinInput < -180 ||
      lonMaxInput > 360 ||
      lonMaxInput - lonMinInput < 0.25
    ) {
      setFilterError('Longitude bounds must satisfy -180 <= lon_min < lon_max <= 360 with >= 0.25° span.');
      return;
    }
    setAppliedQuery({
      start_date: startDateInput,
      end_date: endDateInput,
      lat_min: latMinInput,
      lat_max: latMaxInput,
      lon_min: lonMinInput,
      lon_max: lonMaxInput,
    });
  };

  const applyPreset = (preset: (typeof DOMAIN_PRESETS)[number]) => {
    setLatMinInput(preset.latMin);
    setLatMaxInput(preset.latMax);
    setLonMinInput(preset.lonMin);
    setLonMaxInput(preset.lonMax);
    setFilterError(null);
    setAppliedQuery((prev) => ({
      ...prev,
      lat_min: preset.latMin,
      lat_max: preset.latMax,
      lon_min: preset.lonMin,
      lon_max: preset.lonMax,
    }));
  };

  const {
    data: info,
    isLoading: infoLoading,
    error: infoError,
    refetch: refetchInfo,
  } = useQuery<DatasetInfo>({
    queryKey: ['datasetInfo', domainParams],
    queryFn: () => api.getDatasetInfo(domainParams),
    enabled: isAuthenticated,
  });

  const {
    data: coverage,
    isLoading: covLoading,
    error: covError,
    refetch: refetchCoverage,
  } = useQuery<DatasetCoverage>({
    queryKey: ['datasetCoverage', appliedQuery],
    queryFn: () => api.getDatasetCoverage(appliedQuery),
    enabled: isAuthenticated,
  });

  const {
    data: gridSample,
    isLoading: gridLoading,
    error: gridError,
    refetch: refetchGrid,
  } = useQuery<SpatialGridSample>({
    queryKey: ['spatialGridSample', domainParams],
    queryFn: () => api.getSpatialGridSample(domainParams),
    enabled: isAuthenticated,
  });

  if (!isAuthenticated) {
    return (
      <div className="rounded-xl border border-amber-700/60 bg-amber-950/25 p-4 text-xs text-amber-200 flex items-center justify-between gap-3">
        <span>
          Session authentication is required to view dataset metadata, coverage, and spatial grids.
        </span>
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
    );
  }

  if (infoLoading || covLoading || gridLoading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[400px] space-y-3">
        <RefreshCw className="w-8 h-8 text-blue-400 animate-spin" />
        <p className="text-sm font-mono text-slate-400">Loading dataset metadata, coverage &amp; spatial grids...</p>
      </div>
    );
  }

  if (infoError || covError || gridError || !info) {
    const errObj = infoError || covError || gridError;
    return (
      <div className="max-w-5xl mx-auto py-8 px-4">
        <div role="alert" className="p-6 rounded-xl border border-rose-800 bg-rose-950/20 text-rose-300 space-y-3">
          <h3 className="font-semibold text-sm">Failed to retrieve dataset specifications or coverage</h3>
          <p className="text-xs font-mono">{extractFastApiErrorMessage(errObj)}</p>
          <button
            type="button"
            onClick={() => {
              void refetchInfo();
              void refetchCoverage();
              void refetchGrid();
            }}
            className="inline-flex items-center space-x-1.5 px-3 py-1 rounded bg-rose-900/50 hover:bg-rose-800/60 border border-rose-700 text-xs font-mono"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Retry Dataset Loading</span>
          </button>
        </div>
      </div>
    );
  }

  const sstAvailable = Boolean(gridSample?.sst_available && gridSample?.sample_sst != null);
  const effectiveViewMode = viewMode === 'sst' && sstAvailable ? 'sst' : 'mask';
  const heatmapZ = effectiveViewMode === 'sst' ? gridSample?.sample_sst : gridSample?.ocean_mask;
  const colorscale =
    effectiveViewMode === 'sst'
      ? [
          [0, '#1e3a8a'],
          [0.3, '#0284c7'],
          [0.6, '#38bdf8'],
          [0.8, '#f59e0b'],
          [1.0, '#ef4444'],
        ]
      : [
          [0, '#0f172a'],
          [1, '#0284c7'],
        ];

  const mapData: Plotly.Data[] = [
    {
      type: 'heatmap',
      x: gridSample?.lons || [],
      y: gridSample?.lats || [],
      z: (heatmapZ || []) as number[][],
      colorscale: colorscale as Plotly.ColorScale,
      colorbar: {
        title: {
          text: effectiveViewMode === 'sst' ? 'SST (°C)' : 'Mask (1=Ocean)',
          font: { color: '#94a3b8', size: 11 },
        },
        tickfont: { color: '#cbd5e1', size: 10 },
        len: 0.8,
        thickness: 14,
      },
      hoverongaps: false,
      hovertemplate:
        effectiveViewMode === 'sst'
          ? 'Lon: %{x:.2f}°E<br>Lat: %{y:.2f}°N<br>SST: %{z:.2f} °C<extra></extra>'
          : 'Lon: %{x:.2f}°E<br>Lat: %{y:.2f}°N<br>Mask: %{z}<extra></extra>',
    },
  ];

  const mapLayout: Partial<Plotly.Layout> = {
    title: {
      text:
        effectiveViewMode === 'sst'
          ? `Observed SST Field (${gridSample?.sample_date || 'Sample'}) (°C)`
          : 'NOAA Land-Sea Mask Classification (Actual Grid)',
      font: { color: '#f1f5f9', size: 13 },
      x: 0.05,
    },
    xaxis: {
      title: { text: 'Longitude (°E)' },
      color: '#94a3b8',
      gridcolor: '#1e293b',
      tickformat: '.1f',
    },
    yaxis: {
      title: { text: 'Latitude (°N)' },
      color: '#94a3b8',
      gridcolor: '#1e293b',
      tickformat: '.1f',
    },
    margin: { l: 50, r: 30, t: 40, b: 45 },
  };

  const timeseriesData: Plotly.Data[] = [
    {
      type: 'scatter',
      mode: 'lines+markers',
      name: 'Spatial Validity (%)',
      x: coverage?.coverage_timeseries.map((pt) => pt.date) || [],
      y: coverage?.coverage_timeseries.map((pt) => pt.coverage_percentage) || [],
      line: { color: '#38bdf8', width: 1.5 },
      marker: { size: 5, color: '#0284c7' },
      hovertemplate: 'Date: %{x}<br>Spatial Ocean Validity: %{y:.2f}%<extra></extra>',
    },
  ];

  const timeseriesLayout: Partial<Plotly.Layout> = {
    title: {
      text: 'Observed Spatial Ocean Validity f_valid(t) [%]',
      font: { color: '#f1f5f9', size: 13 },
      x: 0.05,
    },
    xaxis: {
      title: { text: `Observation Date (${coverage?.study_period_start} to ${coverage?.study_period_end})` },
      color: '#94a3b8',
      gridcolor: '#1e293b',
    },
    yaxis: {
      title: { text: 'Spatial Ocean Validity %' },
      color: '#94a3b8',
      gridcolor: '#1e293b',
      range: [0, 105],
    },
    margin: { l: 50, r: 20, t: 40, b: 45 },
  };

  const sampleChecksumEntries = Object.entries(coverage?.sample_checksums || {});

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8">
      {/* Title & Product Information */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <div className="flex items-center space-x-2 text-xs font-mono text-blue-400">
            <Database className="w-4 h-4" />
            <span>SATELLITE DATASET ARCHIVE</span>
          </div>
          <h1 className="text-xl sm:text-2xl font-bold text-white tracking-tight">{info.dataset_name}</h1>
          <p className="text-xs text-slate-400 font-mono mt-0.5">
            Provider: {info.provider} &bull; Product: {info.product_type} &bull; Version: {info.version} &bull;{' '}
            {info.study_domain}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="px-2.5 py-1 rounded bg-slate-800 border border-slate-700 text-xs font-mono text-slate-300">
            Resolution: {info.spatial_resolution}° (~27.8 km)
          </span>
          <span className="px-2.5 py-1 rounded bg-blue-950 border border-blue-800 text-xs font-mono text-blue-300">
            Mask: {info.mask_source}
          </span>
        </div>
      </div>

      {/* Study Period & Spatial Domain Query Bar */}
      <form
        onSubmit={handleApplyFilters}
        className="rounded-xl border border-slate-800 bg-slate-900/50 p-4 space-y-3 text-xs"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center space-x-2 font-semibold text-slate-200">
            <MapPin className="w-4 h-4 text-emerald-400" />
            <span>Query Study Period &amp; Spatial Domain</span>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {DOMAIN_PRESETS.map((p) => (
              <button
                key={p.label}
                type="button"
                onClick={() => applyPreset(p)}
                className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-[11px] font-mono text-slate-300"
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {filterError && (
          <div className="p-2.5 rounded border border-rose-800 bg-rose-950/30 text-rose-300 font-mono text-[11px]">
            {filterError}
          </div>
        )}

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-7 gap-3 font-mono items-end">
          <div>
            <label htmlFor="explorer-start-date" className="block text-slate-400 font-sans mb-1">
              Start Date
            </label>
            <input
              id="explorer-start-date"
              type="date"
              value={startDateInput}
              onChange={(e) => setStartDateInput(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
            />
          </div>
          <div>
            <label htmlFor="explorer-end-date" className="block text-slate-400 font-sans mb-1">
              End Date
            </label>
            <input
              id="explorer-end-date"
              type="date"
              value={endDateInput}
              onChange={(e) => setEndDateInput(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
            />
          </div>
          <div>
            <label htmlFor="explorer-lat-min" className="block text-slate-400 font-sans mb-1">
              Lat Min (°N)
            </label>
            <input
              id="explorer-lat-min"
              type="number"
              step="0.25"
              value={Number.isNaN(latMinInput) ? '' : latMinInput}
              onChange={(e) => setLatMinInput(parseFloat(e.target.value))}
              className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
            />
          </div>
          <div>
            <label htmlFor="explorer-lat-max" className="block text-slate-400 font-sans mb-1">
              Lat Max (°N)
            </label>
            <input
              id="explorer-lat-max"
              type="number"
              step="0.25"
              value={Number.isNaN(latMaxInput) ? '' : latMaxInput}
              onChange={(e) => setLatMaxInput(parseFloat(e.target.value))}
              className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
            />
          </div>
          <div>
            <label htmlFor="explorer-lon-min" className="block text-slate-400 font-sans mb-1">
              Lon Min (°E)
            </label>
            <input
              id="explorer-lon-min"
              type="number"
              step="0.25"
              min={-180}
              max={360}
              value={Number.isNaN(lonMinInput) ? '' : lonMinInput}
              onChange={(e) => setLonMinInput(parseFloat(e.target.value))}
              className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
            />
          </div>
          <div>
            <label htmlFor="explorer-lon-max" className="block text-slate-400 font-sans mb-1">
              Lon Max (°E)
            </label>
            <input
              id="explorer-lon-max"
              type="number"
              step="0.25"
              min={-180}
              max={360}
              value={Number.isNaN(lonMaxInput) ? '' : lonMaxInput}
              onChange={(e) => setLonMaxInput(parseFloat(e.target.value))}
              className="w-full px-2.5 py-1.5 rounded bg-slate-950 border border-slate-800 text-slate-100"
            />
          </div>
          <button
            type="submit"
            className="px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-white font-sans font-semibold"
          >
            Apply Domain &amp; Dates
          </button>
        </div>
      </form>

      {/* 6 Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono text-slate-400">TEMPORAL COMPLETENESS</span>
            {coverage && (
              <span
                className={`text-[10px] font-mono px-1.5 py-0.5 rounded border ${
                  coverage.is_complete_archive
                    ? 'bg-emerald-950/60 border-emerald-800 text-emerald-300'
                    : 'bg-amber-950/60 border-amber-800 text-amber-300'
                }`}
              >
                {coverage.is_complete_archive ? 'Complete 100%' : 'Partial Archive'}
              </span>
            )}
          </div>
          <p className="text-xl font-bold text-purple-400 font-mono">
            {coverage ? `${coverage.temporal_coverage_pct.toFixed(2)}%` : 'Not available'}
          </p>
          <p className="text-xs text-slate-500 font-mono">
            {coverage
              ? `${coverage.unique_available_valid_dates} of ${coverage.total_expected_days} expected study days`
              : 'Not available'}
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono text-slate-400">MEAN SPATIAL OCEAN VALIDITY</span>
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded border bg-blue-950/60 border-blue-800 text-blue-300">
              A_valid / A_eff
            </span>
          </div>
          <p className="text-xl font-bold text-blue-400 font-mono">
            {coverage ? `${coverage.mean_spatial_coverage_pct.toFixed(2)}%` : 'Not available'}
          </p>
          <p className="text-xs text-slate-500 font-mono">Valid ocean support on available observation dates</p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono text-slate-400">OBSERVATION INVENTORY</span>
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded border bg-slate-800 text-slate-400">
              {coverage ? `${coverage.study_period_start} to ${coverage.study_period_end}` : 'Not available'}
            </span>
          </div>
          <p className="text-xl font-bold text-slate-200 font-mono">
            {coverage ? `${coverage.unique_available_valid_dates} Avail / ${coverage.missing_date_count} Missing` : 'Not available'}
          </p>
          <p className="text-xs text-slate-500 font-mono">
            {coverage ? `Total period: ${coverage.total_expected_days} calendar days` : 'Not available'}
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 space-y-1">
          <span className="text-xs font-mono text-slate-400">EFFECTIVE OCEAN AREA (A_eff)</span>
          <p className="text-xl font-bold text-emerald-400 font-mono">
            {info.effective_ocean_area_km2.toLocaleString()} km²
          </p>
          <p className="text-xs text-slate-500 font-mono">{info.area_weighting_method}</p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 space-y-1">
          <span className="text-xs font-mono text-slate-400">CELL ADMISSION RATIO</span>
          <p className="text-xl font-bold text-slate-100 font-mono">
            {info.admitted_ocean_cells} / {info.total_grid_cells} cells
          </p>
          <p className="text-xs text-slate-500 font-mono">
            {info.excluded_land_cells} land cells masked via NOAA lsmask
          </p>
        </div>

        <div className="rounded-lg border border-slate-800 bg-slate-900/40 p-4 space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono text-slate-400">CHECKSUM &amp; INTEGRITY AUDIT</span>
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
          </div>
          <p className="text-xl font-bold text-amber-300 font-mono">
            {coverage ? `${coverage.duplicate_file_count} Dups / ${coverage.invalid_file_count} Invalid` : 'Not available'}
          </p>
          <p className="text-xs text-slate-500 font-mono">
            {coverage?.cache_manifest_present
              ? `${coverage.manifest_checksum_count} files indexed with SHA-256`
              : 'Cache manifest checksums unavailable'}
          </p>
        </div>
      </div>

      {/* Archive Status Callout */}
      {coverage && !coverage.is_complete_archive && (
        <div className="rounded-lg border border-amber-800/60 bg-amber-950/20 p-4 text-amber-300 text-xs font-mono space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
            <div className="flex items-start space-x-2">
              <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold text-amber-200 text-sm">
                  PARTIAL LOCAL ARCHIVE NOTICE ({coverage.temporal_coverage_pct.toFixed(2)}% TEMPORAL COMPLETENESS)
                </p>
                <p className="mt-1 text-slate-300">
                  Local storage contains <strong>{coverage.unique_available_valid_dates}</strong> verified observation dates out of{' '}
                  <strong>{coverage.total_expected_days}</strong> calendar days ({coverage.study_period_start} to{' '}
                  {coverage.study_period_end}). <strong>{coverage.missing_date_count}</strong> days are missing.
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setShowArchiveAudit(!showArchiveAudit)}
              className="px-3 py-1.5 rounded bg-amber-900/40 hover:bg-amber-900/60 border border-amber-700/60 text-amber-200 text-xs flex items-center space-x-1.5 shrink-0 self-start transition"
            >
              <FileCheck className="w-3.5 h-3.5" />
              <span>{showArchiveAudit ? 'Hide Audit Details' : 'View Audit Details'}</span>
              {showArchiveAudit ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
            </button>
          </div>

          {showArchiveAudit && (
            <div className="pt-3 border-t border-amber-800/40 grid grid-cols-1 md:grid-cols-2 gap-4 bg-slate-950/60 p-3 rounded border border-amber-900/40">
              <div>
                <span className="text-slate-400 font-semibold block mb-1">
                  Sample Missing Dates ({coverage.missing_date_count} total missing):
                </span>
                <div className="max-h-28 overflow-y-auto space-y-0.5 text-[11px] text-slate-400">
                  {coverage.missing_dates.slice(0, 30).map((d) => (
                    <span key={d} className="inline-block bg-slate-900 px-1.5 py-0.5 rounded mr-1 mb-1 border border-slate-800">
                      {d}
                    </span>
                  ))}
                  {coverage.missing_date_count > 30 && (
                    <span className="text-slate-500 italic block mt-1">
                      ... and {coverage.missing_date_count - 30} more missing dates
                    </span>
                  )}
                </div>
              </div>
              <div className="space-y-1 text-[11px] text-slate-400">
                <span className="text-slate-400 font-semibold block">Rejected &amp; Duplicate Files:</span>
                <p>
                  <strong>Duplicate Dates:</strong> {coverage.duplicate_dates.length > 0 ? coverage.duplicate_dates.join(', ') : 'None'}
                </p>
                <p>
                  <strong>Invalid Files Rejected:</strong> {coverage.invalid_file_count > 0 ? coverage.invalid_files.join('; ') : 'None'}
                </p>
              </div>
            </div>
          )}
        </div>
      )}

      {coverage && coverage.is_complete_archive && (
        <div className="rounded-lg border border-emerald-800/60 bg-emerald-950/20 px-4 py-3 text-emerald-300 flex items-center space-x-2 text-xs font-mono">
          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>
            <strong>COMPLETE ARCHIVE COVERAGE:</strong> All <strong>{coverage.total_expected_days}</strong> calendar days in{' '}
            {coverage.study_period_start} to {coverage.study_period_end} are present and verified.
          </span>
        </div>
      )}

      {/* Checksum Verification Panel */}
      {(gridSample?.sample_sha256 || sampleChecksumEntries.length > 0) && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-xs font-mono space-y-2">
          <div className="flex items-center space-x-2 text-emerald-400 font-semibold">
            <ShieldCheck className="w-4 h-4" />
            <span>Cached Observation SHA-256 Checksums</span>
          </div>
          {gridSample?.sample_file && gridSample.sample_sha256 && (
            <div className="text-[11px] text-slate-300">
              Preview file <span className="text-blue-300">{gridSample.sample_file}</span>: SHA-256{' '}
              <span className="text-emerald-300 break-all">{gridSample.sample_sha256}</span>
            </div>
          )}
          {sampleChecksumEntries.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 pt-1">
              {sampleChecksumEntries.map(([fname, sha]) => (
                <div key={fname} className="p-2 rounded bg-slate-950 border border-slate-800 text-[11px] truncate">
                  <span className="text-slate-300">{fname}:</span>{' '}
                  <span className="text-emerald-400">{sha}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Spatial Grid & Coverage Timeseries */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2">
              <Compass className="w-4 h-4 text-blue-400" />
              <span className="text-xs font-semibold text-slate-200">Spatial Domain Grid ({info.spatial_resolution}°)</span>
            </div>
            <div className="flex items-center space-x-1 bg-slate-950 p-0.5 rounded border border-slate-800 text-[11px] font-mono">
              <button
                type="button"
                disabled={!sstAvailable}
                onClick={() => setViewMode('sst')}
                className={`px-2 py-0.5 rounded disabled:opacity-40 ${
                  effectiveViewMode === 'sst' ? 'bg-blue-600 text-white font-medium' : 'text-slate-400'
                }`}
              >
                SST Field
              </button>
              <button
                type="button"
                onClick={() => setViewMode('mask')}
                className={`px-2 py-0.5 rounded ${
                  effectiveViewMode === 'mask' ? 'bg-blue-600 text-white font-medium' : 'text-slate-400'
                }`}
              >
                Land-Sea Mask
              </button>
            </div>
          </div>

          {!sstAvailable && (
            <div
              data-testid="sst-unavailable-notice"
              className="p-3 rounded-lg border border-amber-800/60 bg-amber-950/20 text-amber-200 text-[11px] font-mono"
            >
              <strong>SST Field Unavailable:</strong>{' '}
              {gridSample?.sst_unavailable_reason ||
                'No cached satellite NetCDF observations are available for this domain. Displaying verified NOAA land-sea mask instead without fabricating SST values.'}
            </div>
          )}

          <PlotlyChart data={mapData} layout={mapLayout} style={{ height: '340px' }} />
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-3">
          <div className="flex items-center space-x-2">
            <Calendar className="w-4 h-4 text-emerald-400" />
            <span className="text-xs font-semibold text-slate-200">Temporal Ocean Support Continuity</span>
          </div>
          <PlotlyChart data={timeseriesData} layout={timeseriesLayout} style={{ height: '340px' }} />
          <p className="text-[11px] text-slate-500 font-mono">
            * Spatial validity f_valid(t) = A_valid(t) / A_eff across {coverage?.unique_available_valid_dates ?? 0} available dates.
          </p>
        </div>
      </div>

      {/* Provenance, Manifest & Quality vs. Scientific Instability Distinction */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-mono font-bold text-cyan-400">DATASET PROVENANCE &amp; MANIFEST</span>
            <span className="px-2 py-0.5 rounded bg-slate-950 border border-slate-800 font-mono text-[10px] text-slate-300">
              {info.dataset_id || 'noaa_oisst_v21_bob'}
            </span>
          </div>
          <div className="font-mono text-[11px] text-slate-300 space-y-1">
            <div>Area Weighting: <span className="text-slate-100">{info.area_weighting_method}</span></div>
            <div>
              Cache Manifest:{' '}
              <span className={coverage?.cache_manifest_present ? 'text-emerald-300' : 'text-amber-300'}>
                {coverage?.cache_manifest_present
                  ? `Present (${coverage.manifest_checksum_count} indexed SHA-256 digests)`
                  : 'Manifest file unavailable'}
              </span>
            </div>
            <div>
              Ocean / Land Mask Split: <span className="text-slate-100">{info.admitted_ocean_cells} ocean cells</span> &bull;{' '}
              <span className="text-slate-400">{info.excluded_land_cells} excluded land/coastal cells</span>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-2">
          <div className="font-mono font-bold text-amber-300">DATA QUALITY VS. SCIENTIFIC INSTABILITY</div>
          <div className="font-mono text-[11px] text-slate-300 space-y-1">
            <div>
              QC Flags (Missing / Invalid / Duplicate):{' '}
              <span className="text-slate-100">
                {coverage?.missing_date_count ?? 0} missing &bull; {coverage?.invalid_file_count ?? 0} invalid &bull; {coverage?.duplicate_file_count ?? 0} duplicate
              </span>
            </div>
            <div>
              Point-Observation Fields (Depth, Buoy/Float Timestamp Distribution, In-Situ QC):{' '}
              <span className="text-amber-300">{info.observation_level_note || 'Unavailable for gridded L4 satellite analysis'}</span>
            </div>
            <p className="font-sans text-[11px] text-slate-400 pt-0.5">
              Missing or masked observations reflect input data gaps (preserved as NaN without imputation), distinct from representation sensitivity between valid estimators.
            </p>
          </div>
        </div>
      </div>

      {/* Variables Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/40 overflow-hidden space-y-0">
        <div className="p-4 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Table className="w-4 h-4 text-blue-400" />
            <h2 className="text-sm font-semibold text-slate-200">Available NetCDF Variables &amp; Units</h2>
          </div>
          <span className="text-xs font-mono text-slate-400">{info.variables.length} registered variables</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="bg-slate-950/60 text-slate-400 uppercase text-[10px] border-b border-slate-800">
              <tr>
                <th className="py-2.5 px-4">Variable Name</th>
                <th className="py-2.5 px-4">CF Standard Name</th>
                <th className="py-2.5 px-4">Units</th>
                <th className="py-2.5 px-4">Description</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-300">
              {info.variables.map((v) => (
                <tr key={v.name} className="hover:bg-slate-800/20 transition">
                  <td className="py-2.5 px-4 font-bold text-blue-400">{v.name}</td>
                  <td className="py-2.5 px-4 text-slate-400">{v.standard_name}</td>
                  <td className="py-2.5 px-4 text-emerald-400 font-bold">{v.units}</td>
                  <td className="py-2.5 px-4 font-sans text-slate-300">{v.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
