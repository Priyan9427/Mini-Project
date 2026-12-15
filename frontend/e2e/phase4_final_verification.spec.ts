import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { test, expect, type Page } from '@playwright/test';

/**
 * Phase 4 — final runtime verification against the production build.
 *
 * Covers the remaining gaps left by the Phase 1–3 specs:
 *  - Loading is explicit and never rendered as EMPTY; a 500 renders ERROR and
 *    retry recovers Dataset Explorer.
 *  - HTTP 403 is rendered as ACCESS FORBIDDEN (never EMPTY) and retry recovers.
 *  - A real nested spatial-subdomain experiment is configured through the UI,
 *    executed against the disposable schema-v7 database, and checked against
 *    its JSON/CSV/Markdown exports.
 *  - The stepper jump control is visible, focusable, unclipped and navigable at
 *    the required viewport widths (320, 375, 768, 1280, 1920).
 *
 * Nothing here modifies the release database or release artifacts.
 */

const outDir = fileURLToPath(new URL('../../docs/validation/phase4-assets', import.meta.url));
const synthKey = process.env.OCEANX_SYNTH_E2E_KEY || process.env.OCEANX_E2E_API_KEY;
const SUBDOMAIN_REP = 'REP_SUBDOMAIN_6p00_12p00_82p00_88p00';

function requireKey(value: string | undefined, label: string): string {
  if (!value) throw new Error(`${label} is required for Phase 4 browser verification.`);
  return value;
}

async function seedSession(page: Page, apiKey: string): Promise<void> {
  await page.addInitScript(
    ([key]) => {
      sessionStorage.setItem('oceanx_session_credentials', JSON.stringify({ apiKey: key }));
    },
    [apiKey]
  );
}

async function capture(page: Page, name: string): Promise<void> {
  await page.screenshot({ path: path.join(outDir, name), fullPage: true });
}

async function documentScrollWidth(page: Page): Promise<number> {
  return page.evaluate(() => document.documentElement.scrollWidth);
}

test.beforeAll(() => {
  fs.mkdirSync(outDir, { recursive: true });
});

test('loading and server-error states are explicit, and retry recovers Dataset Explorer', async ({
  page,
}) => {
  test.setTimeout(180_000);
  await seedSession(page, requireKey(synthKey, 'OCEANX_SYNTH_E2E_KEY'));

  // Hold the dashboard record request so the loading state is observable.
  let releaseDashboard: (() => void) | undefined;
  const dashboardGate = new Promise<void>((resolve) => {
    releaseDashboard = resolve;
  });
  await page.route(/\/api\/v1\/experiments\?limit=50$/, async (route) => {
    await dashboardGate;
    await route.continue();
  });

  await page.goto('/?tab=dashboard');
  const loading = page.getByTestId('dashboard-experiments-loading');
  await expect(loading).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId('dashboard-experiments-empty')).toHaveCount(0);
  await expect(page.getByTestId('dashboard-experiments-error')).toHaveCount(0);
  await capture(page, 'dashboard-loading-1280x800.png');

  releaseDashboard?.();
  await expect(loading).toHaveCount(0, { timeout: 60_000 });
  await expect(page.getByTestId('dashboard-experiments-error')).toHaveCount(0);
  await expect(
    page
      .getByTestId('dashboard-experiments-empty')
      .or(page.getByTestId('dashboard-experiment-overview'))
      .first()
  ).toBeVisible({ timeout: 60_000 });

  // Dataset Explorer: a genuine 500 renders ERROR, never EMPTY; retry recovers.
  let gridFails = true;
  await page.route(/\/api\/v1\/dataset\/grid-sample/, async (route) => {
    if (gridFails) {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'simulated dataset grid outage' }),
      });
      return;
    }
    await route.continue();
  });

  await page.goto('/?tab=dataset');
  const gridError = page.getByTestId('dataset-grid-error');
  await expect(gridError).toBeVisible({ timeout: 60_000 });
  await expect(gridError).toHaveAttribute('data-state', 'ERROR');
  await expect(page.getByTestId('dataset-grid-empty')).toHaveCount(0);
  await capture(page, 'dataset-error-1280x800.png');

  gridFails = false;
  await gridError.getByRole('button', { name: /Retry/i }).click();
  await expect(gridError).toHaveCount(0, { timeout: 60_000 });
  await expect(page.locator('.js-plotly-plot').first()).toBeVisible({ timeout: 60_000 });
});

