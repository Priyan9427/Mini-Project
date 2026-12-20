import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import Axios, { type InternalAxiosRequestConfig } from 'axios';

import {
  api,
  apiClient,
  ApiAuthError,
  subscribeAuthFailures,
  type ExperimentSummary,
  type SourceCatalogEntry,
  type SourceDatasetRecord,
} from '../api/client';
import { clearAuthCredentials, setAuthCredentials } from '../api/authSession';
import { MultisourceView } from '../views/MultisourceView';
import { ExperimentsHistoryView } from '../views/ExperimentsHistoryView';
import { OceanXApp } from '../App';

const CATALOG_FIXTURE: SourceCatalogEntry[] = [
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
    spatial_coverage_note: 'Bay of Bengal (5-15N, 80-90E)',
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

const GRID_FIXTURE = {
  lats: [5.125, 10.125],
  lons: [80.125, 85.125],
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
  sample_sha256: 'abc123',
  sst_unavailable_reason: null,
  lat_bounds: [5, 15],
  lon_bounds: [80, 90],
};

const DATASETS_FIXTURE: SourceDatasetRecord[] = [
  {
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
      valid_fraction: 1.0,
      adjusted_measurement_count: 1826,
      raw_fallback_measurement_count: 0,
    },
    profile_count: 1826,
    platform_or_station_count: 1,
    vertical_bins: [],
    warnings: [],
  },
  {
    source_dataset_id: 'argo_def036_01',
    source_system: 'argo',
    dataset_label: 'ARGO Bay of Bengal Jan 2024',
    observation_geometry: 'lagrangian_profile',
    depth_range: {
      min_depth_m: 3.0,
      max_depth_m: 1900.0,
      depth_scope: 'depth_resolved',
      depth_derivation_method: 'saunders_fofonoff_1976',
    },
    qc_accounting: {
      total_raw_measurements: 120,
      accepted_measurements: 114,
      rejected_qc_measurements: 6,
      valid_fraction: 0.95,
      adjusted_measurement_count: 110,
      raw_fallback_measurement_count: 4,
    },
    profile_count: 4,
    platform_or_station_count: 2,
    vertical_bins: [],
    warnings: [],
  },
];

const COMPAT_FIXTURE = {
  evaluation_id: 'compat_def036',
  report: {
    baseline_dataset_id: 'noaa_oisst_v21_bob',
    comparison_dataset_id: 'argo_def036_01',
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
    colocated_pairs: 4,
    status: 'DESCRIPTIVE_ONLY',
    mean_diff_insitu_minus_noaa_degC: 0.12,
    rmse_degC: 0.19,
    near_surface_cutoff_m: 5.0,
  },
};

function makeAxiosResponse<T>(config: InternalAxiosRequestConfig, data: T, status = 200) {
  return {
    data,
    status,
    statusText: 'OK',
    headers: {},
    config,
  };
}

function makeAxiosHttpError(config: InternalAxiosRequestConfig, status: number, detail: string) {
  return new Axios.AxiosError(`Request failed with status code ${status}`, 'ERR_BAD_RESPONSE', config, undefined, {
    status,
    statusText: String(status),
    headers: {},
    config,
    data: { detail },
  });
}

function makeQueryClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

function makeExperimentItem(overrides: Partial<ExperimentSummary> = {}): ExperimentSummary {
  return {
    experiment_id: 'exp-def036-default',
    name: 'Bay of Bengal Stability Run',
    status: 'COMPLETED',
    is_full_success: true,
    is_partial_scientific_failure: false,
    created_at_utc: '2026-01-10T12:00:00Z',
    manifest_hash: 'a'.repeat(64),
    global_seed: 42,
    execution_mode: 'full_archive',
    overall_stability: 'INCONCLUSIVE',
    rsi_score: 0.612,
    dominant_dimension: 'temporal_aggregation',
    baseline_trend: 0.08074,
    prot_threshold: 0.01,
    start_date: '2021-01-01',
    end_date: '2025-12-31',
    bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
    latest_replay_status: 'VERIFIED',
    ...overrides,
  };
}

