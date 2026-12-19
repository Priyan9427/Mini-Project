import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import {
  ControlledInvestigationSchema,
  GenerationProtocolSummarySchema,
  MultidimensionalStabilityProfileSchema,
  api,
  type ControlledInvestigation,
  type RegisteredEvidenceConfig,
} from '../api/client';
import {
  AlternativeComparisonPanel,
  BaselineSummary,
  GenerationSummaryPanel,
  InvestigationSummary,
} from '../components/InvestigationOverview';
import { RepresentationCapabilityGuide } from '../components/RepresentationCapabilityGuide';
import { ResearchWorkbenchView } from '../views/ResearchWorkbenchView';
import {
  buildAlternativeRows,
  buildDimensionChange,
  dimensionValue,
  readBaselineSummary,
} from '../utils/investigationPresentation';

const BASE_SPEC = {
  name: 'Baseline 0.25 daily',
  representation: {
    spatial: {
      grid_resolution_deg: 0.25,
      bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
    },
    temporal: { aggregation: 'daily', seasonal_selections: [] },
    depth: { depth_scope: 'satellite_surface', vertical_layers: ['SURFACE_0_2M'] },
    sampling: { sampling_density: 1.0 },
  },
};

const COARSE_SPEC = {
  name: 'Coarsened 0.50 daily',
  representation: {
    spatial: {
      grid_resolution_deg: 0.5,
      bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
    },
    temporal: { aggregation: 'daily', seasonal_selections: [] },
    depth: { depth_scope: 'satellite_surface', vertical_layers: ['SURFACE_0_2M'] },
    sampling: { sampling_density: 1.0 },
  },
};

const MONTHLY_SPEC = {
  name: 'Monthly cadence',
  representation: {
    spatial: {
      grid_resolution_deg: 0.25,
      bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
    },
    temporal: { aggregation: 'monthly', seasonal_selections: [] },
    depth: { depth_scope: 'satellite_surface', vertical_layers: ['SURFACE_0_2M'] },
    sampling: { sampling_density: 1.0 },
  },
};

function makeConfig(overrides: Partial<RegisteredEvidenceConfig> & {
  config_id: string;
  name: string;
  role: string;
}): RegisteredEvidenceConfig {
  return {
    version: 1,
    parent_baseline_id: null,
    config_hash: `hash_${overrides.config_id}`,
    latest_validation_outcome: 'VALID',
    is_executable: true,
    ...overrides,
  };
}

const CONFIGS: RegisteredEvidenceConfig[] = [
  makeConfig({ config_id: 'cfg_base', name: 'Baseline 0.25 daily', role: 'baseline', config: BASE_SPEC }),
  makeConfig({ config_id: 'cfg_alt_stable', name: 'Coarsened 0.50 daily', role: 'alternative', config: COARSE_SPEC }),
  makeConfig({ config_id: 'cfg_alt_inconclusive', name: 'Monthly cadence', role: 'alternative', config: MONTHLY_SPEC }),
  makeConfig({ config_id: 'cfg_alt_unsupported', name: 'Depth-resolved', role: 'alternative', config: BASE_SPEC }),
  makeConfig({ config_id: 'cfg_alt_failed', name: 'Subsampled 50%', role: 'alternative', config: BASE_SPEC }),
  makeConfig({
    config_id: 'cfg_alt_rejected',
    name: 'Upsampled 0.10',
    role: 'alternative',
    latest_validation_outcome: 'INVALID',
    is_executable: false,
    config: BASE_SPEC,
  }),
];

function makeRun(overrides: {
  rep_id: string;
  role: 'baseline' | 'alternative';
  config_id: string;
  changed_dimensions?: string[];
  outcome_status?: string;
  stability_status?: string | null;
  effect_estimate?: number | null;
  delta_trend?: number | null;
  error_message?: string | null;
}) {
  return {
    run_id: `run_${overrides.rep_id}`,
    investigation_id: 'inv_test',
    rep_id: overrides.rep_id,
    role: overrides.role,
    config_id: overrides.config_id,
    config_version: 1,
    config_hash: `hash_${overrides.config_id}`,
    changed_dimensions: overrides.changed_dimensions ?? [],
    outcome_status: overrides.outcome_status ?? 'SUCCESS',
    stability_status: overrides.stability_status ?? null,
    effect_estimate: overrides.effect_estimate ?? null,
    delta_trend: overrides.delta_trend ?? null,
    error_message: overrides.error_message ?? null,
    attempt_count: 1,
    duration_ms: 10,
    worker_id: 'worker',
    warnings: [],
    started_at_utc: '2026-01-01T00:00:00Z',
  };
}

