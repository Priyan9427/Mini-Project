import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, within } from '@testing-library/react';
import {
  ControlledInvestigationSchema,
  MultidimensionalStabilityProfileSchema,
  type ControlledInvestigation,
  type InvestigationReplayVerification,
  type RegisteredEvidenceConfig,
} from '../api/client';
import { BaselineSummary } from '../components/InvestigationOverview';
import {
  EvidenceInspector,
  InvestigationLineagePanel,
  ReplayVerificationDetails,
} from '../components/InvestigationProvenance';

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

const CONFIGS: RegisteredEvidenceConfig[] = [
  {
    config_id: 'cfg_base',
    version: 1,
    name: 'Baseline 0.25 daily',
    role: 'baseline',
    parent_baseline_id: null,
    config_hash: 'baseline-config-hash',
    latest_validation_outcome: 'VALID',
    is_executable: true,
    config: BASE_SPEC,
  },
  {
    config_id: 'cfg_alt',
    version: 1,
    name: 'Coarsened 0.50 daily',
    role: 'alternative',
    parent_baseline_id: 'cfg_base',
    config_hash: 'alt-config-hash',
    latest_validation_outcome: 'VALID',
    is_executable: true,
    config: COARSE_SPEC,
  },
];

const LINEAGE_BASE = {
  baseline_config_id: 'cfg_base',
  baseline_config_version: 1,
  baseline_config_hash: 'baseline-config-hash',
  alternative_config_id: 'cfg_base',
  alternative_config_version: 1,
  alternative_config_hash: 'baseline-config-hash',
  dataset_id: 'noaa_oisst_v21_bob',
  dataset_version: 'v02r01',
  dataset_sha256: 'dataset-sha-prov',
  is_synthetic: false,
  transformation_id: null,
  transformation_version: '2.0.0',
  transformation_hash: null,
  input_data_sha256: 'dataset-sha-prov',
  output_data_sha256: 'dataset-sha-prov',
  analysis_version: 'HarmonicRegression v2.1.0',
  model_specification: 'model_a',
  uncertainty_method: 'method_a_pmbb_auto',
  statistical_parameters: { bootstrap_replications: 200 },
  global_seed: 42,
  derived_rep_seed: 1001,
  derived_paired_seed: null,
  sampling_seed: null,
  lineage_sha256: 'lineage-base-sha',
};

const LINEAGE_ALT = {
  ...LINEAGE_BASE,
  alternative_config_id: 'cfg_alt',
  alternative_config_hash: 'alt-config-hash',
  transformation_id: 'tx_coarsen',
  transformation_version: '2.0.0',
  transformation_hash: 'tx-hash',
  input_data_sha256: 'dataset-sha-prov',
  output_data_sha256: 'coarsened-sha',
  derived_rep_seed: 2002,
  derived_paired_seed: 3003,
  sampling_seed: 4004,
  lineage_sha256: 'lineage-alt-sha',
};

