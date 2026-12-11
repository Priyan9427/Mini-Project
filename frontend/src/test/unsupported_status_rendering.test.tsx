import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ControlledOrchestrationPanel } from '../components/ControlledOrchestrationPanel';
import { MultidimensionalStabilityProfileSchema, api } from '../api/client';

describe('UNSUPPORTED status is distinct from INCONCLUSIVE in the UI (O6)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders an UNSUPPORTED_ANALYSIS run and overall UNSUPPORTED stability', async () => {
    vi.spyOn(api, 'listEvidenceConfigurations').mockResolvedValue([
      {
        config_id: 'cfg_base_1',
        version: 1,
        name: 'BoB Baseline 0.25',
        role: 'baseline',
        parent_baseline_id: null,
        config_hash: 'abc123',
        latest_validation_outcome: 'VALID',
        is_executable: true,
      },
      {
        config_id: 'cfg_alt_depth',
        version: 1,
        name: 'Depth-resolved Alternative',
        role: 'alternative',
        parent_baseline_id: 'cfg_base_1',
        config_hash: 'def456',
        latest_validation_outcome: 'VALID',
        is_executable: true,
      },
    ]);

    const unsupportedInv = {
      investigation_id: 'inv_unsupported_001',
      name: 'Unsupported Analysis Run',
      research_question: 'Does subsurface warming persist?',
      tenant_id: 'default_tenant',
      status: 'COMPLETED',
      execution_mode: 'sequential' as const,
      baseline_config_id: 'cfg_base_1',
      alternative_config_ids: ['cfg_alt_depth'],
      schedule_policy: {
        execution_mode: 'sequential' as const,
        max_workers: 1,
        max_retries: 0,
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
        unsupported_runs: 1,
        insufficient_obs_runs: 0,
        invalid_config_runs: 0,
        cancelled_runs: 0,
        pending_runs: 0,
        total_duration_ms: 120.0,
      },
      analysis_lock: {
        analysis_method: 'harmonic_regression_hac_mbb',
        model_specification: 'model_a',
        uncertainty_method: 'method_a_pmbb_auto',
        comparison_method: 'schuirmann_tost_pmbb',
        analysis_version: 'HarmonicRegression v2.1.0',
        lock_sha256: 'lock1234',
      },
      baseline_finding: { finding_id: 'bf_1' },
      runs: [
        {
          run_id: 'run_1',
          investigation_id: 'inv_unsupported_001',
          rep_id: 'REP_0',
          role: 'baseline' as const,
          config_id: 'cfg_base_1',
          config_version: 1,
          config_hash: 'abc123',
          changed_dimensions: [],
          outcome_status: 'SUCCESS',
          stability_status: 'BASELINE_REFERENCE',
          effect_estimate: 0.025,
          sample_size: 365,
          attempt_count: 1,
          duration_ms: 80.2,
          worker_id: 'MainThread',
          warnings: [],
          started_at_utc: '2026-11-30T00:00:00Z',
        },
        {
          run_id: 'run_2',
          investigation_id: 'inv_unsupported_001',
          rep_id: 'REP_DEPTH',
          role: 'alternative' as const,
          config_id: 'cfg_alt_depth',
          config_version: 1,
          config_hash: 'def456',
          changed_dimensions: ['depth'],
          outcome_status: 'UNSUPPORTED_ANALYSIS',
          stability_status: null,
          sample_size: 365,
          attempt_count: 1,
          duration_ms: 40.0,
          worker_id: 'MainThread',
          warnings: [],
          error_message: 'Subsurface depth-resolved TOST on gridded NOAA OISST is unsupported.',
          started_at_utc: '2026-11-30T00:00:01Z',
        },
      ],
      overall_stability: 'UNSUPPORTED',
      rsi_score: null,
      execution_metadata_comparison: [],
      is_synthetic: true,
      global_seed: 42,
      created_at_utc: '2026-11-30T00:00:00Z',
    };

    vi.spyOn(api, 'listControlledInvestigations').mockResolvedValue([]);
    vi.spyOn(api, 'startControlledInvestigation').mockResolvedValue(unsupportedInv);
    vi.spyOn(api, 'getControlledInvestigation').mockResolvedValue(unsupportedInv);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ControlledOrchestrationPanel />
      </QueryClientProvider>
    );

    fireEvent.click(await screen.findByRole('button', { name: /Depth-resolved Alternative/i }));
    fireEvent.click(screen.getByRole('button', { name: /Start Controlled Run/i }));

    expect(await screen.findByText(/UNSUPPORTED_ANALYSIS/i)).toBeInTheDocument();
    expect(screen.getByText(/Subsurface depth-resolved TOST on gridded NOAA OISST is unsupported\./i)).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByText(/Finding Status:/i).parentElement).toHaveTextContent(/UNSUPPORTED/)
    );
    const unsupportedBadge = screen.getByText('UNSUPPORTED_ANALYSIS');
    expect(unsupportedBadge.className).toContain('orange');
    expect(unsupportedBadge.className).not.toContain('amber');
  });

  it('accepts UNSUPPORTED ratings and counts in the stability profile schema', () => {
    const parsed = MultidimensionalStabilityProfileSchema.parse({
      investigation_id: 'inv_unsupported_002',
      research_question: 'Does warming persist?',
      overall_finding_status: 'UNSUPPORTED',
      dimension_ratings: { depth: 'UNSUPPORTED' },
      dimension_profiles: {
        depth: {
          dimension: 'depth',
          display_label: 'Depth Representation',
          rating: 'UNSUPPORTED',
          tested_count: 1,
          valid_count: 0,
          stable_count: 0,
          unstable_count: 0,
          reversal_count: 0,
          inconclusive_count: 0,
          unsupported_count: 1,
          failed_or_ineligible_count: 0,
          notes: 'All comparisons were UNSUPPORTED.',
        },
      },
      interaction_detected: false,
      tested_configurations_count: 1,
      valid_comparisons_count: 0,
      failed_or_ineligible_count: 0,
      inconclusive_count: 0,
      unsupported_count: 1,
      reversals_count: 0,
      supporting_comparisons: [],
      effect_differences: [],
      attribution: {
        attribution_mode: 'none_observed',
        primary_associated_dimensions: [],
        dimension_evidence: {},
        interaction_attributions: [],
        unattributed_rep_ids: [],
        overall_statement: 'No completed comparison.',
        causal_caveat: 'Associated non-causal sensitivity only.',
      },
      rsi_result: null,
      warnings: ['1 comparison was UNSUPPORTED.'],
      scope_limitations: [],
      rendered_summary: 'Overall Finding Status: UNSUPPORTED',
    });

    expect(parsed.overall_finding_status).toBe('UNSUPPORTED');
    expect(parsed.dimension_profiles.depth.rating).toBe('UNSUPPORTED');
    expect(parsed.dimension_profiles.depth.unsupported_count).toBe(1);
    expect(parsed.unsupported_count).toBe(1);
  });
});
