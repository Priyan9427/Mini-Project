import { test, expect, type Page } from '@playwright/test';

/**
 * Regression guard for the narrow-viewport overflow defects fixed in
 * ExecutionMonitorView, ReportsView, InterpretationView, ProvenanceView,
 * MultisourceView, and EvaluationPlatformView.
 *
 * The experiment list is replaced with two deliberately long names so every
 * experiment selector renders at its worst-case width. The completed status and
 * report-preview endpoints are stubbed so Execution Monitor and Interpretation
 * render their headers instead of an error early-return; without that, this
 * guard could pass without ever mounting the selectors it is meant to protect.
 */

const LONG_ONE = 'exp-responsive-long-1';
const LONG_TWO = 'exp-responsive-long-2';

const longExperiments = [
  {
    experiment_id: LONG_ONE,
    name: 'A very long experiment name that would otherwise force horizontal document overflow on a narrow screen',
    status: 'COMPLETED',
    is_full_success: true,
    is_partial_scientific_failure: false,
    created_at_utc: '2026-01-01T00:00:00Z',
    manifest_hash: 'a'.repeat(64),
    global_seed: 42,
    execution_mode: 'synthetic',
    overall_stability: 'STABLE',
    rsi_score: 0.99,
    latest_replay_status: 'VERIFIED',
  },
  {
    experiment_id: LONG_TWO,
    name: 'Another deliberately long experiment name for the selector regression guard',
    status: 'COMPLETED',
    is_full_success: true,
    is_partial_scientific_failure: false,
    created_at_utc: '2026-01-01T00:00:00Z',
    manifest_hash: 'b'.repeat(64),
    global_seed: 42,
    execution_mode: 'synthetic',
    overall_stability: 'STABLE',
    rsi_score: 0.99,
    latest_replay_status: 'VERIFIED',
  },
];

const tabs: Array<[string, string]> = [
  ['Overview', 'dashboard'],
  ['Dataset Explorer', 'dataset'],
  ['Multisource', 'sources'],
  ['Experiments', 'experiments'],
  ['Configure Experiment', 'configure'],
  ['Execution Monitor', 'monitor'],
  ['Representations', 'representations'],
  ['Stability Analysis', 'stability'],
  ['Attribution', 'attribution'],
  ['Interpretation', 'interpretation'],
  ['Provenance', 'provenance'],
  ['Reports', 'reports'],
  ['Research Workbench', 'workbench'],
  ['Evaluation', 'evaluation'],
];

const protectedSelectors: Array<{ tab: [string, string]; label: RegExp }> = [
  { tab: ['Execution Monitor', 'monitor'], label: /select monitored experiment/i },
  { tab: ['Reports', 'reports'], label: /select report experiment/i },
  { tab: ['Interpretation', 'interpretation'], label: /select interpretation experiment/i },
  { tab: ['Provenance', 'provenance'], label: /select provenance experiment/i },
];

async function stubExperimentDetailEndpoints(page: Page): Promise<void> {
  await page.route(new RegExp(`/api/v1/experiments/${LONG_ONE}/status$`), (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        experiment_id: LONG_ONE,
        status: 'COMPLETED',
        is_terminal: true,
        events_count: 0,
        completed_representations: 5,
        total_representations: 5,
        completed_comparisons: 4,
        total_comparisons: 4,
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
  await page.route(new RegExp(`/api/v1/experiments/${LONG_ONE}/events$`), (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
  );
  await page.route(new RegExp(`/api/v1/experiments/${LONG_ONE}/report$`), (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        experiment_id: LONG_ONE,
        experiment_name: longExperiments[0].name,
        execution_mode: 'synthetic',
        generated_at_utc: '2026-01-01T00:05:00Z',
        markdown: '# Responsive layout fixture',
        json_report: {},
      }),
    })
  );
}

test('every workspace tab stays within the 320, 375, 768, 1280 and 1920 px viewport', async ({
  page,
}) => {
  const apiKey = process.env.OCEANX_E2E_API_KEY;
  if (!apiKey) throw new Error('OCEANX_E2E_API_KEY is required for responsive layout E2E.');

  await page.addInitScript(
    ([key]) => {
      sessionStorage.setItem('oceanx_session_credentials', JSON.stringify({ apiKey: key }));
    },
    [apiKey]
  );

  await page.route(/\/api\/v1\/experiments\?limit=50$/, (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(longExperiments),
    })
  );
  await stubExperimentDetailEndpoints(page);

  const pageErrors: string[] = [];
  page.on('pageerror', (err) => pageErrors.push(String(err)));

  await page.goto(`/?tab=dashboard&exp=${LONG_ONE}`);
  await expect(page.getByTestId('auth-session-button')).toContainText('Session');
  await page.waitForTimeout(1200);

  for (const width of [320, 375, 768, 1280, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    await page.waitForTimeout(400);

    const nav = page.locator('nav[aria-label="Primary sections"]');
    const navMetrics = await nav.evaluate((el) => ({
      scrollWidth: el.scrollWidth,
      clientWidth: el.clientWidth,
    }));
    const navOverflows = navMetrics.scrollWidth - navMetrics.clientWidth > 1;
    if (navOverflows) {
      await expect(page.getByTestId('tab-scroll-left')).toBeVisible();
      await expect(page.getByTestId('tab-scroll-right')).toBeVisible();
    } else {
      await expect(page.getByTestId('tab-scroll-left')).toHaveCount(0);
      await expect(page.getByTestId('tab-scroll-right')).toHaveCount(0);
    }
    const tabTops = await nav.locator('button').evaluateAll((buttons) =>
      buttons.map((button) => Math.round(button.getBoundingClientRect().top))
    );
    expect(Math.max(...tabTops) - Math.min(...tabTops)).toBeLessThanOrEqual(1);

    const stepperBox = await page.getByTestId('demonstration-stepper').boundingBox();
    expect(stepperBox).not.toBeNull();
    expect(stepperBox!.x).toBeGreaterThanOrEqual(-1);
    expect(stepperBox!.x + stepperBox!.width).toBeLessThanOrEqual(width + 1);

    for (const [label, id] of tabs) {
      await page.locator('nav button').filter({ hasText: label }).first().click();
      await page.waitForTimeout(800);
      const layout = await page.evaluate(() => ({
        viewport: window.innerWidth,
        scrollWidth: document.documentElement.scrollWidth,
        mainScrollWidth: document.querySelector('main')?.scrollWidth ?? 0,
      }));
      expect(
        layout.scrollWidth,
        `${id} document overflow at ${width}px (viewport ${layout.viewport}, main ${layout.mainScrollWidth})`
      ).toBeLessThanOrEqual(width + 1);
    }

    for (const { tab, label } of protectedSelectors) {
      await page.locator('nav button').filter({ hasText: tab[0] }).first().click();
      await page.waitForTimeout(800);
      const select = page.getByRole('combobox', { name: label });
      await expect(select, `${tab[1]} selector must render at ${width}px`).toBeVisible();
      const box = await select.boundingBox();
      expect(box, `${tab[1]} selector must have a layout box at ${width}px`).not.toBeNull();
      expect(box!.x, `${tab[1]} selector starts off-screen at ${width}px`).toBeGreaterThanOrEqual(-1);
      expect(
        box!.x + box!.width,
        `${tab[1]} selector overflows the ${width}px viewport`
      ).toBeLessThanOrEqual(width + 1);
    }
  }

  expect(pageErrors, `unexpected page errors: ${pageErrors.join(' | ')}`).toEqual([]);
});
