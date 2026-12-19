import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { test, expect, type Page } from '@playwright/test';

/**
 * Phase 3 — production-build scientific presentation verification.
 *
 * Verifies that canonical governance values, capability metadata, the six
 * stability categories, reference/live separation and RSI source labels are
 * present in the built UI at every required viewport width.
 */

const outDir = fileURLToPath(new URL('../../docs/validation/phase3-assets', import.meta.url));
const EXP_ID = 'exp_phase3_e2e';
const MANIFEST = 'a'.repeat(64);

const experiment = {
  experiment_id: EXP_ID,
  name: 'Phase 3 production verification experiment',
  status: 'COMPLETED',
  is_full_success: true,
  is_partial_scientific_failure: false,
  created_at_utc: '2026-01-01T00:00:00Z',
  manifest_hash: MANIFEST,
  global_seed: 42,
  execution_mode: 'synthetic',
  overall_stability: 'INCONCLUSIVE',
  rsi_score: 0.5123,
  latest_replay_status: 'VERIFIED',
};

const capabilities = {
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

const results = {
  experiment_id: EXP_ID,
  summary: experiment,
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
  },
  manifest_hash: MANIFEST,
  rsi: {
    rsi_final: 0.5123,
    rsi_raw: 0.5123,
    rsi_temporal: 0.5123,
    rsi_spatial: null,
    rsi_sampling: null,
    rsi_dimension_equal: 0.5123,
    dimension_weights_in_rsi: { temporal_resolution: 1 },
    coverage_ratio: 1,
    valid_representations_count: 2,
    has_directional_reversal: false,
    reversal_penalty_applied: false,
    scores_by_rep: { REP_1: 0.5, REP_2: 0.52 },
    qualitative_category: 'Representation-Sensitive',
    interpretation: 'Provisional descriptive result.',
  },
  multidimensional_attribution: {
    temporal_impact: 0.001,
    spatial_impact: null,
    sampling_impact: null,
    weight_temporal: 1,
    weight_spatial: null,
    weight_sampling: null,
    dominant_dimension: 'temporal_resolution',
    max_discrepancy_rep: 'REP_1',
    max_discrepancy_delta: 0.001,
    temporal_reps_evaluated: ['REP_1', 'REP_2'],
    spatial_reps_evaluated: [],
    sampling_reps_evaluated: [],
    single_attributions: {},
    attribution_statement: 'Temporal aggregation is the only evaluated dimension.',
    limitations: 'One-factor-at-a-time description; not causal.',
  },
};

const report = {
  experiment_id: EXP_ID,
  experiment_name: experiment.name,
  execution_mode: 'synthetic',
  generated_at_utc: '2026-01-01T00:05:00Z',
  markdown: '# Phase 3 report\n',
  json_report: {
    section_1_project_and_research_question: { project_title: 'Phase 3 verification' },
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
        dominant_dimension: 'temporal_resolution',
        weight_temporal: 1,
        temporal_impact: 0.001,
      },
    },
  },
};

