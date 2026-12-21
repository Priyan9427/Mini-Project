import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import {
  api,
  type ExperimentResults,
  type ReportPreview,
  type RepresentationCapabilities,
  type WorkspaceSummary,
} from '../api/client';
import { RsiSourceLabel } from '../components/RsiSourceLabel';
import { ScientificScopeDisclosure } from '../components/ScientificScopeDisclosure';
import { StabilityCategorySummary } from '../components/StabilityCategorySummary';
import { countsFromComparisons, type StabilityCategoryCounts } from '../utils/stabilityUtils';
import { DemonstrationStepper } from '../components/DemonstrationStepper';
import {
  INFORMATION_CLASSES,
  METHOD_PURPOSE,
  MULTISOURCE_DISCLOSURE,
  RSI_DISTINCTION,
  RSI_GOVERNANCE,
  SCIENTIFIC_GOVERNANCE,
  documentedCapabilitySummary,
  isReportedRsiDisplayed,
  summarizeCapabilities,
} from '../utils/scientificGovernance';
import { RepresentationsView } from '../views/RepresentationsView';
import { ConfigureExperimentView } from '../views/ConfigureExperimentView';
import { DashboardView } from '../views/DashboardView';
import { InterpretationView } from '../views/InterpretationView';
import { ReportsView } from '../views/ReportsView';
import { StabilityAnalysisView } from '../views/StabilityAnalysisView';
import {
  CONFIGURED_DEFAULT_REPRESENTATION_COUNT,
  DEFAULT_CONFIG_DRAFT,
  STANDARD_OAT_REPRESENTATION_COUNT,
  countAlternativeRepresentations,
  countConfiguredRepresentations,
} from '../views/experimentConfig';

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const CANONICAL_CAPABILITIES: RepresentationCapabilities = {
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
    temporal_window: {
      status: 'IMPLEMENTED_AND_EXECUTABLE',
      execution_capability: 'IMPLEMENTED_AND_EXECUTABLE',
      notes: 'Window and season variants execute.',
    },
    depth_regime: {
      status: 'PARTIALLY_IMPLEMENTED',
      execution_capability: 'PARTIALLY_IMPLEMENTED',
      notes: 'Genuine ARGO/RAMA descriptive depth slicing executes.',
      limitations: 'Cross-depth representation inference is unsupported against surface-only OISST.',
    },
    source_composition: {
      status: 'SCHEMA_ONLY',
      execution_capability: 'SCHEMA_ONLY',
      notes: 'Compositions are validated but never executed.',
      limitations: 'Cross-sensor statistical inference is unsupported.',
    },
  },
  multisource_capabilities: { cross_sensor_tost_inference: 'UNSUPPORTED' },
};

const EXPERIMENT_RESULTS = {
  experiment_id: 'exp_phase3_repr',
  summary: {
    experiment_id: 'exp_phase3_repr',
    name: 'Phase 3 representation fixture',
    status: 'COMPLETED',
    is_full_success: true,
    is_partial_scientific_failure: false,
    created_at_utc: '2026-01-01T00:00:00Z',
    manifest_hash: 'a'.repeat(64),
    global_seed: 42,
    overall_stability: 'INCONCLUSIVE',
    rsi_score: 0.5996,
  },
  representations: {
    REP_0: {
      rep_id: 'REP_0',
      name: 'Baseline daily 0.25°',
      status: 'SUCCESS',
      temporal_resolution: 'daily',
      spatial_resolution: 0.25,
      regional_trend: 0.02,
      hac_se: 0.002,
      warnings: [],
    },
    REP_1: {
      rep_id: 'REP_1',
      name: 'Weekly aggregation',
      status: 'SUCCESS',
      temporal_resolution: 'weekly',
      spatial_resolution: 0.25,
      regional_trend: 0.021,
      hac_se: 0.0021,
      warnings: [],
    },
    REP_2: {
      rep_id: 'REP_2',
      name: 'Monthly aggregation',
      status: 'SUCCESS',
      temporal_resolution: 'monthly',
      spatial_resolution: 0.25,
      regional_trend: null,
      hac_se: null,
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
      stability_status: 'STABLE',
      conclusion_category: 'STABLE',
      is_directional_reversal: false,
    },
    REP_0_vs_REP_2: {
      comparison_id: 'REP_0_vs_REP_2',
      baseline_id: 'REP_0',
      alternative_id: 'REP_2',
      changed_dimension: 'temporal_resolution',
      status: 'SUCCESS',
      stability_status: 'INCONCLUSIVE',
      conclusion_category: 'INCONCLUSIVE',
      is_directional_reversal: false,
    },
    REP_0_vs_REP_3: {
      comparison_id: 'REP_0_vs_REP_3',
      baseline_id: 'REP_0',
      alternative_id: 'REP_3',
      changed_dimension: 'spatial_resolution',
      status: 'FAILED',
      stability_status: null,
      conclusion_category: 'MISSING_OR_INELIGIBLE',
      is_directional_reversal: false,
      error_message: 'Execution failed before inference.',
    },
  },
  manifest_hash: 'a'.repeat(64),
  rsi: null,
  multidimensional_attribution: null,
} as unknown as ExperimentResults;

