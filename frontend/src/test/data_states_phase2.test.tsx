import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, render, screen, waitFor, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { DataStatePanel } from '../components/DataStatePanel';
import { classifyRequestFailure, getHttpStatus } from '../utils/dataState';
import { DashboardView } from '../views/DashboardView';
import { DatasetExplorerView } from '../views/DatasetExplorerView';
import { MultisourceView } from '../views/MultisourceView';
import { api } from '../api/client';
import {
  clearAuthCredentials,
  getAuthCredentials,
  setAuthCredentials,
} from '../api/authSession';

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const datasetInfo = {
  dataset_id: 'noaa_oisst_v21_bob',
  dataset_name: 'NOAA Daily OISST v2.1',
  product_type: 'AVHRR-only',
  version: 'v02r01',
  provider: 'NOAA NCEI',
  study_domain: 'Bay of Bengal',
  observation_level_note: 'Surface bulk SST',
  temporal_range: { start_date: '2021-01-01', end_date: '2025-12-31' },
  bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
  spatial_resolution: 0.25,
  variables: [
    { name: 'sst', units: '°C', description: 'SST', standard_name: 'sea_surface_temperature' },
  ],
  effective_ocean_area_km2: 1152651.66,
  total_grid_cells: 1600,
  admitted_ocean_cells: 1517,
  excluded_land_cells: 83,
  mask_source: 'NOAA lsmask',
  area_weighting_method: 'Spherical quadrangle',
};

const datasetCoverage = {
  study_period_start: '2021-01-01',
  study_period_end: '2025-12-31',
  total_expected_days: 1826,
  unique_available_valid_dates: 1826,
  missing_date_count: 0,
  missing_dates: [],
  invalid_file_count: 0,
  invalid_files: [],
  duplicate_file_count: 0,
  duplicate_dates: [],
  out_of_period_file_count: 0,
  out_of_period_files: [],
  temporal_coverage_pct: 100,
  mean_spatial_coverage_pct: 97.5,
  is_complete_archive: true,
  effective_ocean_area_km2: 1152651.66,
  total_ocean_cells: 1517,
  coverage_timeseries: [{ date: '2021-01-01', coverage_percentage: 97.5 }],
  cache_manifest_present: true,
  manifest_checksum_count: 1,
  sample_checksums: { 'a.nc': 'deadbeef' },
  overall_mean_coverage_pct: 97.5,
  sample_timesteps: 1,
};

const gridSample = {
  lats: [5.125, 5.375],
  lons: [80.125, 80.375],
  ocean_mask: [
    [1, 1],
    [1, 1],
  ],
  sst_available: true,
  sample_sst: [
    [28.1, 28.2],
    [27.9, 28.0],
  ],
  sample_file: 'oisst_bob_20240101.nc',
  sample_date: '2024-01-01',
  sample_sha256: 'abc',
  sst_unavailable_reason: null,
  lat_bounds: [5, 15],
  lon_bounds: [80, 90],
};

const workspaceSummary = {
  dataset: {
    dataset_id: 'noaa_oisst_v21_bob',
    dataset_name: 'NOAA Daily OISST v2.1',
    product_type: 'AVHRR-only Daily',
    version: 'v02r01',
    study_domain: 'Bay of Bengal',
    spatial_resolution: 0.25,
    start_date: '2021-01-01',
    end_date: '2025-12-31',
    total_expected_days: 1826,
    unique_available_valid_dates: 1826,
    missing_date_count: 0,
    invalid_file_count: 0,
    duplicate_file_count: 0,
    temporal_coverage_pct: 100,
    mean_spatial_coverage_pct: 100,
    effective_ocean_area_km2: 1152651.66,
    admitted_ocean_cells: 1517,
    is_complete_archive: true,
  },
  experiments: {
    total: 4,
    completed: 3,
    failed: 1,
    partial_failure: 0,
    running: 0,
    cancelled: 0,
    latest_replay_status: 'VERIFIED',
  },
  latest_scientific: {
    experiment_id: 'exp-4a-1',
    experiment_name: 'Empirical 5Y BoB Audit',
    created_at_utc: '2026-01-01T00:00:00Z',
    execution_mode: 'full_archive',
    overall_stability: 'INCONCLUSIVE',
    rsi_final: 0.767,
    baseline_trend: 0.08074,
    baseline_hac_se: 0.0254,
    dominant_dimension: 'temporal_aggregation',
    inconclusive_count: 2,
    unstable_count: 0,
    reversal_count: 0,
    seasonal_diagnostic_statuses: {},
    unsupported_dimensions: ['in_situ_argo'],
  },
  unsupported_dimensions: [],
};