const RUNS = [
  {
    run_id: 'run_base',
    investigation_id: 'inv_prov',
    rep_id: 'REP_0',
    role: 'baseline' as const,
    config_id: 'cfg_base',
    config_version: 1,
    config_hash: 'baseline-config-hash',
    changed_dimensions: [],
    outcome_status: 'SUCCESS',
    stability_status: 'BASELINE_REFERENCE',
    finding_direction: 'cooling',
    effect_estimate: -0.0042,
    delta_trend: 0,
    uncertainty_se: 0.0011,
    sample_size: 730,
    attempt_count: 1,
    duration_ms: 12,
    worker_id: 'main',
    warnings: [],
    lineage: LINEAGE_BASE,
    started_at_utc: '2026-01-01T00:00:00Z',
  },
  {
    run_id: 'run_alt',
    investigation_id: 'inv_prov',
    rep_id: 'REP_ALT_1',
    role: 'alternative' as const,
    config_id: 'cfg_alt',
    config_version: 1,
    config_hash: 'alt-config-hash',
    parent_config_id: 'cfg_base',
    changed_dimensions: ['spatial_resolution'],
    transformation_id: 'tx_coarsen',
    transformation_hash: 'tx-hash',
    outcome_status: 'SUCCESS',
    stability_status: 'STABLE',
    finding_direction: 'cooling',
    effect_estimate: -0.0038,
    delta_trend: 0.0004,
    uncertainty_se: 0.0012,
    paired_se: 0.0009,
    effective_se: 0.0013,
    independent_se_diff: 0.0007,
    se_method: 'paired_moving_block_bootstrap',
    paired_ci_90: [-0.001, 0.0018],
    paired_ci_95: [-0.0012, 0.002],
    tost_p_value: 0.0001,
    sample_size: 730,
    attempt_count: 1,
    duration_ms: 15,
    worker_id: 'worker-1',
    warnings: [],
    lineage: LINEAGE_ALT,
    started_at_utc: '2026-01-01T00:00:01Z',
  },
  {
    run_id: 'run_alt_2',
    investigation_id: 'inv_prov',
    rep_id: 'REP_ALT_2',
    role: 'alternative' as const,
    config_id: 'cfg_alt_2',
    config_version: 1,
    config_hash: 'alt2-config-hash',
    changed_dimensions: ['temporal_resolution'],
    outcome_status: 'STATISTICAL_INCONCLUSIVE',
    stability_status: 'INCONCLUSIVE',
    finding_direction: 'neutral',
    effect_estimate: -0.001,
    delta_trend: 0.0032,
    uncertainty_se: 0.002,
    sample_size: 365,
    attempt_count: 1,
    duration_ms: 11,
    worker_id: 'worker-2',
    warnings: [],
    started_at_utc: '2026-01-01T00:00:02Z',
  },
];

const BASELINE_FINDING = {
  finding_id: 'bf_prov',
  finding_direction: 'cooling',
  dataset_identifiers: {
    source_dataset_ids: ['noaa_oisst_v21_bob'],
    provider: 'NOAA High-Resolution Daily OISST v2.1 AVHRR-only',
    dataset_version: 'v02r01',
    is_synthetic: false,
    date_range: { start_date: '2021-01-01', end_date: '2022-12-31' },
    dataset_sha256: 'dataset-sha-prov',
    prepared_baseline_sha256: 'prepared-baseline-sha',
  },
  evidence_configuration: {
    config_id: 'cfg_base',
    config_version: 1,
    config_hash: 'baseline-config-hash',
    representation_hash: 'representation-hash',
    composition_hash: null,
    bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
  },
  effect_estimate: { effective_trend_degC_per_yr: -0.0042 },
  uncertainty_information: {
    bootstrap_ci_95_lower: -0.01,
    bootstrap_ci_95_upper: 0.002,
  },
  sample_size: { n_timesteps: 730, valid_cell_observations: 1107410 },
  temporal_and_spatial_coverage: {
    start_date: '2021-01-01',
    end_date: '2022-12-31',
    bounding_box: { lat_min: 5, lat_max: 15, lon_min: 80, lon_max: 90 },
    mean_coverage_percentage: 99.5,
    effective_ocean_area_km2: 1152651,
    spatial_coverage: 1,
    temporal_completeness: 0.998,
  },
  analysis_version: 'HarmonicRegression v2.1.0',
  provenance_references: {
    baseline_dataset_sha256: 'dataset-sha-prov',
    config_hash: 'baseline-config-hash',
    analysis_lock_sha256: 'analysis-lock-sha',
  },
  canonical_sha256: 'canonical-finding-sha',
};

