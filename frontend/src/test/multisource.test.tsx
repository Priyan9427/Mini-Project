import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MultisourceView } from '../views/MultisourceView';
import { api } from '../api/client';

vi.mock('../components/PlotlyChart', () => ({
  PlotlyChart: ({ data }: { data: unknown[] }) => (
    <div data-testid="mock-plotly-chart" data-trace-count={Array.isArray(data) ? data.length : 0} />
  ),
}));

describe('MultisourceView Phase 4B', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders source catalog, geographic overlay, vertical profile, and compatibility limits cleanly', async () => {
    vi.spyOn(api, 'getSourceCatalog').mockResolvedValue({
      sources: [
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
      ],
    });

    vi.spyOn(api, 'listSourceDatasets').mockResolvedValue({
      datasets: [
        {
          source_dataset_id: 'noaa_oisst_v21_bob',
          source_system: 'noaa_oisst',
          dataset_label: 'NOAA OISST v2.1 Baseline',
          observation_geometry: 'gridded_2d',
          depth_range: { min_depth_m: 0.2, max_depth_m: 0.2, depth_scope: 'satellite_surface', depth_derivation_method: 'bulk' },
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
          source_dataset_id: 'argo_abc123',
          source_system: 'argo',
          dataset_label: 'ARGO Bay of Bengal Jan 2024',
          observation_geometry: 'lagrangian_profile',
          depth_range: { min_depth_m: 3.0, max_depth_m: 1900.0, depth_scope: 'depth_resolved', depth_derivation_method: 'saunders_fofonoff_1976' },
          qc_accounting: {
            total_raw_measurements: 500,
            accepted_measurements: 480,
            rejected_qc_measurements: 20,
            valid_fraction: 0.96,
            adjusted_measurement_count: 450,
            raw_fallback_measurement_count: 30,
          },
          profile_count: 5,
          platform_or_station_count: 5,
          vertical_bins: [
            {
              bin_id: 'BIN_0_5',
              label: 'Near-Surface (0-5 m)',
              min_depth_m: 0,
              max_depth_m: 5,
              measurement_count: 10,
              valid_measurement_count: 10,
              unique_profiles_or_stations: 5,
              mean_value: 28.4,
              min_value: 28.1,
              max_value: 28.8,
              std_value: 0.2,
              units: 'degree_Celsius',
              has_missing_gap: false,
            },
          ],
          warnings: [],
        },
      ],
    });

    vi.spyOn(api, 'getSpatialGridSample').mockResolvedValue({
      lats: [5.125, 10.125],
      lons: [80.125, 85.125],
      ocean_mask: [[1, 1], [1, 1]],
      sst_available: true,
      sample_sst: [[28.1, 28.2], [27.9, 28.0]],
      sample_file: 'oisst_bob_20240101.nc',
      sample_date: '2024-01-01',
      sample_sha256: 'abc',
      sst_unavailable_reason: null,
      lat_bounds: [5, 15],
      lon_bounds: [80, 90],
    });

    vi.spyOn(api, 'evaluateSourceCompatibility').mockResolvedValue({
      evaluation_id: 'compat_123',
      report: {
        baseline_dataset_id: 'noaa_oisst_v21_bob',
        comparison_dataset_id: 'argo_abc123',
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
        colocated_pairs: 5,
        status: 'DESCRIPTIVE_ONLY',
        mean_diff_insitu_minus_noaa_degC: 0.14,
        rmse_degC: 0.22,
        near_surface_cutoff_m: 5.0,
      },
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MultisourceView isAuthenticated={true} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/NOAA Daily OISST v2.1/)).toBeTruthy();
      expect(screen.getByText(/ARGO Profiling Floats/)).toBeTruthy();
      expect(screen.getByText(/OVERALL COMPATIBILITY: COMPATIBLE_WITH_LIMITATIONS/)).toBeTruthy();
      expect(screen.getByText(/CROSS-SENSOR STATISTICAL INFERENCE: UNSUPPORTED/)).toBeTruthy();
      expect(screen.getByText(/0.14 °C/)).toBeTruthy();
    });

    const depthDisclosure = screen.getByTestId('multisource-depth-disclosure');
    expect(depthDisclosure).toHaveTextContent('Descriptive inspection only');
    expect(depthDisclosure).toHaveTextContent('Depth regime is PARTIALLY_IMPLEMENTED');
    expect(depthDisclosure).toHaveTextContent('surface OISST');
    expect(depthDisclosure).toHaveTextContent('cannot establish subsurface representation robustness');

    const argoNote = screen.getByTestId('multisource-argo-foundation-sst-note');
    expect(argoNote).toHaveTextContent(
      'ARGO 0–5 m temperature is not identical to OISST foundation SST'
    );
    expect(argoNote).toHaveTextContent('not sensor equivalence or fusion');
  });
});