const RUNS = [
  makeRun({
    rep_id: 'REP_0',
    role: 'baseline',
    config_id: 'cfg_base',
    outcome_status: 'SUCCESS',
    stability_status: 'BASELINE_REFERENCE',
    effect_estimate: -0.0245,
  }),
  makeRun({
    rep_id: 'REP_ALT_1',
    role: 'alternative',
    config_id: 'cfg_alt_stable',
    changed_dimensions: ['spatial_resolution'],
    stability_status: 'STABLE',
    effect_estimate: 0.0102,
    delta_trend: 0.0012,
  }),
  makeRun({
    rep_id: 'REP_ALT_2',
    role: 'alternative',
    config_id: 'cfg_alt_inconclusive',
    changed_dimensions: ['temporal_resolution'],
    outcome_status: 'STATISTICAL_INCONCLUSIVE',
    stability_status: 'INCONCLUSIVE',
    effect_estimate: -0.0201,
    delta_trend: 0.0044,
  }),
  makeRun({
    rep_id: 'REP_ALT_3',
    role: 'alternative',
    config_id: 'cfg_alt_unsupported',
    changed_dimensions: ['depth_regime'],
    outcome_status: 'UNSUPPORTED_ANALYSIS',
    error_message: 'Cross-depth TOST is unsupported for surface-only OISST.',
  }),
  makeRun({
    rep_id: 'REP_ALT_4',
    role: 'alternative',
    config_id: 'cfg_alt_failed',
    changed_dimensions: ['sampling_density'],
    outcome_status: 'ANALYSIS_FAILURE',
    error_message: 'Analysis worker failed.',
  }),
  makeRun({
    rep_id: 'REP_ALT_5',
    role: 'alternative',
    config_id: 'cfg_alt_rejected',
    changed_dimensions: ['spatial_resolution'],
    outcome_status: 'INVALID_CONFIGURATION',
    error_message: 'Upsampling rejected by validation gate.',
  }),
];

function makeInvestigation(overrides: Record<string, unknown> = {}): ControlledInvestigation {
  return ControlledInvestigationSchema.parse({
    investigation_id: 'inv_test',
    name: 'Presentation Test Study',
    research_question: 'Does the trend persist across representations?',
    tenant_id: 'default_tenant',
    status: 'COMPLETED',
    execution_mode: 'sequential',
    baseline_config_id: 'cfg_base',
    alternative_config_ids: [
      'cfg_alt_stable',
      'cfg_alt_inconclusive',
      'cfg_alt_unsupported',
      'cfg_alt_failed',
      'cfg_alt_rejected',
    ],
    schedule_policy: {
      execution_mode: 'sequential',
      max_workers: 1,
      max_retries: 0,
      max_runs: 24,
      max_cell_timesteps: 50000000,
      continue_on_error: true,
    },
    progress: {
      total_runs: 6,
      completed_runs: 6,
      succeeded_runs: 1,
      inconclusive_runs: 1,
      failed_runs: 2,
      unsupported_runs: 1,
      insufficient_obs_runs: 0,
      invalid_config_runs: 1,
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
      lock_sha256: 'lock123',
    },
    baseline_finding: {
      finding_id: 'bf_test',
      finding_direction: 'cooling',
      effect_estimate: { effective_trend_degC_per_yr: -0.024502045667847586 },
      uncertainty_information: {
        bootstrap_ci_95_lower: -0.43769919916847183,
        bootstrap_ci_95_upper: 0.4045185464277233,
      },
      sample_size: { n_timesteps: 730, valid_cell_observations: 1107410 },
      temporal_and_spatial_coverage: {
        start_date: '2021-01-01',
        end_date: '2022-12-31',
        bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
      },
      dataset_identifiers: {
        provider: 'NOAA High-Resolution Daily OISST v2.1 AVHRR-only',
        date_range: { start_date: '2021-01-01', end_date: '2022-12-31' },
      },
    },
    runs: RUNS,
    overall_stability: 'INCONCLUSIVE',
    rsi_score: 0.5918686947695138,
    execution_metadata_comparison: [],
    is_synthetic: false,
    global_seed: 42,
    created_at_utc: '2026-01-01T00:00:00Z',
    ...overrides,
  });
}