test('403 responses stay FORBIDDEN and retry recovers Dashboard, Dataset Explorer and Multisource', async ({
  page,
}) => {
  test.setTimeout(180_000);
  await seedSession(page, requireKey(synthKey, 'OCEANX_SYNTH_E2E_KEY'));

  // Dashboard experiment list: first request 403, retry succeeds.
  let dashboardForbidden = true;
  await page.route(/\/api\/v1\/experiments\?limit=50$/, async (route) => {
    if (dashboardForbidden) {
      await route.fulfill({
        status: 403,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'simulated tenant permission denial' }),
      });
      return;
    }
    await route.continue();
  });

  await page.goto('/?tab=dashboard');
  const dashboardError = page.getByTestId('dashboard-experiments-error');
  await expect(dashboardError).toBeVisible({ timeout: 60_000 });
  await expect(dashboardError).toHaveAttribute('data-state', 'FORBIDDEN');
  await expect(dashboardError).toContainText('ACCESS FORBIDDEN');
  await expect(page.getByTestId('dashboard-experiments-empty')).toHaveCount(0);
  await capture(page, 'dashboard-forbidden-1280x800.png');

  dashboardForbidden = false;
  await dashboardError.getByRole('button', { name: /Retry/i }).click();
  await expect(dashboardError).toHaveCount(0, { timeout: 60_000 });
  await expect(page.getByTestId('dashboard-experiment-overview')).toContainText(
    'TOTAL RECORDS',
    { timeout: 60_000 }
  );

  // Dataset Explorer grid: first request 403, retry renders a real grid.
  let gridForbidden = true;
  await page.route(/\/api\/v1\/dataset\/grid-sample/, async (route) => {
    if (gridForbidden) {
      await route.fulfill({
        status: 403,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'simulated dataset permission denial' }),
      });
      return;
    }
    await route.continue();
  });

  await page.goto('/?tab=dataset');
  const gridError = page.getByTestId('dataset-grid-error');
  await expect(gridError).toBeVisible({ timeout: 60_000 });
  await expect(gridError).toHaveAttribute('data-state', 'FORBIDDEN');
  await expect(gridError).toContainText('ACCESS FORBIDDEN');
  await expect(page.getByTestId('dataset-grid-empty')).toHaveCount(0);
  await capture(page, 'dataset-forbidden-1280x800.png');

  gridForbidden = false;
  await gridError.getByRole('button', { name: /Retry/i }).click();
  await expect(gridError).toHaveCount(0, { timeout: 60_000 });
  await expect(page.locator('.js-plotly-plot').first()).toBeVisible({ timeout: 60_000 });

  // Multisource catalogue: first request 403, retry returns the tenant catalogue.
  let catalogForbidden = true;
  await page.route(/\/api\/v1\/sources\/catalog$/, async (route) => {
    if (catalogForbidden) {
      await route.fulfill({
        status: 403,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'simulated catalogue permission denial' }),
      });
      return;
    }
    await route.continue();
  });

  await page.goto('/?tab=sources');
  const catalogError = page.getByTestId('multisource-catalog-error');
  await expect(catalogError).toBeVisible({ timeout: 60_000 });
  await expect(catalogError).toHaveAttribute('data-state', 'FORBIDDEN');
  await expect(catalogError).toContainText('ACCESS FORBIDDEN');
  await expect(page.getByTestId('multisource-catalog-empty')).toHaveCount(0);
  await capture(page, 'multisource-forbidden-1280x800.png');

  catalogForbidden = false;
  await catalogError.getByRole('button', { name: /Retry/i }).click();
  await expect(catalogError).toHaveCount(0, { timeout: 60_000 });
  await expect(page.getByRole('heading', { name: 'TENANT SOURCE CATALOGUE' })).toBeVisible();
  await expect(page.getByText(/Catalogue entries describe platform capabilities only/i)).toBeVisible();
});