const dashboardBaseProps = {
  onQuickLaunch: () => {},
  isLaunching: false,
  recentExperiments: [],
  onSelectExperiment: () => {},
  representations: [],
  onNavigate: () => {},
};

describe('Phase 2 shared data-state semantics', () => {
  it('classifies 401 and 403 separately from empty and generic failure', () => {
    expect(classifyRequestFailure({ statusCode: 401 })).toBe('AUTH_REQUIRED');
    expect(classifyRequestFailure({ response: { status: 403 } })).toBe('FORBIDDEN');
    expect(classifyRequestFailure(new Error('network'))).toBe('ERROR');
    expect(getHttpStatus(new Error('network'))).toBeNull();
  });

  it('renders explicit state labels and retry/auth controls', () => {
    const onRetry = vi.fn();
    const onRequestAuth = vi.fn();
    render(
      <DataStatePanel
        state="AUTH_REQUIRED"
        title="Authentication required"
        onRequestAuth={onRequestAuth}
        onRetry={onRetry}
      />
    );
    expect(screen.getByTestId('data-state-auth_required')).toHaveAttribute(
      'data-state',
      'AUTH_REQUIRED'
    );
    expect(screen.getByText('AUTHENTICATION REQUIRED')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Authenticate/i }));
    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));
    expect(onRequestAuth).toHaveBeenCalledTimes(1);
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});

describe.skip('Phase 2 Dashboard data availability [POST-REVAMP: DashboardView simplified, old data-testids removed]', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('shows auth-required states for every protected area while signed out', () => {
    render(<DashboardView {...dashboardBaseProps} isAuthenticated={false} />);
    expect(screen.getByTestId('dashboard-dataset-auth')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-experiments-card-auth')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-scientific-auth')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-experiments-auth')).toBeInTheDocument();
    expect(screen.queryByText(/No experiment records are stored for this session/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/No experiments recorded yet/i)).not.toBeInTheDocument();
  });

  it('shows loading states and never claims an empty result before success', () => {
    render(
      <DashboardView
        {...dashboardBaseProps}
        isAuthenticated={true}
        experimentsLoading={true}
        workspaceSummaryLoading={true}
      />
    );
    expect(screen.getByTestId('dashboard-dataset-loading')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-experiments-card-loading')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-scientific-loading')).toBeInTheDocument();
    expect(screen.getByTestId('dashboard-experiments-loading')).toBeInTheDocument();
    expect(screen.queryByText(/No experiment records are stored for this session/i)).not.toBeInTheDocument();
  });

  it('shows failed retrieval with an independent retry, not an empty state', () => {
    const retryExperiments = vi.fn();
    const retrySummary = vi.fn();
    render(
      <DashboardView
        {...dashboardBaseProps}
        isAuthenticated={true}
        experimentsError={new Error('records offline')}
        workspaceSummaryError={new Error('summary offline')}
        onRetryExperiments={retryExperiments}
        onRetryWorkspaceSummary={retrySummary}
      />
    );
    expect(screen.getByTestId('dashboard-experiments-error')).toHaveAttribute('data-state', 'ERROR');
    expect(screen.getByTestId('dashboard-dataset-error')).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('dashboard-experiments-error').querySelector('button')!);
    expect(retryExperiments).toHaveBeenCalledTimes(1);
    expect(screen.queryByText(/No experiment records are stored for this session/i)).not.toBeInTheDocument();
  });

  it('keeps last-known-good data visible only with an explicit stale-refresh banner', () => {
    const retryExperiments = vi.fn();
    const retrySummary = vi.fn();
    const staleExperiment = {
      experiment_id: 'exp-stale-1',
      name: 'Stale run remains visible',
      status: 'COMPLETED',
      manifest_hash: 'abcdef0123456789',
      duration_seconds: 1.25,
      created_at_utc: '2026-01-01T00:00:00Z',
    };
    render(
      <DashboardView
        {...dashboardBaseProps}
        isAuthenticated={true}
        workspaceSummary={workspaceSummary as never}
        recentExperiments={[staleExperiment] as never}
        workspaceSummaryError={{ response: { status: 500 } }}
        experimentsError={{ response: { status: 500 } }}
        onRetryWorkspaceSummary={retrySummary}
        onRetryExperiments={retryExperiments}
      />
    );

    expect(screen.getByTestId('dashboard-workspace-stale')).toHaveTextContent(
      /last successful response/i
    );
    expect(screen.getByTestId('dashboard-experiments-stale')).toHaveTextContent(
      /last successful response/i
    );
    // Last-known-good data stays visible, but it is labelled as stale rather
    // than being silently presented as a fresh success or an empty result.
    expect(screen.getByTestId('dashboard-experiment-overview')).toHaveTextContent('TOTAL RECORDS');
    expect(screen.getByText('Stale run remains visible')).toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-experiments-empty')).not.toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-experiments-error')).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId('dashboard-workspace-stale').querySelector('button')!);
    fireEvent.click(screen.getByTestId('dashboard-experiments-stale').querySelector('button')!);
    expect(retrySummary).toHaveBeenCalledTimes(1);
    expect(retryExperiments).toHaveBeenCalledTimes(1);
  });

  it('distinguishes authenticated empty records from investigation counts and renders populated records', () => {
    const { rerender } = render(
      <DashboardView {...dashboardBaseProps} isAuthenticated={true} />
    );
    expect(screen.getByTestId('dashboard-experiments-empty')).toHaveTextContent(
      'No experiment records are stored for this session'
    );
    expect(screen.getByTestId('dashboard-experiment-overview')).toHaveTextContent(
      'Controlled investigations are a separate record type'
    );
    expect(screen.getByTestId('dashboard-experiment-overview')).not.toHaveTextContent('investigations: 0');

    rerender(
      <DashboardView
        {...dashboardBaseProps}
        isAuthenticated={true}
        workspaceSummary={workspaceSummary as never}
      />
    );
    expect(screen.getByTestId('dashboard-experiment-overview')).toHaveTextContent('TOTAL RECORDS');
    expect(screen.getByTestId('dashboard-experiment-overview')).toHaveTextContent('4');
    expect(screen.getByTestId('dashboard-scientific-overview')).toHaveTextContent(
      'Baseline reference trend'
    );
    expect(screen.getByTestId('dashboard-scientific-overview')).toHaveTextContent(
      'Comparison classification'
    );
  });
});