describe('DemonstrationStepper Phase 4C', () => {
  it('renders 13 workflow stages and navigates forward and backward', async () => {
    const { DemonstrationStepper } = await import('../components/DemonstrationStepper');
    const { DEMONSTRATION_STAGES } = await import('../components/demonstrationStages');
    expect(DEMONSTRATION_STAGES).toHaveLength(13);

    const onNavigateStep = vi.fn();

    const { rerender } = render(
      <DemonstrationStepper
        currentStep={1}
        onNavigateStep={onNavigateStep}
        activeExperimentId="exp_noaa_oisst_20210101_20251231"
      />
    );

    expect(screen.getByText(/STEP 1 OF 13/)).toBeTruthy();
    expect(screen.getAllByText(/Project Framing & Research Question/).length).toBeGreaterThanOrEqual(1);

    const nextBtn = screen.getByTitle('Next Step');
    nextBtn.click();
    expect(onNavigateStep).toHaveBeenCalledTimes(1);
    expect(onNavigateStep).toHaveBeenCalledWith(2);

    rerender(
      <DemonstrationStepper
        currentStep={12}
        onNavigateStep={onNavigateStep}
        activeExperimentId="exp_noaa_oisst_20210101_20251231"
      />
    );

    expect(screen.getByText(/STEP 12 OF 13/)).toBeTruthy();
    expect(screen.getAllByText(/In-Depth Researcher Interpretation/).length).toBeGreaterThanOrEqual(1);
  });

  it('renders nothing when currentStep is null (workspace surface)', async () => {
    const { DemonstrationStepper } = await import('../components/DemonstrationStepper');
    const { container } = render(
      <DemonstrationStepper
        currentStep={null}
        onNavigateStep={() => {}}
        activeExperimentId={null}
      />
    );
    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByText(/STEP \d+ OF 13/)).toBeNull();
  });
});