const COMPARISONS = [
  {
    comparison_id: 'REP_0_vs_REP_ALT_1',
    rep_id: 'REP_ALT_1',
    eligibility: 'ELIGIBLE',
    is_valid_comparison: true,
    conclusion_category: 'STABLE',
    spatial_support_relationship: 'SAME_SUPPORT',
    summary: 'Equivalent trend under coarsened spatial support.',
    tost_equivalent: true,
    paired_ci_95: [-0.001, 0.002],
    sample_size_alternative: 730,
  },
  {
    comparison_id: 'REP_0_vs_REP_ALT_2',
    rep_id: 'REP_ALT_2',
    eligibility: 'ELIGIBLE',
    is_valid_comparison: true,
    conclusion_category: 'INCONCLUSIVE',
    spatial_support_relationship: 'SAME_SUPPORT',
    summary: 'Monthly cadence could not resolve the trend difference.',
    tost_equivalent: false,
    paired_ci_95: [-0.004, 0.009],
    sample_size_alternative: 24,
  },
  {
    comparison_id: 'REP_0_vs_REP_ALT_3',
    rep_id: 'REP_ALT_3',
    eligibility: 'INELIGIBLE',
    is_valid_comparison: false,
    conclusion_category: 'UNSUPPORTED',
    ineligibility_reason: 'Cross-depth TOST unsupported.',
  },
];

function makeProfile(overrides: Record<string, unknown> = {}) {
  return MultidimensionalStabilityProfileSchema.parse({
    investigation_id: 'inv_test',
    research_question: 'Does the trend persist across representations?',
    overall_finding_status: 'INCONCLUSIVE',
    overall_status_explanation:
      '1 of 3 persisted comparisons was inconclusive; inconclusive is not stable.',
    dimension_ratings: {
      spatial_resolution: 'HIGH',
      temporal_resolution: 'INCONCLUSIVE',
      depth_regime: 'UNSUPPORTED',
      sampling_density: 'UNAVAILABLE',
    },
    dimension_profiles: {},
    interaction_detected: false,
    tested_configurations_count: 5,
    valid_comparisons_count: 3,
    failed_or_ineligible_count: 1,
    inconclusive_count: 1,
    unsupported_count: 1,
    reversals_count: 0,
    supporting_comparisons: COMPARISONS,
    effect_differences: [],
    attribution: {
      attribution_mode: 'none_observed',
      primary_associated_dimensions: [],
      dimension_evidence: {},
      interaction_attributions: [],
      unattributed_rep_ids: [],
      overall_statement: 'No causal instability attribution is supported.',
      causal_caveat: 'Associated non-causal sensitivity only.',
    },
    rsi_result: null,
    warnings: [],
    scope_limitations: [],
    rendered_summary: 'Overall Finding Status: INCONCLUSIVE',
    ...overrides,
  });
}

function renderWithClient(node: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{node}</QueryClientProvider>);
}