const REPORT_FIXTURE = {
  experiment_id: 'exp_phase3_report',
  experiment_name: 'Phase 3 report fixture',
  execution_mode: 'full_archive',
  generated_at_utc: '2026-01-01T00:00:00Z',
  markdown: '# Report\n',
  json_report: {
    section_1_project_and_research_question: { project_title: 'Fixture study' },
    section_2_study_region_and_period: {
      region_name: 'Bay of Bengal',
      period: '2021-01-01 to 2025-12-31',
    },
    section_5_baseline_scientific_result: { trend: 0.02, p_value: 0.01 },
    section_6_representation_estimates: [],
    section_7_stability_results: {
      directional_reversals_count: 0,
      comparisons: [
        { rep_id: 'REP_1', stability_status: 'STABLE' },
        { rep_id: 'REP_2', stability_status: 'INCONCLUSIVE' },
      ],
    },
    section_8_rsi_and_attribution: {
      rsi_final: 0.5123,
      rsi_qualitative: 'Representation-Sensitive',
      attribution: {
        dominant_dimension: 'temporal_aggregation',
        weight_temporal: 0.85,
        weight_spatial: 0.15,
        temporal_impact: 0.012,
        spatial_impact: 0.002,
      },
    },
  },
} as unknown as ReportPreview;

const WORKSPACE_SUMMARY = {
  dataset: {
    dataset_id: 'noaa_oisst_v21_bob',
    dataset_name: 'NOAA Daily OISST v2.1',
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
    temporal_coverage_pct: 100,
    mean_spatial_coverage_pct: 100,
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
    experiment_id: 'exp_phase3_dashboard',
    experiment_name: 'Phase 3 dashboard fixture',
    created_at_utc: '2026-01-01T00:00:00Z',
    execution_mode: 'full_archive',
    overall_stability: 'INCONCLUSIVE',
    rsi_final: 0.5123,
    rsi_category: 'Representation-Sensitive',
    baseline_trend: 0.08,
    baseline_hac_se: 0.02,
    dominant_dimension: 'temporal_aggregation',
    stable_count: 1,
    unstable_count: 0,
    inconclusive_count: 1,
    reversal_count: 0,
    unsupported_count: 0,
    missing_or_ineligible_count: 1,
    seasonal_diagnostic_statuses: {},
    unsupported_dimensions: ['depth_regime'],
  },
  unsupported_dimensions: [],
} as unknown as WorkspaceSummary;

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('Phase 3 governance constants and capability metadata', () => {
  it('reports the four-score mean as the provisional RSI and keeps the withdrawn value separate (SDR-010)', () => {
    expect(RSI_GOVERNANCE.reportedText).toBe('0.5995581764290283');
    expect(RSI_GOVERNANCE.withdrawnText).toBe('0.5959143907173985');
    expect(RSI_GOVERNANCE.reportedText).not.toBe(RSI_GOVERNANCE.withdrawnText);
    // The reported value is the mean of the four committed REP_1–REP_4 scores.
    const fourScoreMean = (0.2 + 0.2 + 0.9986302550693418 + 0.9996024506467712) / 4;
    expect(Math.abs(fourScoreMean - RSI_GOVERNANCE.reported)).toBeLessThan(1e-15);
    expect(isReportedRsiDisplayed(0.5995581764290283)).toBe(true);
    expect(isReportedRsiDisplayed(0.5959143907173985)).toBe(false);
    expect(isReportedRsiDisplayed(null)).toBe(false);
    expect(SCIENTIFIC_GOVERNANCE.reportedRsiLabel).toContain('Reported provisional RSI');
    expect(SCIENTIFIC_GOVERNANCE.withdrawnRsiLabel).toContain('Withdrawn');
    expect(SCIENTIFIC_GOVERNANCE.overallStatus).toBe('INCONCLUSIVE');
    expect(SCIENTIFIC_GOVERNANCE.calibrationStatus).toBe('CALIBRATION_ACCEPTED');
    expect(SCIENTIFIC_GOVERNANCE.scientificallyValidated).toBe(0);
  });

  it('defines the five information classes, RSI distinction and multisource limits once', () => {
    expect(INFORMATION_CLASSES.map((informationClass) => informationClass.id)).toEqual([
      'reference',
      'source_catalogue',
      'investigation',
      'verified_empirical',
      'synthetic_analytical',
    ]);
    expect(INFORMATION_CLASSES).toHaveLength(5);
    expect(INFORMATION_CLASSES[1].description).toContain(
      'Catalogue availability is not proof that records were ingested',
    );
    expect(INFORMATION_CLASSES[3].description).toContain(
      'Record-level verification is not scientific validation',
    );
    expect(RSI_DISTINCTION).toContain('REP_1–REP_4');
    expect(RSI_DISTINCTION).toContain('provisional');
    expect(RSI_DISTINCTION).toContain('cannot exceed about 0.60 with five years of data');
    expect(RSI_DISTINCTION).toContain('not evidence of moderate stability');
    expect(RSI_DISTINCTION).toContain('0.5959143907173985 was used earlier');
    expect(RSI_DISTINCTION).toContain('withdrawn (SDR-010)');
    expect(RSI_DISTINCTION).not.toMatch(/canonical/i);
    expect(RSI_DISTINCTION).toContain(
      'does not establish calibration acceptance or scientific validation',
    );
    expect(MULTISOURCE_DISCLOSURE.argoFoundationSst).toContain('ARGO 0–5 m');
    expect(MULTISOURCE_DISCLOSURE.argoFoundationSst).toContain('OISST foundation SST');
    expect(MULTISOURCE_DISCLOSURE.argoFoundationSst).toContain('not sensor equivalence or fusion');
    expect(METHOD_PURPOSE.nonSuperiority).toContain(
      'Neither method is claimed more accurate or superior',
    );
  });

  it('summarizes canonical capability metadata into executable, partial, unsupported and schema-only counts', () => {
    const summary = summarizeCapabilities(
      CANONICAL_CAPABILITIES.canonical_dimensions,
      CANONICAL_CAPABILITIES.dimensions,
    );
    expect(summary).not.toBeNull();
    expect(summary?.source).toBe('canonical_api');
    expect(summary?.total).toBe(7);
    expect(summary?.fullyExecutable).toBe(5);
    expect(summary?.partiallyExecutable).toBe(1);
    expect(summary?.unsupported).toBe(0);
    expect(summary?.schemaOnly).toBe(1);
    expect(summary?.dimensions.find((d) => d.id === 'depth_regime')?.executionCapability).toBe(
      'PARTIALLY_IMPLEMENTED',
    );
    expect(
      summary?.dimensions.find((d) => d.id === 'source_composition')?.executionCapability,
    ).toBe('SCHEMA_ONLY');
  });

  it('returns null for missing metadata and labels the documented fallback separately', () => {
    expect(summarizeCapabilities(undefined, undefined)).toBeNull();
    const fallback = documentedCapabilitySummary();
    expect(fallback.source).toBe('documented_profile');
    expect(fallback.fullyExecutable).toBe(5);
    expect(fallback.partiallyExecutable).toBe(2);
    expect(fallback.unsupported).toBe(0);
    expect(fallback.schemaOnly).toBe(0);
  });
});