async function stubApi(page: Page): Promise<void> {
  await page.route(/\/api\/v1\/experiments\?limit=50$/, (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([experiment]) })
  );
  await page.route(/\/api\/v1\/experiments\/history.*$/, (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ items: [experiment], total: 1, limit: 15, offset: 0, has_more: false }),
    })
  );
  await page.route(/\/api\/v1\/representations\/capabilities$/, (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(capabilities) })
  );
  await page.route(new RegExp(`/api/v1/experiments/${EXP_ID}/status$`), (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        experiment_id: EXP_ID,
        status: 'COMPLETED',
        is_terminal: true,
        events_count: 0,
        completed_representations: 3,
        total_representations: 3,
        completed_comparisons: 2,
        total_comparisons: 2,
        current_stage: 'COMPLETED',
        stage_label: 'Completed',
        started_at_utc: '2026-01-01T00:00:00Z',
        last_updated_utc: '2026-01-01T00:05:00Z',
        completed_at_utc: '2026-01-01T00:05:00Z',
        elapsed_seconds: 300,
        bootstrap_replications: 200,
      }),
    })
  );
  await page.route(new RegExp(`/api/v1/experiments/${EXP_ID}/events$`), (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
  );
  await page.route(new RegExp(`/api/v1/experiments/${EXP_ID}/results$`), (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(results) })
  );
  await page.route(new RegExp(`/api/v1/experiments/${EXP_ID}/report$`), (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(report) })
  );
  await page.route(new RegExp(`/api/v1/experiments/${EXP_ID}/provenance$`), (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{}' })
  );
  await page.route(new RegExp(`/api/v1/experiments/${EXP_ID}/artifacts$`), (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
  );
  await page.route(new RegExp(`/api/v1/experiments/${EXP_ID}/replay-jobs.*$`), (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
  );
  await page.route(/\/api\/v1\/controlled-investigations.*$/, (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
  );
  await page.route(/\/api\/v1\/evidence\/configurations.*$/, (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
  );
  await page.route(/\/api\/v1\/dataset\/info.*$/, (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{}' })
  );
}

test.beforeAll(() => {
  fs.mkdirSync(outDir, { recursive: true });
});

async function capture(page: Page, name: string): Promise<void> {
  await page.screenshot({ path: path.join(outDir, name), fullPage: true });
}

test('Phase 3 scientific disclosures and RSI sources render at every required width', async ({ page }) => {
  const apiKey = process.env.OCEANX_E2E_API_KEY;
  if (!apiKey) throw new Error('OCEANX_E2E_API_KEY is required for Phase 3 E2E.');

  await page.addInitScript(
    ([key]) => {
      sessionStorage.setItem('oceanx_session_credentials', JSON.stringify({ apiKey: key }));
    },
    [apiKey]
  );
  await stubApi(page);

  const pageErrors: string[] = [];
  page.on('pageerror', (err) => pageErrors.push(String(err)));

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/?tab=dashboard&exp=${EXP_ID}`);
  await expect(page.getByTestId('auth-session-button')).toContainText('Session');
  await expect(page.getByTestId('scientific-scope-disclosure')).toBeVisible();
  await expect(page.getByTestId('scientific-scope-reported-rsi')).toHaveText(
    '0.5995581764290283'
  );
  await expect(page.getByTestId('scientific-scope-withdrawn-rsi')).toHaveText(
    '0.5959143907173985'
  );
  await expect(page.getByTestId('scientific-scope-withdrawn-rsi-box')).toContainText(
    'Withdrawn value: no traceable origin (SDR-010)'
  );
  await expect(page.getByTestId('scientific-scope-disclosure')).toContainText(
    'Canonical API metadata'
  );
  await expect(page.getByTestId('scientific-scope-information-classes')).toContainText(
    'Information classes'
  );
  await expect(page.getByTestId('scientific-scope-information-class-source_catalogue')).toContainText(
    'Catalogue availability is not proof that records were ingested'
  );
  await expect(page.getByTestId('scientific-scope-rsi-distinction')).toContainText(
    'no computation produces it, so it is withdrawn (SDR-010)'
  );
  await expect(page.getByTestId('dashboard-reference-grid-badge')).toBeVisible();
  await expect(page.getByTestId('demonstration-stepper')).toContainText(
    'Reference guide — not a live result'
  );
  await capture(page, 'dashboard-disclosure-1440x1000.png');

  await page.getByRole('button', { name: 'Representations', exact: true }).click();
  await expect(page.getByTestId('representation-count-strip')).toContainText(
    'Standard OAT suite (documented): 5'
  );
  const strip = page.getByTestId('representation-count-strip');
  await expect(strip).toContainText('Configured defaults (documented): 8');
  await expect(strip).toContainText('Executed representations: 3');
  await expect(strip).toContainText('Completed comparisons: 2 of 2');
  await expect(page.getByTestId('representation-capability-depth_regime')).toContainText(
    'PARTIALLY SUPPORTED'
  );
  await capture(page, 'representations-counts-and-guide-1440x1000.png');

  await page.getByRole('button', { name: 'Stability Analysis', exact: true }).click();
  await expect(page.getByTestId('stability-category-summary')).toBeVisible();
  for (const label of [
    'stable',
    'unstable',
    'inconclusive',
    'directional_reversal',
    'unsupported',
    'missing_or_ineligible',
  ]) {
    await expect(page.getByTestId(`stability-category-${label}`)).toBeVisible();
  }
  await expect(page.getByTestId('rsi-source-label').first()).toHaveAttribute(
    'data-rsi-source',
    'experiment_comparisons'
  );
  await page.getByText('REP_1 vs REP_0').click();
  await expect(page.getByTestId('method-b-disclosure-REP_0_vs_REP_1')).toContainText(
    'Neither method is claimed more accurate or superior'
  );
  await capture(page, 'stability-six-categories-1440x1000.png');

  await page.getByRole('button', { name: 'Interpretation', exact: true }).click();
  await expect(page.getByText(/EXPERIMENT REPORT RSI/)).toBeVisible();
  await expect(page.getByTestId('rsi-source-label')).toHaveAttribute(
    'data-rsi-source',
    'experiment_comparisons'
  );
  await capture(page, 'interpretation-report-rsi-1440x1000.png');

  await page.getByRole('button', { name: 'Reports', exact: true }).click();
  await expect(page.getByTestId('report-reference-live-note')).toBeVisible();
  await expect(page.getByText(/Report RSI \(Option A, not canonical\)/)).toBeVisible();
  await capture(page, 'reports-reference-live-1440x1000.png');

  await page.getByRole('button', { name: 'Configure Experiment', exact: true }).click();
  await expect(page.getByTestId('configure-method-sampling-disclosure')).toContainText('PCG64');
  await expect(page.getByTestId('configure-method-sampling-disclosure')).toContainText(
    'replace=False'
  );
  await expect(page.getByTestId('configure-representation-counts')).toContainText(
    'Configured defaults: 8'
  );
  await expect(page.getByTestId('configure-capability-temporal_resolution')).toContainText(
    'Fully executable'
  );
  await expect(page.getByTestId('configure-capability-temporal_resolution')).toHaveAttribute(
    'data-capability-source',
    'canonical_api'
  );
  await expect(page.getByTestId('configure-capability-spatial_subdomain')).toContainText(
    'Fully executable'
  );
  await expect(page.getByTestId('configure-method-sampling-disclosure')).toContainText(
    'Neither method is claimed more accurate or superior'
  );
  await capture(page, 'configure-method-sampling-1440x1000.png');

  for (const width of [320, 390, 1024, 1280, 1440, 1920]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.waitForTimeout(250);

    for (const tabLabel of [
      'Overview',
      'Representations',
      'Stability Analysis',
      'Attribution',
      'Interpretation',
      'Reports',
      'Configure Experiment',
      'Experiments',
    ]) {
      await page.getByRole('button', { name: tabLabel, exact: true }).first().click();
      await page.waitForTimeout(350);
      if (tabLabel === 'Overview') {
        await expect(page.getByTestId('scientific-scope-information-classes')).toBeVisible();
        await expect(page.getByTestId('dashboard-reference-grid-badge')).toBeVisible();
        await capture(page, `scientific-scope-${width}x1000.png`);
      }
      const layout = await page.evaluate(() => ({
        viewport: window.innerWidth,
        scrollWidth: document.documentElement.scrollWidth,
      }));
      expect(
        layout.scrollWidth,
        `${tabLabel} document overflow at ${width}px (viewport ${layout.viewport})`
      ).toBeLessThanOrEqual(width + 1);
    }
  }

  expect(pageErrors, `unexpected page errors: ${pageErrors.join(' | ')}`).toEqual([]);
});