function makeInvestigation(
  overrides: Record<string, unknown> = {},
): ControlledInvestigation {
  return ControlledInvestigationSchema.parse({
    investigation_id: 'inv_prov',
    name: 'Provenance Test Study',
    research_question: 'Does the trend persist across representations?',
    tenant_id: 'default_tenant',
    status: 'COMPLETED',
    execution_mode: 'sequential',
    baseline_config_id: 'cfg_base',
    alternative_config_ids: ['cfg_alt', 'cfg_alt_2'],
    schedule_policy: {
      execution_mode: 'sequential',
      max_workers: 1,
      max_retries: 0,
      max_runs: 24,
      max_cell_timesteps: 50000000,
      continue_on_error: true,
    },
    progress: {
      total_runs: 3,
      completed_runs: 3,
      succeeded_runs: 2,
      inconclusive_runs: 1,
      failed_runs: 0,
      unsupported_runs: 0,
      insufficient_obs_runs: 0,
      invalid_config_runs: 0,
      cancelled_runs: 0,
      pending_runs: 0,
      total_duration_ms: 38,
    },
    analysis_lock: {
      analysis_method: 'harmonic_regression_hac_mbb',
      model_specification: 'model_a',
      uncertainty_method: 'method_a_pmbb_auto',
      comparison_method: 'schuirmann_tost_pmbb',
      analysis_version: 'HarmonicRegression v2.1.0',
      lock_sha256: 'analysis-lock-sha',
    },
    baseline_finding: BASELINE_FINDING,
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
    comparison_id: 'cmp_alt_1',
    rep_id: 'REP_ALT_1',
    alternative_config_id: 'cfg_alt',
    eligibility: 'ELIGIBLE',
    is_valid_comparison: true,
    conclusion_category: 'STABLE',
    spatial_support_relationship: 'SAME_SUPPORT',
    summary: 'Equivalent trend under coarsened support.',
    tost_equivalent: true,
    paired_ci_95: [-0.0012, 0.002],
    sample_size_alternative: 730,
  },
  {
    comparison_id: 'cmp_alt_2',
    rep_id: 'REP_ALT_2',
    eligibility: 'ELIGIBLE',
    is_valid_comparison: true,
    conclusion_category: 'INCONCLUSIVE',
    spatial_support_relationship: 'SAME_SUPPORT',
    summary: 'Monthly cadence could not resolve the trend difference.',
    tost_equivalent: false,
    sample_size_alternative: 365,
  },
];

function makeProfile(overrides: Record<string, unknown> = {}) {
  return MultidimensionalStabilityProfileSchema.parse({
    investigation_id: 'inv_prov',
    research_question: 'Does the trend persist across representations?',
    overall_finding_status: 'INCONCLUSIVE',
    overall_status_explanation:
      'One comparison was inconclusive; inconclusive is not evidence of stability.',
    dimension_ratings: { spatial_resolution: 'HIGH', temporal_resolution: 'INCONCLUSIVE' },
    dimension_profiles: {},
    interaction_detected: false,
    tested_configurations_count: 2,
    valid_comparisons_count: 2,
    failed_or_ineligible_count: 0,
    inconclusive_count: 1,
    unsupported_count: 0,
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
    scope_limitations: ['Surface-only OISST cannot validate subsurface regimes.'],
    rendered_summary: 'Overall Finding Status: INCONCLUSIVE',
    ...overrides,
  });
}

const REPLAY: InvestigationReplayVerification = {
  replay_id: 'creplay_inv_prov_1',
  investigation_id: 'inv_prov',
  replay_verified: true,
  replay_tier: 'EXACT_REPLAY',
  baseline_parity_verified: true,
  run_parity_verified: true,
  classification_parity_verified: true,
  lineage_hash_verified: true,
  max_abs_diff: 0,
  details: {
    runs: {
      cfg_alt: {
        effect_diff: 0,
        delta_trend_diff: 0,
        outcome_match: true,
        stability_match: true,
        lineage_hash_match: true,
      },
    },
  },
  verified_at_utc: '2026-01-01T00:05:00Z',
};

describe('Prompt 3 evidence provenance and traceability', () => {
  it('shows persisted baseline source evidence and does not invent missing metadata', () => {
    const investigation = makeInvestigation();
    const profile = makeProfile();
    const { unmount } = render(
      <BaselineSummary
        investigation={investigation}
        registeredConfigs={CONFIGS}
        stabilityProfile={profile}
      />,
    );

    const details = screen.getByTestId('baseline-provenance-details');
    expect(details).toHaveTextContent('noaa_oisst_v21_bob');
    expect(details).toHaveTextContent('NOAA High-Resolution Daily OISST');
    expect(details).toHaveTextContent('dataset-sha-prov');
    expect(details).toHaveTextContent('prepared-baseline-sha');
    expect(details).toHaveTextContent('canonical-finding-sha');
    expect(details).toHaveTextContent('representation-hash');
    expect(details).toHaveTextContent('analysis-lock-sha');
    expect(details).toHaveTextContent('99.5%');
    expect(details).toHaveTextContent('Surface-only OISST cannot validate subsurface regimes.');
    expect(details).toHaveTextContent('REAL_NOAA_OISST_EMPIRICAL');
    unmount();

    const sparse = makeInvestigation({
      baseline_finding: {
        finding_id: 'bf_sparse',
        dataset_identifiers: { is_synthetic: false },
      },
      runs: [{ ...RUNS[0], lineage: undefined }],
    });
    render(<BaselineSummary investigation={sparse} registeredConfigs={[]} />);

    const sparseDetails = screen.getByTestId('baseline-provenance-details');
    expect(within(sparseDetails).getAllByText('Not recorded').length).toBeGreaterThan(0);
    expect(sparseDetails).not.toHaveTextContent('dataset-sha-prov');
    expect(sparseDetails).not.toHaveTextContent('canonical-finding-sha');
    expect(sparseDetails).toHaveTextContent(
      'Missing metadata is shown as not recorded and is never inferred.'
    );
  });

  it('renders the seven-stage lineage and the replay verification state', () => {
    const investigation = makeInvestigation();
    const profile = makeProfile();
    const { unmount } = render(
      <InvestigationLineagePanel
        investigation={investigation}
        stabilityProfile={profile}
        replayHistory={[REPLAY]}
      />,
    );

    expect(screen.getByTestId('lineage-stage-evidence')).toHaveTextContent(
      'noaa_oisst_v21_bob'
    );
    expect(screen.getByTestId('lineage-stage-evidence')).toHaveTextContent(
      '2021-01-01 → 2022-12-31'
    );
    expect(screen.getByTestId('lineage-stage-evidence')).toHaveTextContent(
      'dataset-sha-prov'
    );
    expect(screen.getByTestId('lineage-stage-evidence')).toHaveTextContent(
      'REAL_NOAA_OISST_EMPIRICAL'
    );
    expect(screen.getByTestId('lineage-stage-transformation')).toHaveTextContent(
      'tx_coarsen'
    );
    expect(screen.getByTestId('lineage-stage-transformation')).toHaveTextContent(
      'spatial_resolution'
    );
    expect(screen.getByTestId('lineage-stage-representation')).toHaveTextContent(
      'cfg_base v1'
    );
    expect(screen.getByTestId('lineage-stage-representation')).toHaveTextContent(
      'baseline-config-hash'
    );
    expect(screen.getByTestId('lineage-stage-analysis')).toHaveTextContent(
      'harmonic_regression_hac_mbb'
    );
    expect(screen.getByTestId('lineage-stage-finding')).toHaveTextContent('cooling');
    expect(screen.getByTestId('lineage-stage-finding')).toHaveTextContent(
      'canonical-finding-sha'
    );
    expect(screen.getByTestId('lineage-stage-comparison')).toHaveTextContent('2 / 2');
    expect(screen.getByTestId('lineage-stage-comparison')).toHaveTextContent('STABLE');
    expect(screen.getByTestId('lineage-stage-comparison')).toHaveTextContent('INCONCLUSIVE');
    expect(screen.getByTestId('lineage-stage-stability')).toHaveTextContent('INCONCLUSIVE');
    expect(screen.getByTestId('lineage-stage-stability')).toHaveTextContent(
      'INCONCLUSIVE is not STABLE.'
    );
    expect(screen.getByTestId('lineage-stage-replay')).toHaveTextContent(
      'creplay_inv_prov_1'
    );
    expect(screen.getByTestId('lineage-stage-replay')).toHaveTextContent('EXACT REPLAY');
    unmount();

    render(<InvestigationLineagePanel investigation={investigation} stabilityProfile={profile} />);
    expect(screen.getByTestId('lineage-stage-replay')).toHaveTextContent(
      'No replay verification recorded'
    );
    expect(screen.getByTestId('lineage-stage-replay')).toHaveTextContent(
      'A successful report or export endpoint is not evidence of reproducibility.'
    );
  });

  it('traces an alternative run through source, representation, analysis, comparison and replay', () => {
    const onClose = vi.fn();
    const investigation = makeInvestigation();
    const profile = makeProfile();
    const { rerender } = render(
      <EvidenceInspector
        investigation={investigation}
        run={RUNS[1]}
        registeredConfigs={CONFIGS}
        stabilityProfile={profile}
        replayHistory={[REPLAY]}
        onClose={onClose}
      />,
    );

    const panel = screen.getByTestId('evidence-inspector-panel');
    expect(panel).toHaveTextContent('REP_ALT_1');
    expect(panel).toHaveTextContent('run_alt');
    expect(panel).toHaveTextContent('cfg_alt');
    expect(within(panel).getByTestId('inspector-source-evidence')).toHaveTextContent(
      'noaa_oisst_v21_bob'
    );
    expect(within(panel).getByTestId('inspector-source-evidence')).toHaveTextContent(
      'dataset-sha-prov'
    );
    expect(within(panel).getByTestId('inspector-source-evidence')).toHaveTextContent(
      '2021-01-01 → 2022-12-31'
    );
    expect(within(panel).getByTestId('inspector-source-evidence')).toHaveTextContent(
      'REAL_NOAA_OISST_EMPIRICAL'
    );
    const representation = within(panel).getByTestId('inspector-representation');
    expect(representation).toHaveTextContent('tx_coarsen');
    expect(representation).toHaveTextContent('tx-hash');
    expect(representation).toHaveTextContent('0.25°');
    expect(representation).toHaveTextContent('0.5°');
    const analysis = within(panel).getByTestId('inspector-analysis');
    expect(analysis).toHaveTextContent('HarmonicRegression v2.1.0');
    expect(analysis).toHaveTextContent('lineage-alt-sha');
    expect(analysis).toHaveTextContent('global=42');
    const finding = within(panel).getByTestId('inspector-finding');
    expect(finding).toHaveTextContent('-0.0038 °C/yr');
    expect(finding).toHaveTextContent('0.000900');
    expect(finding).toHaveTextContent('paired_moving_block_bootstrap');
    const comparison = within(panel).getByTestId('inspector-comparison');
    expect(comparison).toHaveTextContent('Equivalent trend under coarsened support.');
    expect(comparison).toHaveTextContent('Counted as evidence');
    expect(within(panel).getByTestId('inspector-replay')).toHaveTextContent(
      'creplay_inv_prov_1'
    );
    expect(within(panel).getByTestId('inspector-replay')).toHaveTextContent(
      'Outcome match: true'
    );
    expect(screen.getByTestId('inspector-replay-note')).toHaveTextContent(
      'not a newly executed investigation'
    );
    fireEvent.click(within(panel).getByRole('button', { name: /Close/i }));
    expect(onClose).toHaveBeenCalledTimes(1);

    const failedReplay: InvestigationReplayVerification = {
      ...REPLAY,
      replay_verified: false,
      replay_tier: 'FAILED_MISMATCH',
      max_abs_diff: 0.5,
    };
    rerender(
      <EvidenceInspector
        investigation={investigation}
        run={RUNS[1]}
        registeredConfigs={CONFIGS}
        stabilityProfile={profile}
        replayHistory={[failedReplay]}
        onClose={onClose}
      />,
    );
    expect(screen.getByTestId('inspector-replay-note')).toHaveTextContent(
      'Do not present this result as reproducible.'
    );

    rerender(
      <EvidenceInspector
        investigation={investigation}
        run={RUNS[1]}
        registeredConfigs={CONFIGS}
        stabilityProfile={profile}
        replayHistory={[]}
        onClose={onClose}
      />,
    );
    expect(screen.getByTestId('inspector-replay')).toHaveTextContent(
      'No replay verification recorded'
    );
    expect(screen.getByTestId('inspector-replay')).toHaveTextContent(
      'A successful analysis endpoint is not evidence that the investigation can be reproduced.'
    );
  });

  it('shows the baseline reference role and unavailable comparisons honestly', () => {
    const investigation = makeInvestigation();
    const profile = makeProfile({ supporting_comparisons: [] });
    const { rerender } = render(
      <EvidenceInspector
        investigation={investigation}
        run={RUNS[0]}
        registeredConfigs={CONFIGS}
        stabilityProfile={profile}
        replayHistory={[REPLAY]}
        onClose={() => undefined}
      />,
    );

    expect(screen.getByTestId('inspector-comparison')).toHaveTextContent(
      'baseline reference finding'
    );
    expect(screen.getByTestId('inspector-comparison')).toHaveTextContent(
      'excluded from comparison counts'
    );

    const unsupportedRun = {
      ...RUNS[1],
      run_id: 'run_alt_unsupported',
      outcome_status: 'UNSUPPORTED_ANALYSIS',
      stability_status: 'UNSUPPORTED',
      error_message: 'Cross-depth TOST is unsupported for surface-only OISST.',
    };
    rerender(
      <EvidenceInspector
        investigation={investigation}
        run={unsupportedRun}
        registeredConfigs={CONFIGS}
        stabilityProfile={profile}
        replayHistory={[REPLAY]}
        onClose={() => undefined}
      />,
    );

    const comparison = screen.getByTestId('inspector-comparison');
    expect(comparison).toHaveTextContent('No persisted comparison record');
    expect(comparison).toHaveTextContent('not counted as stability evidence');
    expect(comparison).toHaveTextContent(
      'Cross-depth TOST is unsupported for surface-only OISST.'
    );
  });

  it('renders replay parity details and refuses reproducibility claims on mismatch', () => {
    const { rerender } = render(<ReplayVerificationDetails replay={REPLAY} />);
    expect(screen.getByTestId('replay-exactness-note')).toHaveTextContent(
      'not a newly executed investigation'
    );
    const detailRow = screen.getByText('cfg_alt').closest('tr');
    expect(detailRow).not.toBeNull();
    expect(detailRow).toHaveTextContent('true');
    expect(detailRow).toHaveTextContent('0');

    const mismatch: InvestigationReplayVerification = {
      ...REPLAY,
      replay_verified: false,
      replay_tier: 'FAILED_MISMATCH',
      run_parity_verified: false,
      max_abs_diff: 0.5,
      details: {
        runs: {
          cfg_alt: {
            effect_diff: 0.5,
            delta_trend_diff: 0.2,
            outcome_match: false,
            stability_match: false,
            lineage_hash_match: false,
          },
        },
      },
    };
    rerender(<ReplayVerificationDetails replay={mismatch} />);
    expect(screen.getByTestId('replay-exactness-note')).toHaveTextContent(
      'Replay did not verify the persisted investigation'
    );
    expect(screen.getAllByText('0.5').length).toBeGreaterThan(0);
  });
});