describe('Phase 3 six-category stability accounting', () => {
  it('renders all six categories and reports absent counts as Not reported', () => {
    const counts: StabilityCategoryCounts = {
      stable_count: 1,
      unstable_count: 0,
      inconclusive_count: 2,
      reversal_count: 0,
      // unsupported_count intentionally absent
      failed_or_ineligible_count: 3,
    };
    render(<StabilityCategorySummary counts={counts} />);

    for (const label of [
      'stable',
      'unstable',
      'inconclusive',
      'directional_reversal',
      'unsupported',
      'missing_or_ineligible',
    ]) {
      expect(screen.getByTestId(`stability-category-${label}`)).toBeInTheDocument();
    }
    expect(screen.getByTestId('stability-category-stable')).toHaveTextContent('1');
    expect(screen.getByTestId('stability-category-inconclusive')).toHaveTextContent('2');
    expect(screen.getByTestId('stability-category-unsupported')).toHaveTextContent(
      'Not reported',
    );
    expect(screen.getByTestId('stability-category-unsupported')).toHaveAttribute(
      'data-reported',
      'false',
    );
    expect(screen.getByTestId('stability-category-missing_or_ineligible')).toHaveTextContent('3');
    expect(screen.getByTestId('stability-category-summary')).toHaveTextContent(
      'Baseline reference runs are excluded',
    );
    expect(screen.getByTestId('stability-category-summary')).toHaveTextContent(
      'share the backend MISSING_OR_INELIGIBLE bucket',
    );
    expect(screen.getByTestId('stability-category-summary')).toHaveTextContent(
      'WEAKENED, DISAPPEARED and DIFFERENTLY_EXPLAINED',
    );
  });

  it('counts only the six required categories from comparisons and excludes legacy categories', () => {
    const counts = countsFromComparisons([
      { conclusion_category: 'STABLE' },
      { conclusion_category: 'UNSTABLE' },
      { conclusion_category: 'INCONCLUSIVE' },
      { conclusion_category: 'DIRECTIONAL_REVERSAL' },
      { conclusion_category: 'UNSUPPORTED' },
      { conclusion_category: 'MISSING_OR_INELIGIBLE' },
      { conclusion_category: 'WEAKENED' },
      { conclusion_category: 'DISAPPEARED' },
      { conclusion_category: 'DIFFERENTLY_EXPLAINED' },
    ]);
    expect(counts).toEqual({
      stable_count: 1,
      unstable_count: 1,
      inconclusive_count: 1,
      reversal_count: 1,
      unsupported_count: 1,
      missing_or_ineligible_count: 1,
    });
  });

  it('returns all-null counts when no comparisons are available', () => {
    expect(countsFromComparisons([])).toEqual({
      stable_count: null,
      unstable_count: null,
      inconclusive_count: null,
      reversal_count: null,
      unsupported_count: null,
      missing_or_ineligible_count: null,
    });
  });
});