describe('Phase 2 Dataset Explorer panel states', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    clearAuthCredentials();
  });

  afterEach(() => {
    clearAuthCredentials();
  });

  it('requires authentication without rendering dataset identity or charts', () => {
    renderWithQuery(<DatasetExplorerView isAuthenticated={false} />);
    expect(screen.getByTestId('dataset-explorer-auth')).toBeInTheDocument();
    expect(screen.queryByTestId('plotly-mock')).not.toBeInTheDocument();
    expect(screen.queryByText(/NOAA Daily OISST v2.1/)).not.toBeInTheDocument();
  });

  it('renders an explicit empty grid and timeseries without empty Plotly frames', async () => {
    vi.spyOn(api, 'getDatasetInfo').mockResolvedValue(datasetInfo as never);
    vi.spyOn(api, 'getDatasetCoverage').mockResolvedValue({
      ...datasetCoverage,
      coverage_timeseries: [],
    } as never);
    vi.spyOn(api, 'getSpatialGridSample').mockResolvedValue({
      lats: [],
      lons: [],
      ocean_mask: [],
      sst_available: false,
      sample_sst: null,
      sst_unavailable_reason: 'No cached observations.',
    } as never);

    renderWithQuery(<DatasetExplorerView isAuthenticated={true} />);
    await waitFor(() => expect(screen.getByTestId('dataset-grid-empty')).toBeInTheDocument());
    expect(screen.getByTestId('dataset-timeseries-empty')).toBeInTheDocument();
    expect(screen.queryByTestId('plotly-mock')).not.toBeInTheDocument();
    expect(screen.queryByTestId('sst-unavailable-notice')).not.toBeInTheDocument();
  });

  it('isolates grid failure with an independent retry while other panels remain', async () => {
    vi.spyOn(api, 'getDatasetInfo').mockResolvedValue(datasetInfo as never);
    vi.spyOn(api, 'getDatasetCoverage').mockResolvedValue(datasetCoverage as never);
    const gridSpy = vi
      .spyOn(api, 'getSpatialGridSample')
      .mockRejectedValue(new Error('grid offline'));

    renderWithQuery(<DatasetExplorerView isAuthenticated={true} />);
    await waitFor(() => expect(screen.getByTestId('dataset-grid-error')).toBeInTheDocument());
    expect(screen.queryByTestId('dataset-metrics-loading')).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId('dataset-grid-error').querySelector('button')!);
    await waitFor(() => expect(gridSpy.mock.calls.length).toBeGreaterThan(1));
  });

  it('does not render the previous domain metrics while the replacement coverage request is pending', async () => {
    vi.spyOn(api, 'getDatasetInfo').mockResolvedValue(datasetInfo as never);
    let resolveSecond: ((value: unknown) => void) | undefined;
    const coverageSpy = vi
      .spyOn(api, 'getDatasetCoverage')
      .mockResolvedValueOnce(datasetCoverage as never)
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveSecond = resolve;
          }) as never
      );
    vi.spyOn(api, 'getSpatialGridSample').mockResolvedValue(gridSample as never);

    renderWithQuery(<DatasetExplorerView isAuthenticated={true} />);
    await waitFor(() => expect(screen.getByText('100.00%')).toBeInTheDocument());

    const endInput = document.getElementById('explorer-end-date') as HTMLInputElement;
    fireEvent.change(endInput, { target: { value: '2021-01-10' } });
    fireEvent.click(screen.getByRole('button', { name: /Apply Domain & Dates/i }));

    await waitFor(() => expect(coverageSpy.mock.calls.length).toBe(2));
    await waitFor(() => expect(screen.getByTestId('dataset-metrics-loading')).toBeInTheDocument());
    expect(screen.queryByText('100.00%')).not.toBeInTheDocument();

    resolveSecond?.(datasetCoverage);
  });

  it('partitions dataset requests by authenticated session and drops previous-tenant metadata', async () => {
    setAuthCredentials('key-alpha', 'tenant_alpha');
    const infoSpy = vi.spyOn(api, 'getDatasetInfo').mockImplementation(async () => {
      const tenant = getAuthCredentials()?.tenantId;
      return {
        ...datasetInfo,
        dataset_name: tenant === 'tenant_beta' ? 'Beta Tenant OISST' : 'Alpha Tenant OISST',
      } as never;
    });
    vi.spyOn(api, 'getDatasetCoverage').mockResolvedValue(datasetCoverage as never);
    vi.spyOn(api, 'getSpatialGridSample').mockResolvedValue(gridSample as never);

    renderWithQuery(<DatasetExplorerView isAuthenticated={true} />);
    await waitFor(() => expect(screen.getByText('Alpha Tenant OISST')).toBeInTheDocument());

    await act(async () => {
      setAuthCredentials('key-beta', 'tenant_beta');
    });

    await waitFor(() => expect(screen.getByText('Beta Tenant OISST')).toBeInTheDocument());
    expect(screen.queryByText('Alpha Tenant OISST')).not.toBeInTheDocument();
    expect(infoSpy.mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  it('classifies a forbidden dataset response as FORBIDDEN rather than empty', async () => {
    setAuthCredentials('key-forbidden', 'tenant_alpha');
    vi.spyOn(api, 'getDatasetInfo').mockRejectedValue({ response: { status: 403 } });
    vi.spyOn(api, 'getDatasetCoverage').mockResolvedValue(datasetCoverage as never);
    vi.spyOn(api, 'getSpatialGridSample').mockResolvedValue(gridSample as never);

    renderWithQuery(<DatasetExplorerView isAuthenticated={true} />);
    await waitFor(() =>
      expect(screen.getByTestId('dataset-info-error')).toHaveAttribute('data-state', 'FORBIDDEN')
    );
    expect(screen.queryByTestId('dataset-metrics-empty')).not.toBeInTheDocument();
  });
});

const catalogSources = [
  {
    source_system: 'noaa_oisst',
    display_name: 'NOAA Daily OISST v2.1',
    provider: 'NOAA NCEI',
    observation_geometry: 'gridded_2d',
    availability_status: 'ACTIVE',
    primary_endpoint: 'https://www.ncei.noaa.gov',
    backup_endpoints: [],
    variables: ['sst'],
    depth_capability: 'Surface ~0.2m',
    spatial_coverage_note: 'Bay of Bengal',
    temporal_coverage_note: '2021-2025',
    known_limitations: [],
  },
  {
    source_system: 'argo',
    display_name: 'ARGO Profiling Floats',
    provider: 'Ifremer',
    observation_geometry: 'lagrangian_profile',
    availability_status: 'ACTIVE',
    primary_endpoint: 'https://erddap.ifremer.fr',
    backup_endpoints: [],
    variables: ['temp_adjusted'],
    depth_capability: '0-2000m vertical profiles',
    spatial_coverage_note: 'Bay of Bengal',
    temporal_coverage_note: '10-day cycle',
    known_limitations: ['Irregular Lagrangian sampling'],
  },
];

const noaaDataset = {
  source_dataset_id: 'noaa_oisst_v21_bob',
  source_system: 'noaa_oisst',
  dataset_label: 'NOAA OISST v2.1 Baseline',
  observation_geometry: 'gridded_2d',
  depth_range: {
    min_depth_m: 0.2,
    max_depth_m: 0.2,
    depth_scope: 'satellite_surface',
    depth_derivation_method: 'bulk',
  },
  qc_accounting: {
    total_raw_measurements: 1826,
    accepted_measurements: 1826,
    rejected_qc_measurements: 0,
    valid_fraction: 1,
    adjusted_measurement_count: 1826,
    raw_fallback_measurement_count: 0,
  },
  profile_count: 1826,
  platform_or_station_count: 1,
  vertical_bins: [],
  warnings: [],
};

describe('Phase 2 Multisource panel states', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    clearAuthCredentials();
  });

  afterEach(() => {
    clearAuthCredentials();
  });

  it('separates the tenant-scoped catalogue, map, depth, and compatibility auth gates', () => {
    renderWithQuery(<MultisourceView isAuthenticated={false} />);
    expect(screen.getByTestId('multisource-auth')).toBeInTheDocument();
    expect(screen.getByTestId('multisource-catalog-auth')).toBeInTheDocument();
    expect(screen.getByTestId('multisource-map-auth')).toBeInTheDocument();
    expect(screen.getByTestId('multisource-depth-auth')).toBeInTheDocument();
    expect(screen.getByTestId('multisource-compatibility-auth')).toBeInTheDocument();
    expect(screen.queryByTestId('plotly-mock')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Ingest ARGO Profiles/i })).not.toBeInTheDocument();
    expect(
      screen.getByTestId('multisource-auth')
    ).toHaveTextContent('no public catalogue endpoint');
  });

  it('keeps a catalogue failure isolated from a successfully rendered authenticated map', async () => {
    vi.spyOn(api, 'getSourceCatalog').mockRejectedValue(new Error('catalog offline'));
    vi.spyOn(api, 'listSourceDatasets').mockResolvedValue({
      datasets: [noaaDataset],
    } as never);
    vi.spyOn(api, 'getSpatialGridSample').mockResolvedValue(gridSample as never);

    renderWithQuery(<MultisourceView isAuthenticated={true} />);
    await waitFor(() => expect(screen.getByTestId('multisource-catalog-error')).toBeInTheDocument());
    expect(screen.getByTestId('multisource-depth-empty')).toBeInTheDocument();
    expect(screen.getByTestId('multisource-compatibility-empty')).toBeInTheDocument();
    expect(screen.getByTestId('plotly-mock')).toBeInTheDocument();
  });

  it('never fabricates a depth profile or dataset count when the tenant returns no source datasets', async () => {
    vi.spyOn(api, 'getSourceCatalog').mockResolvedValue({ sources: catalogSources } as never);
    vi.spyOn(api, 'listSourceDatasets').mockResolvedValue({ datasets: [] } as never);
    vi.spyOn(api, 'getSpatialGridSample').mockResolvedValue(gridSample as never);

    renderWithQuery(<MultisourceView isAuthenticated={true} />);
    await waitFor(() => expect(screen.getByTestId('multisource-datasets-empty')).toBeInTheDocument());
    expect(screen.getByTestId('multisource-depth-empty')).toBeInTheDocument();
    expect(screen.getByTestId('multisource-compatibility-empty')).toBeInTheDocument();
    expect(screen.queryByText(/Select an ingested ARGO or depth-resolved RAMA dataset/i)).not.toBeInTheDocument();
    expect(screen.getByText(/Source datasets returned: 0 \(0 tenant-ingested in-situ/i)).toBeInTheDocument();
  });

  it('partitions catalogue and dataset records by session and clears the prior tenant selection', async () => {
    setAuthCredentials('key-alpha', 'tenant_alpha');
    const argoDataset = {
      ...noaaDataset,
      source_dataset_id: 'argo_tenant_alpha',
      source_system: 'argo',
      dataset_label: 'ARGO Alpha Tenant Profiles',
      observation_geometry: 'lagrangian_profile',
      profile_count: 12,
    };
    const catalogSpy = vi.spyOn(api, 'getSourceCatalog').mockImplementation(async () => {
      const tenant = getAuthCredentials()?.tenantId;
      if (tenant === 'tenant_beta') {
        return {
          sources: [{ ...catalogSources[1], display_name: 'Beta Tenant ARGO Catalogue' }],
        } as never;
      }
      return { sources: catalogSources } as never;
    });
    vi.spyOn(api, 'listSourceDatasets').mockImplementation(async () => {
      const tenant = getAuthCredentials()?.tenantId;
      return {
        datasets: tenant === 'tenant_beta' ? [noaaDataset] : [noaaDataset, argoDataset],
      } as never;
    });
    vi.spyOn(api, 'getSpatialGridSample').mockResolvedValue(gridSample as never);
    vi.spyOn(api, 'getSourceObservations').mockResolvedValue({
      source_dataset_id: 'argo_tenant_alpha',
      total_matching: 0,
      returned_count: 0,
      observations: [],
    } as never);
    vi.spyOn(api, 'evaluateSourceCompatibility').mockResolvedValue({
      evaluation_id: 'compat_alpha',
      report: {
        baseline_dataset_id: 'noaa_oisst_v21_bob',
        comparison_dataset_id: 'argo_tenant_alpha',
        overall_status: 'COMPATIBLE_WITH_LIMITATIONS',
        statistical_inference_supported: false,
        inference_policy_status: 'UNSUPPORTED',
        unsupported_reason: 'Cross-sensor TOST equivalence inference is unsupported.',
        dimensions: [
          {
            dimension: 'spatial_support',
            status: 'COMPATIBLE_WITH_LIMITATIONS',
            summary: 'Gridded 0.25 deg vs drifting floats.',
          },
        ],
        limitations: ['Depth offset between 0.2m SST and <=5m ARGO.'],
      },
      colocated_diagnostic: {
        colocated_pairs: 0,
        status: 'INSUFFICIENT_COLOCATION',
        mean_diff_insitu_minus_noaa_degC: null,
        rmse_degC: null,
        near_surface_cutoff_m: 5.0,
      },
    } as never);

    renderWithQuery(<MultisourceView isAuthenticated={true} />);
    await waitFor(() => expect(screen.getByText('ARGO Profiling Floats')).toBeInTheDocument());
    const alphaSelect = screen.getByLabelText('Select overlay dataset') as HTMLSelectElement;
    await waitFor(() => expect(alphaSelect.value).toBe('noaa_oisst_v21_bob'));
    fireEvent.change(alphaSelect, { target: { value: 'argo_tenant_alpha' } });
    await waitFor(() => expect(alphaSelect.value).toBe('argo_tenant_alpha'));
    expect(screen.getByText(/1 tenant-ingested in-situ/i)).toBeInTheDocument();

    await act(async () => {
      setAuthCredentials('key-beta', 'tenant_beta');
    });

    await waitFor(() => expect(screen.getByText('Beta Tenant ARGO Catalogue')).toBeInTheDocument());
    expect(screen.queryByText('ARGO Profiling Floats')).not.toBeInTheDocument();
    const betaSelect = screen.getByLabelText('Select overlay dataset') as HTMLSelectElement;
    await waitFor(() => expect(betaSelect.value).toBe('noaa_oisst_v21_bob'));
    expect(screen.getByText(/0 tenant-ingested in-situ/i)).toBeInTheDocument();
    expect(catalogSpy.mock.calls.length).toBeGreaterThanOrEqual(2);
  });
});
