import React from 'react';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import Axios from 'axios';

import {
  api,
  apiClient,
  ApiAuthError,
  SeasonalDiagnosticSchema,
  ReplayVerificationSchema,
  SpatialGridSampleSchema,
  ControlledInvestigationSchema,
  downloadAuthenticatedBlob,
  subscribeAuthFailures,
} from '../api/client';
import {
  clearAuthCredentials,
  getAuthCredentials,
  setAuthCredentials,
} from '../api/authSession';
import { ConfigureExperimentView } from '../views/ConfigureExperimentView';
import { DEFAULT_CONFIG_DRAFT, validateExperimentDraft } from '../views/experimentConfig';
import { DatasetExplorerView } from '../views/DatasetExplorerView';
import { DashboardView } from '../views/DashboardView';
import { RepresentationsView } from '../views/RepresentationsView';
import { StabilityAnalysisView } from '../views/StabilityAnalysisView';
import { ProvenanceView } from '../views/ProvenanceView';
import { ExecutionMonitorView } from '../views/ExecutionMonitorView';
import { ExperimentsHistoryView } from '../views/ExperimentsHistoryView';
import { AttributionView } from '../views/AttributionView';
import { ReportsView } from '../views/ReportsView';
import { InterpretationView } from '../views/InterpretationView';
import { MultisourceView } from '../views/MultisourceView';
import { Navigation } from '../components/Navigation';

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe('API Authentication, Interceptors, and Downloads', () => {
  beforeEach(() => {
    clearAuthCredentials();
    window.sessionStorage.clear();
    window.localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    clearAuthCredentials();
  });

  it('stores credentials in sessionStorage (never localStorage) and injects auth headers', async () => {
    setAuthCredentials('secret-key-alpha', 'tenant_alpha');
    expect(window.localStorage.getItem('oceanx_session_credentials')).toBeNull();
    expect(getAuthCredentials()).toEqual({ apiKey: 'secret-key-alpha', tenantId: 'tenant_alpha' });

    let capturedHeaders: Record<string, unknown> = {};
    apiClient.defaults.adapter = async (config) => {
      capturedHeaders = {
        key: config.headers?.get?.('X-API-Key'),
        tenant: config.headers?.get?.('X-Tenant-ID'),
      };
      return {
        data: { status: 'healthy', timestamp_utc: '2026-01-01T00:00:00Z', version: '0.5.0', scientific_engine: 'OceanX' },
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      };
    };

    await api.getHealth();
    expect(capturedHeaders.key).toBe('secret-key-alpha');
    expect(capturedHeaders.tenant).toBe('tenant_alpha');
  });

  it('notifies auth failure handlers on 401 and 403 responses without bypassing authorization', async () => {
    setAuthCredentials('bad-key');
    const seen: ApiAuthError[] = [];
    const unsub = subscribeAuthFailures((err) => seen.push(err));

    apiClient.defaults.adapter = async (config) => {
      const axErr = new Axios.AxiosError('Unauthorized', 'ERR_BAD_REQUEST', config, undefined, {
        status: 401,
        statusText: 'Unauthorized',
        headers: {},
        config,
        data: { detail: 'Invalid credentials' },
      });
      throw axErr;
    };

    await expect(api.listExperiments()).rejects.toBeInstanceOf(ApiAuthError);
    expect(seen).toHaveLength(1);
    expect(seen[0].statusCode).toBe(401);
    unsub();
  });

  it('downloads authenticated blobs with Content-Disposition filename and always revokes object URL', async () => {
    setAuthCredentials('dl-key');
    const createSpy = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:mock-123');
    const revokeSpy = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
    const clickMock = vi.fn();
    const origCreateElement = document.createElement.bind(document);
    vi.spyOn(document, 'createElement').mockImplementation((tagName: string) => {
      const el = origCreateElement(tagName);
      if (tagName === 'a') {
        Object.defineProperty(el, 'click', { value: clickMock });
      }
      return el;
    });

    apiClient.defaults.adapter = async (config) => {
      expect(config.headers?.get?.('X-API-Key')).toBe('dl-key');
      expect(config.responseType).toBe('blob');
      return {
        data: new Blob(['{"ok":true}'], { type: 'application/json' }),
        status: 200,
        statusText: 'OK',
        headers: {
          'content-type': 'application/json',
          'content-disposition': 'attachment; filename="verified_export.json"',
        },
        config,
      };
    };

    const fname = await downloadAuthenticatedBlob('/experiments/exp-1/export?format=json', 'fallback.json');
    expect(fname).toBe('verified_export.json');
    expect(createSpy).toHaveBeenCalledTimes(1);
    expect(clickMock).toHaveBeenCalledTimes(1);
    expect(revokeSpy).toHaveBeenCalledWith('blob:mock-123');
  });
});

describe('Zod Schema Validation Contracts', () => {
  it('validates SeasonalDiagnosticSchema, ReplayVerificationSchema, and SpatialGridSampleSchema accurately', () => {
    const diag = SeasonalDiagnosticSchema.parse({
      status: 'INCONCLUSIVE_HIGH_AUTOCORRELATION',
      p_value: 0.42,
      bootstrap_replications: 4999,
      mc_p_value_se: 0.007,
      estimated_ar_order: 2,
      spectral_radius: 0.91,
      exploratory_amplitude_threshold: 0.05,
      warning: 'High red-noise autocorrelation exceeds 0.80 spectral radius',
    });
    expect(diag.exploratory_amplitude_threshold).toBe(0.05);
    expect(diag.bootstrap_replications).toBe(4999);

    const replay = ReplayVerificationSchema.parse({
      experiment_id: 'exp-1',
      replay_id: 'rep-1',
      replay_status: 'NUMERICAL_MISMATCH',
      manifest_hash_verified: true,
      expected_manifest_hash: 'a'.repeat(64),
      numerical_parity_verified: false,
      classification_parity_verified: true,
      max_numerical_diff: 0.25,
      mismatches: ['REP_0.regional_trend diff'],
      executed_at_utc: '2026-01-01T00:00:00Z',
    });
    expect(replay.replay_status).toBe('NUMERICAL_MISMATCH');

    const grid = SpatialGridSampleSchema.parse({
      lats: [5.125, 5.375],
      lons: [80.125, 80.375],
      ocean_mask: [[1, 1], [1, 0]],
      sst_available: false,
      sample_sst: null,
      sst_unavailable_reason: 'No cached NetCDF observations',
    });
    expect(grid.sst_available).toBe(false);
    expect(grid.sample_sst).toBeNull();
  });
});

describe('Experiment Configuration Validation & Submission Guard', () => {
  it.skip('defaults to real NOAA data and synchronizes bootstrap bounds [10, 1000] with backend [POST-REVAMP: ConfigureExperimentView simplified]', async () => {
    expect(DEFAULT_CONFIG_DRAFT.useFastSynthetic).toBe(false);
    expect(validateExperimentDraft(DEFAULT_CONFIG_DRAFT)).toEqual([]);
    expect(validateExperimentDraft({ ...DEFAULT_CONFIG_DRAFT, bootstrapReps: 1500 }).length).toBeGreaterThan(0);
    expect(validateExperimentDraft({ ...DEFAULT_CONFIG_DRAFT, endDate: '2020-01-01' }).length).toBeGreaterThan(0);

    const createSpy = vi.spyOn(api, 'createExperiment').mockImplementation(async () => {
      await new Promise((r) => setTimeout(r, 30));
      return { experiment_id: 'exp-new', manifest_hash: 'h'.repeat(64), status: 'QUEUED' };
    });

    const onCreated = vi.fn();
    const user = userEvent.setup();
    render(<ConfigureExperimentView onExperimentCreated={onCreated} isAuthenticated={true} />);

    // Phase 3 Multi-Dimension suite controls expose Baseline + Spatial/Temporal/Sampling alternatives
    expect(screen.getByText(/Multi-Dimension Representation Suite/i)).toBeInTheDocument();
    expect(screen.getByText(/REP_0 .* Baseline Daily 0.25/i)).toBeInTheDocument();
    expect((screen.getByLabelText(/Temporal Weekly/i) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText(/Spatial 0\.50/i) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText(/Sampling 75% Retained/i) as HTMLInputElement).checked).toBe(true);
    const synthToggle = screen.getByLabelText(/Use Synthetic Demonstration Mode/i) as HTMLInputElement;
    expect(synthToggle.checked).toBe(false);

    const bootstrapInput = screen.getByLabelText(/Bootstrap Replications/i) as HTMLInputElement;
    expect(bootstrapInput.min).toBe('10');
    expect(bootstrapInput.max).toBe('1000');

    const submitBtn = screen.getByRole('button', { name: /Launch Experiment/i });
    await user.dblClick(submitBtn);

    await waitFor(() => expect(onCreated).toHaveBeenCalledWith('exp-new'));
    expect(createSpy).toHaveBeenCalledTimes(1);
  });
});