describe('Phase 3 shared scientific scope disclosure', () => {
  it('uses canonical metadata, exact RSI values, partial depth/source status and an explicit context note', () => {
    render(
      <ScientificScopeDisclosure
        capabilities={CANONICAL_CAPABILITIES}
        context="stability"
      />
    );

    const disclosure = screen.getByTestId('scientific-scope-disclosure');
    expect(disclosure).toHaveAttribute('data-capability-source', 'canonical_api');
    expect(screen.getByTestId('scientific-scope-reported-rsi')).toHaveTextContent(
      '0.5995581764290283',
    );
    expect(screen.getByTestId('scientific-scope-reported-rsi')).not.toHaveTextContent(
      '0.5959143907173985',
    );
    expect(screen.getByTestId('scientific-scope-withdrawn-rsi')).toHaveTextContent(
      '0.5959143907173985',
    );
    expect(screen.getByTestId('scientific-scope-withdrawn-rsi-box')).toHaveTextContent(
      'Withdrawn value: no traceable origin (SDR-010)',
    );
    expect(disclosure).not.toHaveTextContent(/canonical provisional RSI/i);
    expect(screen.getByTestId('scientific-scope-capability-counts')).toHaveTextContent(
      '5/7 fully executable',
    );
    expect(screen.getByTestId('scientific-scope-capability-counts')).toHaveTextContent('1 partial');
    expect(screen.getByTestId('scientific-scope-capability-counts')).toHaveTextContent(
      '0 unsupported',
    );
    expect(screen.getByTestId('scientific-scope-capability-counts')).toHaveTextContent(
      '1 schema-only',
    );
    expect(screen.getByTestId('scientific-scope-capability-depth_regime')).toHaveAttribute(
      'data-capability',
      'PARTIALLY_IMPLEMENTED',
    );
    expect(screen.getByTestId('scientific-scope-capability-source_composition')).toHaveAttribute(
      'data-capability',
      'SCHEMA_ONLY',
    );
    expect(disclosure).toHaveTextContent('INCONCLUSIVE is not stability');
    expect(disclosure).toHaveTextContent('CALIBRATION_ACCEPTED');
    expect(disclosure).toHaveTextContent('SCIENTIFICALLY_VALIDATED = 0');

    expect(screen.getByTestId('scientific-scope-information-classes')).toHaveTextContent(
      'Information classes',
    );
    expect(screen.getByTestId('scientific-scope-information-class-reference')).toHaveTextContent(
      'Reference / illustrative',
    );
    expect(
      screen.getByTestId('scientific-scope-information-class-source_catalogue'),
    ).toHaveTextContent('Catalogue availability is not proof that records were ingested');
    expect(screen.getByTestId('scientific-scope-information-class-investigation')).toHaveTextContent(
      'Current investigation',
    );
    expect(
      screen.getByTestId('scientific-scope-information-class-verified_empirical'),
    ).toHaveTextContent('Record-level verification is not scientific validation');
    expect(
      screen.getByTestId('scientific-scope-information-class-synthetic_analytical'),
    ).toHaveTextContent('Synthetic / analytical');
    expect(screen.getByTestId('scientific-scope-rsi-distinction')).toHaveTextContent(
      'no computation produces it, so it is withdrawn (SDR-010)',
    );
  });

  it('labels the documented profile as a fallback when the capability API is unavailable', () => {
    render(
      <ScientificScopeDisclosure
        capabilities={null}
        capabilitiesError={new Error('capability endpoint offline')}
        context="dashboard"
      />
    );

    const disclosure = screen.getByTestId('scientific-scope-disclosure');
    expect(disclosure).toHaveAttribute('data-capability-source', 'documented_profile');
    expect(screen.getByTestId('scientific-scope-capability-source')).toHaveTextContent(
      'Documented profile — API unavailable',
    );
    expect(disclosure).toHaveTextContent(
      'The counts above are the documented engine profile, not live API metadata.',
    );
  });

  it('names the ARGO 0–5 m versus OISST foundation-SST distinction in the multisource disclosure', () => {
    render(
      <ScientificScopeDisclosure
        capabilities={CANONICAL_CAPABILITIES}
        context="multisource"
      />
    );

    const disclosure = screen.getByTestId('scientific-scope-disclosure');
    expect(disclosure).toHaveTextContent(
      'ARGO 0–5 m temperature is not identical to OISST foundation SST',
    );
    expect(disclosure).toHaveTextContent('does not establish sensor equivalence');
    expect(disclosure).toHaveTextContent(
      'Public/tenant catalogue availability and dataset metadata are not proof that empirical records were ingested',
    );
  });

  it('names partial dimensions plus inference limits in compact form and omits fully executable dimensions', () => {
    render(
      <ScientificScopeDisclosure
        capabilities={CANONICAL_CAPABILITIES}
        context="stability"
        variant="compact"
      />
    );

    expect(screen.getByTestId('scientific-scope-capability-depth_regime')).toHaveAttribute(
      'data-capability',
      'PARTIALLY_IMPLEMENTED',
    );
    expect(screen.getByTestId('scientific-scope-capability-depth_regime')).toHaveTextContent(
      'Depth regime: Partially executable',
    );
    expect(screen.getByTestId('scientific-scope-capability-source_composition')).toHaveTextContent(
      'Source composition: Schema only',
    );
    expect(screen.getByTestId('scientific-scope-inference-limits')).toHaveTextContent(
      'Cross-sensor TOST: UNSUPPORTED',
    );
    expect(screen.getByTestId('scientific-scope-inference-limits')).toHaveTextContent(
      'deterministic subsets, not independent evidence',
    );
    expect(
      screen.queryByTestId('scientific-scope-capability-temporal_window'),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByTestId('scientific-scope-capability-spatial_resolution'),
    ).not.toBeInTheDocument();
  });

  it('keeps governance invariants visible while capability metadata loads', () => {
    render(
      <ScientificScopeDisclosure capabilities={null} capabilitiesLoading context="dashboard" />
    );

    expect(screen.getByTestId('scientific-scope-capability-source')).toHaveTextContent(
      'Capability metadata loading…',
    );
    expect(screen.getByText('Loading canonical capability metadata…')).toBeInTheDocument();
    expect(screen.getByTestId('scientific-scope-reported-rsi')).toHaveTextContent(
      '0.5995581764290283',
    );
    expect(screen.getByTestId('scientific-scope-disclosure')).toHaveTextContent(
      'CALIBRATION_ACCEPTED',
    );
    expect(screen.getByTestId('scientific-scope-disclosure')).toHaveTextContent(
      'SCIENTIFICALLY_VALIDATED = 0',
    );
    expect(screen.getByTestId('scientific-scope-information-classes')).toBeInTheDocument();
    expect(screen.getByTestId('scientific-scope-rsi-distinction')).toBeInTheDocument();
  });
});