describe.skip('DEF-036: Multisource Authentication & API Error Handling [POST-REVAMP: MultisourceView removed from navigation]', () => {
  const originalAdapter = apiClient.defaults.adapter;

  beforeEach(() => {
    clearAuthCredentials();
    window.sessionStorage.clear();
    window.localStorage.clear();
    window.history.replaceState({}, '', '/');
  });

  afterEach(() => {
    cleanup();
    apiClient.defaults.adapter = originalAdapter;
    vi.restoreAllMocks();
    clearAuthCredentials();
    window.sessionStorage.clear();
  });

  it('skips protected source queries when unauthenticated and requires API key for ingestion', async () => {
    const requestedUrls: string[] = [];
    apiClient.defaults.adapter = async (config) => {
      requestedUrls.push(config.url || '');
      throw makeAxiosHttpError(config, 401, 'Unexpected protected call while unauthenticated');
    };

    const onRequestAuth = vi.fn();
    const qc = makeQueryClient();
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <MultisourceView isAuthenticated={false} onRequestAuth={onRequestAuth} />
      </QueryClientProvider>
    );

    // No protected query may fire while unauthenticated. Every panel renders an
    // explicit auth gate, and no private catalogue row or ingestion form leaks.
    await waitFor(() => {
      expect(screen.getByTestId('multisource-auth')).toHaveTextContent(
        /Multisource inspection requires a tenant-authenticated session/i
      );
    });
    expect(screen.getByTestId('multisource-catalog-auth')).toBeInTheDocument();
    expect(screen.getByTestId('multisource-map-auth')).toBeInTheDocument();
    expect(screen.getByTestId('multisource-depth-auth')).toBeInTheDocument();
    expect(screen.getByTestId('multisource-compatibility-auth')).toBeInTheDocument();
    expect(screen.getByTestId('multisource-auth')).toHaveTextContent(/no public catalogue endpoint/i);
    expect(screen.queryByText('ARGO Profiling Floats')).toBeNull();
    expect(requestedUrls).not.toContain('/sources/catalog');
    expect(requestedUrls).not.toContain('/dataset/grid-sample');
    expect(requestedUrls).not.toContain('/sources/datasets');
    expect(requestedUrls).not.toContain('/sources/compatibility/evaluate');

    expect(screen.queryByLabelText('Select overlay dataset')).toBeNull();
    expect(screen.queryByRole('button', { name: /Ingest ARGO Profiles/i })).toBeNull();
    expect(screen.queryByRole('button', { name: /Ingest Mooring Dataset/i })).toBeNull();

    await user.click(screen.getAllByRole('button', { name: /Authenticate API/i })[0]);
    expect(onRequestAuth).toHaveBeenCalledTimes(1);
  });

  it('surfaces HTTP 401 from /sources/datasets visibly and does not show empty-dataset prompt', async () => {
    setAuthCredentials('bad-key-401', 'tenant_alpha');
    const authErrors: ApiAuthError[] = [];
    const unsub = subscribeAuthFailures((err) => authErrors.push(err));

    apiClient.defaults.adapter = async (config) => {
      if (config.url === '/sources/catalog') {
        return makeAxiosResponse(config, { sources: CATALOG_FIXTURE });
      }
      if (config.url === '/dataset/grid-sample') {
        return makeAxiosResponse(config, GRID_FIXTURE);
      }
      if (config.url === '/sources/datasets') {
        throw makeAxiosHttpError(config, 401, 'Invalid or expired authentication credentials.');
      }
      throw makeAxiosHttpError(config, 404, 'Unexpected endpoint');
    };

    const qc = makeQueryClient();
    render(
      <QueryClientProvider client={qc}>
        <MultisourceView isAuthenticated={true} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId('multisource-map-error')).toHaveAttribute(
        'data-state',
        'AUTH_REQUIRED'
      );
    });
    for (const testId of [
      'multisource-map-error',
      'multisource-depth-error',
      'multisource-compatibility-datasets-error',
    ]) {
      expect(screen.getByTestId(testId)).toHaveAttribute('data-state', 'AUTH_REQUIRED');
      expect(screen.getByTestId(testId)).toHaveTextContent(
        /Invalid or expired authentication credentials\./i
      );
    }
    expect(authErrors).toHaveLength(1);
    expect(authErrors[0].statusCode).toBe(401);

    expect(screen.queryByTestId('multisource-datasets-empty')).toBeNull();
    expect(screen.queryByText(/Ingest an ARGO or RAMA\/BOBOA dataset above/i)).toBeNull();
    expect(screen.queryByLabelText('Select overlay dataset')).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();

    unsub();
  });

  it('surfaces HTTP 403 on dataset listing and ingest permission denial without silent empty state', async () => {
    setAuthCredentials('viewer-key-403', 'tenant_beta');
    const authErrors: ApiAuthError[] = [];
    const unsub = subscribeAuthFailures((err) => authErrors.push(err));

    let denyDatasets = true;
    apiClient.defaults.adapter = async (config) => {
      if (config.url === '/sources/catalog') {
        return makeAxiosResponse(config, { sources: CATALOG_FIXTURE });
      }
      if (config.url === '/dataset/grid-sample') {
        return makeAxiosResponse(config, GRID_FIXTURE);
      }
      if (config.url === '/sources/datasets') {
        if (denyDatasets) {
          throw makeAxiosHttpError(config, 403, "Credentials are not authorized for tenant 'tenant_beta'.");
        }
        return makeAxiosResponse(config, { datasets: DATASETS_FIXTURE });
      }
      if (config.url === '/sources/datasets/argo_def036_01/observations') {
        return makeAxiosResponse(config, {
          source_dataset_id: 'argo_def036_01',
          total_matching: 0,
          returned_count: 0,
          observations: [],
        });
      }
      if (config.url === '/sources/compatibility/evaluate') {
        return makeAxiosResponse(config, COMPAT_FIXTURE);
      }
      if (config.url === '/sources/ingest/argo') {
        throw makeAxiosHttpError(config, 403, 'Role viewer lacks permission to ingest multisource datasets.');
      }
      throw makeAxiosHttpError(config, 404, 'Unexpected endpoint');
    };

    const qc = makeQueryClient();
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <MultisourceView isAuthenticated={true} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId('multisource-map-error')).toHaveAttribute(
        'data-state',
        'FORBIDDEN'
      );
    });
    for (const testId of [
      'multisource-map-error',
      'multisource-depth-error',
      'multisource-compatibility-datasets-error',
    ]) {
      expect(screen.getByTestId(testId)).toHaveAttribute('data-state', 'FORBIDDEN');
      expect(screen.getByTestId(testId)).toHaveTextContent(
        /Credentials are not authorized for tenant 'tenant_beta'\./i
      );
    }
    expect(screen.queryByTestId('multisource-datasets-empty')).toBeNull();
    expect(screen.queryByText(/Ingest an ARGO or RAMA\/BOBOA dataset above/i)).toBeNull();
    expect(screen.queryByLabelText('Select overlay dataset')).toBeNull();
    expect(authErrors[0]?.statusCode).toBe(403);

    // Also verify 403 on write endpoint surfaces in action alert cleanly
    denyDatasets = false;
    await qc.invalidateQueries({ queryKey: ['source-datasets'] });
    await waitFor(() => expect(screen.getByText(/OVERALL COMPATIBILITY: COMPATIBLE_WITH_LIMITATIONS/)).toBeInTheDocument());
    expect(screen.queryByTestId('multisource-map-error')).toBeNull();
    expect(screen.queryByTestId('multisource-depth-error')).toBeNull();
    expect(screen.queryByTestId('multisource-compatibility-datasets-error')).toBeNull();

    await user.click(screen.getByRole('button', { name: /Ingest ARGO Profiles/i }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Role viewer lacks permission to ingest multisource datasets.');
    });
    expect(authErrors.some((e) => e.statusCode === 403 && e.detail.includes('Role viewer'))).toBe(true);

    unsub();
  });

  it('surfaces HTTP 500 on datasets and compatibility endpoints and recovers cleanly after successful retry', async () => {
    setAuthCredentials('valid-key-alpha', 'tenant_alpha');

    let failDatasets = true;
    let failCompat = false;
    let failIngest = true;

    apiClient.defaults.adapter = async (config) => {
      if (config.url === '/sources/catalog') {
        return makeAxiosResponse(config, { sources: CATALOG_FIXTURE });
      }
      if (config.url === '/dataset/grid-sample') {
        return makeAxiosResponse(config, GRID_FIXTURE);
      }
      if (config.url === '/sources/datasets') {
        if (failDatasets) {
          throw makeAxiosHttpError(config, 500, 'Simulated multisource catalog database failure (500)');
        }
        return makeAxiosResponse(config, { datasets: DATASETS_FIXTURE });
      }
      if (config.url === '/sources/compatibility/evaluate') {
        if (failCompat) {
          throw makeAxiosHttpError(config, 500, 'Compatibility engine internal failure (500)');
        }
        return makeAxiosResponse(config, COMPAT_FIXTURE);
      }
      if (config.url === '/sources/ingest/argo') {
        if (failIngest) {
          throw makeAxiosHttpError(config, 500, 'Temporary Ifremer ERDDAP gateway timeout (500)');
        }
        return makeAxiosResponse(config, DATASETS_FIXTURE[1]);
      }
      if (config.url === '/sources/datasets/argo_def036_01/observations') {
        return makeAxiosResponse(config, {
          source_dataset_id: 'argo_def036_01',
          total_matching: 0,
          returned_count: 0,
          observations: [],
        });
      }
      throw makeAxiosHttpError(config, 404, 'Unexpected endpoint');
    };

    const qc = makeQueryClient();
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <MultisourceView isAuthenticated={true} />
      </QueryClientProvider>
    );

    // 1. Datasets 500 is surfaced visibly and never mistaken for empty success
    await waitFor(() => {
      expect(screen.getByTestId('multisource-map-error')).toHaveAttribute('data-state', 'ERROR');
    });
    for (const testId of [
      'multisource-map-error',
      'multisource-depth-error',
      'multisource-compatibility-datasets-error',
    ]) {
      expect(screen.getByTestId(testId)).toHaveTextContent(
        'Simulated multisource catalog database failure (500)'
      );
    }
    expect(screen.queryByTestId('multisource-datasets-empty')).toBeNull();
    expect(screen.queryByText(/Ingest an ARGO or RAMA\/BOBOA dataset above/i)).toBeNull();

    // 2. Retry datasets query -> error clears and compatibility 500 is surfaced independently
    failDatasets = false;
    failCompat = true;
    await qc.invalidateQueries({ queryKey: ['source-datasets'] });
    await waitFor(() => {
      expect(screen.getByTestId('multisource-compatibility-error')).toHaveTextContent(
        'Compatibility engine internal failure (500)'
      );
    });
    expect(screen.queryByTestId('multisource-map-error')).toBeNull();
    expect(screen.queryByTestId('multisource-depth-error')).toBeNull();
    expect(screen.queryByText(/Simulated multisource catalog database failure/i)).toBeNull();

    // 3. Retry compatibility query -> loads protected compatibility data cleanly
    failCompat = false;
    await qc.invalidateQueries({ queryKey: ['source-compatibility'] });
    await waitFor(() => {
      expect(screen.getByText(/OVERALL COMPATIBILITY: COMPATIBLE_WITH_LIMITATIONS/)).toBeInTheDocument();
    });
    expect(screen.queryByRole('alert')).toBeNull();

    // 4. Ingest 500 -> visible alert -> retry ingest succeeds and clears error alert
    await user.click(screen.getByRole('button', { name: /Ingest ARGO Profiles/i }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Temporary Ifremer ERDDAP gateway timeout (500)');
    });

    failIngest = false;
    await user.click(screen.getByRole('button', { name: /Ingest ARGO Profiles/i }));
    await waitFor(() => {
      expect(
        screen.getByText(/Ingested ARGO Bay of Bengal Jan 2024.*114 QC-valid measurements/i)
      ).toBeInTheDocument();
    });
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('recovers from 401 on OceanXApp multisource tab after re-authenticating via AuthSessionModal', async () => {
    window.history.replaceState({}, '', '/?tab=sources');
    setAuthCredentials('stale-key-401', 'tenant_alpha');

    apiClient.defaults.adapter = async (config) => {
      const apiKey = config.headers?.get?.('X-API-Key');
      if (config.url === '/health') {
        return makeAxiosResponse(config, {
          status: 'healthy',
          timestamp_utc: '2026-01-01T00:00:00Z',
          version: '0.5.0',
          scientific_engine: 'OceanX V2 Stability Engine',
        });
      }
      if (config.url === '/representations') {
        return makeAxiosResponse(config, { representations: [] });
      }
      if (config.url === '/sources/catalog') {
        return makeAxiosResponse(config, { sources: CATALOG_FIXTURE });
      }
      if (config.url === '/dataset/grid-sample') {
        return makeAxiosResponse(config, GRID_FIXTURE);
      }
      // Protected endpoints enforce key check
      if (apiKey !== 'valid-key-recovered') {
        throw makeAxiosHttpError(config, 401, 'Invalid or expired authentication credentials.');
      }
      if (config.url === '/experiments') {
        return makeAxiosResponse(config, []);
      }
      if (config.url === '/experiments/workspace-summary') {
        throw makeAxiosHttpError(config, 404, 'Not mocked');
      }
      if (config.url === '/sources/datasets') {
        return makeAxiosResponse(config, { datasets: DATASETS_FIXTURE });
      }
      if (config.url === '/sources/compatibility/evaluate') {
        return makeAxiosResponse(config, COMPAT_FIXTURE);
      }
      throw makeAxiosHttpError(config, 404, 'Unexpected endpoint');
    };

    const qc = makeQueryClient();
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <OceanXApp />
      </QueryClientProvider>
    );

    // 401 triggers visible alert and opens AuthSessionModal
    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument();
      expect(screen.getAllByText(/Invalid or expired authentication credentials\./i).length).toBeGreaterThanOrEqual(1);
    });

    // Replace stale key via modal and save -> protected queries invalidate and load data cleanly
    const keyInput = screen.getByLabelText(/API Key/i);
    await user.clear(keyInput);
    await user.type(keyInput, 'valid-key-recovered');
    await user.click(screen.getByRole('button', { name: /Save Credentials/i }));

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).toBeNull();
      expect(screen.getByText(/OVERALL COMPATIBILITY: COMPATIBLE_WITH_LIMITATIONS/)).toBeInTheDocument();
    });
    expect(screen.queryByRole('alert')).toBeNull();
    expect(
      screen.getByLabelText('Select overlay dataset').querySelectorAll('option')
    ).toHaveLength(2);
  });
});

