import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ResearchWorkbenchView } from '../views/ResearchWorkbenchView';
import { api } from '../api/client';
import {
  clearAuthCredentials,
  getAuthCredentials,
  setAuthCredentials,
} from '../api/authSession';
import { getQueryScope } from '../api/queryScope';

/**
 * Phase 2 — Workbench investigation identity isolation.
 *
 * A replay that is still in flight when the user switches investigations must
 * never be attributed to the newly selected investigation. Returning to the
 * origin investigation may show its own completed result again.
 */

function makeInvestigation(id: string, name: string) {
  return {
    investigation_id: id,
    name,
    research_question: `Does warming persist for ${name}?`,
    tenant_id: 'default_tenant',
    status: 'COMPLETED',
    execution_mode: 'parallel' as const,
    baseline_config_id: 'cfg_wb_base',
    alternative_config_ids: ['cfg_wb_alt'],
    schedule_policy: {
      execution_mode: 'parallel' as const,
      max_workers: 2,
      max_retries: 1,
      max_runs: 24,
      max_cell_timesteps: 50000000,
      continue_on_error: true,
    },
    progress: {
      total_runs: 2,
      completed_runs: 2,
      succeeded_runs: 1,
      inconclusive_runs: 0,
      failed_runs: 0,
      unsupported_runs: 0,
      insufficient_obs_runs: 0,
      invalid_config_runs: 0,
      cancelled_runs: 0,
      pending_runs: 0,
      total_duration_ms: 120,
    },
    analysis_lock: {
      analysis_method: 'harmonic_regression_hac_mbb',
      model_specification: 'model_a',
      uncertainty_method: 'method_a_pmbb_auto',
      comparison_method: 'schuirmann_tost_pmbb',
      analysis_version: 'HarmonicRegression v2.1.0',
      lock_sha256: 'lock999',
    },
    baseline_finding: { finding_id: `bf_${id}` },
    runs: [
      {
        run_id: `${id}-r1`,
        investigation_id: id,
        rep_id: 'REP_0',
        role: 'baseline' as const,
        config_id: 'cfg_wb_base',
        config_version: 1,
        config_hash: 'h1234567890abcdef',
        changed_dimensions: [],
        outcome_status: 'SUCCESS',
        stability_status: 'BASELINE_REFERENCE',
        effect_estimate: 0.04,
        delta_trend: 0.0,
        uncertainty_se: 0.004,
        sample_size: 731,
        attempt_count: 1,
        duration_ms: 60,
        worker_id: 'MainThread',
        warnings: [],
        started_at_utc: '2026-11-30T00:00:00Z',
      },
    ],
    overall_stability: 'INCONCLUSIVE',
    rsi_score: 0.9,
    execution_metadata_comparison: [],
    is_synthetic: false,
    global_seed: 42,
    created_at_utc: '2026-11-30T00:00:00Z',
  };
}

const invA = makeInvestigation('inv_alpha', 'Investigation Alpha');
const invB = makeInvestigation('inv_beta', 'Investigation Beta');

const replayResultA = {
  replay_id: 'creplay_delayed_alpha',
  investigation_id: 'inv_alpha',
  replay_verified: true,
  replay_tier: 'EXACT_REPLAY' as const,
  baseline_parity_verified: true,
  run_parity_verified: true,
  classification_parity_verified: true,
  lineage_hash_verified: true,
  max_abs_diff: 0.0,
  details: { runs: {} },
  verified_at_utc: '2026-11-30T00:05:00Z',
};