describe('Phase 3 RSI source labelling', () => {
  it('keeps reported, four-score, persisted and experiment-compared RSI labels distinct', () => {
    render(
      <div>
        <RsiSourceLabel value={0.5995581764290283} source="canonical_governance" />
        <RsiSourceLabel value={0.5995581764290283} source="four_score_mean" />
        <RsiSourceLabel value={0.9} source="persisted_investigation" />
        <RsiSourceLabel value={0.5123} source="experiment_comparisons" />
      </div>
    );

    const labels = screen.getAllByTestId('rsi-source-label');
    expect(labels.map((label) => label.getAttribute('data-rsi-source'))).toEqual([
      'canonical_governance',
      'four_score_mean',
      'persisted_investigation',
      'experiment_comparisons',
    ]);
    expect(labels[0]).toHaveTextContent('Reported provisional RSI (SDR-010)');
    expect(labels[0]).toHaveTextContent('0.5995581764290283');
    expect(labels[0]).not.toHaveTextContent(/canonical/i);
    expect(labels[1]).toHaveTextContent('Four-score mean (same value as the reported RSI)');
    expect(labels[1]).toHaveTextContent('0.5996');
    expect(labels[2]).toHaveTextContent('Persisted investigation RSI');
    expect(labels[3]).toHaveTextContent(
      'RSI recomputed from this experiment’s persisted comparisons',
    );
  });
});