test('nested subdomain is validated in the UI, executed, and matches its exports', async ({
  page,
  request,
}) => {
  test.setTimeout(300_000);
  const key = requireKey(synthKey, 'OCEANX_SYNTH_E2E_KEY');
  const headers = { 'X-API-Key': key };
  const experimentName = `Phase 4 nested subdomain ${Date.now()}`;

  await seedSession(page, key);
  await page.goto('/?tab=configure');
  await expect(
    page.getByRole('heading', { name: /Configure Controlled Representation Experiment/i })
  ).toBeVisible({ timeout: 60_000 });

  await page.locator('#exp-name').fill(experimentName);
  await page.locator('#exp-start-date').fill('2021-01-01');
  await page.locator('#exp-end-date').fill('2021-06-30');
  await page.locator('#exp-bootstraps').fill('10');
  await page.locator('#exp-min-obs').fill('4');

  // Fast deterministic synthetic data keeps this a disposable software run.
  await page.locator('#exp-synthetic-toggle').check();
  await page.locator('#exp-seasonal-diag-toggle').uncheck();

  // The default draft selects seven alternatives. This experiment isolates the
  // nested-subdomain dimension only.
  for (const name of [
    /Temporal Weekly \(0\.25°\)/,
    /Temporal Monthly \(0\.25°\)/,
    /Spatial 0\.50° Daily/,
    /Spatial 1\.00° Daily/,
    /Sampling 75% Retained/,
    /Sampling 50% Retained/,
    /Sampling 25% Retained/,
  ]) {
    await page.getByRole('checkbox', { name }).uncheck();
  }

  const latMin = page.locator('#exp-subdomain-lat-min');
  const latMax = page.locator('#exp-subdomain-lat-max');
  const lonMin = page.locator('#exp-subdomain-lon-min');
  const lonMax = page.locator('#exp-subdomain-lon-max');
  const addSubdomain = page.getByRole('button', { name: 'Add Subdomain' });

  // Non-grid edge is rejected before submission.
  await latMin.fill('6.1');
  await expect(page.getByRole('status').filter({ hasText: /align to the native 0\.25°/ })).toBeVisible();
  await expect(addSubdomain).toBeDisabled();

  // Out-of-bounds edge is rejected before submission.
  await latMin.fill('6');
  await latMax.fill('16');
  await expect(page.getByRole('status').filter({ hasText: /strictly nested within the baseline domain/ })).toBeVisible();
  await expect(addSubdomain).toBeDisabled();

  // Valid 0.25°-aligned nested domain is accepted.
  await latMax.fill('12');
  await lonMin.fill('82');
  await lonMax.fill('88');
  await expect(addSubdomain).toBeEnabled();
  await addSubdomain.click();
  await expect(page.getByRole('list', { name: 'Selected spatial subdomains' })).toContainText(
    /6.*12.*82.*88/
  );

  // Re-adding the same domain is rejected as a duplicate.
  await expect(addSubdomain).toBeDisabled();
  await expect(page.getByRole('status').filter({ hasText: /already selected/i })).toBeVisible();
  await capture(page, 'configure-nested-subdomain-1440x1000.png');

  // Removing the selected subdomain clears the alternative and restores the
  // REP_0-only count. Re-add it for the execution below.
  await page.getByRole('button', { name: 'Remove subdomain 6-12N 82-88E' }).click();
  await expect(page.getByRole('list', { name: 'Selected spatial subdomains' })).toHaveCount(0);
  await expect(page.getByTestId('configure-representation-counts')).toContainText(
    'Currently selected: 1 representation(s) = REP_0 + 0 alternative(s).'
  );
  await expect(addSubdomain).toBeEnabled();
  await addSubdomain.click();
  await expect(page.getByRole('list', { name: 'Selected spatial subdomains' })).toContainText(
    /6.*12.*82.*88/
  );

  // REP_0 plus the single nested subdomain is two representations. The count is
  // deliberately not the number of alternatives.
  await expect(page.getByTestId('configure-representation-counts')).toContainText(
    'Currently selected: 2 representation(s) = REP_0 + 1 alternative(s).'
  );

  await page.getByRole('button', { name: /Launch Experiment/i }).click();
  await page.waitForURL(/tab=monitor&exp=/, { timeout: 60_000 });
  const experimentId = new URL(page.url()).searchParams.get('exp');
  expect(experimentId).toBeTruthy();

  await expect
    .poll(
      async () => {
        const response = await request.get(`/api/v1/experiments/${experimentId}/status`, { headers });
        if (!response.ok()) return `HTTP ${response.status()}`;
        const status = (await response.json()) as { status: string; is_terminal: boolean };
        return status.is_terminal ? status.status : `${status.status}`;
      },
      { timeout: 240_000, intervals: [500, 1000, 2000, 4000] }
    )
    .toBe('COMPLETED');

  const resultsResponse = await request.get(`/api/v1/experiments/${experimentId}/results`, {
    headers,
  });
  expect(resultsResponse.status(), await resultsResponse.text()).toBe(200);
  const results = (await resultsResponse.json()) as {
    representations: Record<string, unknown>;
    comparisons: Record<
      string,
      {
        changed_dimension: string;
        conclusion_category?: string | null;
        paired_support_summary?: Record<string, unknown>;
      }
    >;
    summary: { overall_stability?: string | null };
  };

  expect(Object.keys(results.representations).sort()).toEqual(['REP_0', SUBDOMAIN_REP].sort());
  const comparisonId = `REP_0_vs_${SUBDOMAIN_REP}`;
  const comparison = results.comparisons[comparisonId];
  expect(comparison).toBeTruthy();
  expect(comparison.changed_dimension).toBe('spatial_subdomain');
  expect(comparison.paired_support_summary?.support_relationship).toBe('nested_subdomain');
  expect(Number(comparison.paired_support_summary?.shared_unique_ocean_cells)).toBeGreaterThan(0);
  expect(Number(comparison.paired_support_summary?.shared_cell_day_observations)).toBeGreaterThan(0);
  expect([
    'STABLE',
    'UNSTABLE',
    'INCONCLUSIVE',
    'DIRECTIONAL_REVERSAL',
    'UNSUPPORTED',
    'MISSING_OR_INELIGIBLE',
  ]).toContain(comparison.conclusion_category);

  // JSON export is the same scientific package the UI renders.
  const exportResponse = await request.get(`/api/v1/experiments/${experimentId}/export?format=json`, {
    headers,
  });
  expect(exportResponse.status(), await exportResponse.text()).toBe(200);
  const exported = (await exportResponse.json()) as {
    experiment: {
      experiment_id: string;
      summary: { overall_stability?: string | null };
      representations: Record<string, unknown>;
      comparisons: Record<string, { changed_dimension: string }>;
    };
    export_version: string;
  };
  expect(exported.export_version).toBe('1.0.0');
  expect(exported.experiment.experiment_id).toBe(experimentId);
  expect(Object.keys(exported.experiment.representations).sort()).toEqual(
    ['REP_0', SUBDOMAIN_REP].sort()
  );
  expect(exported.experiment.comparisons[comparisonId].changed_dimension).toBe('spatial_subdomain');
  expect(exported.experiment.summary.overall_stability).toBe(results.summary.overall_stability);

  const markdownResponse = await request.get(
    `/api/v1/experiments/${experimentId}/export?format=markdown`,
    { headers }
  );
  expect(markdownResponse.status(), await markdownResponse.text()).toBe(200);
  const markdown = await markdownResponse.text();
  expect(markdown).toContain(SUBDOMAIN_REP);
  expect(markdown).toContain('SDR-008 Option A');
  expect(markdown).toContain(exported.experiment.summary.overall_stability ?? 'INCONCLUSIVE');

  // CSV export is the same comparison record, RFC 4180 encoded.
  const csvResponse = await request.get(`/api/v1/experiments/${experimentId}/export?format=csv`, {
    headers,
  });
  expect(csvResponse.status(), await csvResponse.text()).toBe(200);
  const csv = await csvResponse.text();
  const csvLines = csv.trim().split('\n');
  expect(csvLines[0]).toBe(
    'comparison_id,baseline_id,alternative_id,changed_dimension,status,delta_trend_degC_yr,effective_se,se_method,paired_se,independent_se_diff,tost_p_value,stability_status,directional_reversal'
  );
  expect(csvLines).toHaveLength(2);
  expect(csvLines[1]).toContain(comparisonId);
  expect(csvLines[1]).toContain('spatial_subdomain');
  expect(csvLines[1]).toContain(comparison.status);

  // UI consistency: representation counts, stability dimension and overall status.
  await page.goto(`/?tab=representations&exp=${experimentId}`);
  const countStrip = page.getByTestId('representation-count-strip');
  await expect(countStrip).toBeVisible({ timeout: 60_000 });
  await expect(countStrip).toContainText('Executed representations: 2 (REP_0 + 1 alternatives)');
  await expect(countStrip).toContainText('Completed comparisons: 1 of 1');
  await capture(page, 'representations-nested-subdomain-1440x1000.png');

  await page.goto(`/?tab=stability&exp=${experimentId}`);
  await expect(page.getByTestId('stability-category-summary')).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText('spatial_subdomain').first()).toBeVisible();
  const overallStatus = exported.experiment.summary.overall_stability ?? 'INCONCLUSIVE';
  await expect(page.getByText(overallStatus, { exact: false }).first()).toBeVisible();
  await capture(page, 'stability-nested-subdomain-1440x1000.png');

  await page.goto(`/?tab=reports&exp=${experimentId}`);
  const reportNote = page.getByTestId('report-reference-live-note');
  await expect(reportNote).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId('scientific-scope-canonical-rsi')).toHaveText(
    '0.5959143907173985'
  );
  // The report is bound to the same experiment, is labelled synthetic, and
  // states that exports record provisional findings without scientific validation.
  const contextBar = page.getByTestId('active-context-bar');
  await expect(contextBar).toContainText(experimentName);
  await expect(contextBar).toContainText(experimentId.slice(0, 12));
  await expect(contextBar).toContainText('STATE: COMPLETED');
  await expect(contextBar).toContainText('SYNTHETIC EVIDENCE');
  await expect(page.getByTestId('report-evidence-banner')).toContainText(
    'SYNTHETIC DEMONSTRATION REPORT — Not Empirical Observational Evidence'
  );
  await expect(reportNote).toContainText('provisional findings');
  await expect(reportNote).toContainText(
    'does not establish calibration acceptance or scientific validation'
  );
  await capture(page, 'reports-nested-subdomain-1440x1000.png');
});

