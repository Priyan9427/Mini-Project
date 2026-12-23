import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { KeyRound, Database } from 'lucide-react';
import { api, type DatasetInfo, type DatasetCoverage, type SpatialGridSample, type DatasetQueryParams } from '../api/client';
import { useQueryScope } from '../api/queryScope';
import { PlotlyChart } from '../components/PlotlyChart';

interface Props {
  isAuthenticated: boolean;
  onRequestAuth: () => void;
}

// ── Helpers ─────────────────────────────────────────────────────────────────

function fmtArea(km2: number): string {
  return km2.toLocaleString('en-US', { maximumFractionDigits: 0 }) + ' km²';
}

function fmtPct(val: number): string {
  return val.toFixed(2) + '%';
}

// ── Stat tile ────────────────────────────────────────────────────────────────

function StatTile({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-700/60 bg-slate-900 px-4 py-3 space-y-1">
      <div className="text-xs text-slate-500 uppercase tracking-wide">{label}</div>
      <div className="text-sm font-mono text-slate-100 leading-tight">{value}</div>
    </div>
  );
}

// ── Ocean mask SVG ───────────────────────────────────────────────────────────

function OceanMaskGrid({ data }: { data: SpatialGridSample | undefined }) {
  const CELL = 5;
  const SIZE = 200; // 40 × 5 px

  if (!data) {
    return (
      <div
        className="inline-flex items-center justify-center rounded border border-slate-700 bg-slate-900"
        style={{ width: SIZE, height: SIZE }}
      >
        <span className="text-xs text-slate-500 font-mono">Loading mask…</span>
      </div>
    );
  }

  const mask = data.ocean_mask; // rows × cols, each value 0 or 1
  if (!mask || mask.length === 0) {
    return (
      <div
        className="inline-flex items-center justify-center rounded border border-slate-700 bg-slate-900"
        style={{ width: SIZE, height: SIZE }}
      >
        <span className="text-xs text-slate-500 font-mono">No mask data</span>
      </div>
    );
  }

  const rows = mask.length;
  const cols = mask[0]?.length ?? 0;

  // Build rect elements. We render at most 40×40 cells; if the grid is larger
  // we subsample uniformly so the SVG stays at exactly 200×200 px.
  const targetRows = Math.min(rows, 40);
  const targetCols = Math.min(cols, 40);

  const rects: React.ReactNode[] = [];
  for (let ri = 0; ri < targetRows; ri++) {
    const srcRow = Math.floor((ri / targetRows) * rows);
    for (let ci = 0; ci < targetCols; ci++) {
      const srcCol = Math.floor((ci / targetCols) * cols);
      const isOcean = (mask[srcRow]?.[srcCol] ?? 0) === 1;
      rects.push(
        <rect
          key={`${ri}-${ci}`}
          x={ci * CELL}
          y={ri * CELL}
          width={CELL}
          height={CELL}
          fill={isOcean ? '#1e40af' : '#374151'}
        />
      );
    }
  }

  return (
    <svg
      width={SIZE}
      height={SIZE}
      className="rounded border border-slate-700"
      aria-label="Ocean mask grid"
    >
      {rects}
    </svg>
  );
}

// ── Row helpers ──────────────────────────────────────────────────────────────

function PropRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <tr className="border-t border-slate-800">
      <td className="py-1.5 pr-4 text-xs text-slate-500 whitespace-nowrap align-top w-44">{label}</td>
      <td className="py-1.5 text-xs font-mono text-slate-200 align-top break-all">{value}</td>
    </tr>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return (
    <div className="text-xs font-semibold text-slate-400 uppercase tracking-wide mb-2">{children}</div>
  );
}

// ── Main view ────────────────────────────────────────────────────────────────