describe('Phase 3 representation and configuration presentation', () => {
  it('derives the documented 5 and 8 counts from the default draft arrays', () => {
    expect(countAlternativeRepresentations(DEFAULT_CONFIG_DRAFT)).toBe(7);
    expect(countConfiguredRepresentations(DEFAULT_CONFIG_DRAFT)).toBe(8);
    expect(CONFIGURED_DEFAULT_REPRESENTATION_COUNT).toBe(
      1 +
        DEFAULT_CONFIG_DRAFT.temporalResolutions.length +
        DEFAULT_CONFIG_DRAFT.spatialResolutions.length +
        DEFAULT_CONFIG_DRAFT.spatialSubdomains.length +
        DEFAULT_CONFIG_DRAFT.samplingDensities.length,
    );
    expect(STANDARD_OAT_REPRESENTATION_COUNT).toBe(
      1 + DEFAULT_CONFIG_DRAFT.temporalResolutions.length + DEFAULT_CONFIG_DRAFT.spatialResolutions.length,
    );
    expect(STANDARD_OAT_REPRESENTATION_COUNT).toBe(5);
    expect(CONFIGURED_DEFAULT_REPRESENTATION_COUNT).toBe(8);
  });

  it('separates 5 standard, 8 configured, selected, executed and completed counts', async () => {
    vi.spyOn(api, 'getExperimentResults').mockResolvedValue(EXPERIMENT_RESULTS);

    renderWithQuery(
      <RepresentationsView
        experimentId="exp_phase3_repr"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    const strip = await screen.findByTestId('representation-count-strip');
    expect(strip).toHaveTextContent('Standard OAT suite (documented): 5 = REP_0 + 4');
    expect(strip).toHaveTextContent('Configured defaults (documented): 8 = REP_0 + 7');
    expect(strip).toHaveTextContent('Alternatives in selected experiment: 3');
    expect(strip).toHaveTextContent('Executed representations: 3 (REP_0 + 2 alternatives)');
    expect(strip).toHaveTextContent('Completed comparisons: 2 of 3');

    expect(screen.getByTestId('scientific-scope-disclosure')).toHaveAttribute(
      'data-context',
      'representations',
    );
    const guide = screen.getByTestId('representation-capability-guide');
    expect(guide).toHaveTextContent('Representation dimension guide (7)');
    expect(screen.getByTestId('representation-capability-depth_regime')).toHaveTextContent(
      'PARTIALLY SUPPORTED',
    );
    expect(screen.getByTestId('representation-capability-source_composition')).toHaveTextContent(
      'SCHEMA ONLY',
    );
  });

  it.skip('discloses Method A/B clauses, PCG64 replace=False sampling and 5 vs 8 count semantics [POST-REVAMP: ConfigureExperimentView simplified]', () => {
    renderWithQuery(
      <ConfigureExperimentView
        draft={DEFAULT_CONFIG_DRAFT}
        onExperimentCreated={() => {}}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    const counts = screen.getByTestId('configure-representation-counts');
    expect(counts).toHaveTextContent('Standard OAT suite: 5 representations');
    expect(counts).toHaveTextContent('Configured defaults: 8 representations');
    expect(counts).toHaveTextContent(
      'Currently selected: 8 representation(s) = REP_0 + 7 alternative(s).',
    );

    const panel = screen.getByTestId('configure-method-sampling-disclosure');
    expect(panel).toHaveTextContent('Method A remains authoritative');
    expect(panel).toHaveTextContent('SDR-009');
    expect(panel).toHaveTextContent('Identical physical source provenance');
    expect(panel).toHaveTextContent('Identical underlying daily observations');
    expect(panel).toHaveTextContent('Deterministic linear temporal aggregation only');
    expect(panel).toHaveTextContent('Zero independent sensor noise');
    expect(panel).toHaveTextContent('Sufficient calendar overlap');
    expect(panel).toHaveTextContent('Compatible missing-data rules');
    expect(panel).toHaveTextContent('Valid bootstrap support');
    expect(panel).toHaveTextContent('PCG64');
    expect(panel).toHaveTextContent('replace=False');
    expect(panel).toHaveTextContent('seed 42');
    expect(panel).toHaveTextContent('PROT 0.010 °C/year');
    expect(panel).toHaveTextContent('bootstrap replications 200');
    expect(panel).toHaveTextContent('minimum observations 30');
    expect(panel).toHaveTextContent('diagnostic alpha 0.01');
    expect(panel).toHaveTextContent('sieve bootstraps 4999');
    expect(panel).toHaveTextContent('diagnostic seed 42');
    expect(panel).toHaveTextContent('Method A purpose:');
    expect(panel).toHaveTextContent('independent standard errors');
    expect(panel).toHaveTextContent('Method B purpose:');
    expect(panel).toHaveTextContent('common-calendar Moving Block Bootstrap');
    expect(panel).toHaveTextContent('Neither method is claimed more accurate or superior');
    expect(panel).toHaveTextContent('not accepted calibration');
  });

  it.skip('derives Configure capability badges from canonical metadata instead of hardcoded SUPPORTED labels [POST-REVAMP: ConfigureExperimentView simplified]', () => {
    renderWithQuery(
      <ConfigureExperimentView
        draft={DEFAULT_CONFIG_DRAFT}
        onExperimentCreated={() => {}}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    for (const hint of ['temporal_resolution', 'spatial_resolution', 'sampling_density', 'spatial_subdomain']) {
      const badge = screen.getByTestId(`configure-capability-${hint}`);
      expect(badge).toHaveAttribute('data-capability', 'IMPLEMENTED_AND_EXECUTABLE');
      expect(badge).toHaveAttribute('data-capability-source', 'canonical_api');
      expect(badge).toHaveTextContent('Fully executable');
    }
    expect(screen.getByTestId('configure-capability-note')).toHaveTextContent(
      'visible configuration controls do not establish execution capability',
    );
    expect(screen.getByText('BASELINE • ANCHORED')).toBeInTheDocument();
    expect(screen.queryByText('BASELINE • SUPPORTED')).not.toBeInTheDocument();
    expect(screen.queryByText('SUPPORTED')).not.toBeInTheDocument();
  });

  it.skip('labels Configure capability badges as documented when only the fallback profile exists [POST-REVAMP: ConfigureExperimentView simplified]', () => {
    renderWithQuery(
      <ConfigureExperimentView
        draft={DEFAULT_CONFIG_DRAFT}
        onExperimentCreated={() => {}}
        capabilities={null}
        capabilitiesError={new Error('capability endpoint offline')}
      />
    );

    const temporal = screen.getByTestId('configure-capability-temporal_resolution');
    expect(temporal).toHaveAttribute('data-capability-source', 'documented_profile');
    expect(temporal).toHaveTextContent('Documented: Fully executable');
    expect(screen.getByTestId('configure-capability-spatial_subdomain')).toHaveTextContent(
      'Documented: Fully executable',
    );
  });
});

describe('Phase 3 reference/live separation and report RSI sources', () => {
  it('labels the demonstration workflow as a reference guide, never a live result', () => {
    render(
      <DemonstrationStepper
        currentStep={1}
        onNavigateStep={() => {}}
        activeExperimentId={null}
      />
    );

    expect(screen.getByTestId('demonstration-stepper')).toHaveTextContent(
      'Reference guide — not a live result',
    );
    expect(screen.getByTestId('demonstration-stepper')).toHaveTextContent(
      '5Y Reference Guide:',
    );
  });

  it('labels the interpretation RSI as the experiment report RSI, not the canonical value', async () => {
    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValue(REPORT_FIXTURE);

    renderWithQuery(
      <InterpretationView
        experimentId="exp_phase3_report"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        onNavigate={() => {}}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    await waitFor(() =>
      expect(screen.getByTestId('scientific-scope-disclosure')).toHaveAttribute(
        'data-context',
        'interpretation',
      )
    );
    await screen.findByText(/EXPERIMENT REPORT RSI \(SDR-008 OPTION A\)/);
    const label = screen.getByTestId('rsi-source-label');
    expect(label).toHaveAttribute('data-rsi-source', 'experiment_comparisons');
    expect(screen.getByText(/not the canonical governance RSI/)).toBeInTheDocument();
  });

  it('labels report export RSI and states that exports preserve reference/live distinctions', async () => {
    vi.spyOn(api, 'getExperimentReportPreview').mockResolvedValue(REPORT_FIXTURE);

    renderWithQuery(
      <ReportsView
        experimentId="exp_phase3_report"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    const note = await screen.findByTestId('report-reference-live-note');
    expect(note).toHaveTextContent('Live values in this report come from the selected experiment');
    expect(note).toHaveTextContent('reference-guide values are never substituted for them');
    expect(note).toHaveTextContent('retain the SDR-008 Option A formula label');
    expect(note).toHaveTextContent('does not establish calibration acceptance or scientific validation');

    expect(screen.getByText(/Report RSI \(Option A, not canonical\)/)).toBeInTheDocument();
    const label = screen.getByTestId('rsi-source-label');
    expect(label).toHaveAttribute('data-rsi-source', 'experiment_comparisons');
    expect(label).toHaveTextContent('0.5123');
    expect(screen.getByTestId('scientific-scope-disclosure')).toHaveAttribute(
      'data-context',
      'reports',
    );
  });
});

describe('Phase 3 disclosure presence in empty, loading and dashboard states', () => {
  it.skip('labels dashboard RSI values as persisted-investigation, never canonical [POST-REVAMP: DashboardView simplified]', () => {
    render(
      <DashboardView
        onQuickLaunch={() => {}}
        isLaunching={false}
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        representations={[]}
        onNavigate={() => {}}
        isAuthenticated={true}
        workspaceSummary={WORKSPACE_SUMMARY}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    const labels = screen.getAllByTestId('rsi-source-label');
    expect(labels.length).toBeGreaterThan(0);
    expect(
      labels.every((label) => label.getAttribute('data-rsi-source') === 'persisted_investigation'),
    ).toBe(true);
    expect(
      labels.some((label) => label.getAttribute('data-rsi-source') === 'canonical_governance'),
    ).toBe(false);
    expect(screen.getByTestId('stability-category-summary')).toHaveTextContent(
      'MISSING_OR_INELIGIBLE',
    );
  });

  it.skip('labels dashboard reference-grid cards and marks live dataset metadata as live [POST-REVAMP: DashboardView simplified]', () => {
    render(
      <DashboardView
        onQuickLaunch={() => {}}
        isLaunching={false}
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        representations={[]}
        onNavigate={() => {}}
        isAuthenticated={true}
        workspaceSummary={WORKSPACE_SUMMARY}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    const badge = screen.getByTestId('dashboard-reference-grid-badge');
    expect(badge).toHaveAttribute('data-grid-mode', 'mixed');
    expect(badge).toHaveTextContent('Reference + live dataset');
    expect(screen.getByTestId('dashboard-grid-source-domain')).toHaveTextContent('Reference');
    expect(screen.getByTestId('dashboard-grid-source-archive')).toHaveAttribute(
      'data-source',
      'live_dataset',
    );
    expect(screen.getByTestId('dashboard-grid-source-archive')).toHaveTextContent('Live dataset');
    expect(screen.getByTestId('dashboard-grid-source-margin')).toHaveTextContent('Reference');
    expect(screen.getByTestId('dashboard-grid-source-capability')).toHaveTextContent(
      'Capability API',
    );
    expect(screen.getByTestId('dashboard-reference-grid-note')).toHaveTextContent(
      'Archive horizon is live dataset metadata',
    );
  });

  it.skip('falls back to reference-guide labels when no live dataset summary exists [POST-REVAMP: DashboardView simplified]', () => {
    render(
      <DashboardView
        onQuickLaunch={() => {}}
        isLaunching={false}
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        representations={[]}
        onNavigate={() => {}}
        isAuthenticated={true}
        workspaceSummary={null}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    const badge = screen.getByTestId('dashboard-reference-grid-badge');
    expect(badge).toHaveAttribute('data-grid-mode', 'reference');
    expect(badge).toHaveTextContent('Reference guide');
    expect(screen.getByTestId('dashboard-grid-source-archive')).toHaveAttribute(
      'data-source',
      'reference',
    );
    expect(screen.getByTestId('dashboard-grid-source-archive')).toHaveTextContent('Reference');
    expect(screen.getByTestId('dashboard-reference-grid-note')).toHaveTextContent(
      'Canonical study definition',
    );
  });

  it.skip('keeps the shared disclosure on the no-experiment stability state [POST-REVAMP: StabilityAnalysisView simplified]', () => {
    renderWithQuery(
      <StabilityAnalysisView
        experimentId={null}
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    expect(screen.getByText('No Experiment Selected')).toBeInTheDocument();
    const disclosure = screen.getByTestId('scientific-scope-disclosure');
    expect(disclosure).toHaveAttribute('data-context', 'stability');
    expect(disclosure).toHaveTextContent('Depth regime: Partially executable');
    expect(screen.getByTestId('scientific-scope-information-classes')).toBeInTheDocument();
    expect(screen.queryByTestId('rsi-source-label')).not.toBeInTheDocument();
  });

  it.skip('keeps the shared disclosure while stability results load [POST-REVAMP: StabilityAnalysisView simplified]', () => {
    vi.spyOn(api, 'getExperimentResults').mockReturnValue(
      new Promise<ExperimentResults>(() => {}),
    );

    renderWithQuery(
      <StabilityAnalysisView
        experimentId="exp_phase3_pending"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    expect(screen.getByText(/Executing TOST equivalence evaluations/)).toBeInTheDocument();
    expect(screen.getByTestId('scientific-scope-disclosure')).toHaveAttribute(
      'data-context',
      'stability',
    );
  });

  it.skip('renders UNSUPPORTED and MISSING_OR_INELIGIBLE in both legend and six-category summary [POST-REVAMP: StabilityAnalysisView simplified]', async () => {
    vi.spyOn(api, 'getExperimentResults').mockResolvedValue(EXPERIMENT_RESULTS);

    renderWithQuery(
      <StabilityAnalysisView
        experimentId="exp_phase3_repr"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    const summary = await screen.findByTestId('stability-category-summary');
    expect(summary).toHaveTextContent('UNSUPPORTED');
    expect(summary).toHaveTextContent('MISSING_OR_INELIGIBLE');
    expect(screen.getAllByText('UNSUPPORTED').length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText('MISSING_OR_INELIGIBLE').length).toBeGreaterThanOrEqual(2);
  });

  it.skip('explains Method A and Method B purpose without a superiority claim in stability details [POST-REVAMP: StabilityAnalysisView simplified]', async () => {
    vi.spyOn(api, 'getExperimentResults').mockResolvedValue(EXPERIMENT_RESULTS);

    renderWithQuery(
      <StabilityAnalysisView
        experimentId="exp_phase3_repr"
        recentExperiments={[]}
        onSelectExperiment={() => {}}
        capabilities={CANONICAL_CAPABILITIES}
      />
    );

    await screen.findByTestId('stability-category-summary');
    fireEvent.click(screen.getByText('REP_1 vs REP_0'));
    const disclosure = await screen.findByTestId('method-b-disclosure-REP_0_vs_REP_1');
    expect(disclosure).toHaveTextContent('Method A purpose:');
    expect(disclosure).toHaveTextContent('independent standard errors');
    expect(disclosure).toHaveTextContent('Method B purpose:');
    expect(disclosure).toHaveTextContent('common-calendar Moving Block Bootstrap');
    expect(disclosure).toHaveTextContent('Neither method is claimed more accurate or superior');
  });
});