describe('InterpretationView Phase 4C', () => {
  it('renders cards A through H synthesizing scientific findings and disclosures', async () => {
    const { InterpretationView } = await import('../views/InterpretationView');
    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValue({
      experiment_id: 'exp_noaa_oisst_20210101_20251231',
      experiment_name: 'Standard Bay of Bengal Pilot (NOAA Observational 5-Year)',
      execution_mode: 'empirical',
      generated_at_utc: '2026-11-28T10:00:00Z',
      markdown: '# Full Scientific Report\n',
      json_report: {
        section_1_project_and_research_question: {
          research_question: 'Does the warming finding remain stable across representations?',
        },
        section_2_study_region_and_period: {
          region_name: 'Bay of Bengal',
          period: '2021-01-01 to 2025-12-31',
        },
        section_5_baseline_scientific_result: {
          trend: 0.080738,
          hac_se: 0.025396,
          p_value: 0.001502,
          t_stat: 3.1791,
        },
        section_6_representation_configurations: [
          { rep_id: 'REP_0', cadence: 'Daily', resolution_deg: 0.25, n_obs: 1826, trend: 0.080738, hac_se: 0.025396 },
          { rep_id: 'REP_1', cadence: 'Weekly (W-MON)', resolution_deg: 0.25, n_obs: 262, trend: 0.079442, hac_se: 0.045229 },
        ],
        section_7_stability_results: {
          directional_reversals_count: 0,
          tost_evaluations: { prot_threshold: 0.01, comparisons: [] },
        },
        section_8_rsi_and_attribution: {
          rsi_final: 0.5996,
          rsi_qualitative: 'Representation-Sensitive',
          attribution: {
            dominant_dimension: 'temporal_aggregation',
            weight_temporal: 0.981741,
            weight_spatial: 0.018259,
            temporal_impact: 0.001188,
            spatial_impact: 0.000022,
          },
        },
        section_9_argo_ingestion_and_vertical_profile: {
          active_floats: 18,
          profiles_collected: 57,
          accepted_levels: 8152,
          vertical_bins: [{ label: '0-5m' }, { label: '5-20m' }, { label: '20-50m' }, { label: '50-100m' }, { label: '100-200m' }, { label: '200-500m' }, { label: '500-2000m' }],
        },
        section_10_noaa_argo_descriptive_diagnostic: {
          status: 'DESCRIPTIVE_ONLY',
          bias_convention: 'ARGO - NOAA',
          colocated_pairs: 294,
          noaa_observation_dates: 23,
          mean_bias_degC: 0.0729,
          rmse_degC: 0.2595,
          min_diff_degC: -1.028,
          max_diff_degC: 1.11,
        },
        section_11_rama_evidence_and_limitations: {
          location: '8°S, 65°E (Tropical Indian Ocean)',
          accepted_records: 1141,
          depth_levels: 16,
          geographic_limitation: 'Explicitly documented as outside the Bay of Bengal domain (8°S, 65°E).',
        },
        section_12_boboa_evidence_and_limitations: {
          period: '2021-01-01 to 2021-04-04',
          valid_observations: 1,
          telemetry_nan_rejected: 734,
        },
        section_16_replay_verification_status: {
          status: 'FAILED',
          raw_replay_status: 'NUMERICAL_MISMATCH',
          replay_id: 'rep_interp_fail',
          executed_at_utc: '2026-11-28T15:00:00Z',
          manifest_canonical_hash_match: true,
          numerical_discrepancy: 3.717272e-5,
          tolerance_label: '< 1e-12',
          failure_details: '[REP_1] Trend difference 3.72e-05 exceeded 1e-12',
          status_summary: 'FAILED (NUMERICAL_MISMATCH) recorded in persisted ledger.',
        },
      },
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <InterpretationView
          experimentId="exp_noaa_oisst_20210101_20251231"
          recentExperiments={[
            {
              experiment_id: 'exp_noaa_oisst_20210101_20251231',
              name: 'Standard Bay of Bengal Pilot (NOAA Observational 5-Year)',
              execution_mode: 'empirical',
              status: 'COMPLETED',
              is_full_success: true,
              is_partial_scientific_failure: false,
              created_at_utc: '2026-11-28T00:00:00Z',
              manifest_hash: 'sha-mock-123',
              global_seed: 42,
            },
          ]}
          onSelectExperiment={vi.fn()}
          onNavigate={vi.fn()}
        />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/Observational Scientific Finding Formulation/)).toBeTruthy();
      expect(screen.getByText(/Representation Sensitivity Across Alternative Representations/)).toBeTruthy();
      expect(screen.getByText(/Stability Assessment \(TOST Equivalence & Boundary Conditions\)/)).toBeTruthy();
      expect(screen.getByText(/Multidimensional Attribution & Representation Sensitivity Index/)).toBeTruthy();
      expect(screen.getByText(/Empirical Multisource Evidence/)).toBeTruthy();
      expect(screen.getByText(/Compatibility Assessment & Descriptive Colocation Diagnostic/)).toBeTruthy();
      expect(screen.getByText(/UNSUPPORTED INFERENCE DISCLOSURE/)).toBeTruthy();
      expect(screen.getByText(/Independent Reproducibility & Provenance Replay/)).toBeTruthy();
      expect(screen.getAllByText(/\+0.08074 °C\/yr/).length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/294 pairs/)).toBeTruthy();
      expect(screen.getByText(/MEAN BIAS \(ARGO - NOAA\)/)).toBeTruthy();
      expect(screen.getByText(/16 depths/)).toBeTruthy();
      expect(screen.getByTestId('interpretation-replay-card')).toHaveTextContent('FAILED');
      expect(screen.getByTestId('interpretation-replay-card')).toHaveTextContent('rep_interp_fail');
      expect(screen.getByTestId('interpretation-replay-card')).toHaveTextContent('3.717e-5');
      expect(screen.queryByText(/VERIFIED_EXACT/)).toBeNull();
      expect(screen.queryByText(/0\.0000000000000000/)).toBeNull();
    });
  });

  it('renders NOT_RUN replay status and unavailable colocation metrics without fabricated fallbacks', async () => {
    const { InterpretationView } = await import('../views/InterpretationView');
    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValue({
      experiment_id: 'exp_unverified',
      experiment_name: 'Unverified Run',
      execution_mode: 'empirical',
      generated_at_utc: '2026-11-28T16:00:00Z',
      markdown: '# Report\n',
      json_report: {
        section_10_noaa_argo_descriptive_diagnostic: {
          status: 'UNAVAILABLE',
          bias_convention: 'ARGO - NOAA',
          colocated_pairs: 0,
          noaa_observation_dates: 0,
          mean_bias_degC: null,
          rmse_degC: null,
        },
        section_16_replay_verification_status: {
          status: 'NOT_RUN',
          replay_id: null,
          executed_at_utc: null,
          manifest_canonical_hash_match: null,
          numerical_discrepancy: null,
          tolerance_label: '< 1e-12',
          status_summary: 'NOT RUN — No persisted replay_verifications record exists.',
        },
      },
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <InterpretationView
          experimentId="exp_unverified"
          recentExperiments={[]}
          onSelectExperiment={vi.fn()}
          onNavigate={vi.fn()}
        />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId('interpretation-replay-card')).toHaveTextContent('NOT_RUN');
      expect(screen.getByTestId('interpretation-replay-card')).toHaveTextContent('Not verified');
      expect(screen.getAllByText('Unavailable').length).toBeGreaterThanOrEqual(3);
      expect(screen.queryByText(/VERIFIED_EXACT/)).toBeNull();
      expect(screen.queryByText(/0\.0729/)).toBeNull();
    });
  });
});