export const DatasetView: React.FC<Props> = ({ isAuthenticated, onRequestAuth }) => {
  const queryScope = useQueryScope();

  const {
    data: info,
    isLoading: infoLoading,
    error: infoError,
  } = useQuery<DatasetInfo>({
    queryKey: ['datasetInfo', queryScope],
    queryFn: () => api.getDatasetInfo(),
    enabled: isAuthenticated,
  });

  const {
    data: coverage,
    isLoading: covLoading,
    error: covError,
  } = useQuery<DatasetCoverage>({
    queryKey: ['datasetCoverage', queryScope],
    queryFn: () => api.getDatasetCoverage(),
    enabled: isAuthenticated,
  });

  const { data: grid, isLoading: gridLoading } = useQuery<SpatialGridSample>({
    queryKey: ['datasetGrid', queryScope],
    queryFn: () => api.getSpatialGridSample(),
    enabled: isAuthenticated,
  });

  const { data: coverage100 } = useQuery<DatasetCoverage>({
    queryKey: ['datasetCoverage100', queryScope],
    queryFn: () => api.getDatasetCoverage({ n_points: 100 } as unknown as DatasetQueryParams),
    enabled: isAuthenticated,
  });

  // ── Auth gate ──────────────────────────────────────────────────────────────
  if (!isAuthenticated) {
    return (
      <div className="max-w-2xl mx-auto py-24 px-4 text-center space-y-4">
        <div className="p-4 inline-flex rounded-full bg-blue-600/10 border border-blue-600/30">
          <KeyRound className="w-8 h-8 text-blue-400" />
        </div>
        <h2 className="text-xl font-semibold text-white">Authentication required</h2>
        <p className="text-sm text-slate-400">
          Dataset metadata, coverage statistics, and the ocean mask grid require an authenticated session.
        </p>
        <button
          onClick={onRequestAuth}
          className="inline-flex items-center gap-2 px-6 py-3 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-medium text-sm"
        >
          <KeyRound className="w-4 h-4" />
          Authenticate
        </button>
      </div>
    );
  }

  const anyLoading = infoLoading || covLoading || gridLoading;
  const anyError = infoError || covError;

  return (
    <div className="max-w-5xl mx-auto py-6 px-4 sm:px-6 lg:px-8 space-y-6">

      {/* ── Section 1: Header ─────────────────────────────────────────────── */}
      <div className="border-b border-slate-800 pb-4">
        <div className="flex items-center gap-2 text-xs font-mono text-blue-400 mb-1">
          <Database className="w-4 h-4" />
          <span>DATASET</span>
        </div>
        <h1 className="text-lg font-bold text-white tracking-tight">
          {info ? info.dataset_name : 'Dataset: NOAA OISST v2.1 · Bay of Bengal'}
        </h1>
        <p className="text-xs font-mono text-slate-500 mt-0.5">
          {info
            ? `${info.product_type} · ${info.temporal_range?.start ?? '2021'} – ${info.temporal_range?.end ?? '2025'} · ${info.total_grid_cells?.toLocaleString()} total cells`
            : 'AVHRR-only Daily 0.25° · 2021–2025 · 1826 days'}
        </p>
      </div>

      {/* Error banner */}
      {anyError && (
        <div className="rounded-lg border border-red-700/50 bg-red-950/30 px-4 py-3 text-xs font-mono text-red-300">
          Failed to load dataset metadata. The API may be unavailable or the session expired.
        </div>
      )}

      {/* ── Section 2: 4 stat tiles ───────────────────────────────────────── */}
      <div>
        <SectionTitle>Coverage Summary</SectionTitle>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <StatTile
            label="Ocean Area"
            value={
              info
                ? fmtArea(info.effective_ocean_area_km2)
                : anyLoading
                ? '—'
                : 'N/A'
            }
          />
          <StatTile
            label="Ocean Cells"
            value={
              info
                ? `${info.admitted_ocean_cells.toLocaleString()} / ${info.total_grid_cells.toLocaleString()}`
                : anyLoading
                ? '—'
                : 'N/A'
            }
          />
          <StatTile
            label="Temporal Coverage"
            value={
              coverage
                ? fmtPct(coverage.temporal_coverage_pct)
                : anyLoading
                ? '—'
                : 'N/A'
            }
          />
          <StatTile
            label="Spatial Coverage"
            value={
              coverage
                ? fmtPct(coverage.mean_spatial_coverage_pct)
                : anyLoading
                ? '—'
                : 'N/A'
            }
          />
        </div>
      </div>

      {/* ── Section 3: Ocean mask SVG ─────────────────────────────────────── */}
      <div>
        <SectionTitle>Ocean Mask</SectionTitle>
        <div className="flex items-start gap-4">
          <OceanMaskGrid data={grid} />
          <div className="space-y-2 pt-1">
            <p className="text-xs font-mono text-slate-400">
              Ocean Mask · 5°–15°N 80°–90°E · 40×40 cells at 0.25°
            </p>
            <div className="flex items-center gap-3 text-xs font-mono text-slate-500">
              <span className="flex items-center gap-1.5">
                <span
                  className="inline-block w-3 h-3 rounded-sm"
                  style={{ background: '#1e40af' }}
                />
                Ocean (mask=1)
              </span>
              <span className="flex items-center gap-1.5">
                <span
                  className="inline-block w-3 h-3 rounded-sm"
                  style={{ background: '#374151' }}
                />
                Land (mask=0)
              </span>
            </div>
            {info && (
              <p className="text-xs font-mono text-slate-500">
                Mask source: {info.mask_source}
              </p>
            )}
            {grid?.sample_date && (
              <p className="text-xs font-mono text-slate-500">
                Sample date: {grid.sample_date}
              </p>
            )}
          </div>
        </div>
      </div>

      {/* ── Section 4: Dataset properties table ──────────────────────────── */}
      <div>
        <SectionTitle>Dataset Specification</SectionTitle>
        <div className="rounded-lg border border-slate-700/60 bg-slate-900 overflow-hidden">
          <table className="w-full">
            <tbody>
              <PropRow label="Provider" value={info?.provider ?? '—'} />
              <PropRow label="Version" value={info?.version ?? '—'} />
              <PropRow label="Product Type" value={info?.product_type ?? '—'} />
              <PropRow label="Study Domain" value={info?.study_domain ?? '—'} />
              <PropRow
                label="Spatial Resolution"
                value={info ? `${info.spatial_resolution}°` : '—'}
              />
              <PropRow
                label="Variables"
                value={
                  info?.variables?.length
                    ? info.variables.map((v) => `${v.name} (${v.units})`).join(', ')
                    : '—'
                }
              />
              <PropRow label="Mask Source" value={info?.mask_source ?? '—'} />
              <PropRow label="Area Weighting" value={info?.area_weighting_method ?? '—'} />
            </tbody>
          </table>
        </div>
      </div>

      {/* ── Section 5: Archive Integrity ──────────────────────────────────── */}
      <div>
        <SectionTitle>Archive Integrity</SectionTitle>
        <div className="rounded-lg border border-slate-700/60 bg-slate-900 overflow-hidden">
          <table className="w-full">
            <tbody>
              <PropRow
                label="Expected Days"
                value={coverage ? coverage.total_expected_days.toLocaleString() : '—'}
              />
              <PropRow
                label="Available Dates"
                value={coverage ? coverage.unique_available_valid_dates.toLocaleString() : '—'}
              />
              <PropRow
                label="Missing Dates"
                value={coverage ? coverage.missing_date_count.toLocaleString() : '—'}
              />
              <PropRow
                label="Complete Archive"
                value={
                  coverage
                    ? coverage.is_complete_archive
                      ? 'YES'
                      : 'NO'
                    : '—'
                }
              />
              <PropRow
                label="Manifest Checksums"
                value={coverage ? coverage.manifest_checksum_count.toLocaleString() : '—'}
              />
            </tbody>
          </table>
        </div>
      </div>

      {/* ── Section 5b: Spatial Coverage Timeseries chart ────────────────── */}
      {(coverage100?.coverage_timeseries ?? coverage?.coverage_timeseries ?? []).length > 0 && (
        <div>
          <SectionTitle>Spatial Coverage Timeseries</SectionTitle>
          <div className="rounded-lg border border-slate-700/60 bg-slate-900 overflow-hidden">
            <PlotlyChart
              data={[
                {
                  type: 'scatter' as const,
                  mode: 'lines' as const,
                  x: (coverage100?.coverage_timeseries ?? coverage?.coverage_timeseries ?? []).map((p) => p.date),
                  y: (coverage100?.coverage_timeseries ?? coverage?.coverage_timeseries ?? []).map((p) => p.coverage_percentage),
                  line: { color: '#3b82f6', width: 1.5 },
                  fill: 'tozeroy' as const,
                  fillcolor: 'rgba(59,130,246,0.08)',
                  hovertemplate: '%{x}<br>Coverage: %{y:.1f}%<extra></extra>',
                  name: '',
                } as unknown as import('plotly.js').Data,
              ]}
              layout={{
                paper_bgcolor: '#0f172a',
                plot_bgcolor: '#1e293b',
                font: { color: '#94a3b8', family: 'ui-monospace, monospace', size: 11 },
                height: 200,
                margin: { t: 10, r: 20, b: 50, l: 55 },
                xaxis: {
                  gridcolor: '#334155',
                  linecolor: '#334155',
                  tickfont: { size: 10, color: '#64748b' },
                  type: 'date' as const,
                },
                yaxis: {
                  range: [0, 100],
                  gridcolor: '#334155',
                  linecolor: '#334155',
                  tickfont: { size: 10, color: '#94a3b8' },
                  title: { text: 'Coverage (%)', font: { size: 10, color: '#94a3b8' } },
                },
                showlegend: false,
              }}
              config={{ displayModeBar: false, responsive: true }}
              style={{ height: '200px' }}
            />
          </div>
        </div>
      )}

      {/* ── Section 6: Variables table ────────────────────────────────────── */}
      {info?.variables && info.variables.length > 0 && (
        <div>
          <SectionTitle>Variables</SectionTitle>
          <div className="rounded-lg border border-slate-700/60 bg-slate-900 overflow-x-auto">
            <table className="w-full text-xs font-mono">
              <thead>
                <tr className="border-b border-slate-800">
                  <th className="text-left py-2 px-3 text-slate-500 font-normal uppercase tracking-wide">Name</th>
                  <th className="text-left py-2 px-3 text-slate-500 font-normal uppercase tracking-wide">Units</th>
                  <th className="text-left py-2 px-3 text-slate-500 font-normal uppercase tracking-wide">Standard Name</th>
                  <th className="text-left py-2 px-3 text-slate-500 font-normal uppercase tracking-wide">Description</th>
                </tr>
              </thead>
              <tbody>
                {info.variables.map((v) => (
                  <tr key={v.name} className="border-t border-slate-800">
                    <td className="py-1.5 px-3 text-slate-200">{v.name}</td>
                    <td className="py-1.5 px-3 text-slate-400">{v.units}</td>
                    <td className="py-1.5 px-3 text-slate-400">{v.standard_name}</td>
                    <td className="py-1.5 px-3 text-slate-500">{v.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
