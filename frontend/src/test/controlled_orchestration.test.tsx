import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ControlledOrchestrationPanel } from '../components/ControlledOrchestrationPanel';
import { api } from '../api/client';

describe('ControlledOrchestrationPanel (Implementation 03)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('lists configs, starts controlled investigation, displays run metadata & failure diagnostics, and triggers replay', async () => {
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
        config_id: 'cfg_alt_050',
        version: 1,
        name: 'BoB Coarse 0.50',
        role: 'alternative',
        parent_baseline_id: 'cfg_base_1',
        config_hash: 'def456',
        latest_validation_outcome: 'VALID',
        is_executable: true,
      },
    ]);

    const sampleInv = {
      investigation_id: 'inv_ui_001',
      name: 'UI Controlled Run',
      research_question: 'Does BoB warming persist?',
      tenant_id: 'default_tenant',
      status: 'PARTIAL_FAILURE',
      execution_mode: 'parallel' as const,
      baseline_config_id: 'cfg_base_1',
      alternative_config_ids: ['cfg_alt_050'],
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
        failed_runs: 1,
        unsupported_runs: 0,
        insufficient_obs_runs: 0,
        invalid_config_runs: 0,
        cancelled_runs: 0,
        pending_runs: 0,
        total_duration_ms: 140.5,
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
          investigation_id: 'inv_ui_001',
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
          investigation_id: 'inv_ui_001',
          rep_id: 'REP_ALT_1',
          role: 'alternative' as const,
          config_id: 'cfg_alt_050',
          config_version: 1,
          config_hash: 'def456',
          changed_dimensions: ['spatial'],
          outcome_status: 'ANALYSIS_FAILURE',
          stability_status: null,
          sample_size: 365,
          attempt_count: 2,
          duration_ms: 60.3,
          worker_id: 'oceanx-inv_0',
          warnings: [],
          error_message: 'Synthetic diagnostic failure for UI check',
          started_at_utc: '2026-11-30T00:00:01Z',
        },
      ],
      overall_stability: 'UNAVAILABLE',
      rsi_score: null,
      execution_metadata_comparison: [],
      is_synthetic: true,
      global_seed: 42,
      created_at_utc: '2026-11-30T00:00:00Z',
    };

    vi.spyOn(api, 'listControlledInvestigations').mockResolvedValue([]);
    const startSpy = vi.spyOn(api, 'startControlledInvestigation').mockResolvedValue(sampleInv);
    vi.spyOn(api, 'getControlledInvestigation').mockResolvedValue(sampleInv);
    const replaySpy = vi.spyOn(api, 'replayControlledInvestigation').mockResolvedValue({
      investigation_id: 'inv_ui_001',
      replay_verified: true,
      replay_tier: 'EXACT_REPLAY' as const,
      baseline_parity_verified: true,
      run_parity_verified: true,
      classification_parity_verified: true,
      lineage_hash_verified: true,
      max_abs_diff: 0.0,
      details: {},
      verified_at_utc: '2026-11-30T00:01:00Z',
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ControlledOrchestrationPanel />
      </QueryClientProvider>
    );

    const altBtn = await screen.findByRole('button', { name: /BoB Coarse 0\.50/i });
    fireEvent.click(altBtn);

    fireEvent.click(screen.getByRole('button', { name: /Start Controlled Run/i }));
    await waitFor(() => expect(startSpy).toHaveBeenCalledTimes(1));

    expect(await screen.findByText(/Synthetic diagnostic failure for UI check/i)).toBeInTheDocument();
    expect(screen.getByText(/ANALYSIS_FAILURE/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Verify Replay/i }));
    await waitFor(() => expect(replaySpy).toHaveBeenCalledWith('inv_ui_001'));
    expect(await screen.findByText(/Replay VERIFIED/i)).toBeInTheDocument();
  });
});