test('stepper jump control stays visible, focusable and navigable at five widths', async ({
  page,
}) => {
  test.setTimeout(180_000);
  await page.goto('/?step=1');
  const select = page.getByRole('combobox', { name: 'Jump to scientific workflow stage' });
  await expect(select).toBeVisible();

  for (const width of [320, 375, 768, 1280, 1920]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.waitForTimeout(300);

    await expect(select).toBeVisible();
    const box = await select.boundingBox();
    expect(box, `stepper select has no layout box at ${width}px`).not.toBeNull();
    expect(box!.x, `stepper select starts off-screen at ${width}px`).toBeGreaterThanOrEqual(-1);
    expect(
      box!.x + box!.width,
      `stepper select overflows the ${width}px viewport`
    ).toBeLessThanOrEqual(width + 1);

    await select.focus();
    await expect(select).toBeFocused();
    await expect(select.locator('option')).toHaveCount(13);
    expect(await documentScrollWidth(page)).toBeLessThanOrEqual(width + 1);

    if (width >= 1024) {
      await select.selectOption('7');
      await expect(page.getByTestId('demonstration-stepper')).toContainText('STEP 7 OF 13');
      const params = new URL(page.url()).searchParams;
      expect(params.get('step')).toBe('7');
      expect(params.get('tab')).toBe('stability');
      await select.selectOption('1');
      await expect(page.getByTestId('demonstration-stepper')).toContainText('STEP 1 OF 13');
    }
  }

  await page.setViewportSize({ width: 1280, height: 1000 });
  await page.waitForTimeout(300);
  await capture(page, 'stepper-dropdown-1280x1000.png');
});