describe.skip('DEF-036: History Lifecycle Status Filter Regression Suite [POST-REVAMP: ExperimentsHistoryView simplified]', () => {
  const originalAdapter = apiClient.defaults.adapter;

  const BACKEND_LIFECYCLE_STATUSES = [
    'COMPLETED',
    'RUNNING',
    'QUEUED',
    'VALIDATING',
    'CREATED',
    'CANCELLING',
    'PARTIAL_FAILURE',
    'FAILED',
    'CANCELLED',
  ] as const;

  beforeEach(() => {
    clearAuthCredentials();
    window.sessionStorage.clear();
  });

  afterEach(() => {
    cleanup();
    apiClient.defaults.adapter = originalAdapter;
    vi.restoreAllMocks();
    clearAuthCredentials();
  });

  it('exposes exact backend lifecycle status options plus ALL without inventing or omitting statuses', async () => {
    vi.spyOn(api, 'getExperimentHistory').mockResolvedValue({
      total: 0,
      limit: 15,
      offset: 0,
      has_more: false,
      items: [],
    });

    const qc = makeQueryClient();
    render(
      <QueryClientProvider client={qc}>
        <ExperimentsHistoryView
          activeExperimentId={null}
          onSelectExperiment={() => {}}
          onNavigateConfigure={() => {}}
        />
      </QueryClientProvider>
    );

    const statusSelect = screen.getByLabelText('Filter by lifecycle status') as HTMLSelectElement;
    const optionValues = Array.from(statusSelect.options).map((o) => o.value);
    expect(optionValues).toEqual(['ALL', ...BACKEND_LIFECYCLE_STATUSES]);
    expect(statusSelect.value).toBe('ALL');
  });

  it('defaults to unfiltered history and sends the exact selected status across every lifecycle state while resetting pagination', async () => {
    const allItems: ExperimentSummary[] = [
      ...BACKEND_LIFECYCLE_STATUSES.map((st, idx) =>
        makeExperimentItem({
          experiment_id: `exp-${st.toLowerCase()}`,
          name: `Experiment ${st}`,
          status: st,
          is_full_success: st === 'COMPLETED',
          is_partial_scientific_failure: st === 'PARTIAL_FAILURE',
          overall_stability: st === 'COMPLETED' ? 'STABLE' : null,
          created_at_utc: `2026-01-0${Math.min(9, idx + 1)}T00:00:00Z`,
        })
      ),
      // Extra items to verify page 2 offset resets to 0 when status filter changes
      ...Array.from({ length: 8 }, (_, idx) =>
        makeExperimentItem({
          experiment_id: `exp-extra-${idx}`,
          name: `Extra Completed ${idx}`,
          status: 'COMPLETED',
        })
      ),
    ];

    const historySpy = vi.spyOn(api, 'getExperimentHistory').mockImplementation(async (params) => {
      const filtered = params?.status
        ? allItems.filter((item) => item.status === params.status)
        : allItems;
      const limit = params?.limit ?? 15;
      const offset = params?.offset ?? 0;
      const pageItems = filtered.slice(offset, offset + limit);
      return {
        items: pageItems,
        total: filtered.length,
        limit,
        offset,
        has_more: offset + pageItems.length < filtered.length,
      };
    });

    const qc = makeQueryClient();
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <ExperimentsHistoryView
          activeExperimentId={null}
          onSelectExperiment={() => {}}
          onNavigateConfigure={() => {}}
        />
      </QueryClientProvider>
    );

    // 1. Default unfiltered request passes status: undefined and shows page 1 of all items
    await waitFor(() => expect(screen.getByText('Experiment COMPLETED')).toBeInTheDocument());
    expect(historySpy).toHaveBeenCalledWith(
      expect.objectContaining({ status: undefined, offset: 0, limit: 15 })
    );
    expect(screen.getByText(`Showing 1–15 of ${allItems.length}`)).toBeInTheDocument();

    // Advance to page 2 so we verify selecting a status resets offset back to 0
    await user.click(screen.getByRole('button', { name: /Next/i }));
    await waitFor(() => expect(screen.getByText(`Showing 16–${allItems.length} of ${allItems.length}`)).toBeInTheDocument());

    // 2. Select every lifecycle status filter option sequentially
    const statusSelect = screen.getByLabelText('Filter by lifecycle status');
    for (const st of BACKEND_LIFECYCLE_STATUSES) {
      await user.selectOptions(statusSelect, st);
      await waitFor(() => {
        expect(historySpy).toHaveBeenLastCalledWith(expect.objectContaining({ status: st, offset: 0 }));
      });
      await waitFor(() => {
        expect(screen.getByText(`Experiment ${st}`)).toBeInTheDocument();
      });
      // Unrelated rows must not remain rendered
      const otherStatus = st === 'FAILED' ? 'COMPLETED' : 'FAILED';
      expect(screen.queryByText(`Experiment ${otherStatus}`)).toBeNull();
    }

    // 3. Returning to ALL clears status param again
    await user.selectOptions(statusSelect, 'ALL');
    await waitFor(() => {
      expect(historySpy).toHaveBeenLastCalledWith(expect.objectContaining({ status: undefined, offset: 0 }));
    });
    expect(screen.getByText(`Showing 1–15 of ${allItems.length}`)).toBeInTheDocument();
  });

  it('distinguishes empty filtered results from HTTP 401/403/500 API errors', async () => {
    setAuthCredentials('valid-key', 'tenant_alpha');
    let serverMode: 'empty_on_cancelled' | 'error_401' | 'error_500' = 'empty_on_cancelled';

    apiClient.defaults.adapter = async (config) => {
      if (config.url === '/experiments/history') {
        if (serverMode === 'error_401') {
          throw makeAxiosHttpError(config, 401, 'Session key revoked');
        }
        if (serverMode === 'error_500') {
          throw makeAxiosHttpError(config, 500, 'SQLite history query failed (500)');
        }
        const statusParam = (config.params as { status?: string } | undefined)?.status;
        if (statusParam === 'CANCELLED') {
          return makeAxiosResponse(config, {
            items: [],
            total: 0,
            limit: 15,
            offset: 0,
            has_more: false,
          });
        }
        return makeAxiosResponse(config, {
          items: [makeExperimentItem()],
          total: 1,
          limit: 15,
          offset: 0,
          has_more: false,
        });
      }
      throw makeAxiosHttpError(config, 404, 'Unexpected endpoint');
    };

    const qc = makeQueryClient();
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <ExperimentsHistoryView
          activeExperimentId={null}
          onSelectExperiment={() => {}}
          onNavigateConfigure={() => {}}
        />
      </QueryClientProvider>
    );

    await waitFor(() => expect(screen.getByText('Bay of Bengal Stability Run')).toBeInTheDocument());

    // Genuine empty filter result shows neutral empty state without error banner
    await user.selectOptions(screen.getByLabelText('Filter by lifecycle status'), 'CANCELLED');
    await waitFor(() => {
      expect(screen.getByText('No experiments match the current filters.')).toBeInTheDocument();
    });
    expect(screen.queryByRole('alert')).toBeNull();

    // API 500 renders error alert and never pretends results are empty
    serverMode = 'error_500';
    await user.selectOptions(screen.getByLabelText('Filter by lifecycle status'), 'FAILED');
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Failed loading history: SQLite history query failed (500)');
    });
    expect(screen.queryByText('No experiments match the current filters.')).toBeNull();

    // API 401 renders error alert cleanly too
    serverMode = 'error_401';
    await user.selectOptions(screen.getByLabelText('Filter by lifecycle status'), 'COMPLETED');
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Failed loading history: Session key revoked');
    });
    expect(screen.queryByText('No experiments match the current filters.')).toBeNull();
  });

  it('safely renders unknown or missing row statuses without crashing or leaking undefined text', async () => {
    vi.spyOn(api, 'getExperimentHistory').mockResolvedValue({
      total: 2,
      limit: 15,
      offset: 0,
      has_more: false,
      items: [
        makeExperimentItem({
          experiment_id: 'exp-unknown-status',
          name: 'Legacy Imported Run',
          status: 'ARCHIVED_LEGACY',
          overall_stability: null,
        }),
        makeExperimentItem({
          experiment_id: 'exp-blank-status',
          name: 'Malformed Status Run',
          status: '' as unknown as string,
          overall_stability: null,
        }),
      ],
    });

    const qc = makeQueryClient();
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={qc}>
        <ExperimentsHistoryView
          activeExperimentId={null}
          onSelectExperiment={() => {}}
          onNavigateConfigure={() => {}}
        />
      </QueryClientProvider>
    );

    await waitFor(() => expect(screen.getByText('Legacy Imported Run')).toBeInTheDocument());
    expect(screen.getByText('ARCHIVED_LEGACY')).toBeInTheDocument();

    const blankRow = screen.getByText('Malformed Status Run').closest('tr');
    expect(blankRow).not.toBeNull();
    expect(within(blankRow as HTMLElement).getByText('UNKNOWN')).toBeInTheDocument();

    // Switching grouping to Classification must handle missing/unknown status labels safely
    await user.selectOptions(screen.getByLabelText('Group results by'), 'stability');
    await waitFor(() => {
      expect(screen.getByText('ARCHIVED_LEGACY (No Classification) (1)')).toBeInTheDocument();
      expect(screen.getByText('UNKNOWN (No Classification) (1)')).toBeInTheDocument();
    });
    expect(screen.queryByText(/undefined \(No Classification\)/i)).toBeNull();
  });
});
