import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ResearchWorkbenchView } from '../views/ResearchWorkbenchView';
import { EvaluationPlatformView } from '../views/EvaluationPlatformView';
import { api } from '../api/client';

describe('Implementation 05 Frontend Workbench & Evaluation Views', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('ResearchWorkbenchView exposes dataset info, accepts/rejects representations, displays NOT_ASSESSED stability & replay tier', async () => {
    vi.spyOn(api, 'getDatasetInfo').mockResolvedValue({
      dataset_id: 'noaa_oisst_v21_bob',
      dataset_name: 'NOAA Daily Optimum Interpolation SST (OISST) v2.1',
      product_type: 'AVHRR-only Daily',
      version: 'v02r01',
      provider: 'NOAA NCEI',
      study_domain: 'Bay of Bengal',
      observation_level_note: 'Depth/cross-sensor TOST unsupported for gridded satellite surface OISST.',
      temporal_range: { start_date: '2021-01-01', end_date: '2025-12-31' },
      bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
      spatial_resolution: 0.25,
      variables: [],
      effective_ocean_area_km2: 1152651,
      total_grid_cells: 1600,
      admitted_ocean_cells: 1517,
      excluded_land_cells: 83,
      mask_source: 'NOAA lsmask',
      area_weighting_method: 'Spherical',
    });

    vi.spyOn(api, 'listEvidenceConfigurations').mockResolvedValue([
      {
        config_id: 'cfg_wb_base',
        version: 1,
        name: 'BoB Baseline',
        role: 'baseline',
        parent_baseline_id: null,
        config_hash: 'h1',
        latest_validation_outcome: 'VALID',
        is_executable: true,
        config: {
          name: 'BoB Baseline',
          representation: {
            spatial: {
              grid_resolution_deg: 0.25,
              bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
            },
            temporal: { aggregation: 'daily' },
            depth: { depth_scope: 'satellite_surface', vertical_layers: ['SURFACE_0_2M'] },
            sampling: { sampling_density: 1.0 },
          },
        },
      },
      {
        config_id: 'cfg_wb_alt',
        version: 1,
        name: 'BoB Coarsened 0.50',
        role: 'alternative',
        parent_baseline_id: 'cfg_wb_base',
        config_hash: 'h2',
        latest_validation_outcome: 'VALID',
        is_executable: true,
        config: {
          name: 'BoB Coarsened 0.50',
          representation: {
            spatial: {
              grid_resolution_deg: 0.5,
              bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
            },
            temporal: { aggregation: 'daily' },
            depth: { depth_scope: 'satellite_surface', vertical_layers: ['SURFACE_0_2M'] },
            sampling: { sampling_density: 1.0 },
          },
        },
      },
    ]);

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
    });

    const invRecord = {
      investigation_id: 'inv_wb_001',
      name: 'Workbench E2E Study',
      research_question: 'Does warming persist?',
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
      baseline_finding: { finding_id: 'bf_wb' },
      runs: [
        {
          run_id: 'r1',
          investigation_id: 'inv_wb_001',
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
        {
          run_id: 'r2',
          investigation_id: 'inv_wb_001',
          rep_id: 'REP_ALT_1',
          role: 'alternative' as const,
          config_id: 'cfg_wb_alt',
          config_version: 1,
          config_hash: 'a1234567890abcdef',
          changed_dimensions: ['spatial'],
          transformation_id: 'tx_123',
          outcome_status: 'SUCCESS',
          stability_status: 'STABLE',
          effect_estimate: 0.041,
          delta_trend: 0.001,
          uncertainty_se: 0.004,
          paired_se: 0.002,
          tost_p_value: 0.0001,
          sample_size: 731,
          attempt_count: 1,
          duration_ms: 60,
          worker_id: 'oceanx-inv_0',
          warnings: [],
          started_at_utc: '2026-11-30T00:00:01Z',
        },
      ],
      overall_stability: 'STABLE',
      rsi_score: 0.9,
      execution_metadata_comparison: [],
      is_synthetic: false,
      global_seed: 42,
      created_at_utc: '2026-11-30T00:00:00Z',
    };

    vi.spyOn(api, 'listControlledInvestigations').mockResolvedValue([invRecord]);
    vi.spyOn(api, 'getControlledInvestigation').mockResolvedValue(invRecord);
    vi.spyOn(api, 'getControlledInvestigationStabilityProfile').mockResolvedValue({
      investigation_id: 'inv_wb_001',
      research_question: 'Does warming persist?',
      overall_finding_status: 'STABLE',
      overall_status_explanation: 'All 1 valid comparison(s) passed TOST practical equivalence.',
      dimension_ratings: { 'Spatial Scale': 'HIGH', 'Depth Representation': 'NOT_ASSESSED' },
      dimension_profiles: {
        spatial_scale: {
          dimension: 'spatial_scale',
          display_label: 'Spatial Scale',
          rating: 'HIGH',
          tested_count: 1,
          valid_count: 1,
          stable_count: 1,
          unstable_count: 0,
          reversal_count: 0,
          inconclusive_count: 0,
          unsupported_count: 0,
          failed_or_ineligible_count: 0,
          spatial_support_qualifications: [],
          notes: 'Equivalent',
        },
        depth: {
          dimension: 'depth',
          display_label: 'Depth Representation',
          rating: 'NOT_ASSESSED',
          tested_count: 0,
          valid_count: 0,
          stable_count: 0,
          unstable_count: 0,
          reversal_count: 0,
          inconclusive_count: 0,
          unsupported_count: 0,
          failed_or_ineligible_count: 0,
          spatial_support_qualifications: [],
          notes: 'Not tested',
        },
      },
      interaction_detected: false,
      tested_configurations_count: 1,
      valid_comparisons_count: 1,
      failed_or_ineligible_count: 0,
      inconclusive_count: 0,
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
        overall_statement: 'No instability observed across tested representations.',
        causal_caveat: 'Associated non-causal sensitivity only.',
      },
      rsi_result: { rsi_final: 0.9 },
      warnings: ['1 comparison(s) could not independently confirm identical geographic support.'],
      scope_limitations: ['OISST surface only'],
      rendered_summary: 'Spatial Stability: HIGH\nDepth Stability: NOT_ASSESSED',
    });
    const replayListSpy = vi.spyOn(api, 'listControlledInvestigationReplays').mockResolvedValue([
      {
        replay_id: 'creplay_wb_1',
        investigation_id: 'inv_wb_001',
        replay_verified: true,
        replay_tier: 'EXACT_REPLAY',
        baseline_parity_verified: true,
        run_parity_verified: true,
        classification_parity_verified: true,
        lineage_hash_verified: true,
        max_abs_diff: 0.0,
        details: {
          runs: {
            cfg_wb_alt: {
              effect_diff: 0.0,
              delta_trend_diff: 0.0,
              outcome_match: true,
              stability_match: true,
              lineage_hash_match: true,
            },
          },
        },
        verified_at_utc: '2026-11-30T00:05:00Z',
      },
    ]);
    const reportSpy = vi.spyOn(api, 'getControlledInvestigationReport').mockResolvedValue({
      investigation_id: 'inv_wb_001',
      evidence_origin: 'REAL_NOAA_OISST_EMPIRICAL',
      is_synthetic: false,
      report: {},
      markdown: '# OceanX Scientific Stability Report — Workbench E2E Study\n## 11. Provenance, Lineage & Replay Verification',
    });
    const generateSpy = vi.spyOn(api, 'generateRepresentations').mockResolvedValue({
      baseline_config_id: 'cfg_wb_base',
      generated_count: 2,
      accepted_count: 1,
      rejected_count: 1,
      truncated_by_budget: false,
      max_generated_budget: 12,
      total_estimated_workload: {},
      accepted: [{ config: { config_id: 'cfg_wb_alt', name: '0.50d Daily' }, changed_dimensions: ['spatial'] }],
      rejected: [{ validation: { overall_outcome: 'INVALID', primary_reason: 'Upsampling rejected' } }],
      relationships: {},
    });
    vi.spyOn(api, 'replayControlledInvestigation').mockResolvedValue({
      replay_id: 'creplay_wb_1',
      investigation_id: 'inv_wb_001',
      replay_verified: true,
      replay_tier: 'EXACT_REPLAY',
      baseline_parity_verified: true,
      run_parity_verified: true,
      classification_parity_verified: true,
      lineage_hash_verified: true,
      max_abs_diff: 0.0,
      details: {
        runs: {
          cfg_wb_alt: {
            effect_diff: 0.0,
            delta_trend_diff: 0.0,
            outcome_match: true,
            stability_match: true,
            lineage_hash_match: true,
          },
        },
      },
      verified_at_utc: '2026-11-30T00:05:00Z',
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <ResearchWorkbenchView isAuthenticated={true} />
      </QueryClientProvider>
    );

    expect(await screen.findByText(/REAL NOAA OISST v2\.1 EMPIRICAL/i)).toBeInTheDocument();
    expect(await screen.findByTestId('workbench-stability-profile')).toBeInTheDocument();
    expect(screen.getByText('NOT_ASSESSED')).toBeInTheDocument();
    expect(screen.getByTestId('workbench-status-interpretation')).toHaveTextContent(
      'All 1 valid comparison(s) passed TOST practical equivalence.'
    );
    expect(screen.getByTestId('workbench-status-interpretation')).toHaveTextContent(
      'not a stability verdict'
    );
    expect(screen.queryByText('DECISIVE / INCONC')).not.toBeInTheDocument();
    expect(screen.getByTitle('Reference run; not a stability verdict')).toBeInTheDocument();
    expect(screen.getByTestId('calibration-status-banner')).toHaveTextContent('CALIBRATION_NOT_ACCEPTED');

    // Prompt 2: baseline, alternative representation changes, and comparison accounting are visible.
    const investigationSummary = await screen.findByTestId('workbench-investigation-summary');
    expect(within(investigationSummary).getByTestId('summary-alternatives-tested')).toHaveTextContent(
      'Alternatives tested'
    );
    expect(investigationSummary).toHaveTextContent('Baseline reference excluded');
    expect(investigationSummary).toHaveTextContent('INCONCLUSIVE does not mean STABLE');

    const baselineSection = screen.getByTestId('workbench-baseline-summary');
    expect(baselineSection).toHaveTextContent('BoB Baseline');
    expect(baselineSection).toHaveTextContent('0.25°');
    expect(baselineSection).toHaveTextContent('BASELINE REFERENCE');
    expect(baselineSection).toHaveTextContent('excluded from alternative counts');

    const alternativeSection = screen.getByTestId('workbench-alternative-comparisons');
    expect(alternativeSection).toHaveTextContent('Alternative Representations (1)');
    const alternativeCard = screen.getByTestId('workbench-alternative-REP_ALT_1');
    expect(alternativeCard).toHaveTextContent('BoB Coarsened 0.50');
    expect(alternativeCard).toHaveTextContent('Spatial representation');
    expect(alternativeCard).toHaveTextContent('0.25° · 5–15° lat, 80–90° lon');
    expect(alternativeCard).toHaveTextContent('0.5° · 5–15° lat, 80–90° lon');
    expect(alternativeCard).toHaveTextContent('STABLE');

    const depthCapability = screen.getByTestId('representation-capability-depth_regime');
    expect(depthCapability).toHaveTextContent('PARTIALLY SUPPORTED');
    expect(depthCapability).toHaveTextContent(/Surface-only OISST cannot validate subsurface regimes/i);
    expect(screen.getByTestId('representation-capability-source_composition')).toHaveTextContent(
      'SCHEMA ONLY'
    );

    // Each ticked season is one alternative. The backend contract
    // (GenerationProtocolRequest.seasonal_selections: List[List[int|str]])
    // rejects a flat ["JJAS"] with HTTP 422, so the request must be nested.
    fireEvent.click(screen.getByRole('checkbox', { name: 'JJAS' }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'DJF' }));

    // Generate & validate shows both accepted and rejected
    fireEvent.click(screen.getByRole('button', { name: /Generate & Validate/i }));
    expect(await screen.findByText(/Upsampling rejected/i)).toBeInTheDocument();
    expect(generateSpy).toHaveBeenCalledTimes(1);
    expect(generateSpy.mock.calls[0][0].protocol.seasonal_selections).toEqual([['JJAS'], ['DJF']]);

    // Verify Evidence Inspector drawer opens on Inspect click
    const inspectBtns = screen.getAllByRole('button', { name: /Inspect/i });
    fireEvent.click(inspectBtns[1]);
    expect(await screen.findByTestId('evidence-inspector-panel')).toBeInTheDocument();
    expect(screen.getByTestId('evidence-inspector-panel')).toHaveTextContent('tx_123');

    // Replay displays EXACT_REPLAY tier, persists replay history, and refreshes Section 11 report
    fireEvent.click(screen.getByRole('button', { name: /Verify Deterministic Replay/i }));
    const replayBanner = await screen.findByTestId('replay-tier-banner');
    expect(replayBanner.textContent).toContain('EXACT_REPLAY');

    const historyPanel = await screen.findByTestId('workbench-replay-history');
    expect(historyPanel).toHaveTextContent('Persisted Replay Verification History (1)');
    expect(historyPanel).toHaveTextContent('EXACT_REPLAY');
    expect(historyPanel).toHaveTextContent('creplay_wb_1');
    expect(historyPanel).toHaveTextContent('cfg_wb_alt');
    expect(screen.getByTestId('replay-scope-note')).toHaveTextContent(
      'not a reproducibility claim'
    );
    expect(screen.getByTestId('replay-tier-banner')).toHaveTextContent(
      'not a newly executed investigation'
    );
    expect(replayListSpy).toHaveBeenCalledWith('inv_wb_001');
    expect(reportSpy).toHaveBeenCalledWith('inv_wb_001');

    expect(screen.getByTestId('report-traceability-summary')).toHaveTextContent(
      'JSON export contains'
    );
    expect(screen.getByTestId('report-traceability-summary')).toHaveTextContent(
      'CSV export contains'
    );
    expect(await screen.findByText(/# OceanX Scientific Stability Report/i)).toBeInTheDocument();
    expect(screen.getByTestId('report-preview')).toHaveTextContent('## 11');

    // S2-1: changing the URL-backed investigation identity clears every scoped
    // analysis artifact while preserving the separate draft form fields.
    expect(screen.getByTestId('generation-summary')).toBeInTheDocument();
    expect(screen.getByTestId('replay-tier-banner')).toBeInTheDocument();
    expect(screen.getByTestId('evidence-inspector-panel')).toBeInTheDocument();
    expect(
      screen.getByText(/Selected Executable Alternatives \(pending launch\):/)
    ).toHaveTextContent('1');

    rerender(
      <QueryClientProvider client={qc}>
        <ResearchWorkbenchView isAuthenticated={true} investigationId="inv_wb_002" />
      </QueryClientProvider>
    );

    await waitFor(() => expect(screen.queryByTestId('generation-summary')).not.toBeInTheDocument());
    expect(screen.queryByTestId('replay-tier-banner')).not.toBeInTheDocument();
    expect(screen.queryByTestId('evidence-inspector-panel')).not.toBeInTheDocument();
    expect(
      screen.getByText(/Selected Executable Alternatives \(pending launch\):/)
    ).toHaveTextContent('0');
    expect(screen.getByDisplayValue('Bay of Bengal Multidimensional Warming Study')).toBeInTheDocument();
  });

  it('EvaluationPlatformView separates synthetic benchmarks from real empirical telemetry', async () => {
    vi.spyOn(api, 'getPlatformEvaluationSummary').mockResolvedValue({
      synthetic_benchmark: {
        n_scenarios: 6,
        stability_classification_accuracy: 1.0,
        instability_detection_sensitivity: 1.0,
        false_stable_rate: 0.0,
        false_instability_rate: 0.0,
        attribution_precision: 1.0,
        attribution_recall: 1.0,
        interaction_detection_rate: 1.0,
        scenarios: [
          {
            scenario_id: 'S1_KNOWN_STABLE',
            description: 'Stable',
            expected_status: 'STABLE',
            observed_status: 'STABLE',
            passed: true,
          },
        ],
      },
      real_data_summary: {
        total_empirical_investigations: 2,
        completed_count: 2,
        partial_failure_count: 0,
        failed_count: 0,
        cancelled_count: 0,
        mean_duration_seconds: 1.9,
        synthetic_investigations_count: 1,
      },
      workflow_comparison: [
        {
          capability: 'Repeated Analysis',
          conventional_single_run: 'Single scale only',
          oceanx_platform: 'AnalysisProcedureLock enforced',
        },
      ],
      evidence_separation_note:
        'Synthetic ground-truth benchmarks must never be presented as empirical real-ocean accuracy.',
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <EvaluationPlatformView />
      </QueryClientProvider>
    );

    expect(await screen.findByTestId('evaluation-separation-banner')).toHaveTextContent(
      /never be presented as empirical real-ocean accuracy/i
    );
    expect(screen.getByText(/SYNTHETIC GROUND TRUTH/i)).toBeInTheDocument();
    expect(screen.getByText(/EMPIRICAL ARCHIVE/i)).toBeInTheDocument();
    expect(screen.getByText(/AnalysisProcedureLock enforced/i)).toBeInTheDocument();
  });

  it('skips protected queries when unauthenticated on workbench and evaluation views', () => {
    vi.spyOn(api, 'getDatasetInfo').mockResolvedValue({
      dataset_name: 'NOAA OISST v2.1 AVHRR-Only Daily SST (Bay of Bengal)',
      spatial_resolution: 0.25,
      effective_ocean_area_km2: 1152651.66,
      admitted_ocean_cells: 1517,
      observation_level_note: 'Surface bulk SST (~0.2m)',
    } as never);
    const listCfgSpy = vi.spyOn(api, 'listEvidenceConfigurations');
    const listInvSpy = vi.spyOn(api, 'listControlledInvestigations');
    const evalSpy = vi.spyOn(api, 'getPlatformEvaluationSummary');

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ResearchWorkbenchView isAuthenticated={false} />
        <EvaluationPlatformView isAuthenticated={false} />
      </QueryClientProvider>
    );

    expect(screen.getByText(/Session authentication is required to register configurations/i)).toBeInTheDocument();
    expect(screen.getByText(/Session authentication is required to query evaluation metrics/i)).toBeInTheDocument();
    expect(listCfgSpy).not.toHaveBeenCalled();
    expect(listInvSpy).not.toHaveBeenCalled();
    expect(evalSpy).not.toHaveBeenCalled();
  });
});