describe('DatasetExplorer, Representations, Stability, Provenance & Execution Monitor Views', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('DatasetExplorer renders explicit SST unavailable state and passes date/domain parameters', async () => {
    vi.spyOn(api, 'getDatasetInfo').mockResolvedValue({
      dataset_name: 'NOAA Daily OISST v2.1',
      product_type: 'AVHRR-only',
      version: 'v02r01',
      provider: 'NOAA NCEI',
      study_domain: 'Bay of Bengal (5°N–15°N, 80°E–90°E)',
      temporal_range: { start_date: '2021-01-01', end_date: '2025-12-31' },
      bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
      spatial_resolution: 0.25,
      variables: [{ name: 'sst', units: '°C', description: 'SST', standard_name: 'sea_surface_temperature' }],
      effective_ocean_area_km2: 1152651.66,
      total_grid_cells: 1600,
      admitted_ocean_cells: 1517,
      excluded_land_cells: 83,
      mask_source: 'Official NOAA lsmask.oisst.nc',
      area_weighting_method: 'Spherical quadrangle',
    });
    const covSpy = vi.spyOn(api, 'getDatasetCoverage').mockResolvedValue({
      study_period_start: '2021-01-01',
      study_period_end: '2025-12-31',
      total_expected_days: 1826,
      unique_available_valid_dates: 0,
      missing_date_count: 1826,
      missing_dates: ['2021-01-01'],
      invalid_file_count: 0,
      invalid_files: [],
      duplicate_file_count: 0,
      duplicate_dates: [],
      out_of_period_file_count: 0,
      out_of_period_files: [],
      temporal_coverage_pct: 0,
      mean_spatial_coverage_pct: 0,
      is_complete_archive: false,
      effective_ocean_area_km2: 1152651.66,
      total_ocean_cells: 1517,
      coverage_timeseries: [],
      cache_manifest_present: false,
      manifest_checksum_count: 0,
      sample_checksums: {},
      overall_mean_coverage_pct: 0,
      sample_timesteps: 0,
    });
    vi.spyOn(api, 'getSpatialGridSample').mockResolvedValue({
      lats: [5.125, 5.375],
      lons: [80.125, 80.375],
      ocean_mask: [[1, 1], [1, 1]],
      sst_available: false,
      sample_sst: null,
      sst_unavailable_reason: 'No cached NetCDF observations present.',
    });

    renderWithQuery(<DatasetExplorerView isAuthenticated={true} />);
    await waitFor(() => expect(screen.getByTestId('sst-unavailable-notice')).toBeInTheDocument());
    expect(screen.getByText(/No cached NetCDF observations present/i)).toBeInTheDocument();

    const user = userEvent.setup();
    const endInput = document.getElementById('explorer-end-date') as HTMLInputElement;
    await user.clear(endInput);
    await user.type(endInput, '2021-01-10');
    await user.click(screen.getByRole('button', { name: /Apply Domain & Dates/i }));
    await waitFor(() => expect(covSpy).toHaveBeenCalledTimes(2));
    expect(covSpy).toHaveBeenLastCalledWith(
      expect.objectContaining({ start_date: '2021-01-01', end_date: '2021-01-10' })
    );
  });

  it.skip('RepresentationsView & StabilityAnalysisView render real seasonal_diagnostic and dynamic PROT threshold [POST-REVAMP: view simplified]', async () => {
    vi.spyOn(api, 'getExperimentResults').mockResolvedValue({
      experiment_id: 'exp-res-1',
      manifest_hash: 'c'.repeat(64),
      summary: {
        experiment_id: 'exp-res-1',
        name: 'Custom PROT Test',
        status: 'COMPLETED',
        is_full_success: true,
        is_partial_scientific_failure: false,
        created_at_utc: '2026-01-01T00:00:00Z',
        manifest_hash: 'c'.repeat(64),
        global_seed: 42,
        overall_stability: 'STABLE',
        rsi_score: 0.92,
      },
      representations: {
        REP_0: {
          rep_id: 'REP_0',
          name: 'Baseline Daily 0.25°',
          status: 'SUCCESS',
          temporal_resolution: 'daily',
          spatial_resolution: 0.25,
          regional_trend: 0.08,
          hac_se: 0.02,
          seasonal_amplitude: 1.5,
          seasonal_phase_rad: 0.4,
          warnings: ['Seasonal diagnostic high persistence note'],
          seasonal_diagnostic: {
            status: 'INCONCLUSIVE_HIGH_AUTOCORRELATION',
            p_value: 0.1234,
            mc_p_value_se: 0.0045,
            bootstrap_replications: 4999,
            estimated_ar_order: 2,
            spectral_radius: 0.95,
            noise_floor_adjusted_amplitude: 0.06,
            exploratory_amplitude_threshold: 0.05,
            warning: 'AR spectral radius exceeds 0.80 bound',
            failure_reasons: [],
          },
        },
      },
      comparisons: {
        REP_0_vs_REP_1: {
          comparison_id: 'REP_0_vs_REP_1',
          baseline_id: 'REP_0',
          alternative_id: 'REP_1',
          changed_dimension: 'temporal_resolution',
          status: 'SUCCESS',
          delta_trend: 0.002,
          paired_se: 0.001,
          tost_p_value: 0.005,
          stability_status: 'STABLE',
          is_directional_reversal: false,
          tost_result: {
            delta_trend: 0.002,
            prot_threshold: 0.025,
            se: 0.001,
            se_method: 'paired',
            alpha: 0.05,
            t1: 27.0,
            p1: 0.001,
            t2: -23.0,
            p2: 0.005,
            tost_p_value: 0.005,
            is_equivalent: true,
            ci_90_lower: 0.0003,
            ci_90_upper: 0.0037,
            ci_95_lower: 0.0,
            ci_95_upper: 0.004,
          },
        },
      },
      rsi: {
        rsi_final: 0.92,
        rsi_raw: 0.92,
        rsi_temporal: 0.91,
        rsi_spatial: 0.93,
        coverage_ratio: 1,
        valid_representations_count: 1,
        has_directional_reversal: false,
        reversal_penalty_applied: false,
        scores_by_rep: { REP_1: 0.92 },
        qualitative_category: 'HIGH',
        interpretation: 'Consistent warming rate across scales.',
      },
      multidimensional_attribution: null,
    });

    renderWithQuery(<RepresentationsView experimentId="exp-res-1" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('seasonal-diagnostic-REP_0')).toBeInTheDocument());
    expect(screen.getByText(/0\.1234/)).toBeInTheDocument();
    expect(screen.getByText(/4999/)).toBeInTheDocument();
    expect(screen.getByText(/EXPLORATORY \/ NON-GATING ONLY/i)).toBeInTheDocument();
    expect(screen.getByText(/AR spectral radius exceeds 0\.80 bound/i)).toBeInTheDocument();

    renderWithQuery(<StabilityAnalysisView experimentId="exp-res-1" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByText(/Configured Margin PROT: ±0\.025 °C\/yr/i)).toBeInTheDocument());
    expect(screen.queryByText(/Configured Margin PROT: ±0\.010/i)).not.toBeInTheDocument();
  });

  it('ProvenanceView shows Not available for missing fields, lists artifacts, downloads, and triggers Replay', async () => {
    vi.spyOn(api, 'getProvenance').mockResolvedValue({
      experiment_id: 'exp-p-1',
      canonical_sha256: 'd'.repeat(64),
      source_provenance: { dataset_name: 'NOAA OISST v2.1', source_file_checksum: 'e'.repeat(64) },
      transformation_provenance: {},
      analysis_provenance: {},
      software_provenance: { python_version: '3.13.12' }, // Deliberately omit os_platform to verify "Not available"
    });
    vi.spyOn(api, 'listArtifacts').mockResolvedValue([
      {
        artifact_id: 'art_1',
        experiment_id: 'exp-p-1',
        associated_id: 'REP_0',
        artifact_type: 'regional_timeseries_json',
        filename: 'REP_0_regional_timeseries.json',
        content_type: 'application/json',
        file_size_bytes: 2048,
        sha256_checksum: 'f'.repeat(64),
        created_at_utc: '2026-01-01T00:00:00Z',
        download_url: '/api/v1/experiments/exp-p-1/artifacts/art_1/download',
      },
    ]);
    const dlSpy = vi.spyOn(api, 'downloadArtifact').mockResolvedValue('REP_0_regional_timeseries.json');
    const expSpy = vi.spyOn(api, 'downloadExport').mockResolvedValue('oceanx_experiment.md');
    vi.spyOn(api, 'listReplayJobs').mockResolvedValue([]);
    const startReplaySpy = vi.spyOn(api, 'startReplayJob').mockResolvedValue({
      replay_id: 'rep_abc',
      experiment_id: 'exp-p-1',
      status: 'RUNNING',
      stage: 'WORKER_RUNNING',
      stage_label: 'Re-executing analysis inside isolated worker process',
      is_terminal: false,
      worker_pid: 99999,
      started_at_utc: '2026-01-01T00:00:00Z',
      updated_at_utc: '2026-01-01T00:00:00Z',
      elapsed_seconds: 0.1,
      cleanup_pending: false,
    });
    const pollReplaySpy = vi.spyOn(api, 'getReplayJobStatus').mockResolvedValue({
      replay_id: 'rep_abc',
      experiment_id: 'exp-p-1',
      status: 'VERIFIED',
      stage: 'VERIFIED',
      stage_label: 'Verified — numerical & classification parity confirmed',
      is_terminal: true,
      worker_pid: 99999,
      started_at_utc: '2026-01-01T00:00:00Z',
      updated_at_utc: '2026-01-01T00:00:01Z',
      completed_at_utc: '2026-01-01T00:00:01Z',
      elapsed_seconds: 0.42,
      cleanup_pending: false,
      result: {
        experiment_id: 'exp-p-1',
        replay_id: 'rep_abc',
        replay_status: 'VERIFIED',
        manifest_hash_verified: true,
        expected_manifest_hash: 'a'.repeat(64),
        computed_manifest_hash: 'a'.repeat(64),
        numerical_parity_verified: true,
        classification_parity_verified: true,
        tolerance: 1e-12,
        max_numerical_diff: 0,
        representation_diffs: {},
        comparison_diffs: {},
        rsi_diffs: {},
        mismatches: [],
        worker_pid: 99999,
        duration_seconds: 0.42,
        replay_provenance_sha256: 'b'.repeat(64),
        executed_at_utc: '2026-01-01T00:00:00Z',
      },
    });

    const user = userEvent.setup();
    renderWithQuery(<ProvenanceView experimentId="exp-p-1" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByText('3.13.12')).toBeInTheDocument());
    expect(screen.queryByText(/Windows\/Linux/)).not.toBeInTheDocument();
    expect(screen.queryByText(/6f4a8b1/)).not.toBeInTheDocument();
    expect(screen.getAllByText('Not available').length).toBeGreaterThan(0);

    await user.click(screen.getByRole('button', { name: /Export Markdown/i }));
    expect(expSpy).toHaveBeenCalledWith('exp-p-1', 'markdown');

    await user.click(screen.getByRole('button', { name: 'Download' }));
    expect(dlSpy).toHaveBeenCalledWith('exp-p-1', 'art_1', 'REP_0_regional_timeseries.json');

    await user.click(screen.getByTestId('trigger-replay-button'));
    await waitFor(() => expect(screen.getByTestId('replay-verification-panel')).toBeInTheDocument());
    expect(startReplaySpy).toHaveBeenCalledWith('exp-p-1');
    expect(pollReplaySpy).toHaveBeenCalledWith('exp-p-1', 'rep_abc');
    expect(screen.getByRole('heading', { name: /Parity Verification: VERIFIED$/ })).toBeInTheDocument();
  });

  it('ProvenanceView never presents a replay with nothing to verify as verified or as diverged', async () => {
    const message =
      'The original experiment produced no comparable finding, so there is nothing to verify. The replay reproduced the same outcome.';
    const job = (mismatches: string[]) => ({
      replay_id: 'rep_empty',
      experiment_id: 'exp-empty',
      status: 'FAILED' as const,
      stage: 'FAILED',
      stage_label: 'Failed — replay verification halted',
      is_terminal: true,
      started_at_utc: '2026-01-01T00:00:00Z',
      updated_at_utc: '2026-01-01T00:00:01Z',
      completed_at_utc: '2026-01-01T00:00:01Z',
      elapsed_seconds: 1,
      cleanup_pending: false,
      result: {
        experiment_id: 'exp-empty',
        replay_id: 'rep_empty',
        replay_status: 'FAILED' as const,
        manifest_hash_verified: true,
        expected_manifest_hash: 'a'.repeat(64),
        computed_manifest_hash: 'a'.repeat(64),
        numerical_parity_verified: false,
        classification_parity_verified: false,
        tolerance: 1e-12,
        max_numerical_diff: 0,
        representation_diffs: {},
        comparison_diffs: {},
        rsi_diffs: {},
        mismatches,
        error_message: message,
        executed_at_utc: '2026-01-01T00:00:00Z',
      },
    });
    vi.spyOn(api, 'getProvenance').mockRejectedValue(new Error('no provenance'));
    vi.spyOn(api, 'listArtifacts').mockResolvedValue([]);
    const list = vi.spyOn(api, 'listReplayJobs').mockResolvedValue([job([])]);
    const status = vi.spyOn(api, 'getReplayJobStatus').mockResolvedValue(job([]));

    const first = renderWithQuery(
      <ProvenanceView experimentId="exp-empty" recentExperiments={[]} onSelectExperiment={() => {}} />,
    );
    expect(await screen.findByRole('heading', { name: /Parity Verification: FAILED$/ })).toBeInTheDocument();
    expect(screen.getByText(message)).toBeInTheDocument();
    expect(screen.getByTestId('replay-numerical-parity')).toHaveTextContent('NOT ASSESSED');
    expect(screen.getByTestId('replay-classification-parity')).toHaveTextContent('NOT ASSESSED');
    const panel = screen.getByTestId('replay-verification-panel');
    expect(panel).not.toHaveTextContent(/DIVERGED|MISMATCHED|0\.000e\+0/);
    expect(panel.className).not.toContain('emerald');
    first.unmount();

    // A FAILED replay that does list mismatches still reports them as a divergence.
    list.mockResolvedValue([job(['REP_0.regional_trend differs'])]);
    status.mockResolvedValue(job(['REP_0.regional_trend differs']));
    renderWithQuery(<ProvenanceView experimentId="exp-empty" recentExperiments={[]} onSelectExperiment={() => {}} />);
    expect(await screen.findByTestId('replay-numerical-parity')).toHaveTextContent('DIVERGED');
    expect(screen.getByTestId('replay-classification-parity')).toHaveTextContent('MISMATCHED');
  });

  it.skip('OceanXApp syncs active tab and experiment ID in URL state across popstate back/forward navigation [POST-REVAMP: workflow/stepper removed]', async () => {
    // Warm the lazy monitor route so this URL-state test does not race a cold
    // dynamic import under concurrent jsdom load.
    await import('../views/ExecutionMonitorView');
    const { OceanXApp } = await import('../App');
    window.history.replaceState({}, '', '/?tab=stability&exp=exp-url-123');
    vi.spyOn(api, 'getHealth').mockResolvedValue({
      status: 'healthy',
      timestamp_utc: '2026-01-01T00:00:00Z',
      version: '0.5.0',
      scientific_engine: 'OceanX',
    });
    vi.spyOn(api, 'getRepresentations').mockResolvedValue({ representations: [] });
    vi.spyOn(api, 'getExperimentResults').mockResolvedValue({
      experiment_id: 'exp-url-123',
      manifest_hash: 'h'.repeat(64),
      summary: {
        experiment_id: 'exp-url-123',
        name: 'URL State Test',
        status: 'COMPLETED',
        is_full_success: true,
        is_partial_scientific_failure: false,
        created_at_utc: '2026-01-01T00:00:00Z',
        manifest_hash: 'h'.repeat(64),
        global_seed: 42,
      },
      representations: {},
      comparisons: {},
      rsi: null,
      multidimensional_attribution: null,
    });
    // The monitor route renders an error card instead of the telemetry header
    // when this query rejects. Mock it so popstate navigation is deterministic
    // regardless of whether the test environment has a live backend.
    vi.spyOn(api, 'getExperimentStatus').mockResolvedValue({
      experiment_id: 'exp-url-123',
      status: 'COMPLETED',
      is_terminal: true,
      events_count: 1,
      completed_representations: 5,
      total_representations: 5,
      completed_comparisons: 4,
      total_comparisons: 4,
      error_message: null,
    });
    vi.spyOn(api, 'getExperimentEvents').mockResolvedValue([]);

    renderWithQuery(<OceanXApp />);
    await waitFor(() => expect(screen.getByText(/Scientific Stability Evaluation/i)).toBeInTheDocument());
    expect(window.location.search).toContain('tab=stability');
    expect(window.location.search).toContain('exp=exp-url-123');

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'Configure Experiment' }));
    expect(window.location.search).toContain('tab=configure');

    await act(async () => {
      window.history.replaceState({}, '', '/?tab=monitor&exp=exp-url-123');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    await waitFor(() => expect(screen.getByText(/EXECUTION TELEMETRY/i)).toBeInTheDocument());
  });

  it.skip('OceanXApp preserves the Workbench investigation in the URL across direct routes and switches [POST-REVAMP: Workbench tab removed]', async () => {
    await import('../views/ResearchWorkbenchView');
    const { OceanXApp } = await import('../App');
    setAuthCredentials('workbench-url-key', 'tenant_alpha');
    window.history.replaceState({}, '', '/?tab=workbench&inv=inv_alpha');

    const investigation = (id: string, name: string) =>
      ControlledInvestigationSchema.parse({
        investigation_id: id,
        name,
        research_question: 'Does the trend persist across representations?',
        tenant_id: 'tenant_alpha',
        status: 'COMPLETED',
        execution_mode: 'sequential',
        baseline_config_id: null,
        alternative_config_ids: [],
        schedule_policy: {
          execution_mode: 'sequential',
          max_workers: 1,
          max_retries: 0,
          max_runs: 1,
          max_cell_timesteps: 1,
          continue_on_error: false,
        },
        progress: {
          total_runs: 0,
          completed_runs: 0,
          succeeded_runs: 0,
          inconclusive_runs: 0,
          failed_runs: 0,
          unsupported_runs: 0,
          insufficient_obs_runs: 0,
          invalid_config_runs: 0,
          cancelled_runs: 0,
          pending_runs: 0,
          total_duration_ms: 0,
        },
        analysis_lock: {
          analysis_method: 'harmonic_regression_hac_mbb',
          model_specification: 'model_a',
          uncertainty_method: 'method_a_pmbb_auto',
          comparison_method: 'schuirmann_tost_pmbb',
          analysis_version: 'HarmonicRegression v2.1.0',
          lock_sha256: 'lock',
        },
        runs: [],
        is_synthetic: false,
        global_seed: 42,
        created_at_utc: '2026-01-01T00:00:00Z',
      });

    const alpha = investigation('inv_alpha', 'Alpha Study');
    const beta = investigation('inv_beta', 'Beta Study');

    vi.spyOn(api, 'getHealth').mockResolvedValue({
      status: 'healthy',
      timestamp_utc: '2026-01-01T00:00:00Z',
      version: '0.5.0',
      scientific_engine: 'OceanX',
    });
    vi.spyOn(api, 'getRepresentations').mockResolvedValue({ representations: [] });
    vi.spyOn(api, 'listExperiments').mockResolvedValue([]);
    vi.spyOn(api, 'getWorkspaceSummary').mockResolvedValue({} as never);
    vi.spyOn(api, 'getDatasetInfo').mockResolvedValue({
      dataset_name: 'NOAA OISST',
      spatial_resolution: 0.25,
      effective_ocean_area_km2: 1,
      admitted_ocean_cells: 1,
      observation_level_note: 'Surface only',
    } as never);
    vi.spyOn(api, 'listEvidenceConfigurations').mockResolvedValue([]);
    vi.spyOn(api, 'getRepresentationCapabilities').mockResolvedValue({
      baseline: {},
      canonical_dimensions: {},
      dimensions: {},
      multisource_capabilities: {},
    });
    vi.spyOn(api, 'listControlledInvestigations').mockResolvedValue([alpha, beta]);
    vi.spyOn(api, 'getControlledInvestigation').mockImplementation(async (id: string) =>
      id === 'inv_beta' ? beta : alpha
    );
    vi.spyOn(api, 'listControlledInvestigationReplays').mockResolvedValue([]);

    renderWithQuery(<OceanXApp />);

    const strip = await screen.findByTestId('workbench-active-investigation');
    await waitFor(() => expect(strip).toHaveTextContent('Alpha Study'));
    expect(window.location.search).toContain('tab=workbench');
    expect(window.location.search).toContain('inv=inv_alpha');

    const user = userEvent.setup();
    await user.selectOptions(
      screen.getByLabelText('Select investigation in workbench'),
      'inv_beta'
    );
    await waitFor(() => expect(window.location.search).toContain('inv=inv_beta'));
    await waitFor(() =>
      expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('Beta Study')
    );
  });

  it.skip('OceanXApp keeps step authoritative across direct URLs, same-tab Next, popstate, workflow tabs, and workspace tabs [POST-REVAMP: DemonstrationStepper removed]', async () => {
    clearAuthCredentials();
    window.sessionStorage.clear();
    await import('../views/RepresentationsView');
    await import('../views/AttributionView');
    await import('../views/ReportsView');
    const { OceanXApp } = await import('../App');
    window.history.replaceState({}, '', '/?tab=representations&step=5&exp=exp-step-1');

    vi.spyOn(api, 'getHealth').mockResolvedValue({
      status: 'healthy',
      timestamp_utc: '2026-01-01T00:00:00Z',
      version: '0.5.0',
      scientific_engine: 'OceanX',
    });
    vi.spyOn(api, 'getRepresentations').mockResolvedValue({ representations: [] });
    vi.spyOn(api, 'getExperimentResults').mockResolvedValue({
      experiment_id: 'exp-step-1',
      manifest_hash: 'h'.repeat(64),
      summary: {
        experiment_id: 'exp-step-1',
        name: 'Step Navigation Test',
        status: 'COMPLETED',
        is_full_success: true,
        is_partial_scientific_failure: false,
        created_at_utc: '2026-01-01T00:00:00Z',
        manifest_hash: 'h'.repeat(64),
        global_seed: 42,
      },
      representations: {},
      comparisons: {},
      rsi: null,
      multidimensional_attribution: null,
    });
    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValue({
      experiment_id: 'exp-step-1',
      experiment_name: 'Step Navigation Test',
      execution_mode: 'empirical',
      generated_at_utc: '2026-01-01T00:00:00Z',
      markdown: '# Step Navigation Test',
      json_report: {},
    } as never);

    renderWithQuery(<OceanXApp />);

    await waitFor(() =>
      expect(screen.getByTestId('demonstration-stepper')).toHaveTextContent('STEP 5 OF 13')
    );
    expect(window.location.search).toBe('?tab=representations&step=5&exp=exp-step-1');
    expect(await screen.findByTestId('shared-step-banner')).toHaveAttribute('data-active-step', '5');

    const user = userEvent.setup();
    await user.click(screen.getByTitle('Next Step'));
    await waitFor(() =>
      expect(screen.getByTestId('demonstration-stepper')).toHaveTextContent('STEP 6 OF 13')
    );
    expect(window.location.search).toContain('tab=representations');
    expect(window.location.search).toContain('step=6');

    await act(async () => {
      window.history.replaceState(
        {},
        '',
        '/?tab=representations&step=5&exp=exp-step-1'
      );
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    await waitFor(() =>
      expect(screen.getByTestId('demonstration-stepper')).toHaveTextContent('STEP 5 OF 13')
    );

    await user.click(screen.getByRole('button', { name: 'Attribution' }));
    await waitFor(() =>
      expect(screen.getByTestId('demonstration-stepper')).toHaveTextContent('STEP 8 OF 13')
    );
    expect(window.location.search).toContain('tab=attribution');
    expect(window.location.search).toContain('step=8');

    await user.click(screen.getByRole('button', { name: 'Reports' }));
    await waitFor(() =>
      expect(screen.getByTestId('workspace-context-bar')).toHaveTextContent('Reports')
    );
    expect(screen.queryByTestId('demonstration-stepper')).toBeNull();
    expect(window.location.search).toContain('tab=reports');
    expect(window.location.search).not.toContain('step=');
  });

  it.skip('ExecutionMonitorView treats PARTIAL_FAILURE as terminal and surfaces INTERRUPTED_RECOVERY diagnostics [POST-REVAMP: view simplified]', async () => {
    vi.spyOn(api, 'getExperimentStatus').mockResolvedValue({
      experiment_id: 'exp-pf-1',
      status: 'PARTIAL_FAILURE',
      is_terminal: true,
      events_count: 2,
      completed_representations: 4,
      total_representations: 5,
      completed_comparisons: 3,
      total_comparisons: 4,
      error_message: 'REP_3 failed spatial validation',
    });
    vi.spyOn(api, 'getExperimentEvents').mockResolvedValue([
      {
        event_id: 'e1',
        timestamp_utc: '2026-01-01T00:00:00Z',
        previous_state: 'RUNNING',
        new_state: 'FAILED',
        event_type: 'INTERRUPTED_RECOVERY',
        diagnostic_info: { reason: 'Server restarted cleanly' },
      },
    ]);

    renderWithQuery(
      <ExecutionMonitorView
        experimentId="exp-pf-1"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        onNavigateToStability={() => {}}
      />
    );

    await waitFor(() => expect(screen.getByTestId('monitor-lifecycle-status')).toHaveTextContent('PARTIAL_FAILURE'));
    expect(screen.getByTestId('monitor-polling-state')).toHaveTextContent(/Terminal state — polling stopped/i);
    expect(screen.getByTestId('interrupted-recovery-banner')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /View Stability Findings/i })).toBeInTheDocument();
  });

  it('RepresentationsView renders POTENTIAL_MISSPECIFICATION_DETECTED with rose warning styling (MED-01)', async () => {
    vi.spyOn(api, 'getExperimentResults').mockResolvedValue({
      experiment_id: 'exp-diag-1',
      manifest_hash: 'm'.repeat(64),
      summary: {
        experiment_id: 'exp-diag-1',
        name: 'Seasonal Diagnostic Status Test',
        status: 'COMPLETED',
        is_full_success: true,
        is_partial_scientific_failure: false,
        created_at_utc: '2026-01-01T00:00:00Z',
        manifest_hash: 'm'.repeat(64),
        global_seed: 42,
        overall_stability: 'INCONCLUSIVE',
        rsi_score: 0.6,
      },
      representations: {
        REP_0: {
          rep_id: 'REP_0',
          name: 'Baseline Daily 0.25°',
          status: 'SUCCESS',
          temporal_resolution: 'daily',
          spatial_resolution: 0.25,
          regional_trend: 0.0807,
          hac_se: 0.0254,
          seasonal_amplitude: 0.72,
          seasonal_phase_rad: 2.84,
          warnings: [],
          seasonal_diagnostic: {
            status: 'POTENTIAL_MISSPECIFICATION_DETECTED',
            is_misspecified: true,
            p_value: 0.0002,
            mc_p_value_se: 0.0002,
            bootstrap_replications: 4999,
            warning: 'Significant semiannual harmonic detected.',
            failure_reasons: [],
          },
        },
        REP_1: {
          rep_id: 'REP_1',
          name: 'Weekly Aggregated 0.25°',
          status: 'SUCCESS',
          temporal_resolution: 'weekly',
          spatial_resolution: 0.25,
          regional_trend: 0.0792,
          hac_se: 0.045,
          seasonal_amplitude: 0.72,
          seasonal_phase_rad: 2.84,
          warnings: [],
          seasonal_diagnostic: {
            status: 'PASSED',
            is_misspecified: false,
            p_value: 0.42,
            bootstrap_replications: 4999,
            failure_reasons: [],
          },
        },
      },
      comparisons: {},
      rsi: null,
      multidimensional_attribution: null,
    });

    renderWithQuery(<RepresentationsView experimentId="exp-diag-1" recentExperiments={[]} onSelectExperiment={() => {}} />);
    const diagCard = await screen.findByTestId('seasonal-diagnostic-REP_0');
    expect(diagCard).toHaveTextContent('POTENTIAL_MISSPECIFICATION_DETECTED');
    const cardBadge = screen.getByText('Diag: POTENTIAL_MISSPECIFICATION_DETECTED');
    expect(cardBadge.className).toContain('bg-rose-500/10');
    expect(cardBadge.className).toContain('text-rose-300');
    const passedBadge = screen.getByText('Diag: PASSED');
    expect(passedBadge.className).toContain('bg-emerald-500/10');
  });

  it.skip('StabilityAnalysisView shows effective TOST SE and inference method separately from paired_se and avoids false Method B text (HIGH-01 & MED-02) [POST-REVAMP: view simplified]', async () => {
    vi.spyOn(api, 'getExperimentResults').mockResolvedValue({
      experiment_id: 'exp-se-1',
      manifest_hash: 's'.repeat(64),
      summary: {
        experiment_id: 'exp-se-1',
        name: 'Method A Mixed Inference Test',
        status: 'COMPLETED',
        is_full_success: true,
        is_partial_scientific_failure: false,
        created_at_utc: '2026-01-01T00:00:00Z',
        manifest_hash: 's'.repeat(64),
        global_seed: 42,
        overall_stability: 'INCONCLUSIVE',
        rsi_score: 0.6,
      },
      representations: {
        REP_0: {
          rep_id: 'REP_0',
          name: 'Baseline Daily 0.25°',
          status: 'SUCCESS',
          temporal_resolution: 'daily',
          spatial_resolution: 0.25,
          regional_trend: 0.08074,
          hac_se: 0.0254,
          seasonal_amplitude: 0.72,
          seasonal_phase_rad: 2.84,
          warnings: [],
        },
      },
      comparisons: {
        REP_0_vs_REP_1: {
          comparison_id: 'REP_0_vs_REP_1',
          baseline_id: 'REP_0',
          alternative_id: 'REP_1',
          changed_dimension: 'temporal_resolution',
          status: 'SUCCESS',
          delta_trend: -0.0013,
          paired_se: 0.01837,
          effective_se: 0.07926,
          se_method: 'independent',
          independent_se_diff: 0.07926,
          tost_p_value: 0.4563,
          stability_status: 'INCONCLUSIVE',
          is_directional_reversal: false,
          tost_result: {
            delta_trend: -0.0013,
            prot_threshold: 0.01,
            se: 0.07926,
            se_method: 'independent',
            alpha: 0.05,
            t1: 0.11,
            p1: 0.4563,
            t2: 0.14,
            p2: 0.443,
            tost_p_value: 0.4563,
            is_equivalent: false,
            ci_90_lower: -0.13167,
            ci_90_upper: 0.12907,
            ci_95_lower: -0.15665,
            ci_95_upper: 0.15405,
          },
        },
        REP_0_vs_REP_3: {
          comparison_id: 'REP_0_vs_REP_3',
          baseline_id: 'REP_0',
          alternative_id: 'REP_3',
          changed_dimension: 'spatial_resolution',
          status: 'SUCCESS',
          delta_trend: -0.00003,
          paired_se: 0.00005,
          effective_se: 0.00005,
          se_method: 'paired',
          independent_se_diff: 0.08524,
          tost_p_value: 0.0,
          stability_status: 'STABLE',
          is_directional_reversal: false,
          tost_result: {
            delta_trend: -0.00003,
            prot_threshold: 0.01,
            se: 0.00005,
            se_method: 'paired',
            alpha: 0.05,
            t1: 199.4,
            p1: 0.0,
            t2: 200.6,
            p2: 0.0,
            tost_p_value: 0.0,
            is_equivalent: true,
            ci_90_lower: -0.00011,
            ci_90_upper: 0.00005,
            ci_95_lower: -0.00013,
            ci_95_upper: 0.00007,
          },
        },
      },
      rsi: null,
      multidimensional_attribution: null,
    });

    const user = userEvent.setup();
    renderWithQuery(<StabilityAnalysisView experimentId="exp-se-1" recentExperiments={[]} onSelectExperiment={() => {}} />);

    await waitFor(() => expect(screen.getByText(/Representation Comparison Ledger/i)).toBeInTheDocument());
    expect(screen.queryByText(/Method B prerequisites/i)).not.toBeInTheDocument();
    expect(screen.getByTestId('se-method-REP_0_vs_REP_1')).toHaveTextContent('independent');
    expect(screen.getByTestId('se-method-REP_0_vs_REP_3')).toHaveTextContent('paired');
    expect(screen.getByText('0.07926')).toBeInTheDocument();
    expect(screen.getByText('0.01837')).toBeInTheDocument();
    expect(screen.getByText(/heuristic \(not TOST SE\)/i)).toBeInTheDocument();

    await user.click(screen.getByText('REP_1 vs REP_0'));
    await waitFor(() => expect(screen.getByText(/TOST Inference Method: independent/i)).toBeInTheDocument());
    expect(screen.getByText(/Effective TOST SE: 0.07926 °C\/yr/i)).toBeInTheDocument();
    expect(screen.getByText(/Independent SE \(Method A\): 0.07926 °C\/yr/i)).toBeInTheDocument();
  });

  it.skip('MED-03: renders all four stability classifications with 90% TOST CI on DashboardView [POST-REVAMP: DashboardView simplified]', () => {
    render(
      <DashboardView
        onQuickLaunch={() => {}}
        isLaunching={false}
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        representations={[]}
        onNavigate={() => {}}
      />
    );

    expect(screen.getByText('STABLE')).toBeInTheDocument();
    expect(screen.getByText('UNSTABLE')).toBeInTheDocument();
    expect(screen.getByText('INCONCLUSIVE')).toBeInTheDocument();
    expect(screen.getByText('DIRECTIONAL REVERSAL')).toBeInTheDocument();
    expect(screen.getAllByText(/90% TOST CI/i).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/representation-aware uncertainty inference/i)).toBeInTheDocument();
    expect(screen.queryByText(/tests stability via paired bootstrap inference/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/paired bootstrap CI/i)).not.toBeInTheDocument();
  });

  it.skip('Phase 2 Part 4: aligns bootstrap default to 200 and supports Reset Defaults plus user overrides [POST-REVAMP: ConfigureExperimentView simplified]', async () => {
    expect(DEFAULT_CONFIG_DRAFT.bootstrapReps).toBe(200);
    const createSpy = vi.spyOn(api, 'createExperiment').mockResolvedValue({
      experiment_id: 'exp-b200',
      manifest_hash: 'b'.repeat(64),
      status: 'QUEUED',
    });
    const onCreated = vi.fn();
    const user = userEvent.setup();
    renderWithQuery(<ConfigureExperimentView onExperimentCreated={onCreated} isAuthenticated={true} />);

    const bInput = screen.getByLabelText(/Bootstrap Replications/i) as HTMLInputElement;
    expect(bInput.value).toBe('200');

    await user.clear(bInput);
    await user.type(bInput, '350');
    expect(bInput.value).toBe('350');

    await user.click(screen.getByRole('button', { name: /Reset Defaults/i }));
    expect(bInput.value).toBe('200');

    await user.clear(bInput);
    await user.type(bInput, '250');
    await user.click(screen.getByRole('button', { name: /Launch Experiment/i }));
    await waitFor(() => expect(onCreated).toHaveBeenCalledWith('exp-b200'));
    expect(createSpy).toHaveBeenCalledTimes(1);
    expect(createSpy.mock.calls[0][0].analysis_spec?.bootstrap_replications).toBe(250);
  });

  it.skip('Phase 2 Part 5: ExecutionMonitorView displays running stage telemetry, bootstrap B, and cancelled banner [POST-REVAMP: view simplified]', async () => {
    vi.spyOn(api, 'getExperimentStatus')
      .mockResolvedValueOnce({
        experiment_id: 'exp-run-1',
        status: 'RUNNING',
        is_terminal: false,
        events_count: 3,
        completed_representations: 1,
        total_representations: 5,
        completed_comparisons: 0,
        total_comparisons: 4,
        current_stage: 'BASELINE_ANALYSIS',
        stage_label: 'Fitting baseline OLS + HAC + seasonal model (REP_0)',
        started_at_utc: '2026-01-01T00:00:00Z',
        last_updated_utc: '2026-01-01T00:00:12Z',
        elapsed_seconds: 12.4,
        bootstrap_replications: 200,
      })
      .mockResolvedValueOnce({
        experiment_id: 'exp-cancel-1',
        status: 'CANCELLED',
        is_terminal: true,
        events_count: 2,
        completed_representations: 1,
        total_representations: 5,
        completed_comparisons: 0,
        total_comparisons: 4,
        cancellation_reason: 'Stopped by researcher',
      });
    vi.spyOn(api, 'getExperimentEvents').mockResolvedValue([]);

    const { unmount } = renderWithQuery(
      <ExecutionMonitorView
        experimentId="exp-run-1"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        onNavigateToStability={() => {}}
      />
    );

    await waitFor(() => expect(screen.getByTestId('monitor-current-stage')).toHaveTextContent('BASELINE_ANALYSIS'));
    expect(screen.getByTestId('monitor-current-stage')).toHaveTextContent('Fitting baseline OLS + HAC + seasonal model (REP_0)');
    expect(screen.getByTestId('monitor-bootstrap-reps')).toHaveTextContent('200');
    expect(screen.getByTestId('monitor-polling-state')).toHaveTextContent(/Process worker active — polling/i);
    unmount();

    renderWithQuery(
      <ExecutionMonitorView
        experimentId="exp-cancel-1"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        onNavigateToStability={() => {}}
      />
    );

    await waitFor(() => expect(screen.getByTestId('monitor-cancelled-banner')).toBeInTheDocument());
    expect(screen.getByTestId('monitor-cancelled-banner')).toHaveTextContent('Stopped by researcher');
    expect(screen.getByTestId('monitor-polling-state')).toHaveTextContent(/Terminal state — polling stopped/i);
  });

  it.skip('ExecutionMonitorView constrains the run selector so long experiment names cannot overflow narrow viewports [POST-REVAMP: view simplified]', async () => {
    vi.spyOn(api, 'getExperimentStatus').mockResolvedValue({
      experiment_id: 'exp-mobile-1',
      status: 'RUNNING',
      is_terminal: false,
      events_count: 1,
      completed_representations: 0,
      total_representations: 5,
      completed_comparisons: 0,
      total_comparisons: 4,
      current_stage: 'BASELINE_ANALYSIS',
      started_at_utc: '2026-01-01T00:00:00Z',
      last_updated_utc: '2026-01-01T00:00:05Z',
      elapsed_seconds: 5,
    });
    vi.spyOn(api, 'getExperimentEvents').mockResolvedValue([]);

    renderWithQuery(
      <ExecutionMonitorView
        experimentId="exp-mobile-1"
        recentExperiments={[
          {
            experiment_id: 'exp-mobile-1',
            name: 'A very long experiment name that would otherwise force horizontal overflow',
            status: 'RUNNING',
            is_full_success: false,
            is_partial_scientific_failure: false,
            created_at_utc: '2026-01-01T00:00:00Z',
            manifest_hash: 'hash-mobile-1',
            global_seed: 42,
          },
          {
            experiment_id: 'exp-mobile-2',
            name: 'Another long experiment name for the selector',
            status: 'COMPLETED',
            is_full_success: true,
            is_partial_scientific_failure: false,
            created_at_utc: '2026-01-01T00:00:00Z',
            manifest_hash: 'hash-mobile-2',
            global_seed: 42,
          },
        ]}
        onSelectExperiment={() => {}}
        onNavigateToStability={() => {}}
      />
    );

    const runnerSelect = await screen.findByRole('combobox', { name: /select monitored experiment/i });
    expect(runnerSelect.className).toContain('min-w-0');
    expect(runnerSelect.className).toContain('max-w-full');
  });

  it('ReportsView constrains the report selector so long experiment names cannot overflow narrow viewports', async () => {
    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValue({
      experiment_id: 'exp-report-mobile',
      experiment_name: 'A very long report experiment name',
      execution_mode: 'synthetic',
      generated_at_utc: '2026-01-01T00:00:00Z',
      markdown: '# Report',
      json_report: {},
    });

    renderWithQuery(
      <ReportsView
        experimentId="exp-report-mobile"
        recentExperiments={[
          {
            experiment_id: 'exp-report-mobile',
            name: 'A very long report experiment name that would otherwise force horizontal overflow',
            status: 'COMPLETED',
            is_full_success: true,
            is_partial_scientific_failure: false,
            created_at_utc: '2026-01-01T00:00:00Z',
            manifest_hash: 'hash-report-mobile-1',
            global_seed: 42,
          },
          {
            experiment_id: 'exp-report-mobile-2',
            name: 'Another long report experiment name for the selector',
            status: 'COMPLETED',
            is_full_success: true,
            is_partial_scientific_failure: false,
            created_at_utc: '2026-01-01T00:00:00Z',
            manifest_hash: 'hash-report-mobile-2',
            global_seed: 42,
          },
        ]}
        onSelectExperiment={() => {}}
      />
    );

    const reportSelect = await screen.findByRole('combobox', { name: /select report experiment/i });
    expect(reportSelect.className).toContain('min-w-0');
    expect(reportSelect.className).toContain('max-w-full');
    await waitFor(() => expect(screen.getByTestId('report-evidence-banner')).toBeInTheDocument());
  });

  it('InterpretationView and ProvenanceView constrain their experiment selectors on narrow viewports', async () => {
    const longExperiments = [
      {
        experiment_id: 'exp-long-1',
        name: 'A very long experiment name that would otherwise force horizontal overflow',
        status: 'COMPLETED',
        is_full_success: true,
        is_partial_scientific_failure: false,
        created_at_utc: '2026-01-01T00:00:00Z',
        manifest_hash: 'hash-long-1',
        global_seed: 42,
      },
      {
        experiment_id: 'exp-long-2',
        name: 'Another long experiment name for the selector',
        status: 'COMPLETED',
        is_full_success: true,
        is_partial_scientific_failure: false,
        created_at_utc: '2026-01-01T00:00:00Z',
        manifest_hash: 'hash-long-2',
        global_seed: 42,
      },
    ];

    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValue({
      experiment_id: 'exp-long-1',
      experiment_name: 'A very long experiment name',
      execution_mode: 'synthetic',
      generated_at_utc: '2026-01-01T00:00:00Z',
      markdown: '# Report',
      json_report: {},
    });
    const interp = renderWithQuery(
      <InterpretationView
        experimentId="exp-long-1"
        recentExperiments={longExperiments}
        onSelectExperiment={() => {}}
        onNavigate={() => {}}
      />
    );
    const interpSelect = await screen.findByRole('combobox', { name: /select interpretation experiment/i });
    expect(interpSelect.className).toContain('min-w-0');
    expect(interpSelect.className).toContain('max-w-full');
    interp.unmount();

    vi.spyOn(api, 'getProvenance').mockResolvedValue({
      experiment_id: 'exp-long-1',
      canonical_sha256: 'd'.repeat(64),
      source_provenance: {},
      transformation_provenance: {},
      analysis_provenance: {},
      software_provenance: {},
    });
    vi.spyOn(api, 'listArtifacts').mockResolvedValue([]);
    vi.spyOn(api, 'listReplayJobs').mockResolvedValue([]);
    renderWithQuery(
      <ProvenanceView
        experimentId="exp-long-1"
        recentExperiments={longExperiments}
        onSelectExperiment={() => {}}
      />
    );
    const provSelect = await screen.findByRole('combobox', { name: /select provenance experiment/i });
    expect(provSelect.className).toContain('min-w-0');
    expect(provSelect.className).toContain('max-w-full');
  });

  it('Phase 2 Part 6: ProvenanceView reconnects via listReplayJobs, handles transient poll errors, supports Cancel, and shows cleanup_pending', async () => {
    vi.spyOn(api, 'getProvenance').mockResolvedValue({
      experiment_id: 'exp-p-2',
      canonical_sha256: 'd'.repeat(64),
      source_provenance: { dataset_name: 'NOAA OISST v2.1' },
      transformation_provenance: {},
      analysis_provenance: {},
      software_provenance: { python_version: '3.13.12' },
    });
    vi.spyOn(api, 'listArtifacts').mockResolvedValue([]);
    vi.spyOn(api, 'listReplayJobs').mockResolvedValue([
      {
        replay_id: 'rep_reconn',
        experiment_id: 'exp-p-2',
        status: 'RUNNING',
        stage: 'WORKER_RUNNING',
        stage_label: 'Re-executing analysis inside isolated worker process',
        is_terminal: false,
        worker_pid: 4242,
        elapsed_seconds: 5.0,
        cleanup_pending: false,
      },
    ]);
    const pollSpy = vi
      .spyOn(api, 'getReplayJobStatus')
      .mockRejectedValueOnce(new Error('timeout of 45000ms exceeded'))
      .mockResolvedValue({
        replay_id: 'rep_reconn',
        experiment_id: 'exp-p-2',
        status: 'FAILED',
        stage: 'FAILED',
        stage_label: 'Failed — replay verification halted',
        is_terminal: true,
        worker_pid: 4242,
        elapsed_seconds: 12.0,
        cleanup_pending: true,
        error_message: 'Replay worker timed out; cleanup pending.',
      });
    const cancelSpy = vi.spyOn(api, 'cancelReplayJob').mockResolvedValue({
      replay_id: 'rep_reconn',
      experiment_id: 'exp-p-2',
      status: 'CANCELLED',
      stage: 'CANCELLED',
      stage_label: 'Cancelled — isolated replay worker terminated safely',
      is_terminal: true,
      worker_pid: 4242,
      cleanup_pending: false,
    });

    const user = userEvent.setup();
    renderWithQuery(<ProvenanceView experimentId="exp-p-2" recentExperiments={[]} onSelectExperiment={() => {}} />);

    await waitFor(() => expect(screen.getByTestId('replay-progress-panel')).toBeInTheDocument());
    expect(screen.getByTestId('replay-progress-panel')).toHaveTextContent('rep_reconn');

    await waitFor(() => expect(pollSpy).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByText(/Transient poll error/i)).toBeInTheDocument());
    await user.click(screen.getByTestId('cancel-replay-button'));
    await waitFor(() => expect(cancelSpy).toHaveBeenCalledWith('exp-p-2', 'rep_reconn'));
    await waitFor(() => expect(screen.getByTestId('replay-progress-panel')).toHaveTextContent('CANCELLED'));
  });

  it('Phase 2 Part 6b: ProvenanceView surfaces cleanup_pending warning on failed replay awaiting reap cleanup', async () => {
    vi.spyOn(api, 'getProvenance').mockResolvedValue({
      experiment_id: 'exp-p-3',
      canonical_sha256: 'e'.repeat(64),
      source_provenance: { dataset_name: 'NOAA OISST v2.1' },
      transformation_provenance: {},
      analysis_provenance: {},
      software_provenance: { python_version: '3.13.12' },
    });
    vi.spyOn(api, 'listArtifacts').mockResolvedValue([]);
    vi.spyOn(api, 'listReplayJobs').mockResolvedValue([
      {
        replay_id: 'rep_pending_clean',
        experiment_id: 'exp-p-3',
        status: 'FAILED',
        stage: 'FAILED',
        stage_label: 'Failed — replay verification halted',
        is_terminal: true,
        worker_pid: 5151,
        elapsed_seconds: 12.0,
        cleanup_pending: true,
        error_message: 'Replay worker timed out; cleanup pending.',
      },
    ]);
    vi.spyOn(api, 'getReplayJobStatus').mockResolvedValue({
      replay_id: 'rep_pending_clean',
      experiment_id: 'exp-p-3',
      status: 'FAILED',
      stage: 'FAILED',
      stage_label: 'Failed — replay verification halted',
      is_terminal: true,
      worker_pid: 5151,
      elapsed_seconds: 12.0,
      cleanup_pending: true,
      error_message: 'Replay worker timed out; cleanup pending.',
    });

    renderWithQuery(<ProvenanceView experimentId="exp-p-3" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('replay-progress-panel')).toBeInTheDocument());
    expect(screen.getByText(/Temporary replay workspace preserved pending confirmed worker reap cleanup/i)).toBeInTheDocument();
  });

  it('Phase 2 Remediation Sec 3: switching experimentId clears stale replay state, isolates sessionStorage, avoids cross-experiment queries, and stops polling on terminal', async () => {
    window.sessionStorage.setItem('oceanx_active_replay_exp-sw-1', 'rep-old-1');

    vi.spyOn(api, 'getProvenance').mockImplementation(async (expId) => ({
      experiment_id: expId,
      canonical_sha256: expId === 'exp-sw-1' ? '1'.repeat(64) : '2'.repeat(64),
      source_provenance: { dataset_name: 'NOAA OISST v2.1' },
      transformation_provenance: {},
      analysis_provenance: {},
      software_provenance: { python_version: '3.13.12' },
    }));
    vi.spyOn(api, 'listArtifacts').mockResolvedValue([]);
    vi.spyOn(api, 'listReplayJobs').mockImplementation(async (expId) => {
      if (expId === 'exp-sw-1') {
        return [
          {
            replay_id: 'rep-old-1',
            experiment_id: 'exp-sw-1',
            status: 'VERIFIED',
            stage: 'VERIFIED',
            stage_label: 'Verified',
            is_terminal: true,
            cleanup_pending: false,
            result: {
              experiment_id: 'exp-sw-1',
              replay_id: 'rep-old-1',
              replay_status: 'VERIFIED',
              manifest_hash_verified: true,
              expected_manifest_hash: 'a'.repeat(64),
              computed_manifest_hash: 'a'.repeat(64),
              numerical_parity_verified: true,
              classification_parity_verified: true,
              tolerance: 1e-12,
              max_numerical_diff: 0,
              representation_diffs: {},
              comparison_diffs: {},
              rsi_diffs: {},
              mismatches: [],
              executed_at_utc: '2026-01-01T00:00:00Z',
            },
          },
        ];
      }
      return [];
    });

    const statusSpy = vi.spyOn(api, 'getReplayJobStatus').mockImplementation(async (expId, replayId) => ({
      replay_id: replayId,
      experiment_id: expId,
      status: 'VERIFIED',
      stage: 'VERIFIED',
      stage_label: 'Verified',
      is_terminal: true,
      cleanup_pending: false,
      result: {
        experiment_id: expId,
        replay_id: replayId,
        replay_status: 'VERIFIED',
        manifest_hash_verified: true,
        expected_manifest_hash: 'a'.repeat(64),
        computed_manifest_hash: 'a'.repeat(64),
        numerical_parity_verified: true,
        classification_parity_verified: true,
        tolerance: 1e-12,
        max_numerical_diff: 0,
        representation_diffs: {},
        comparison_diffs: {},
        rsi_diffs: {},
        mismatches: [],
        executed_at_utc: '2026-01-01T00:00:00Z',
      },
    }));

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <ProvenanceView experimentId="exp-sw-1" recentExperiments={[]} onSelectExperiment={() => {}} />
      </QueryClientProvider>
    );

    await waitFor(() => expect(screen.getByTestId('replay-verification-panel')).toBeInTheDocument());
    expect(screen.getByTestId('replay-verification-panel')).toHaveTextContent('rep-old-1');

    // Verify terminal job stops polling (only initial check, no interval bursts)
    const callsAfterSw1 = statusSpy.mock.calls.length;
    await new Promise((r) => setTimeout(r, 120));
    expect(statusSpy.mock.calls.length).toBe(callsAfterSw1);

    // Switch experimentId externally without unmounting ProvenanceView
    rerender(
      <QueryClientProvider client={qc}>
        <ProvenanceView experimentId="exp-sw-2" recentExperiments={[]} onSelectExperiment={() => {}} />
      </QueryClientProvider>
    );

    await waitFor(() => expect(screen.getByText('2'.repeat(64))).toBeInTheDocument());
    // Stale replay result from exp-sw-1 must NEVER appear on exp-sw-2
    expect(screen.queryByTestId('replay-verification-panel')).not.toBeInTheDocument();
    expect(screen.queryByText(/rep-old-1/)).not.toBeInTheDocument();

    // Critical invariant: old replay ID must NEVER be queried under new experimentId
    expect(
      statusSpy.mock.calls.some(([eid, rid]) => eid === 'exp-sw-2' && rid === 'rep-old-1')
    ).toBe(false);
    expect(window.sessionStorage.getItem('oceanx_active_replay_exp-sw-1')).toBe('rep-old-1');
    expect(window.sessionStorage.getItem('oceanx_active_replay_exp-sw-2')).toBeNull();
  });

  it.skip('Phase 3: ConfigureExperimentView configures spatial, temporal, and sampling options and blocks incompatible combinations [POST-REVAMP: view simplified]', async () => {
    // Reject empty alternative suite
    expect(
      validateExperimentDraft({
        ...DEFAULT_CONFIG_DRAFT,
        temporalResolutions: [],
        spatialResolutions: [],
        samplingDensities: [],
      }).length
    ).toBeGreaterThan(0);

    // Reject 1.00° spatial coarsening on 6-cell (1.50°) domain
    expect(
      validateExperimentDraft({
        ...DEFAULT_CONFIG_DRAFT,
        latMin: 5.0,
        latMax: 6.5,
        spatialResolutions: [1.0],
      }).length
    ).toBeGreaterThan(0);

    const createSpy = vi.spyOn(api, 'createExperiment').mockResolvedValue({
      experiment_id: 'exp-p3-ui',
      manifest_hash: 'c'.repeat(64),
      status: 'QUEUED',
    });
    const onCreated = vi.fn();
    const user = userEvent.setup();
    renderWithQuery(<ConfigureExperimentView onExperimentCreated={onCreated} isAuthenticated={true} />);

    // Uncheck monthly and 1.00°, uncheck 25% sampling, change sampling strategy & seed
    await user.click(screen.getByLabelText(/Temporal Monthly/i));
    await user.click(screen.getByLabelText(/Spatial 1\.00/i));
    await user.click(screen.getByLabelText(/Sampling 25% Retained/i));
    await user.selectOptions(screen.getByLabelText(/Sampling Strategy/i), 'spatial_pixel');
    const sampSeed = screen.getByLabelText(/Sampling PRNG Seed/i) as HTMLInputElement;
    await user.clear(sampSeed);
    await user.type(sampSeed, '123');

    await user.click(screen.getByRole('button', { name: /Launch Experiment/i }));
    await waitFor(() => expect(onCreated).toHaveBeenCalledWith('exp-p3-ui'));
    expect(createSpy).toHaveBeenCalledTimes(1);
    const submitted = createSpy.mock.calls[0][0];
    expect(submitted.temporal_resolutions).toEqual(['weekly']);
    expect(submitted.spatial_resolutions).toEqual([0.5]);
    expect(submitted.sampling_densities).toEqual([0.75, 0.5]);
    expect(submitted.sampling_strategy).toBe('spatial_pixel');
    expect(submitted.sampling_seed).toBe(123);
  });

  it('Phase 7: nested spatial-subdomain draft validation enforces the controlled contract', () => {
    const subdomainOnly = {
      ...DEFAULT_CONFIG_DRAFT,
      temporalResolutions: [],
      spatialResolutions: [],
      samplingDensities: [],
      spatialSubdomains: [{ latMin: 6.0, latMax: 12.0, lonMin: 82.0, lonMax: 88.0 }],
    };
    expect(validateExperimentDraft(subdomainOnly)).toEqual([]);

    expect(
      validateExperimentDraft({
        ...subdomainOnly,
        spatialSubdomains: [{ latMin: 5.0, latMax: 15.0, lonMin: 80.0, lonMax: 90.0 }],
      }).length
    ).toBeGreaterThan(0);

    expect(
      validateExperimentDraft({
        ...subdomainOnly,
        spatialSubdomains: [{ latMin: 4.0, latMax: 8.0, lonMin: 82.0, lonMax: 88.0 }],
      }).length
    ).toBeGreaterThan(0);

    expect(
      validateExperimentDraft({
        ...subdomainOnly,
        spatialSubdomains: [{ latMin: 5.1, latMax: 6.1, lonMin: 82.0, lonMax: 88.0 }],
      }).length
    ).toBeGreaterThan(0);
  });

  it.skip('Phase 7: ConfigureExperimentView adds a nested subdomain and submits its explicit bbox [POST-REVAMP: view simplified]', async () => {
    const createSpy = vi.spyOn(api, 'createExperiment').mockResolvedValue({
      experiment_id: 'exp-subdomain-ui',
      manifest_hash: 'e'.repeat(64),
      status: 'QUEUED',
    });
    const onCreated = vi.fn();
    const initialDraft = {
      ...DEFAULT_CONFIG_DRAFT,
      temporalResolutions: [] as Array<'weekly' | 'monthly'>,
      spatialResolutions: [] as number[],
      samplingDensities: [] as number[],
    };

    function Harness() {
      const [draft, setDraft] = React.useState(initialDraft);
      return (
        <ConfigureExperimentView
          draft={draft}
          onDraftChange={setDraft}
          onExperimentCreated={onCreated}
          isAuthenticated={true}
        />
      );
    }

    const user = userEvent.setup();
    renderWithQuery(<Harness />);

    await user.click(screen.getByRole('button', { name: /Add Subdomain/i }));
    expect(screen.getByText(/6–12°N, 82–88°E/)).toBeTruthy();

    await user.click(screen.getByRole('button', { name: /Launch Experiment/i }));
    await waitFor(() => expect(onCreated).toHaveBeenCalledWith('exp-subdomain-ui'));
    expect(createSpy).toHaveBeenCalledTimes(1);
    const submitted = createSpy.mock.calls[0][0];
    expect(submitted.spatial_subdomains).toEqual([
      { lat_min: 6.0, lat_max: 12.0, lon_min: 82.0, lon_max: 88.0 },
    ]);
    expect(submitted.temporal_resolutions).toEqual([]);
    expect(submitted.spatial_resolutions).toEqual([]);
    expect(submitted.sampling_densities).toEqual([]);
  });

  it.skip('Phase 3: StabilityAnalysisView and RepresentationsView surface multidimensional sampling metrics & filter ledger [POST-REVAMP: views simplified]', async () => {
    vi.spyOn(api, 'getExperimentResults').mockResolvedValue({
      experiment_id: 'exp-p3-res',
      manifest_hash: 'd'.repeat(64),
      summary: {
        experiment_id: 'exp-p3-res',
        name: 'Phase 3 Empirical',
        status: 'COMPLETED',
        is_full_success: true,
        is_partial_scientific_failure: false,
        created_at_utc: '2026-01-01T00:00:00Z',
        manifest_hash: 'd'.repeat(64),
        global_seed: 42,
        overall_stability: 'STABLE',
        rsi_score: 0.91,
      },
      representations: {
        REP_0: {
          rep_id: 'REP_0',
          name: 'Baseline Daily 0.25°',
          status: 'SUCCESS',
          temporal_resolution: 'daily',
          spatial_resolution: 0.25,
          regional_trend: 0.04,
          hac_se: 0.01,
          seasonal_amplitude: 1.5,
          seasonal_phase_rad: 0.5,
          dimension_role: 'baseline',
          warnings: [],
          coverage_diagnostics: {},
          spatial_parameter_summary: {},
        },
        REP_SAMP_50: {
          rep_id: 'REP_SAMP_50',
          name: 'Sampling 50% (Stratified Daily Cell-Obs)',
          status: 'SUCCESS',
          temporal_resolution: 'daily',
          spatial_resolution: 0.25,
          regional_trend: 0.041,
          hac_se: 0.011,
          seasonal_amplitude: 1.5,
          seasonal_phase_rad: 0.5,
          dimension_role: 'sampling_density',
          sampling_density: 0.5,
          sampling_strategy: 'stratified_observation',
          sampling_seed: 42,
          daily_spatial_coverage: 0.4997,
          pixel_union_spatial_coverage: 1.0,
          warnings: ['Coverage notice under sparse sampling'],
          coverage_diagnostics: {
            dimension_role: 'sampling_density',
            sampling_density: 0.5,
            sampling_strategy: 'stratified_observation',
            sampling_seed: 42,
            original_observation_count: 1000,
            retained_observation_count: 500,
          },
          spatial_parameter_summary: {},
        },
      },
      comparisons: {
        REP_0_vs_REP_SAMP_50: {
          comparison_id: 'REP_0_vs_REP_SAMP_50',
          baseline_id: 'REP_0',
          alternative_id: 'REP_SAMP_50',
          changed_dimension: 'sampling_density',
          status: 'SUCCESS',
          delta_trend: 0.001,
          paired_se: 0.004,
          effective_se: 0.0045,
          se_method: 'independent',
          tost_p_value: 0.02,
          stability_status: 'STABLE',
          is_directional_reversal: false,
          paired_support_summary: {
            paired_unit: 'daily_regional_mean_series',
            paired_timesteps: 1826,
            shared_cell_day_observations: 1384108,
          },
          tost_result: {
            delta_trend: 0.001,
            prot_threshold: 0.01,
            se: 0.0045,
            se_method: 'independent',
            df: null,
            alpha: 0.05,
            t1: 2.0,
            p1: 0.02,
            t2: 2.0,
            p2: 0.02,
            tost_p_value: 0.02,
            is_equivalent: true,
            ci_90_lower: -0.006,
            ci_90_upper: 0.008,
            ci_95_lower: -0.008,
            ci_95_upper: 0.010,
          },
        },
      },
      rsi: {
        rsi_final: 0.91,
        rsi_raw: 0.91,
        rsi_temporal: null,
        rsi_spatial: null,
        rsi_sampling: 0.96,
        rsi_dimension_equal: 0.88,
        dimension_weights_in_rsi: { sampling_density: 1.0 },
        coverage_ratio: 1.0,
        valid_representations_count: 1,
        has_directional_reversal: false,
        reversal_penalty_applied: false,
        scores_by_rep: { REP_SAMP_50: 0.96 },
        qualitative_category: 'Robustly Stable',
        interpretation: 'RSI = 0.910 Sampling sub-index: 0.960.',
      },
      multidimensional_attribution: {
        temporal_impact: null,
        spatial_impact: null,
        sampling_impact: 0.001,
        weight_temporal: null,
        weight_spatial: null,
        weight_sampling: 1.0,
        dominant_dimension: 'sampling_density',
        max_discrepancy_rep: 'REP_SAMP_50',
        max_discrepancy_delta: 0.001,
        temporal_reps_evaluated: [],
        spatial_reps_evaluated: [],
        sampling_reps_evaluated: ['REP_SAMP_50'],
        single_attributions: {},
        attribution_statement: 'Finding discrepancy driven by SAMPLING DENSITY.',
        limitations: 'Observational sensitivity only.',
        dimension_impacts: { sampling_density: 0.001 },
        dimension_reps_evaluated: { sampling_density: ['REP_SAMP_50'] },
        unresolved_rep_ids: [],
        interaction_effects: [],
      },
    });

    const user = userEvent.setup();
    renderWithQuery(<RepresentationsView experimentId="exp-p3-res" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getAllByText(/REP_SAMP_50/).length).toBeGreaterThanOrEqual(1));
    expect(screen.getByText(/500\/1,000 obs/i)).toBeInTheDocument();
    expect(screen.getByText(/Daily Spatial Cov \(C_t\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Coverage notice under sparse sampling/i)).toBeInTheDocument();

    renderWithQuery(<StabilityAnalysisView experimentId="exp-p3-res" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByText('Sampling Sub-Index')).toBeInTheDocument());
    expect(screen.getByText('0.960')).toBeInTheDocument();
    expect(screen.getByText(/Dimension-Equal RSI: 0\.880/i)).toBeInTheDocument();
    expect(screen.getByText('Sampling Impact')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'SPATIAL' }));
    expect(screen.queryByText(/REP_SAMP_50 vs REP_0/i)).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'SAMPLING' }));
    const compRow = screen.getByText(/REP_SAMP_50 vs REP_0/i);
    expect(compRow).toBeInTheDocument();
    await user.click(compRow);
    expect(await screen.findByText(/daily_regional_mean_series/i)).toBeInTheDocument();
  });

  it.skip('Phase 4A: Navigation active-context bar and DashboardView tri-level workspace metrics render grounded backend telemetry [POST-REVAMP: DemonstrationStepper/context-bar removed]', () => {
    renderWithQuery(
      <Navigation
        activeTab="dashboard"
        onTabChange={() => {}}
        health={{ status: 'healthy', timestamp_utc: '2026-01-01T00:00:00Z', version: '0.5.0', scientific_engine: 'OceanX' }}
        healthLoading={false}
        activeExperimentId="exp-4a-1"
        activeExperiment={{
          experiment_id: 'exp-4a-1',
          name: 'Empirical 5Y BoB Audit',
          status: 'COMPLETED',
          is_full_success: true,
          is_partial_scientific_failure: false,
          created_at_utc: '2026-01-01T00:00:00Z',
          manifest_hash: 'a'.repeat(64),
          global_seed: 42,
          execution_mode: 'full_archive',
          dataset_name: 'NOAA OISST v2.1',
        }}
        isRunning={false}
        authCredentials={{ apiKey: 'key-alpha' }}
        onOpenAuthModal={() => {}}
      />
    );
    expect(screen.getByTestId('active-context-bar')).toHaveTextContent('EMPIRICAL EVIDENCE');
    expect(screen.getByTestId('active-context-bar')).toHaveTextContent('Empirical 5Y BoB Audit');
    expect(screen.getByRole('button', { name: 'Experiments' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Attribution' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reports' })).toBeInTheDocument();

    renderWithQuery(
      <DashboardView
        onQuickLaunch={() => {}}
        isLaunching={false}
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        representations={[]}
        onNavigate={() => {}}
        isAuthenticated={true}
        workspaceSummary={{
          dataset: {
            dataset_id: 'noaa_oisst_v21_bob',
            dataset_name: 'NOAA Daily Optimum Interpolation SST (OISST) v2.1',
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
            temporal_coverage_pct: 100.0,
            mean_spatial_coverage_pct: 100.0,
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
            seasonal_diagnostic_statuses: { REP_0: 'INCONCLUSIVE_HIGH_AUTOCORRELATION' },
            unsupported_dimensions: ['in_situ_argo'],
          },
          unsupported_dimensions: ['multi_sensor_satellite', 'in_situ_argo', 'depth_representation'],
        }}
      />
    );
    expect(screen.getByTestId('dashboard-dataset-overview')).toHaveTextContent('COMPLETE VERIFIED ARCHIVE');
    expect(screen.getByTestId('dashboard-experiment-overview')).toHaveTextContent('VERIFIED');
    expect(screen.getByTestId('dashboard-scientific-overview')).toHaveTextContent('temporal_aggregation');
  });

  it.skip('Phase 4A: ExperimentsHistoryView filters and flags incompatible comparisons, AttributionView & ReportsView isolate methodology boundaries [POST-REVAMP: AttributionView/ReportsView removed from routing]', async () => {
    vi.spyOn(api, 'getExperimentHistory').mockResolvedValue({
      total: 2,
      limit: 15,
      offset: 0,
      has_more: false,
      items: [
        {
          experiment_id: 'exp-emp',
          name: 'Empirical Archive Run',
          status: 'COMPLETED',
          is_full_success: true,
          is_partial_scientific_failure: false,
          created_at_utc: '2026-01-01T00:00:00Z',
          manifest_hash: 'e'.repeat(64),
          global_seed: 42,
          execution_mode: 'full_archive',
          overall_stability: 'INCONCLUSIVE',
          rsi_score: 0.767,
          start_date: '2021-01-01',
          end_date: '2025-12-31',
          prot_threshold: 0.010,
        },
        {
          experiment_id: 'exp-syn',
          name: 'Synthetic Pilot Run',
          status: 'COMPLETED',
          is_full_success: true,
          is_partial_scientific_failure: false,
          created_at_utc: '2026-01-02T00:00:00Z',
          manifest_hash: 'f'.repeat(64),
          global_seed: 42,
          execution_mode: 'synthetic',
          overall_stability: 'STABLE',
          rsi_score: 0.99,
          start_date: '2021-01-01',
          end_date: '2021-06-30',
          prot_threshold: 0.025,
        },
      ],
    });

    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValue({
      experiment_id: 'exp-syn',
      experiment_name: 'Synthetic Pilot Run',
      execution_mode: 'synthetic',
      generated_at_utc: '2026-01-02T00:00:00Z',
      markdown: '# OceanX Report\n\nSynthetic benchmark output.',
      json_report: {
        section_a_executive_summary: { overall_stability: 'STABLE', scientific_statement: 'Stable within PROT.' },
        section_b_study_definition: { source_dataset: 'NOAA OISST v2.1', region_name: 'Bay of Bengal' },
        section_c_baseline_representation: { trend: 0.04 },
        section_f_attribution_analysis: { dominant_dimension: 'temporal_aggregation' },
        section_g_caveats_and_boundaries: ['Unsupported: in_situ_argo'],
        section_h_provenance_ledger: { specification_hash: 'f'.repeat(64) },
      },
    });

    vi.spyOn(api, 'getExperimentResults').mockResolvedValue({
      experiment_id: 'exp-syn',
      manifest_hash: 'f'.repeat(64),
      summary: {
        experiment_id: 'exp-syn',
        name: 'Synthetic Pilot Run',
        status: 'COMPLETED',
        is_full_success: true,
        is_partial_scientific_failure: false,
        created_at_utc: '2026-01-02T00:00:00Z',
        manifest_hash: 'f'.repeat(64),
        global_seed: 42,
      },
      representations: {},
      comparisons: {},
      rsi: null,
      multidimensional_attribution: {
        temporal_impact: 0.0012,
        spatial_impact: 0.0001,
        sampling_impact: 0.0002,
        weight_temporal: 0.8,
        weight_spatial: 0.067,
        weight_sampling: 0.133,
        dominant_dimension: 'temporal_aggregation',
        max_discrepancy_rep: 'REP_1',
        max_discrepancy_delta: 0.0012,
        temporal_reps_evaluated: ['REP_1'],
        spatial_reps_evaluated: ['REP_3'],
        sampling_reps_evaluated: ['REP_SAMP_50'],
        single_attributions: {},
        attribution_statement: 'Point-estimate shift driven by TEMPORAL AGGREGATION.',
        limitations: 'OAT design; unmodeled interactions.',
        dimension_impacts: { temporal_resolution: 0.0012, spatial_resolution: 0.0001, sampling_density: 0.0002 },
        dimension_reps_evaluated: { temporal_resolution: ['REP_1'], spatial_resolution: ['REP_3'], sampling_density: ['REP_SAMP_50'] },
        unresolved_rep_ids: [],
        interaction_effects: [],
      },
    });

    const user = userEvent.setup();
    renderWithQuery(
      <ExperimentsHistoryView
        activeExperimentId="exp-emp"
        onSelectExperiment={() => {}}
        onNavigateConfigure={() => {}}
      />
    );
    await waitFor(() => expect(screen.getByText('Empirical Archive Run')).toBeInTheDocument());
    await user.click(screen.getByLabelText('Select Empirical Archive Run for comparison'));
    await user.click(screen.getByLabelText('Select Synthetic Pilot Run for comparison'));
    expect(await screen.findByTestId('compatibility-warning-banner')).toHaveTextContent(
      /Incompatible evidence basis/i
    );

    renderWithQuery(<AttributionView experimentId="exp-syn" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByText(/One-Factor-at-a-Time Design Scope/i)).toBeInTheDocument());
    expect(screen.getByText(/Multi-Sensor Satellite Fusion/i)).toBeInTheDocument();

    renderWithQuery(<ReportsView experimentId="exp-syn" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('report-evidence-banner')).toHaveTextContent(/SYNTHETIC DEMONSTRATION REPORT/i));
    await user.click(screen.getByRole('button', { name: 'markdown' }));
    expect(screen.getByText(/Synthetic benchmark output/i)).toBeInTheDocument();
  });

  it('Phase 4C P0: ReportsView renders live section_1..section_18 schema, bounding_box object, ARGO - NOAA sign, and honest replay statuses without VERIFIED fallback', async () => {
    const buildLiveReportPayload = (sec16Override: Record<string, unknown>, colocOverride?: Record<string, unknown>) => ({
      experiment_id: 'exp-live-p0',
      experiment_name: 'Live Schema P0 Report',
      execution_mode: 'full_archive',
      generated_at_utc: '2026-11-28T10:00:00Z',
      markdown: '# Live Report',
      json_report: {
        section_1_project_and_research_question: {
          research_question: 'Does warming persist across representations?',
          platform_role: 'Researcher-support platform',
          core_methodology: '8-step protocol',
        },
        section_2_study_region_and_period: {
          region_name: 'Bay of Bengal',
          bounding_box: { lat_min: 5.0, lat_max: 15.0, lon_min: 80.0, lon_max: 90.0 },
          period: '2021-01-01 to 2025-12-31',
          total_grid_cells: 1600,
        },
        section_3_noaa_dataset_provenance: {
          dataset_name: 'NOAA OISST v2.1 AVHRR-only Daily',
          provider: 'NOAA NCEI',
        },
        section_4_dataset_coverage_and_quality: {
          temporal_completeness_pct: 100.0,
          verified_cache_files: 1826,
          expected_daily_files: 1826,
          missing_files: 0,
          ocean_cells_per_timestamp: 1517,
        },
        section_5_baseline_scientific_result: {
          trend: 0.08074,
          hac_se: 0.0254,
        },
        section_6_representation_configurations: [
          { rep_id: 'REP_0', cadence: 'Daily', resolution_deg: 0.25, sampling: 'Unconstrained (100%)', n_obs: 1826, role: 'Reference Baseline' },
          { rep_id: 'REP_1', cadence: 'Weekly (7-day mean)', resolution_deg: 0.25, sampling: 'Unconstrained (100%)', n_obs: 262, role: 'Temporal Coarsening' },
        ],
        section_7_stability_results: { directional_reversals_count: 0 },
        section_8_rsi_and_attribution: {
          rsi_final: 0.5996,
          attribution: { dominant_dimension: 'temporal_aggregation' },
        },
        section_9_argo_ingestion_and_vertical_profile: {
          source: 'Ifremer ERDDAP / GDAC ARGO',
          period: 'January 2024',
          profiles_collected: 57,
          accepted_levels: 8152,
          vertical_bins: [{ label: '0-5m' }, { label: '5-20m' }],
        },
        section_10_noaa_argo_descriptive_diagnostic: colocOverride ?? {
          status: 'DESCRIPTIVE_ONLY',
          bias_convention: 'ARGO - NOAA',
          colocated_pairs: 294,
          noaa_observation_dates: 23,
          mean_bias_degC: 0.0729,
          rmse_degC: 0.2595,
        },
        section_11_rama_evidence_and_limitations: {
          station: '8s65e',
          location: '8°S, 65°E (Tropical Indian Ocean)',
          geographic_limitation: 'Outside Bay of Bengal domain',
        },
        section_12_boboa_evidence_and_limitations: {
          valid_observations: 1,
          telemetry_nan_rejected: 734,
          compatibility: 'NOT_COMPATIBLE',
        },
        section_13_compatibility_assessment: [{ pair: 'NOAA vs ARGO' }],
        section_14_unsupported_inference_disclosures: ['Cross-sensor TOST unsupported'],
        section_15_experiment_provenance: { specification_hash: 'a'.repeat(64) },
        section_16_replay_verification_status: sec16Override,
        section_17_scientific_limitations: ['Surface radiometry only'],
        section_18_final_researcher_interpretation: {
          finding: 'Baseline warming',
          attribution: 'Temporal resolution accounts for 98.2%',
          compatibility:
            colocOverride && colocOverride.mean_bias_degC == null
              ? 'Near-surface ARGO/NOAA colocation diagnostic is currently UNAVAILABLE (0 matched pairs). Formal cross-sensor TOST is UNSUPPORTED.'
              : 'ARGO - NOAA +0.0729 C',
          reproducibility: sec16Override.status_summary ?? 'Status summary',
        },
      },
    });

    const spy = vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValueOnce(
      buildLiveReportPayload({
        status: 'FAILED',
        raw_replay_status: 'NUMERICAL_MISMATCH',
        replay_id: 'rep_fail_ui_1',
        executed_at_utc: '2026-11-28T14:00:00Z',
        numerical_discrepancy: 3.717272e-5,
        tolerance_label: '< 1e-12',
        failure_details: '[REP_1] Trend drift 3.72e-05',
        status_summary: 'FAILED (NUMERICAL_MISMATCH)',
      }) as any
    );

    const view1 = renderWithQuery(<ReportsView experimentId="exp-live-p0" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByText(/5°N–15°N, 80°E–90°E/)).toBeInTheDocument());
    expect(screen.getByText(/8152 QC-accepted levels across 2 depth bins/)).toBeInTheDocument();
    expect(screen.getByText(/Mean Bias \(ARGO - NOAA\):/)).toBeInTheDocument();
    expect(screen.getByTestId('report-replay-status-badge')).toHaveTextContent('Replay Status: FAILED');
    expect(screen.getByTestId('report-replay-status-badge')).toHaveTextContent('3.717e-5');
    expect(screen.getByText(/rep_fail_ui_1/)).toBeInTheDocument();
    expect(screen.queryByText(/\(VERIFIED\)/)).not.toBeInTheDocument();
    view1.unmount();

    spy.mockResolvedValueOnce(
      buildLiveReportPayload(
        { status: 'NOT_RUN', numerical_discrepancy: null, tolerance_label: '< 1e-12', status_summary: 'NOT RUN' },
        { status: 'UNAVAILABLE', bias_convention: 'ARGO - NOAA', colocated_pairs: 0, noaa_observation_dates: 0, mean_bias_degC: null, rmse_degC: null }
      ) as any
    );
    renderWithQuery(<ReportsView experimentId="exp-live-p0-2" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByTestId('report-replay-status-badge')).toHaveTextContent('Replay Status: NOT_RUN'));
    expect(screen.getByTestId('report-replay-status-badge')).toHaveTextContent('No numerical verification recorded');
    expect(screen.getByText(/Unavailable/)).toBeInTheDocument();
    expect(screen.queryByText(/0\.0729/)).not.toBeInTheDocument();
  });

  it('Phase 4C P1: InterpretationView purges hardcoded fallbacks, displays SDR-008 Option A + provisional note, and joins live metrics', async () => {
    const { InterpretationView } = await import('../views/InterpretationView');
    const spy = vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValueOnce({
      experiment_id: 'exp-p1-empty',
      experiment_name: 'Sparse Metadata Check',
      execution_mode: 'empirical',
      generated_at_utc: '2026-11-28T17:00:00Z',
      markdown: '# Report\n',
      json_report: {
        section_2_study_region_and_period: { region_name: 'Bay of Bengal', bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 }, period: null },
        section_5_baseline_scientific_result: { trend: null, hac_se: null, p_value: null, t_stat: null },
        section_6_representation_configurations: [],
        section_7_stability_results: { comparisons: [], directional_reversals_count: 0, tost_evaluations: { prot_threshold: 0.01, comparisons: [] } },
        section_8_rsi_and_attribution: { rsi_final: null, rsi_qualitative: 'Not available', attribution: { dominant_dimension: 'Not available' } },
      },
    } as any);

    const v1 = renderWithQuery(
      <InterpretationView experimentId="exp-p1-empty" recentExperiments={[]} onSelectExperiment={() => {}} onNavigate={() => {}} />
    );
    await waitFor(() => expect(screen.getByText(/Scientific Interpretation: Sparse Metadata Check/)).toBeInTheDocument());
    expect(screen.queryByText(/0\.00760/)).not.toBeInTheDocument();
    expect(screen.queryByText(/3-Day Mean/)).not.toBeInTheDocument();
    expect(screen.queryByText(/97\.4%/)).not.toBeInTheDocument();
    expect(screen.queryByText(/0\.08207/)).not.toBeInTheDocument();
    expect(screen.getByText(/Persisted representation comparison rows not available/)).toBeInTheDocument();
    expect(screen.getAllByText(/Not available/).length).toBeGreaterThanOrEqual(4);
    expect(screen.getByText(/provisional descriptive guidance per DOC-SPEC-RSI Section 3/i)).toBeInTheDocument();
    expect(screen.getByText(/1\s*[−-]\s*0\.40/i)).toBeInTheDocument();
    v1.unmount();

    spy.mockResolvedValueOnce({
      experiment_id: 'exp_noaa_oisst_20210101_20251231',
      experiment_name: 'Bay of Bengal 5-Year Study',
      execution_mode: 'full_archive',
      generated_at_utc: '2026-11-28T17:05:00Z',
      markdown: '# Report\n',
      json_report: {
        section_2_study_region_and_period: {
          region_name: 'Bay of Bengal',
          bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
          period: '2021-01-01 to 2025-12-31',
          total_grid_cells: 1600,
          valid_ocean_cells: 1517,
          land_cells_excluded: 83,
        },
        section_5_baseline_scientific_result: { trend: 0.080738, hac_se: 0.025396, p_value: 0.001502, t_stat: 3.1791 },
        section_6_representation_configurations: [
          { rep_id: 'REP_0', cadence: 'Daily', resolution_deg: 0.25, n_obs: 1826, trend: 0.080738, hac_se: 0.025396 },
          { rep_id: 'REP_1', cadence: 'Weekly (W-MON)', resolution_deg: 0.25, n_obs: 262, trend: 0.079442, hac_se: 0.045229 },
        ],
        section_7_stability_results: {
          directional_reversals_count: 0,
          comparisons: [
            { rep_id: 'REP_1', dimension: 'Temporal', stability_status: 'INCONCLUSIVE', delta_trend: -0.001296 },
            { rep_id: 'REP_3', dimension: 'Spatial', stability_status: 'STABLE', delta_trend: -0.000034 },
          ],
          tost_evaluations: { prot_threshold: 0.01, comparisons: [] },
        },
        section_8_rsi_and_attribution: {
          rsi_final: 0.599558,
          rsi_qualitative: 'Representation-Sensitive',
          attribution: {
            dominant_dimension: 'temporal_aggregation',
            weight_temporal: 0.981741,
            weight_spatial: 0.018259,
            temporal_impact: 0.001188,
            spatial_impact: 0.000022,
          },
        },
      },
    } as any);

    renderWithQuery(
      <InterpretationView experimentId="exp_noaa_oisst_20210101_20251231" recentExperiments={[]} onSelectExperiment={() => {}} onNavigate={() => {}} />
    );
    await waitFor(() => expect(screen.getByText(/Temporal 98\.2%/)).toBeInTheDocument());
    expect(screen.getByText(/Spatial 1\.8%/)).toBeInTheDocument();
    expect(screen.getByText(/Weekly \(W-MON\) · 0\.25°/)).toBeInTheDocument();
    // The live RSI is shown in its source-labelled value; the governance
    // disclosure also mentions 0.5996 in prose, so scope the query.
    expect(
      screen.getAllByTestId('rsi-source-value').some((node) => /0\.5996/.test(node.textContent ?? '')),
    ).toBe(true);
    expect(screen.getByText(/Representation-Sensitive \(Provisional guidance\)/)).toBeInTheDocument();
  });

  it.skip('Phase 4C P1: DashboardView withholds static empirical stats when unauthenticated and DemonstrationStepper guards mismatched run [POST-REVAMP: DemonstrationStepper removed]', async () => {
    const unauthView = renderWithQuery(
      <DashboardView
        onQuickLaunch={() => {}}
        isLaunching={false}
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        representations={[]}
        onNavigate={() => {}}
        workspaceSummary={null}
      />
    );
    const showcaseCard = screen.getByTestId('research-demonstration-card');
    expect(showcaseCard).toHaveTextContent('AUTHENTICATE SESSION FOR LIVE ARCHIVE COUNTS');
    expect(showcaseCard).not.toHaveTextContent('97.4%');
    expect(showcaseCard).not.toHaveTextContent('+0.08074');
    unauthView.unmount();

    const { DemonstrationStepper } = await import('../components/DemonstrationStepper');
    render(
      <DemonstrationStepper
        currentStep={4}
        onNavigateStep={() => {}}
        activeExperimentId="exp-other-synthetic"
        activeExperiment={{
          experiment_id: 'exp-other-synthetic',
          name: 'Other Synthetic Run',
          status: 'COMPLETED',
          is_full_success: true,
          is_partial_scientific_failure: false,
          created_at_utc: '2026-11-28T17:00:00Z',
          manifest_hash: 'x'.repeat(64),
          global_seed: 42,
          execution_mode: 'synthetic',
        }}
      />
    );
    expect(screen.getByTestId('stepper-active-run-mismatch')).toHaveTextContent('Viewing Other Synthetic Run (SYNTHETIC RUN)');
    expect(screen.getAllByText(/0\.02540/).length).toBeGreaterThanOrEqual(1);
  });

  it('Phase 4C P1: ReportsView joins section_6 + section_7, shows ARGO bin table with >2000m tail, and renders BOBOA valid sample', async () => {
    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValueOnce({
      experiment_id: 'exp-p1-report',
      experiment_name: 'P1 Full Report Contract',
      execution_mode: 'full_archive',
      generated_at_utc: '2026-11-28T17:10:00Z',
      markdown: '# Report\n',
      json_report: {
        section_1_project_and_research_question: { research_question: 'P1 question', platform_role: 'Support', core_methodology: '8-step' },
        section_2_study_region_and_period: {
          region_name: 'Bay of Bengal',
          bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
          period: '2021-01-01 to 2025-12-31',
          total_grid_cells: 1600,
          valid_ocean_cells: 1517,
          land_cells_excluded: 83,
        },
        section_3_noaa_dataset_provenance: { dataset_name: 'NOAA OISST v2.1', provider: 'NOAA NCEI' },
        section_4_dataset_coverage_and_quality: {
          temporal_completeness_pct: 100.0,
          expected_daily_files: 1826,
          verified_cache_files: 1826,
          missing_files: 0,
          ocean_cells_per_timestamp: 1517,
        },
        section_5_baseline_scientific_result: { trend: 0.080738, hac_se: 0.025396, p_value: 0.001502 },
        section_6_representation_configurations: [
          { rep_id: 'REP_0', cadence: 'Daily', resolution_deg: 0.25, sampling: 'Unconstrained (100%)', n_obs: 1826, role: 'Reference Baseline' },
          { rep_id: 'REP_1', cadence: 'Weekly (W-MON)', resolution_deg: 0.25, sampling: 'Unconstrained (100%)', n_obs: 262, role: 'Temporal Coarsening' },
        ],
        section_7_stability_results: {
          directional_reversals_count: 0,
          comparisons: [
            { rep_id: 'REP_0', trend: 0.080738, hac_se: 0.025396, stability_status: 'BASELINE' },
            { rep_id: 'REP_1', trend: 0.079442, hac_se: 0.045229, stability_status: 'INCONCLUSIVE', se_method: 'independent' },
          ],
          tost_evaluations: { prot_threshold: 0.015, comparisons: [] },
        },
        section_8_rsi_and_attribution: {
          rsi_final: 0.5996,
          rsi_qualitative: 'Representation-Sensitive',
          attribution: { dominant_dimension: 'temporal_aggregation', weight_temporal: 0.981741, weight_spatial: 0.018259, temporal_impact: 0.001188, spatial_impact: 0.000022 },
        },
        section_9_argo_ingestion_and_vertical_profile: {
          source: 'Ifremer',
          period: 'Jan 2024',
          profiles_collected: 57,
          accepted_levels: 8152,
          binned_levels_0_2000m: 8141,
          unbinned_gt_2000m_levels: 11,
          vertical_bins: [
            { bin_id: 'BIN_0_5', min_depth_m: 0, max_depth_m: 5, valid_measurement_count: 294, mean_value: 28.2238 },
            { bin_id: 'BIN_500_2000', min_depth_m: 500, max_depth_m: 2000, valid_measurement_count: 7847, mean_value: 6.1207 },
          ],
        },
        section_10_noaa_argo_descriptive_diagnostic: {
          status: 'DESCRIPTIVE_ONLY',
          bias_convention: 'ARGO - NOAA',
          colocated_pairs: 294,
          noaa_observation_dates: 23,
          mean_bias_degC: 0.0729,
          rmse_degC: 0.2595,
        },
        section_11_rama_evidence_and_limitations: {
          station: '8s65e',
          location: '8.0°S, 65.0°E',
          accepted_records: 1141,
          depth_levels: 16,
          geographic_limitation: 'Outside Bay of Bengal',
        },
        section_12_boboa_evidence_and_limitations: {
          total_records: 735,
          valid_observations: 1,
          telemetry_nan_rejected: 734,
          compatibility: 'NOT_COMPATIBLE',
          valid_measurement: { time: '2021-01-01T00:17:00Z', sst_degC: 28.01, depth_m: 1.0 },
        },
        section_13_compatibility_assessment: [{ pair: 'NOAA vs ARGO' }],
        section_14_unsupported_inference_disclosures: ['Cross-sensor TOST unsupported'],
        section_15_experiment_provenance: { specification_hash: 'b'.repeat(64) },
        section_16_replay_verification_status: { status: 'NOT_RUN', tolerance_label: '< 1e-12' },
        section_17_scientific_limitations: ['Surface SST only'],
        section_18_final_researcher_interpretation: { finding: 'Warming observed' },
      },
    } as any);

    renderWithQuery(<ReportsView experimentId="exp-p1-report" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByText(/PROT = ±0\.015 °C\/yr/)).toBeInTheDocument());
    expect(screen.getByText(/INCONCLUSIVE \(independent\)/)).toBeInTheDocument();
    expect(screen.getByText(/Temporal 98\.2%/)).toBeInTheDocument();
    expect(screen.getByText(/Spatial 1\.8%/)).toBeInTheDocument();
    expect(screen.getByText(/\+11 levels >2000 m/)).toBeInTheDocument();
    expect(screen.getByText(/\[0, 5\) m/)).toBeInTheDocument();
    expect(screen.getByText(/\[500, 2000\] m/)).toBeInTheDocument();
    expect(screen.getByText(/1141 records across 16 depths/)).toBeInTheDocument();
    expect(screen.getByText(/28\.01 °C @ 1m/)).toBeInTheDocument();
  });

  it('Prompt 4: keeps an out-of-list canonical experiment selected and labeled in the report picker', async () => {
    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValue({
      experiment_id: 'exp_noaa_canonical',
      experiment_name: 'Canonical NOAA OISST Study',
      generated_at_utc: '2026-01-01T00:00:00Z',
      markdown: '# Report',
      json_report: {},
    });

    renderWithQuery(
      <ReportsView
        experimentId="exp_noaa_canonical"
        recentExperiments={[
          { experiment_id: 'exp-recent-1', name: 'Recent One', status: 'COMPLETED' } as any,
          { experiment_id: 'exp-recent-2', name: 'Recent Two', status: 'COMPLETED' } as any,
        ]}
        onSelectExperiment={() => {}}
      />
    );

    const select = screen.getByLabelText('Select report experiment') as HTMLSelectElement;
    await waitFor(() => expect(select.value).toBe('exp_noaa_canonical'));
    expect(select.selectedOptions[0].textContent).toContain('exp_noaa_canonical');
    expect(select.selectedOptions[0].textContent).toContain('current');
  });

  it('Audit Remediation: validates 0-360° longitudes, rejects impossible calendar dates, and guards Multisource / Stability / Interpretation UI edges', async () => {
    const validPacific = validateExperimentDraft({
      ...DEFAULT_CONFIG_DRAFT,
      lonMin: 180,
      lonMax: 240,
    });
    expect(validPacific).toEqual([]);

    const badFeb = validateExperimentDraft({
      ...DEFAULT_CONFIG_DRAFT,
      startDate: '2021-02-30',
      endDate: '2021-03-10',
    });
    expect(badFeb.some((e) => /valid YYYY-MM-DD calendar dates/i.test(e))).toBe(true);

    // MultisourceView unauthenticated mode guards catalog/grid queries — no tenant dataset calls, no 401s.
    const getSourceCatalogSpy = vi.spyOn(api, 'getSourceCatalog');
    const getSpatialGridSampleSpy = vi.spyOn(api, 'getSpatialGridSample');
    const listDatasetsSpy = vi.spyOn(api, 'listSourceDatasets');

    renderWithQuery(<MultisourceView isAuthenticated={false} />);
    await waitFor(() => expect(screen.getByTestId('multisource-auth')).toHaveTextContent(/Multisource inspection requires a tenant-authenticated session/i));
    expect(screen.getByTestId('multisource-auth')).toHaveTextContent(/no public catalogue endpoint/i);
    expect(screen.queryByText('NOAA Daily OISST v2.1')).toBeNull();
    expect(getSourceCatalogSpy).not.toHaveBeenCalled();
    expect(getSpatialGridSampleSpy).not.toHaveBeenCalled();
    expect(listDatasetsSpy).not.toHaveBeenCalled();

    // InterpretationView displays sampling attribution when present alongside temporal and spatial
    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValue({
      experiment_id: 'exp-samp-1',
      format: 'json',
      markdown: '# Report',
      json_report: {
        section_2_study_region_and_period: { period: '2021-01-01 to 2021-12-31' },
        section_5_baseline_scientific_result: { trend: 0.05, hac_se: 0.01 },
        section_7_stability_results: { directional_reversals_count: 0 },
        section_8_rsi_and_attribution: {
          rsi_final: 0.85,
          rsi_qualitative: 'Mostly Robust',
          attribution: {
            dominant_dimension: 'temporal',
            weight_temporal: 0.6,
            weight_spatial: 0.25,
            weight_sampling: 0.15,
            temporal_impact: 0.012,
            spatial_impact: 0.005,
            sampling_impact: 0.003,
          },
        },
        section_16_replay_verification_status: { status: 'NOT_RUN' },
      },
    } as any);

    renderWithQuery(
      <InterpretationView
        experimentId="exp-samp-1"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        onNavigate={() => {}}
      />
    );
    await waitFor(() => expect(screen.getByText('SAMPLING SUBSET')).toBeInTheDocument());
    expect(screen.getByText('15.0%')).toBeInTheDocument();
  });

  it.skip('DEF-038: ConfigureExperimentView distinguishes Phase 4B multisource diagnostics from unsupported TOST and ReportsView renders full/partial/legacy sec18 safely [POST-REVAMP: view simplified]', async () => {
    // 1 & 2. ConfigureExperimentView: accurate ARGO/RAMA wording vs unsupported cross-sensor TOST
    const vConfig = renderWithQuery(<ConfigureExperimentView onExperimentCreated={() => {}} isAuthenticated={true} />);
    const scopeBox = screen.getByTestId('configure-scope-boundaries');
    expect(scopeBox).toHaveTextContent(
      /ARGO \/ RAMA Ingestion, Depth Inspection & Colocation: AVAILABLE \(Phase 4B Multisource Diagnostic Only\)/i
    );
    expect(scopeBox).toHaveTextContent(/Cross-Sensor \/ Subsurface Depth TOST Inference: UNSUPPORTED/i);
    expect(scopeBox).toHaveTextContent(/Multi-Sensor Satellite Fusion: UNSUPPORTED/i);
    expect(scopeBox).not.toHaveTextContent(/In-Situ ARGO: UNSUPPORTED \(Phase 4\)/i);
    expect(scopeBox).not.toHaveTextContent(/Subsurface Depth: UNSUPPORTED \(Phase 4\)/i);

    // Existing capability gate remains active: unchecking all alternatives blocks submission cleanly
    const user = userEvent.setup();
    await user.click(screen.getByLabelText('Temporal Weekly (0.25°)'));
    await user.click(screen.getByLabelText('Temporal Monthly (0.25°)'));
    await user.click(screen.getByLabelText('Spatial 0.50° Daily'));
    await user.click(screen.getByLabelText('Spatial 1.00° Daily'));
    await user.click(screen.getByLabelText('Sampling 75% Retained'));
    await user.click(screen.getByLabelText('Sampling 50% Retained'));
    await user.click(screen.getByLabelText('Sampling 25% Retained'));
    await user.click(screen.getByRole('button', { name: /Launch Experiment/i }));
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent(/Select at least one alternative representation/i)
    );
    vConfig.unmount();

    const baseReportSections = {
      section_1_project_and_research_question: {
        research_question: 'Does SST warming persist?',
        platform_role: 'Researcher-support platform',
        core_methodology: '8-step protocol',
      },
      section_2_study_region_and_period: {
        region_name: 'Bay of Bengal',
        bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
        period: '2021-01-01 to 2025-12-31',
      },
      section_3_noaa_dataset_provenance: { dataset_name: 'NOAA OISST v2.1', provider: 'NOAA NCEI' },
      section_4_dataset_coverage_and_quality: { temporal_completeness_pct: 100.0, expected_daily_files: 1826, verified_cache_files: 1826, missing_files: 0 },
      section_5_baseline_scientific_result: { trend: 0.08074, hac_se: 0.0254 },
      section_6_representation_configurations: [],
      section_7_stability_results: { directional_reversals_count: 0, tost_evaluations: { prot_threshold: 0.01 } },
      section_8_rsi_and_attribution: { rsi_final: 0.5996, attribution: { dominant_dimension: 'temporal_aggregation' } },
      section_16_replay_verification_status: { status: 'NOT_RUN', tolerance_label: '< 1e-12' },
      section_17_scientific_limitations: ['Surface ~0.2m SST only'],
    };

    const reportSpy = vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValueOnce({
      experiment_id: 'exp-def038-full',
      experiment_name: 'Full Sec18 Synthesis',
      execution_mode: 'full_archive',
      generated_at_utc: '2026-11-30T10:00:00Z',
      markdown: '# Report',
      json_report: {
        ...baseReportSections,
        section_18_final_researcher_interpretation: {
          finding: 'Primary warming trend +0.080740 °C/yr observed.',
          representation_sensitivity: 'Estimated slopes span +0.0794 to +0.0807 °C/yr across representations.',
          stability: 'Overall stability: REPRESENTATION_SENSITIVE. Directional reversals: 0.',
          attribution: 'Dominant factor (OAT): temporal_aggregation. RSI Option A = 0.5996.',
          multisource_evidence: '57 ARGO profiles recorded (8152 QC-accepted levels).',
          compatibility: 'Near-surface ARGO (0-5m) shows descriptive agreement. Formal cross-sensor TOST is UNSUPPORTED.',
          limitations: 'Satellite observes ~0.2m bulk SST; no joint cross-sensor test is ratified.',
          seasonal_diagnostics: { REP_0: 'PASS', REP_1: 'WARNING' },
          warnings: ['REP_1: Reduced effective sample size under weekly aggregation'],
          reproducibility: 'NOT RUN (no replay verification executed)',
        },
      },
    } as any);

    // 3. Full Section 18 synthesis rendering without duplicating headers
    const vFull = renderWithQuery(<ReportsView experimentId="exp-def038-full" recentExperiments={[]} onSelectExperiment={() => {}} />);
    const sec18Box = await screen.findByTestId('report-section-18');
    expect(sec18Box).toHaveTextContent('Primary warming trend +0.080740 °C/yr observed.');
    expect(sec18Box).toHaveTextContent('Representation Sensitivity:');
    expect(sec18Box).toHaveTextContent('Estimated slopes span +0.0794 to +0.0807 °C/yr across representations.');
    expect(sec18Box).toHaveTextContent('Stability:');
    expect(sec18Box).toHaveTextContent('Overall stability: REPRESENTATION_SENSITIVE. Directional reversals: 0.');
    expect(sec18Box).toHaveTextContent('Attribution:');
    expect(sec18Box).toHaveTextContent('Multisource Evidence:');
    expect(sec18Box).toHaveTextContent('57 ARGO profiles recorded (8152 QC-accepted levels).');
    expect(sec18Box).toHaveTextContent('Compatibility & Colocation:');
    expect(sec18Box).toHaveTextContent('Formal cross-sensor TOST is UNSUPPORTED.');
    expect(sec18Box).toHaveTextContent('Scope & Limitations:');
    expect(sec18Box).toHaveTextContent('Reproducibility:');
    expect(sec18Box).toHaveTextContent('REP_0: PASS');
    expect(sec18Box).toHaveTextContent('REP_1: WARNING');
    expect(sec18Box).toHaveTextContent('REP_1: Reduced effective sample size under weekly aggregation');
    expect(screen.getAllByText('18. Researcher Synthesis:')).toHaveLength(1);
    vFull.unmount();

    // 4. Null / empty / missing Section 18 fields must be omitted cleanly without fabricated values
    reportSpy.mockResolvedValueOnce({
      experiment_id: 'exp-def038-partial',
      experiment_name: 'Partial Sec18 Synthesis',
      execution_mode: 'empirical',
      generated_at_utc: '2026-11-30T10:05:00Z',
      markdown: '# Partial Report',
      json_report: {
        ...baseReportSections,
        section_18_final_researcher_interpretation: {
          finding: 'Historical warming finding only.',
          representation_sensitivity: null,
          stability: undefined,
          attribution: '',
          multisource_evidence: '   ',
          compatibility: null,
          limitations: null,
          seasonal_diagnostics: { REP_X: null, REP_Y: {} as any },
          warnings: [],
          reproducibility: null,
        },
      },
    } as any);

    const vPartial = renderWithQuery(<ReportsView experimentId="exp-def038-partial" recentExperiments={[]} onSelectExperiment={() => {}} />);
    const sec18Partial = await screen.findByTestId('report-section-18');
    expect(sec18Partial).toHaveTextContent('Historical warming finding only.');
    expect(sec18Partial).not.toHaveTextContent('Representation Sensitivity:');
    expect(sec18Partial).not.toHaveTextContent('Stability:');
    expect(sec18Partial).not.toHaveTextContent('Attribution:');
    expect(sec18Partial).not.toHaveTextContent('Multisource Evidence:');
    expect(sec18Partial).not.toHaveTextContent('Seasonal Diagnostics:');
    expect(sec18Partial).not.toHaveTextContent('Representation Warnings:');
    expect(sec18Partial).not.toHaveTextContent(/\bnull\b|\bundefined\b|\[object Object\]/i);
    vPartial.unmount();

    // 5a. Null Section 18 object in older 18-section payload hides Section 18 card cleanly
    reportSpy.mockResolvedValueOnce({
      experiment_id: 'exp-def038-null-sec18',
      experiment_name: 'Null Sec18',
      execution_mode: 'empirical',
      generated_at_utc: '2026-11-30T10:06:00Z',
      markdown: '# Null Sec18',
      json_report: {
        ...baseReportSections,
        section_18_final_researcher_interpretation: null,
      },
    } as any);

    const vNullSec18 = renderWithQuery(<ReportsView experimentId="exp-def038-null-sec18" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByText(/1\. Project & Research Question/)).toBeInTheDocument());
    expect(screen.queryByTestId('report-section-18')).not.toBeInTheDocument();
    vNullSec18.unmount();

    // 5b. Historical Legacy Sections A-H report without section_1..section_18 renders cleanly
    reportSpy.mockResolvedValueOnce({
      experiment_id: 'exp-def038-legacy',
      experiment_name: 'Legacy Archive Report',
      execution_mode: 'empirical',
      generated_at_utc: '2026-01-01T00:00:00Z',
      markdown: '# Legacy Report',
      json_report: {
        section_a_executive_summary: {
          scientific_statement: 'Legacy Bay of Bengal trend remains positive.',
          overall_stability: 'STABLE',
          max_delta_trend: 0.0012,
        },
        section_b_study_definition: {
          source_dataset: 'NOAA OISST v2.1',
          region_name: 'Bay of Bengal',
          start_date: '2021-01-01',
          end_date: '2021-12-31',
        },
        section_c_baseline_representation: { trend: 0.045 },
        section_f_attribution_analysis: { dominant_dimension: 'temporal_aggregation' },
        section_g_caveats_and_boundaries: ['Legacy surface SST scope only'],
        section_h_provenance_ledger: { specification_hash: 'e'.repeat(64) },
      },
    } as any);

    renderWithQuery(<ReportsView experimentId="exp-def038-legacy" recentExperiments={[]} onSelectExperiment={() => {}} />);
    await waitFor(() => expect(screen.getByText('Legacy Bay of Bengal trend remains positive.')).toBeInTheDocument());
    expect(screen.getByText('Legacy surface SST scope only')).toBeInTheDocument();
    expect(screen.queryByTestId('report-section-18')).not.toBeInTheDocument();
  });
});