function stabilityProfileFor(id: string) {
  return {
    investigation_id: id,
    research_question: 'Does warming persist?',
    overall_finding_status: 'INCONCLUSIVE',
    overall_status_explanation: 'Insufficient comparable representations for a verdict.',
    dimension_ratings: { 'Spatial Scale': 'INCONCLUSIVE' },
    dimension_profiles: {
      spatial_scale: {
        dimension: 'spatial_scale',
        display_label: 'Spatial Scale',
        rating: 'INCONCLUSIVE',
        tested_count: 1,
        valid_count: 1,
        stable_count: 0,
        unstable_count: 0,
        reversal_count: 0,
        inconclusive_count: 1,
        unsupported_count: 0,
        failed_or_ineligible_count: 0,
        spatial_support_qualifications: [],
        notes: 'Inconclusive',
      },
    },
    interaction_detected: false,
    tested_configurations_count: 1,
    valid_comparisons_count: 1,
    failed_or_ineligible_count: 0,
    inconclusive_count: 1,
    unsupported_count: 0,
    reversals_count: 0,
    supporting_comparisons: [],
    effect_differences: [],
    attribution: {
      attribution_mode: 'none_observed',
      primary_associated_dimensions: [],
      dimension_evidence: {},
      interaction_attributions: [],
      unattributed_rep_ids: [],
      overall_statement: 'No attribution beyond inconclusive evidence.',
      causal_caveat: 'Associated non-causal sensitivity only.',
    },
    rsi_result: { rsi_final: 0.9 },
    warnings: [],
    scope_limitations: ['OISST surface only'],
    rendered_summary: 'Spatial Stability: INCONCLUSIVE',
  };
}

function renderWorkbench() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <ResearchWorkbenchView isAuthenticated={true} />
    </QueryClientProvider>
  );
}