describe('Prompt 2 investigation presentation', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('reads real config values and never invents missing representation settings', () => {
    const investigation = makeInvestigation();

    expect(dimensionValue(BASE_SPEC, 'spatial_resolution')).toBe('0.25°');
    expect(dimensionValue(BASE_SPEC, 'temporal_resolution')).toBe('daily');
    expect(dimensionValue(BASE_SPEC, 'sampling_density')).toBe('100%');
    expect(dimensionValue(BASE_SPEC, 'depth_regime')).toBe('SURFACE_0_2M');
    expect(dimensionValue(null, 'spatial_resolution')).toBeNull();

    const change = buildDimensionChange('spatial_resolution', BASE_SPEC, COARSE_SPEC);
    expect(change.label).toBe('Spatial resolution');
    expect(change.before).toBe('0.25°');
    expect(change.after).toBe('0.5°');

    const missingChange = buildDimensionChange('spatial_resolution', null, null);
    expect(missingChange.before).toBe('Not available');
    expect(missingChange.after).toBe('Not available');

    const baseline = readBaselineSummary(investigation, CONFIGS);
    expect(baseline.configName).toBe('Baseline 0.25 daily');
    expect(baseline.spatialResolution).toBe('0.25°');
    expect(baseline.temporalAggregation).toBe('daily');
    expect(baseline.provider).toContain('NOAA');
    expect(baseline.period).toBe('2021-01-01 → 2022-12-31');
    expect(baseline.effect).toBeCloseTo(-0.024502, 6);
    expect(baseline.ci95).toContain('-0.4377');
    expect(baseline.sampleSize).toBe(730);
    expect(baseline.executionStatus).toBe('SUCCESS');
    expect(baseline.scientificStatus).toBe('BASELINE_REFERENCE');

    const rows = buildAlternativeRows(investigation, CONFIGS, COMPARISONS);
    const rejected = rows.find((row) => row.run.rep_id === 'REP_ALT_5');
    expect(rejected?.gateStatus).toBe('REJECTED');
    expect(rejected?.isEvidence).toBe(false);
  });

  it('renders baseline, alternatives, and comparison accounting with distinct scientific states', () => {
    const investigation = makeInvestigation();
    const profile = makeProfile();

    render(
      <div>
        <BaselineSummary investigation={investigation} registeredConfigs={CONFIGS} />
        <AlternativeComparisonPanel
          investigation={investigation}
          registeredConfigs={CONFIGS}
          stabilityProfile={profile}
        />
      </div>
    );

    const baseline = screen.getByTestId('workbench-baseline-summary');
    expect(baseline).toHaveTextContent('Baseline 0.25 daily');
    expect(baseline).toHaveTextContent('0.25°');
    expect(baseline).toHaveTextContent('daily');
    expect(baseline).toHaveTextContent('NOAA');
    expect(baseline).toHaveTextContent('cooling');
    expect(baseline).toHaveTextContent('-0.0245 °C/yr');
    expect(baseline).toHaveTextContent('BASELINE REFERENCE');
    expect(baseline).toHaveTextContent('excluded from alternative counts');
    expect(baseline.querySelector('.grid')).toHaveClass('md:grid-cols-3');

    const alternatives = screen.getByTestId('workbench-alternative-comparisons');
    expect(alternatives).toHaveTextContent('Alternative Representations (5)');
    expect(alternatives).toHaveTextContent('SUCCESS 1');
    expect(alternatives).toHaveTextContent('INCONCLUSIVE 1');
    expect(alternatives).toHaveTextContent('FAILED 2');
    expect(alternatives).toHaveTextContent('UNSUPPORTED 1');
    expect(alternatives.querySelector('.grid')).toHaveClass('xl:grid-cols-2');

    const stable = screen.getByTestId('workbench-alternative-REP_ALT_1');
    expect(stable).toHaveTextContent('Spatial resolution');
    expect(stable).toHaveTextContent('0.25°');
    expect(stable).toHaveTextContent('0.5°');
    expect(stable).toHaveTextContent('STABLE');
    expect(stable).toHaveTextContent('Equivalent trend under coarsened spatial support.');
    expect(stable).toHaveTextContent('TOST equivalent: yes');
    expect(stable).toHaveTextContent('Paired 95% CI: [-0.0010, +0.0020]');

    const inconclusive = screen.getByTestId('workbench-alternative-REP_ALT_2');
    expect(inconclusive).toHaveTextContent('INCONCLUSIVE');
    expect(inconclusive).toHaveTextContent('Inconclusive results are not evidence of stability.');

    const unsupported = screen.getByTestId('workbench-alternative-REP_ALT_3');
    expect(unsupported).toHaveTextContent('UNSUPPORTED ANALYSIS');
    expect(unsupported).toHaveTextContent(
      'Unsupported configurations are not evidence of stability or instability.'
    );
    expect(unsupported).toHaveTextContent('Cross-depth TOST is unsupported for surface-only OISST.');

    const failed = screen.getByTestId('workbench-alternative-REP_ALT_4');
    expect(failed).toHaveTextContent('ANALYSIS FAILURE');
    expect(failed).toHaveTextContent('Failed execution is not a scientific conclusion.');
    expect(failed).toHaveTextContent('No persisted comparison record');

    const rejected = screen.getByTestId('workbench-alternative-REP_ALT_5');
    expect(rejected).toHaveTextContent('REJECTED');
    expect(rejected).toHaveTextContent('Upsampling rejected by validation gate.');
    expect(rejected).toHaveTextContent('not counted as stability evidence');
  });

  it('separates execution counts from scientific counts and generation-gate rejects', () => {
    const investigation = makeInvestigation();
    const profile = makeProfile();
    const generation = GenerationProtocolSummarySchema.parse({
      baseline_config_id: 'cfg_base',
      generated_count: 3,
      accepted_count: 1,
      rejected_count: 2,
      truncated_by_budget: false,
      max_generated_budget: 12,
      accepted: [],
      rejected: [],
      relationships: {},
    });

    render(
      <InvestigationSummary
        investigation={investigation}
        registeredConfigs={CONFIGS}
        stabilityProfile={profile}
        generationSummary={generation}
      />
    );

    const summary = screen.getByTestId('workbench-investigation-summary');
    expect(summary).toHaveTextContent('Alternatives tested');
    expect(within(summary).getByTestId('summary-alternatives-tested')).toHaveTextContent('5');
    expect(summary).toHaveTextContent('Baseline reference excluded');

    const execution = within(summary).getByTestId('summary-execution-counts');
    expect(execution).toHaveTextContent('SUCCESS 1');
    expect(execution).toHaveTextContent('INCONCLUSIVE 1');
    expect(execution).toHaveTextContent('FAILED 2');
    expect(execution).toHaveTextContent('UNSUPPORTED 1');
    expect(summary).toHaveTextContent('Execution outcomes only.');

    const scientific = within(summary).getByTestId('summary-scientific-counts');
    expect(scientific).toHaveTextContent('STABLE 1');
    expect(scientific).toHaveTextContent('INCONCLUSIVE 1');
    expect(scientific).toHaveTextContent('UNSUPPORTED 1');
    expect(scientific).toHaveTextContent('FAILED/INELIG 1');
    expect(summary).toHaveTextContent('Generation-gate rejects this session: 2');

    expect(summary).toHaveTextContent('INCONCLUSIVE');
    expect(summary).toHaveTextContent(/Persisted investigation RSI\s*0\.5919/);
    expect(summary).toHaveTextContent('INCONCLUSIVE does not mean STABLE.');
    expect(summary.querySelector('.grid')).toHaveClass('xl:grid-cols-4');
  });

  it('shows accepted and rejected generation candidates with original -> changed values', () => {
    const generation = GenerationProtocolSummarySchema.parse({
      baseline_config_id: 'cfg_base',
      generated_count: 2,
      accepted_count: 1,
      rejected_count: 1,
      truncated_by_budget: true,
      max_generated_budget: 2,
      accepted: [
        {
          config: COARSE_SPEC,
          changed_dimensions: ['spatial_resolution'],
          validation: { overall_outcome: 'VALID' },
          estimated_workload: { estimated_runtime_seconds: 12.5 },
        },
      ],
      rejected: [
        {
          config: { ...BASE_SPEC, name: 'Upsampled 0.10' },
          changed_dimensions: ['spatial_resolution'],
          validation: { overall_outcome: 'INVALID', primary_reason: 'Upsampling rejected' },
          rejection_reasons: ['Upsampling rejected'],
        },
      ],
      relationships: {},
    });

    render(
      <GenerationSummaryPanel
        summary={generation}
        baselineConfig={CONFIGS[0]}
      />
    );

    const accepted = screen.getByTestId('generation-summary-accepted');
    expect(accepted).toHaveTextContent('Accepted configurations (1)');
    expect(accepted).toHaveTextContent('Coarsened 0.50 daily');
    expect(accepted).toHaveTextContent('0.25°');
    expect(accepted).toHaveTextContent('0.5°');
    expect(accepted).toHaveTextContent('Estimated runtime: 12.5 s');

    const rejected = screen.getByTestId('generation-summary-rejected');
    expect(rejected).toHaveTextContent('Rejected / unsupported configurations (1)');
    expect(rejected).toHaveTextContent('Upsampling rejected');
    expect(rejected).toHaveTextContent('INVALID');

    expect(screen.getByTestId('generation-summary')).toHaveTextContent(
      'Generation stopped at the configured budget of 2 configurations.'
    );
    expect(screen.getByTestId('generation-summary')).toHaveTextContent(
      'They are not failed analyses and are not stability evidence.'
    );
  });

  it('renders capability metadata, loading, and unavailable states without inventing claims', () => {
    const capabilities = {
      baseline: { spatial_resolution: 0.25 },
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
          notes: 'Exact spherical area-weighted coarsening.',
        },
        depth_regime: {
          status: 'PARTIALLY_IMPLEMENTED',
          execution_capability: 'PARTIALLY_IMPLEMENTED',
          notes: 'Genuine ARGO/RAMA descriptive depth slicing executes.',
          limitations: 'Cross-depth statistical TOST is unsupported against surface-only OISST.',
        },
      },
      multisource_capabilities: {},
    };

    const { rerender } = render(<RepresentationCapabilityGuide isLoading />);
    expect(screen.getByTestId('representation-capability-guide-loading')).toHaveTextContent(
      'Loading representation capability metadata'
    );

    rerender(<RepresentationCapabilityGuide error={new Error('offline')} />);
    expect(screen.getByTestId('representation-capability-guide-unavailable')).toHaveTextContent(
      'No execution-capability claims are shown'
    );

    rerender(<RepresentationCapabilityGuide capabilities={capabilities} />);
    const guide = screen.getByTestId('representation-capability-guide');
    expect(guide).toHaveTextContent('Representation dimension guide (7)');
    expect(guide).toHaveTextContent(
      'Only IMPLEMENTED_AND_EXECUTABLE dimensions are offered as executable alternatives.'
    );
    expect(screen.getByTestId('representation-capability-spatial_resolution')).toHaveTextContent(
      'Exact spherical area-weighted coarsening.'
    );
    expect(screen.getByTestId('representation-capability-depth_regime')).toHaveTextContent(
      'PARTIALLY SUPPORTED'
    );
    expect(screen.getByTestId('representation-capability-depth_regime')).toHaveTextContent(
      'Cross-depth statistical TOST is unsupported against surface-only OISST.'
    );
    expect(screen.getByTestId('representation-capability-source_composition')).toHaveTextContent(
      'SCHEMA ONLY'
    );
    expect(screen.getByTestId('representation-capability-temporal_window')).toHaveTextContent(
      'No descriptive metadata was returned for this dimension.'
    );
    expect(guide.querySelector('.grid')).toHaveClass('md:grid-cols-2', 'xl:grid-cols-3');
  });

  it('shows loading, empty, and error states instead of stale investigation content', async () => {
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

    const listSpy = vi
      .spyOn(api, 'listControlledInvestigations')
      .mockImplementation(() => new Promise(() => undefined));

    const { unmount } = renderWithClient(<ResearchWorkbenchView isAuthenticated={true} />);
    expect(await screen.findByTestId('workbench-investigation-loading')).toHaveTextContent(
      'Loading persisted investigation evidence'
    );
    unmount();

    listSpy.mockResolvedValue([]);
    renderWithClient(<ResearchWorkbenchView isAuthenticated={true} />);
    expect(await screen.findByTestId('workbench-investigations-empty')).toHaveTextContent(
      'No controlled investigations are recorded yet'
    );
    unmount();

    listSpy.mockRejectedValue(new Error('investigation store offline'));
    renderWithClient(<ResearchWorkbenchView isAuthenticated={true} />);
    expect(await screen.findByTestId('workbench-investigation-error')).toHaveTextContent(
      'investigation store offline'
    );
  });

  it('switches investigations, updates the baseline, and clears stale generated state', async () => {
    const alphaRun = makeRun({
      rep_id: 'REP_0',
      role: 'baseline',
      config_id: 'cfg_alpha',
      stability_status: 'BASELINE_REFERENCE',
      effect_estimate: -0.01,
    });
    const betaRun = makeRun({
      rep_id: 'REP_0',
      role: 'baseline',
      config_id: 'cfg_beta',
      stability_status: 'BASELINE_REFERENCE',
      effect_estimate: 0.02,
    });
    const alpha = makeInvestigation({
      investigation_id: 'inv_alpha',
      name: 'Alpha Study',
      baseline_config_id: 'cfg_alpha',
      alternative_config_ids: ['cfg_alpha_alt'],
      runs: [alphaRun],
      overall_stability: 'STABLE',
      baseline_finding: {
        finding_id: 'bf_alpha',
        finding_direction: 'cooling',
        dataset_identifiers: {
          source_dataset_ids: ['noaa_alpha'],
          dataset_sha256: 'dataset_sha_alpha',
          is_synthetic: false,
        },
        temporal_and_spatial_coverage: {
          start_date: '2021-01-01',
          end_date: '2022-12-31',
          bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
        },
        provenance_references: {
          config_hash: 'hash_cfg_alpha',
          analysis_lock_sha256: 'lock_alpha',
        },
        canonical_sha256: 'canonical_sha_alpha',
      },
    });
    const beta = makeInvestigation({
      investigation_id: 'inv_beta',
      name: 'Beta Study',
      baseline_config_id: 'cfg_beta',
      alternative_config_ids: ['cfg_beta_alt'],
      runs: [betaRun],
      overall_stability: 'INCONCLUSIVE',
      baseline_finding: {
        finding_id: 'bf_beta',
        finding_direction: 'warming',
        dataset_identifiers: {
          source_dataset_ids: ['noaa_beta'],
          dataset_sha256: 'dataset_sha_beta',
          is_synthetic: false,
        },
        temporal_and_spatial_coverage: {
          start_date: '2021-01-01',
          end_date: '2022-12-31',
          bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
        },
        provenance_references: {
          config_hash: 'hash_cfg_beta',
          analysis_lock_sha256: 'lock_beta',
        },
        canonical_sha256: 'canonical_sha_beta',
      },
    });
    const alphaBaseline = makeConfig({
      config_id: 'cfg_alpha',
      name: 'Alpha Baseline',
      role: 'baseline',
      config: BASE_SPEC,
    });
    const betaBaseline = makeConfig({
      config_id: 'cfg_beta',
      name: 'Beta Baseline',
      role: 'baseline',
      config: COARSE_SPEC,
    });
    const alphaAlt = makeConfig({
      config_id: 'cfg_alpha_alt',
      name: 'Alpha Coarsened',
      role: 'alternative',
      config: COARSE_SPEC,
    });

    vi.spyOn(api, 'getDatasetInfo').mockResolvedValue({
      dataset_name: 'NOAA OISST',
      spatial_resolution: 0.25,
      effective_ocean_area_km2: 1,
      admitted_ocean_cells: 1,
      observation_level_note: 'Surface only',
    } as never);
    vi.spyOn(api, 'listEvidenceConfigurations').mockResolvedValue([
      alphaBaseline,
      betaBaseline,
      alphaAlt,
    ]);
    vi.spyOn(api, 'listControlledInvestigations').mockResolvedValue([alpha, beta]);
    vi.spyOn(api, 'getControlledInvestigation').mockImplementation(async (id: string) =>
      id === 'inv_beta' ? beta : alpha
    );
    vi.spyOn(api, 'getControlledInvestigationStabilityProfile').mockImplementation(async (id: string) =>
      makeProfile({
        investigation_id: id,
        overall_finding_status: id === 'inv_beta' ? 'INCONCLUSIVE' : 'STABLE',
        supporting_comparisons: [],
      })
    );
    vi.spyOn(api, 'getControlledInvestigationReport').mockResolvedValue({
      investigation_id: 'inv_alpha',
      evidence_origin: 'REAL_NOAA_OISST_EMPIRICAL',
      is_synthetic: false,
      report: {},
      markdown: '',
    });
    vi.spyOn(api, 'listControlledInvestigationReplays').mockResolvedValue([]);
    vi.spyOn(api, 'getRepresentationCapabilities').mockResolvedValue({
      baseline: {},
      canonical_dimensions: {},
      dimensions: {},
      multisource_capabilities: {},
    });
    vi.spyOn(api, 'generateRepresentations').mockResolvedValue(
      GenerationProtocolSummarySchema.parse({
        baseline_config_id: 'cfg_alpha',
        generated_count: 1,
        accepted_count: 1,
        rejected_count: 0,
        truncated_by_budget: false,
        max_generated_budget: 12,
        accepted: [
          {
            config: COARSE_SPEC,
            changed_dimensions: ['spatial_resolution'],
            validation: { overall_outcome: 'VALID' },
          },
        ],
        rejected: [],
        relationships: {},
      })
    );

    renderWithClient(<ResearchWorkbenchView isAuthenticated={true} />);

    const alphaBaselineSection = await screen.findByTestId('workbench-baseline-summary');
    expect(alphaBaselineSection).toHaveTextContent('Alpha Baseline');
    expect(alphaBaselineSection).toHaveTextContent('0.25°');
    expect(screen.getByTestId('lineage-stage-evidence')).toHaveTextContent('noaa_alpha');
    expect(screen.getByTestId('lineage-stage-evidence')).toHaveTextContent('dataset_sha_alpha');

    fireEvent.click(screen.getByRole('button', { name: /Generate & Validate/i }));
    expect(await screen.findByTestId('generation-summary')).toHaveTextContent(
      'Accepted configurations (1)'
    );

    fireEvent.change(screen.getByLabelText('Select investigation in workbench'), {
      target: { value: 'inv_beta' },
    });

    const betaBaselineSection = await screen.findByTestId('workbench-baseline-summary');
    expect(betaBaselineSection).toHaveTextContent('Beta Baseline');
    expect(betaBaselineSection).toHaveTextContent('0.5°');
    await waitFor(() =>
      expect(screen.getByTestId('lineage-stage-evidence')).toHaveTextContent('noaa_beta')
    );
    expect(screen.getByTestId('lineage-stage-evidence')).toHaveTextContent('dataset_sha_beta');
    expect(screen.queryByText('noaa_alpha')).not.toBeInTheDocument();
    expect(screen.queryByText('dataset_sha_alpha')).not.toBeInTheDocument();
    expect(screen.queryByText('Alpha Baseline')).not.toBeInTheDocument();
    expect(screen.queryByTestId('generation-summary')).not.toBeInTheDocument();
  });

  it('honors the URL-backed investigation and reports switches to the router', async () => {
    const alpha = makeInvestigation({
      investigation_id: 'inv_alpha',
      name: 'Alpha Study',
      runs: [
        makeRun({
          rep_id: 'REP_0',
          role: 'baseline',
          config_id: 'cfg_alpha',
          stability_status: 'BASELINE_REFERENCE',
        }),
      ],
    });
    const beta = makeInvestigation({
      investigation_id: 'inv_beta',
      name: 'Beta Study',
      runs: [
        makeRun({
          rep_id: 'REP_0',
          role: 'baseline',
          config_id: 'cfg_beta',
          stability_status: 'BASELINE_REFERENCE',
        }),
      ],
    });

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
    vi.spyOn(api, 'getControlledInvestigationStabilityProfile').mockImplementation(async (id: string) =>
      makeProfile({ investigation_id: id, supporting_comparisons: [] })
    );
    vi.spyOn(api, 'getControlledInvestigationReport').mockResolvedValue({
      investigation_id: 'inv_alpha',
      evidence_origin: 'REAL_NOAA_OISST_EMPIRICAL',
      is_synthetic: false,
      report: {},
      markdown: '',
    });
    vi.spyOn(api, 'listControlledInvestigationReplays').mockResolvedValue([]);

    const onSelectInvestigation = vi.fn();
    const first = renderWithClient(
      <ResearchWorkbenchView
        isAuthenticated={true}
        investigationId="inv_alpha"
        onSelectInvestigation={onSelectInvestigation}
      />
    );

    const strip = await screen.findByTestId('workbench-active-investigation');
    expect(strip).toHaveTextContent('inv_alpha');
    await waitFor(() => expect(strip).toHaveTextContent('Alpha Study'));
    const select = screen.getByLabelText('Select investigation in workbench') as HTMLSelectElement;
    expect(select.value).toBe('inv_alpha');

    fireEvent.change(select, { target: { value: 'inv_beta' } });
    expect(onSelectInvestigation).toHaveBeenCalledWith('inv_beta', undefined);
    first.unmount();

    // A fresh mount carrying the updated URL must open the selected investigation directly.
    renderWithClient(
      <ResearchWorkbenchView
        isAuthenticated={true}
        investigationId="inv_beta"
        onSelectInvestigation={onSelectInvestigation}
      />
    );
    const betaStrip = await screen.findByTestId('workbench-active-investigation');
    expect(betaStrip).toHaveTextContent('inv_beta');
    await waitFor(() => expect(betaStrip).toHaveTextContent('Beta Study'));
    expect(
      (screen.getByLabelText('Select investigation in workbench') as HTMLSelectElement).value
    ).toBe('inv_beta');
  });

  it('recovers a stale investigation link to the latest persisted investigation', async () => {
    const alpha = makeInvestigation({ investigation_id: 'inv_alpha', name: 'Alpha Study' });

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
    vi.spyOn(api, 'listControlledInvestigations').mockResolvedValue([alpha]);
    vi.spyOn(api, 'getControlledInvestigation').mockRejectedValue(
      Object.assign(new Error('Investigation not found'), { response: { status: 404 } })
    );

    const onSelectInvestigation = vi.fn();
    renderWithClient(
      <ResearchWorkbenchView
        isAuthenticated={true}
        investigationId="inv_stale"
        onSelectInvestigation={onSelectInvestigation}
      />
    );

    await waitFor(() =>
      expect(onSelectInvestigation).toHaveBeenCalledWith('inv_alpha', { replace: true })
    );
    expect(await screen.findByTestId('workbench-investigation-error')).toHaveTextContent(
      'was not found in the persisted store'
    );
  });
});
