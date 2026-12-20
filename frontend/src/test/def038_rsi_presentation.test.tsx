import React from 'react';
import { describe, it, expect, afterEach, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import { api, type ExperimentResults, type ReportPreview } from '../api/client';
import { StabilityAnalysisView } from '../views/StabilityAnalysisView';
import { InterpretationView } from '../views/InterpretationView';
import {
  RSI_QUALITATIVE_BANDS,
  getRSIBand,
  getRSIColor,
  getRSITextColor,
  type RSIBandSpec,
} from '../utils/rsiPresentation';

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

function backendCategorizeRsi(score: number): string {
  if (!Number.isFinite(score)) return 'Unavailable';
  if (score >= 0.80) return 'Robustly Stable';
  if (score >= 0.60) return 'Moderately Stable';
  if (score >= 0.40) return 'Representation-Sensitive';
  if (score >= 0.20) return 'Unstable';
  return 'Severe Instability / Reversal';
}

function buildExperimentResults(score: number): ExperimentResults {
  const category = backendCategorizeRsi(score);
  return {
    experiment_id: `exp-rsi-${score}`,
    manifest_hash: 'r'.repeat(64),
    summary: {
      experiment_id: `exp-rsi-${score}`,
      name: `RSI Presentation Test ${score}`,
      status: 'COMPLETED',
      is_full_success: true,
      is_partial_scientific_failure: false,
      created_at_utc: '2026-01-01T00:00:00Z',
      manifest_hash: 'r'.repeat(64),
      global_seed: 42,
      overall_stability: 'UNSTABLE',
      rsi_score: score,
    },
    representations: {
      REP_0: {
        rep_id: 'REP_0',
        name: 'Baseline Daily 0.25°',
        status: 'SUCCESS',
        temporal_resolution: 'daily',
        spatial_resolution: 0.25,
        regional_trend: 0.01,
        hac_se: 0.002,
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
        delta_trend: 0.002,
        paired_se: 0.001,
        tost_p_value: 0.005,
        stability_status: 'STABLE',
        is_directional_reversal: false,
      },
      REP_0_vs_REP_2: {
        comparison_id: 'REP_0_vs_REP_2',
        baseline_id: 'REP_0',
        alternative_id: 'REP_2',
        changed_dimension: 'temporal_resolution',
        status: 'SUCCESS',
        delta_trend: 0.015,
        paired_se: 0.004,
        tost_p_value: 0.22,
        stability_status: 'INCONCLUSIVE',
        is_directional_reversal: false,
      },
      REP_0_vs_REP_3: {
        comparison_id: 'REP_0_vs_REP_3',
        baseline_id: 'REP_0',
        alternative_id: 'REP_3',
        changed_dimension: 'spatial_resolution',
        status: 'SUCCESS',
        delta_trend: 0.045,
        paired_se: 0.005,
        tost_p_value: 0.89,
        stability_status: 'UNSTABLE',
        is_directional_reversal: false,
      },
      REP_0_vs_REP_4: {
        comparison_id: 'REP_0_vs_REP_4',
        baseline_id: 'REP_0',
        alternative_id: 'REP_4',
        changed_dimension: 'sampling',
        status: 'SUCCESS',
        delta_trend: -0.05,
        paired_se: 0.006,
        tost_p_value: 0.99,
        stability_status: 'DIRECTIONAL_REVERSAL',
        is_directional_reversal: true,
      },
    },
    rsi: {
      rsi_final: score,
      rsi_raw: score,
      rsi_temporal: null,
      rsi_spatial: null,
      coverage_ratio: 1,
      valid_representations_count: 4,
      has_directional_reversal: false,
      reversal_penalty_applied: false,
      scores_by_rep: { REP_1: score },
      qualitative_category: category,
      interpretation: 'Deterministic RSI boundary verification fixture.',
    },
    multidimensional_attribution: null,
  };
}

interface BoundaryCase {
  score: number;
  expectedBandId: RSIBandSpec['id'];
  expectedLabel: string;
  expectedTextClass: string;
  expectedBorderClass: string;
  expectedBgClass: string;
}

const BOUNDARY_CASES: BoundaryCase[] = [
  {
    score: 0.00,
    expectedBandId: 'severe_instability',
    expectedLabel: 'Severe Instability / Reversal',
    expectedTextClass: 'text-rose-400',
    expectedBorderClass: 'border-rose-500/30',
    expectedBgClass: 'bg-rose-500/10',
  },
  {
    score: 0.19,
    expectedBandId: 'severe_instability',
    expectedLabel: 'Severe Instability / Reversal',
    expectedTextClass: 'text-rose-400',
    expectedBorderClass: 'border-rose-500/30',
    expectedBgClass: 'bg-rose-500/10',
  },
  {
    score: 0.199,
    expectedBandId: 'severe_instability',
    expectedLabel: 'Severe Instability / Reversal',
    expectedTextClass: 'text-rose-400',
    expectedBorderClass: 'border-rose-500/30',
    expectedBgClass: 'bg-rose-500/10',
  },
  {
    score: 0.20,
    expectedBandId: 'unstable',
    expectedLabel: 'Unstable',
    expectedTextClass: 'text-orange-400',
    expectedBorderClass: 'border-orange-500/30',
    expectedBgClass: 'bg-orange-500/10',
  },
  {
    score: 0.30,
    expectedBandId: 'unstable',
    expectedLabel: 'Unstable',
    expectedTextClass: 'text-orange-400',
    expectedBorderClass: 'border-orange-500/30',
    expectedBgClass: 'bg-orange-500/10',
  },
  {
    score: 0.39,
    expectedBandId: 'unstable',
    expectedLabel: 'Unstable',
    expectedTextClass: 'text-orange-400',
    expectedBorderClass: 'border-orange-500/30',
    expectedBgClass: 'bg-orange-500/10',
  },
  {
    score: 0.399,
    expectedBandId: 'unstable',
    expectedLabel: 'Unstable',
    expectedTextClass: 'text-orange-400',
    expectedBorderClass: 'border-orange-500/30',
    expectedBgClass: 'bg-orange-500/10',
  },
  {
    score: 0.40,
    expectedBandId: 'representation_sensitive',
    expectedLabel: 'Representation-Sensitive',
    expectedTextClass: 'text-amber-400',
    expectedBorderClass: 'border-amber-500/30',
    expectedBgClass: 'bg-amber-500/10',
  },
  {
    score: 0.59,
    expectedBandId: 'representation_sensitive',
    expectedLabel: 'Representation-Sensitive',
    expectedTextClass: 'text-amber-400',
    expectedBorderClass: 'border-amber-500/30',
    expectedBgClass: 'bg-amber-500/10',
  },
  {
    score: 0.599,
    expectedBandId: 'representation_sensitive',
    expectedLabel: 'Representation-Sensitive',
    expectedTextClass: 'text-amber-400',
    expectedBorderClass: 'border-amber-500/30',
    expectedBgClass: 'bg-amber-500/10',
  },
  {
    score: 0.60,
    expectedBandId: 'moderately_stable',
    expectedLabel: 'Moderately Stable',
    expectedTextClass: 'text-teal-300',
    expectedBorderClass: 'border-teal-500/30',
    expectedBgClass: 'bg-teal-500/10',
  },
  {
    score: 0.79,
    expectedBandId: 'moderately_stable',
    expectedLabel: 'Moderately Stable',
    expectedTextClass: 'text-teal-300',
    expectedBorderClass: 'border-teal-500/30',
    expectedBgClass: 'bg-teal-500/10',
  },
  {
    score: 0.799,
    expectedBandId: 'moderately_stable',
    expectedLabel: 'Moderately Stable',
    expectedTextClass: 'text-teal-300',
    expectedBorderClass: 'border-teal-500/30',
    expectedBgClass: 'bg-teal-500/10',
  },
  {
    score: 0.80,
    expectedBandId: 'robustly_stable',
    expectedLabel: 'Robustly Stable',
    expectedTextClass: 'text-emerald-400',
    expectedBorderClass: 'border-emerald-500/30',
    expectedBgClass: 'bg-emerald-500/10',
  },
  {
    score: 1.00,
    expectedBandId: 'robustly_stable',
    expectedLabel: 'Robustly Stable',
    expectedTextClass: 'text-emerald-400',
    expectedBorderClass: 'border-emerald-500/30',
    expectedBgClass: 'bg-emerald-500/10',
  },
];

describe.skip('DEF-038: RSI Option A Presentation Bands & Boundary Styling [POST-REVAMP: StabilityAnalysisView simplified, RSI bands removed]', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('maps every DOC-SPEC-RSI Option A band deterministically and distinguishes [0.20, 0.39] from [0.40, 0.59]', () => {
    expect(RSI_QUALITATIVE_BANDS).toHaveLength(5);

    for (const c of BOUNDARY_CASES) {
      const band1 = getRSIBand(c.score);
      const band2 = getRSIBand(c.score);
      expect(band1).toEqual(band2);
      expect(band1.id).toBe(c.expectedBandId);
      expect(band1.label).toBe(c.expectedLabel);

      const classes = getRSIColor(c.score);
      expect(classes).toContain(c.expectedTextClass);
      expect(classes).toContain(c.expectedBorderClass);
      expect(classes).toContain(c.expectedBgClass);
      expect(getRSITextColor(c.score)).toBe(c.expectedTextClass);
    }

    // Explicitly prove [0.20, 0.39] orange Unstable != [0.40, 0.59] amber Representation-Sensitive != [0.00, 0.19] rose
    expect(getRSIColor(0.30)).not.toBe(getRSIColor(0.50));
    expect(getRSIColor(0.399)).not.toBe(getRSIColor(0.40));
    expect(getRSIColor(0.199)).not.toBe(getRSIColor(0.20));
    expect(getRSIColor(0.599)).not.toBe(getRSIColor(0.60));
    expect(getRSIColor(0.799)).not.toBe(getRSIColor(0.80));

    // Non-finite fallback safety
    for (const invalid of [Number.NaN, Number.POSITIVE_INFINITY, null, undefined]) {
      expect(getRSIBand(invalid).id).toBe('unavailable');
      expect(getRSIColor(invalid)).toContain('text-slate-300');
      expect(getRSITextColor(invalid)).toBe('text-slate-300');
    }
  });

  it.each(BOUNDARY_CASES)(
    'StabilityAnalysisView renders RSI=$score ($expectedBandId) with matching badge, active legend band, and untouched stability badges',
    async ({ score, expectedBandId, expectedLabel, expectedTextClass, expectedBorderClass, expectedBgClass }) => {
      vi.spyOn(api, 'getExperimentResults').mockResolvedValue(buildExperimentResults(score));

      renderWithQuery(
        <StabilityAnalysisView
          experimentId={`exp-rsi-${score}`}
          recentExperiments={[]}
          onSelectExperiment={() => {}}
        />
      );

      const badge = await screen.findByTestId('rsi-qualitative-badge');
      expect(badge).toHaveTextContent(expectedLabel);
      expect(badge).toHaveAttribute('data-rsi-band', expectedBandId);
      expect(badge.className).toContain(expectedTextClass);
      expect(badge.className).toContain(expectedBorderClass);
      expect(badge.className).toContain(expectedBgClass);

      // Numeric RSI readout remains unchanged
      expect(screen.getByText(score.toFixed(3))).toBeInTheDocument();

      // Legend displays all 5 bands and agrees strictly with the active badge
      const legend = screen.getByTestId('rsi-qualitative-legend');
      expect(legend).toBeInTheDocument();
      for (const band of RSI_QUALITATIVE_BANDS) {
        const legendItem = screen.getByTestId(`rsi-legend-band-${band.id}`);
        expect(legendItem).toHaveTextContent(band.rangeLabel);
        expect(legendItem).toHaveTextContent(band.label);
        expect(legendItem.className).toContain(band.badgeClass);
        expect(legendItem).toHaveAttribute('data-active', band.id === expectedBandId ? 'true' : 'false');
      }

      // Per-comparison stability status badges remain intact regardless of RSI color band
      const stableRowBadge = screen.getByText('STABLE', { selector: 'span' });
      expect(stableRowBadge.className).toContain('text-emerald-400');
      const inconclusiveRowBadge = screen.getByText('INCONCLUSIVE', { selector: 'span' });
      expect(inconclusiveRowBadge.className).toContain('text-amber-300');
      const unstableRowBadge = screen.getByText('UNSTABLE', { selector: 'span' });
      expect(unstableRowBadge.className).toContain('text-orange-400');
      const reversalRowBadge = screen.getByText('DIRECTIONAL REVERSAL', { selector: 'span' });
      expect(reversalRowBadge.className).toContain('text-rose-300');
    }
  );

  it('InterpretationView Card D styles [0.20, 0.39] Unstable RSI category in orange distinct from [0.40, 0.59] amber', async () => {
    const mockReport = (score: number): ReportPreview => ({
      experiment_id: `exp-interp-${score}`,
      experiment_name: `Interpretation RSI ${score}`,
      execution_mode: 'full_archive',
      generated_at_utc: '2026-01-01T00:00:00Z',
      markdown: '# Report\n',
      json_report: {
        section_2_study_region_and_period: {
          region_name: 'Bay of Bengal',
          period: '2021-01-01 to 2025-12-31',
        },
        section_5_baseline_scientific_result: { trend: 0.02, p_value: 0.01 },
        section_7_stability_results: { directional_reversals_count: 0, comparisons: [] },
        section_8_rsi_and_attribution: {
          rsi_final: score,
          rsi_qualitative: backendCategorizeRsi(score),
          attribution: {
            dominant_dimension: 'temporal_aggregation',
            weight_temporal: 0.85,
            weight_spatial: 0.15,
            temporal_impact: 0.012,
            spatial_impact: 0.002,
          },
        },
      },
    } as unknown as ReportPreview);

    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValueOnce(mockReport(0.30));
    renderWithQuery(
      <InterpretationView
        experimentId="exp-interp-0.3"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        onNavigate={() => {}}
      />
    );
    const cat30 = await screen.findByTestId('interpretation-rsi-category');
    expect(cat30).toHaveTextContent('Unstable (Provisional guidance)');
    expect(cat30.className).toContain('text-orange-400');
    expect(screen.getByText('0.3000')).toBeInTheDocument();

    cleanup();
    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValueOnce(mockReport(0.40));
    renderWithQuery(
      <InterpretationView
        experimentId="exp-interp-0.4"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        onNavigate={() => {}}
      />
    );
    const cat40 = await screen.findByTestId('interpretation-rsi-category');
    expect(cat40).toHaveTextContent('Representation-Sensitive (Provisional guidance)');
    expect(cat40.className).toContain('text-amber-400');
  });
});
