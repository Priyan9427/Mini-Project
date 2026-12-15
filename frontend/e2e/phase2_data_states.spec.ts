import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { test, expect, type Page } from '@playwright/test';

/**
 * Phase 2 — truthful data-availability states in the browser.
 *
 * Every fixture used here is either the disposable synthetic scratch database
 * seeded by globalSetup, a genuine record created through the real API, or an
 * explicitly simulated transport failure / empty payload. No experiment,
 * investigation, dataset, or sensor record is fabricated in the UI.
 */

const synthKey = process.env.OCEANX_SYNTH_E2E_KEY || process.env.OCEANX_E2E_API_KEY;
const emptyTenantKey = process.env.OCEANX_E2E_API_KEY;
const outDir = fileURLToPath(new URL('../../docs/validation/phase2-assets', import.meta.url));

const VIEWPORTS: Array<[number, number]> = [
  [320, 900],
  [390, 900],
  [1024, 768],
  [1280, 800],
  [1440, 900],
  [1920, 1080],
];

function requireKey(value: string | undefined, label: string): string {
  if (!value) throw new Error(`${label} is required for Phase 2 browser verification.`);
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

async function documentScrollWidth(page: Page): Promise<number> {
  return page.evaluate(() => document.documentElement.scrollWidth);
}

async function openTab(page: Page, label: string): Promise<void> {
  await page
    .locator('nav[aria-label="Primary sections"] button')
    .filter({ hasText: label })
    .first()
    .click();
}

test.describe('Phase 2 truthful data states', () => {
  test.beforeAll(() => {
    fs.mkdirSync(outDir, { recursive: true });
  });

  test('signed-out views expose authentication states and no protected data', async ({ page }) => {
    await page.goto('/?tab=dashboard');

    await expect(page.getByTestId('dashboard-dataset-auth')).toBeVisible();
    await expect(page.getByTestId('dashboard-experiments-auth')).toBeVisible();
    await expect(page.getByTestId('dashboard-experiments-card-auth')).toBeVisible();
    await expect(page.getByTestId('dashboard-scientific-auth')).toBeVisible();
    await expect(page.getByText(/No experiments recorded yet/i)).toHaveCount(0);
    await expect(page.getByTestId('dashboard-experiment-overview')).not.toContainText(
      'TOTAL RECORDS'
    );
    await expect(page.getByTestId('dashboard-dataset-overview')).not.toContainText(/\bDays:/);
    await page.screenshot({
      path: path.join(outDir, 'signed-out-dashboard-1280x800.png'),
      fullPage: true,
    });

    await openTab(page, 'Dataset Explorer');
    await expect(page.getByTestId('dataset-explorer-auth')).toBeVisible();
    await expect(page.getByText(/NOAA Daily Optimum Interpolation SST/i)).toHaveCount(0);
    await expect(page.locator('.js-plotly-plot')).toHaveCount(0);
    await page.screenshot({
      path: path.join(outDir, 'signed-out-dataset-1280x800.png'),
      fullPage: true,
    });

    await openTab(page, 'Multisource');
    await expect(page.getByTestId('multisource-auth')).toBeVisible();
    await expect(page.getByTestId('multisource-catalog-auth')).toBeVisible();
    await expect(page.getByTestId('multisource-map-auth')).toBeVisible();
    await expect(page.getByTestId('multisource-depth-auth')).toBeVisible();
    await expect(page.getByTestId('multisource-compatibility-auth')).toBeVisible();
    // No ingest action may be offered while signed out. The glossary's
    // "Explain: Ingested records" help button carries the word in its accessible
    // name but performs no action, so it is excluded explicitly rather than
    // softening the /Ingest/i guard on every other button.
    await expect(
      page
        .getByRole('button', { name: /Ingest/i })
        .and(page.locator(':not([data-testid="term-help"])'))
    ).toHaveCount(0);
    await expect(page.locator('.js-plotly-plot')).toHaveCount(0);
    await page.screenshot({
      path: path.join(outDir, 'signed-out-multisource-1280x800.png'),
      fullPage: true,
    });

    await openTab(page, 'Research Workbench');
    await expect(page.getByTestId('workbench-auth-required')).toBeVisible();
    await expect(page.getByTestId('workbench-active-investigation')).toHaveCount(0);
    await page.screenshot({
      path: path.join(outDir, 'signed-out-workbench-1280x800.png'),
      fullPage: true,
    });
  });

  test('authenticated empty workspace states are explicit, not failures or zeros of convenience', async ({
    page,
  }) => {
    await seedSession(page, requireKey(emptyTenantKey, 'OCEANX_E2E_API_KEY'));
    await page.goto('/?tab=dashboard');

    await expect(page.getByTestId('dashboard-experiments-empty')).toBeVisible({
      timeout: 60_000,
    });
    await expect(page.getByTestId('dashboard-experiments-empty')).toContainText(
      'No experiment records are stored for this session'
    );
    await expect(page.getByTestId('dashboard-experiment-overview')).toContainText(
      'Controlled investigations are a separate record type'
    );
    await expect(page.getByText(/No experiments recorded yet/i)).toHaveCount(0);
    await expect(page.getByTestId('dashboard-dataset-overview')).toContainText(
      'Days: 10 / 1826'
    );
    await page.screenshot({
      path: path.join(outDir, 'authenticated-empty-dashboard-1280x800.png'),
      fullPage: true,
    });
  });

  test('authenticated populated workspace renders real record counts and separates record types', async ({
    page,
    request,
  }) => {
    const key = requireKey(synthKey, 'OCEANX_SYNTH_E2E_KEY');
    const headers = { 'X-API-Key': key };

    const existing = await request.get('/api/v1/experiments?limit=5', { headers });
    expect(existing.ok()).toBeTruthy();
    const existingRows = (await existing.json()) as unknown[];
    if (existingRows.length === 0) {
      // A genuine record created through the real API; never a mocked listing.
      const created = await request.post('/api/v1/experiments', {
        headers,
        data: {
          name: 'Phase 2 state verification run',
          research_question: 'Does the dashboard keep record types distinct?',
          start_date: '2021-01-01',
          end_date: '2021-01-10',
          lat_min: 5,
          lat_max: 15,
          lon_min: 80,
          lon_max: 90,
          use_fast_synthetic: true,
          temporal_resolutions: ['weekly'],
          spatial_resolutions: [0.5],
          analysis_spec: { bootstrap_replications: 10, min_observations: 4 },
        },
      });
      expect(created.status(), await created.text()).toBe(202);
    }

    await seedSession(page, key);
    await page.goto('/?tab=dashboard');

    await expect(page.getByTestId('dashboard-experiment-overview')).toContainText(
      'TOTAL RECORDS',
      { timeout: 60_000 }
    );
    const overview = await page.getByTestId('dashboard-experiment-overview').innerText();
    const totalRecords = Number(/TOTAL RECORDS\s+(\d+)/.exec(overview)?.[1] ?? Number.NaN);
    expect(totalRecords).toBeGreaterThan(0);
    await expect(page.getByTestId('dashboard-experiments-empty')).toHaveCount(0);
    await expect(page.getByTestId('dashboard-scientific-overview')).not.toContainText(
      'Not loaded'
    );
    await page.screenshot({
      path: path.join(outDir, 'authenticated-populated-dashboard-1280x800.png'),
      fullPage: true,
    });
  });

  test('switching authentication context clears the previous tenant experiment records', async ({
    page,
  }) => {
    await seedSession(page, requireKey(synthKey, 'OCEANX_SYNTH_E2E_KEY'));
    await page.goto('/?tab=dashboard');

    // The populated tenant has at least the record created above.
    await expect(page.getByText('Manifest Hash')).toBeVisible({ timeout: 60_000 });
    await expect(page.getByTestId('dashboard-experiments-empty')).toHaveCount(0);

    await page.getByTestId('auth-session-button').click();
    await page
      .locator('#oceanx-api-key-input')
      .fill(requireKey(emptyTenantKey, 'OCEANX_E2E_API_KEY'));
    await page.getByRole('button', { name: 'Save Credentials' }).click();

    // The new session is authenticated but has no experiment records. The old
    // tenant's table must not survive the credential change.
    await expect(page.getByTestId('dashboard-experiments-empty')).toBeVisible({
      timeout: 60_000,
    });
    await expect(page.getByText('Manifest Hash')).toHaveCount(0);
    await expect(page.getByTestId('dashboard-experiments-card-auth')).toHaveCount(0);
    await expect(page.getByTestId('dashboard-dataset-auth')).toHaveCount(0);
  });

  test('failed record retrieval shows an error with retry and never an empty claim', async ({
    page,
  }) => {
    const key = requireKey(emptyTenantKey, 'OCEANX_E2E_API_KEY');
    await seedSession(page, key);

    let failRecordRequests = true;
    let recordRequests = 0;
    await page.route(/\/api\/v1\/experiments\?limit=50$/, async (route) => {
      recordRequests += 1;
      if (failRecordRequests) {
        await route.fulfill({
          status: 500,
          contentType: 'application/json',
          body: JSON.stringify({ detail: 'simulated experiment record outage' }),
        });
        return;
      }
      await route.continue();
    });

    await page.goto('/?tab=dashboard');
    await expect(page.getByTestId('dashboard-experiments-error')).toBeVisible({
      timeout: 60_000,
    });
    await expect(page.getByTestId('dashboard-experiments-error')).toHaveAttribute(
      'data-state',
      'ERROR'
    );
    await expect(page.getByTestId('dashboard-experiments-empty')).toHaveCount(0);
    await page.screenshot({
      path: path.join(outDir, 'failed-retrieval-dashboard-1280x800.png'),
      fullPage: true,
    });

    failRecordRequests = false;
    await page
      .getByTestId('dashboard-experiments-error')
      .getByRole('button', { name: /Retry/i })
      .click();
    await expect(page.getByTestId('dashboard-experiments-error')).toHaveCount(0, {
      timeout: 60_000,
    });
    await expect(page.getByTestId('dashboard-experiments-empty')).toBeVisible();
    expect(recordRequests).toBeGreaterThanOrEqual(3);
  });

  test('Dataset Explorer renders real grids and an explicit geographic empty state', async ({
    page,
  }) => {
    const key = requireKey(synthKey, 'OCEANX_SYNTH_E2E_KEY');
    await seedSession(page, key);
    await page.goto('/?tab=dataset');

    await expect(
      page.getByRole('heading', { name: /NOAA Daily Optimum Interpolation SST/i })
    ).toBeVisible({
      timeout: 60_000,
    });
    await expect(page.locator('.js-plotly-plot').first()).toBeVisible({ timeout: 60_000 });
    await expect(page.getByTestId('dataset-grid-empty')).toHaveCount(0);
    await expect(page.getByTestId('dataset-grid-error')).toHaveCount(0);
    await page.screenshot({
      path: path.join(outDir, 'dataset-populated-1280x800.png'),
      fullPage: true,
    });

    // A successful but genuinely empty grid payload: no coordinates, no cells,
    // no SST. The UI must state that instead of drawing default axes.
    await page.route(/\/api\/v1\/dataset\/grid-sample/, (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          lats: [],
          lons: [],
          ocean_mask: [],
          sst_available: false,
          sample_sst: null,
          sst_unavailable_reason: 'No cached observations exist for the selected domain.',
        }),
      })
    );

    await page.locator('#explorer-lon-max').fill('89.5');
    await page.getByRole('button', { name: /Apply Domain & Dates/i }).click();
    await expect(page.getByTestId('dataset-grid-empty')).toBeVisible({ timeout: 60_000 });
    await expect(page.getByTestId('dataset-grid-empty')).toContainText(
      'No spatial grid coordinates or cells were returned'
    );
    await expect(page.getByTestId('sst-unavailable-notice')).toHaveCount(0);
    await page.screenshot({
      path: path.join(outDir, 'dataset-geographic-empty-1280x800.png'),
      fullPage: true,
    });
  });

  test('authenticated Multisource separates tenant catalog from absent tenant datasets', async ({
    page,
  }) => {
    await seedSession(page, requireKey(synthKey, 'OCEANX_SYNTH_E2E_KEY'));
    await page.goto('/?tab=sources');

    await expect(
      page.getByRole('heading', { name: 'TENANT SOURCE CATALOGUE' })
    ).toBeVisible({ timeout: 60_000 });
    await expect(page.getByTestId('multisource-catalog-auth')).toHaveCount(0);
    await expect(page.getByTestId('multisource-depth-empty')).toBeVisible({ timeout: 60_000 });
    await expect(page.getByTestId('multisource-compatibility-empty')).toBeVisible();
    await expect(page.getByText(/Source datasets returned: 1 .*0 tenant-ingested in-situ/i)).toBeVisible();
    await expect(page.getByText(/Ingest Official ARGO Profiles/i)).toBeVisible();
    await expect(page.locator('.js-plotly-plot').first()).toBeVisible({ timeout: 60_000 });
    await page.screenshot({
      path: path.join(outDir, 'multisource-authenticated-empty-1280x800.png'),
      fullPage: true,
    });
  });

  test('signed-out state panels stay within six viewports without horizontal overflow', async ({
    page,
  }) => {
    await page.goto('/?tab=dashboard');
    await expect(page.getByTestId('dashboard-dataset-auth')).toBeVisible();

    for (const [width, height] of VIEWPORTS) {
      await page.setViewportSize({ width, height });
      await page.waitForTimeout(350);
      expect(
        await documentScrollWidth(page),
        `signed-out dashboard document overflow at ${width}px`
      ).toBeLessThanOrEqual(width + 1);
      await page.screenshot({
        path: path.join(outDir, `signed-out-dashboard-${width}x${height}.png`),
        fullPage: true,
      });
    }
  });
});