describe('Phase 2 Workbench identity isolation', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    clearAuthCredentials();

    vi.spyOn(api, 'getDatasetInfo').mockResolvedValue({
      dataset_id: 'noaa_oisst_v21_bob',
      dataset_name: 'NOAA Daily Optimum Interpolation SST (OISST) v2.1',
      product_type: 'AVHRR-only Daily',
      version: 'v02r01',
      provider: 'NOAA NCEI',
      study_domain: 'Bay of Bengal',
      observation_level_note: 'Surface bulk SST',
      temporal_range: { start_date: '2021-01-01', end_date: '2025-12-31' },
      bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
      spatial_resolution: 0.25,
      variables: [],
      effective_ocean_area_km2: 1152651.66,
      total_grid_cells: 1600,
      admitted_ocean_cells: 1517,
      excluded_land_cells: 83,
      mask_source: 'NOAA lsmask',
      area_weighting_method: 'Spherical quadrangle',
    } as never);
    vi.spyOn(api, 'listEvidenceConfigurations').mockResolvedValue([] as never);
    vi.spyOn(api, 'getRepresentationCapabilities').mockResolvedValue({
      baseline: { temporal_resolution: 'daily', spatial_resolution: 0.25 },
      canonical_dimensions: {
        spatial_resolution: 'IMPLEMENTED_AND_EXECUTABLE',
        temporal_resolution: 'IMPLEMENTED_AND_EXECUTABLE',
        sampling_density: 'IMPLEMENTED_AND_EXECUTABLE',
        temporal_window: 'IMPLEMENTED_AND_EXECUTABLE',
        spatial_subdomain: 'IMPLEMENTED_AND_EXECUTABLE',
        depth_regime: 'PARTIALLY_IMPLEMENTED',
        source_composition: 'SCHEMA_ONLY',
      },
      dimensions: {
        spatial_resolution: {
          status: 'SUPPORTED',
          execution_capability: 'IMPLEMENTED_AND_EXECUTABLE',
          baseline: 0.25,
          alternatives: [0.5, 1.0],
          notes: 'Exact spherical area-weighted coarsening.',
        },
        temporal_resolution: {
          status: 'SUPPORTED',
          execution_capability: 'IMPLEMENTED_AND_EXECUTABLE',
          baseline: 'daily',
          alternatives: ['weekly', 'monthly'],
          notes: 'Selectable weekly and monthly aggregations.',
        },
        depth_regime: {
          status: 'PARTIALLY_IMPLEMENTED',
          execution_capability: 'PARTIALLY_IMPLEMENTED',
          notes: 'Genuine ARGO/RAMA descriptive depth slicing executes.',
          limitations: 'Surface-only OISST cannot validate subsurface regimes.',
        },
      },
      multisource_capabilities: {
        argo_ingestion: 'SUPPORTED',
        cross_sensor_tost_inference: 'UNSUPPORTED',
      },
    } as never);
    vi.spyOn(api, 'listControlledInvestigations').mockResolvedValue([invA, invB] as never);
    vi.spyOn(api, 'getControlledInvestigation').mockImplementation(async (id: string) => {
      return (id === 'inv_beta' ? invB : invA) as never;
    });
    vi.spyOn(api, 'getControlledInvestigationStabilityProfile').mockImplementation(
      async (id: string) => stabilityProfileFor(id) as never
    );
    vi.spyOn(api, 'getControlledInvestigationReport').mockImplementation(
      async (id: string) =>
        ({
          investigation_id: id,
          evidence_origin: 'REAL_NOAA_OISST_EMPIRICAL',
          is_synthetic: false,
          report: {},
          markdown: `# Report ${id}`,
        }) as never
    );
    vi.spyOn(api, 'listControlledInvestigationReplays').mockResolvedValue([] as never);
  });

  afterEach(() => {
    clearAuthCredentials();
  });

  it('never attributes an in-flight replay to a newly selected investigation, and restores it for its origin', async () => {
    let resolveReplay: ((value: unknown) => void) | undefined;
    const replaySpy = vi.spyOn(api, 'replayControlledInvestigation').mockImplementation(
      (id: string) => {
        if (id === 'inv_alpha') {
          return new Promise((resolve) => {
            resolveReplay = resolve;
          }) as never;
        }
        return Promise.resolve(replayResultA) as never;
      }
    );

    renderWorkbench();

    // Default selection is the first listed investigation (Alpha).
    await waitFor(() =>
      expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_alpha')
    );

    const replayButton = await screen.findByRole('button', {
      name: /Verify Deterministic Replay/i,
    });
    await waitFor(() => expect(replayButton).toBeEnabled());
    fireEvent.click(
      screen.getByRole('button', { name: /Verify Deterministic Replay/i })
    );
    await waitFor(() => expect(replaySpy).toHaveBeenCalledWith('inv_alpha'));
    expect(await screen.findByText('Replaying...')).toBeInTheDocument();

    // Switch to Beta while Alpha's replay is still in flight.
    fireEvent.change(screen.getByLabelText('Select investigation in workbench'), {
      target: { value: 'inv_beta' },
    });
    await waitFor(() =>
      expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_beta')
    );
    expect(screen.queryByTestId('replay-tier-banner')).not.toBeInTheDocument();
    expect(screen.queryByText('Replaying...')).not.toBeInTheDocument();
    expect(
      await screen.findByRole('button', { name: /Verify Deterministic Replay/i })
    ).toBeInTheDocument();

    // Alpha's replay completes late, while Beta is the selected investigation.
    await act(async () => {
      resolveReplay?.(replayResultA);
    });

    // It must remain invisible under Beta: no cross-investigation attribution.
    expect(screen.queryByTestId('replay-tier-banner')).not.toBeInTheDocument();
    expect(screen.queryByText(/creplay_delayed_alpha/)).not.toBeInTheDocument();
    expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_beta');

    // Switching back to Alpha reveals its own retained result.
    fireEvent.change(screen.getByLabelText('Select investigation in workbench'), {
      target: { value: 'inv_alpha' },
    });
    await waitFor(() =>
      expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_alpha')
    );
    await waitFor(() =>
      expect(screen.getByTestId('replay-tier-banner')).toHaveTextContent(
        'replay_id=creplay_delayed_alpha'
      )
    );

    // And leaving again hides it without discarding the record.
    fireEvent.change(screen.getByLabelText('Select investigation in workbench'), {
      target: { value: 'inv_beta' },
    });
    await waitFor(() =>
      expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_beta')
    );
    expect(screen.queryByTestId('replay-tier-banner')).not.toBeInTheDocument();
  });

  it('keeps an in-flight export result attached to the investigation that started it', async () => {
    let resolveExport: ((value: string) => void) | undefined;
    const exportSpy = vi.spyOn(api, 'exportControlledInvestigation').mockImplementation((id: string) => {
      if (id === 'inv_alpha') {
        return new Promise<string>((resolve) => {
          resolveExport = resolve;
        }) as never;
      }
      return Promise.resolve('beta-export.json') as never;
    });

    renderWorkbench();

    await waitFor(() =>
      expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_alpha')
    );

    const exportButton = await screen.findByRole('button', { name: /Export JSON/i });
    await waitFor(() => expect(exportButton).toBeEnabled());
    fireEvent.click(exportButton);
    await waitFor(() =>
      expect(exportSpy).toHaveBeenCalledWith('inv_alpha', 'json')
    );
    expect(await screen.findByText('Exporting…')).toBeInTheDocument();

    // Switch to Beta while Alpha's export is still in flight.
    fireEvent.change(screen.getByLabelText('Select investigation in workbench'), {
      target: { value: 'inv_beta' },
    });
    await waitFor(() =>
      expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_beta')
    );
    expect(screen.queryByText('Exporting…')).not.toBeInTheDocument();
    expect(screen.queryByText(/Downloaded alpha-export\.json/)).not.toBeInTheDocument();

    // Alpha's export finishes late; it must not surface under Beta.
    await act(async () => {
      resolveExport?.('alpha-export.json');
    });
    expect(screen.queryByText(/Downloaded alpha-export\.json/)).not.toBeInTheDocument();
    expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_beta');

    // Returning to Alpha reveals its own completed export notice.
    fireEvent.change(screen.getByLabelText('Select investigation in workbench'), {
      target: { value: 'inv_alpha' },
    });
    await waitFor(() =>
      expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_alpha')
    );
    expect(await screen.findByText(/Downloaded alpha-export\.json/)).toBeInTheDocument();
  });

  it('clears local analysis, replay and export evidence when the authentication context changes', async () => {
    setAuthCredentials('key-alpha', 'tenant_alpha');
    const detailSpy = vi.mocked(api.getControlledInvestigation);

    renderWorkbench();

    await waitFor(() =>
      expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_alpha')
    );
    expect(getQueryScope()).toContain('tenant_alpha');

    // Open investigation-specific evidence, then produce a replay result.
    const inspectButton = (await screen.findAllByRole('button', { name: /^Inspect$/ }))[0];
    fireEvent.click(inspectButton);
    expect(await screen.findByTestId('evidence-inspector-panel')).toBeInTheDocument();

    const replaySpy = vi
      .spyOn(api, 'replayControlledInvestigation')
      .mockResolvedValue(replayResultA as never);
    fireEvent.click(await screen.findByRole('button', { name: /Verify Deterministic Replay/i }));
    await waitFor(() => expect(replaySpy).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByTestId('replay-tier-banner')).toBeInTheDocument());

    const callsBeforeSwitch = detailSpy.mock.calls.length;

    // The investigation id does not change, but the authenticated session does.
    await act(async () => {
      setAuthCredentials('key-beta', 'tenant_beta');
    });

    await waitFor(() => {
      expect(screen.queryByTestId('evidence-inspector-panel')).not.toBeInTheDocument();
      expect(screen.queryByTestId('replay-tier-banner')).not.toBeInTheDocument();
    });
    expect(getAuthCredentials()?.tenantId).toBe('tenant_beta');
    expect(getQueryScope()).toContain('tenant_beta');

    // The same investigation is re-fetched under the new session partition.
    await waitFor(() =>
      expect(detailSpy.mock.calls.length).toBeGreaterThan(callsBeforeSwitch)
    );
    await waitFor(() =>
      expect(screen.getByTestId('workbench-active-investigation')).toHaveTextContent('inv_alpha')
    );
    // Local evidence from the previous session stays gone.
    expect(screen.queryByTestId('evidence-inspector-panel')).not.toBeInTheDocument();
    expect(screen.queryByTestId('replay-tier-banner')).not.toBeInTheDocument();
  });
});
