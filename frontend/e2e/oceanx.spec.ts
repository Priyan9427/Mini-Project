import { test, expect } from '@playwright/test';

test('OceanX Phase 4A workflow: Dataset -> Configure -> Execute -> Representations -> Stability -> Attribution -> Reports -> Provenance -> Replay -> History', async ({
  page,
}) => {
  test.setTimeout(300_000);
  await page.goto('/');

  // 1. Session Authentication (isolated synthetic test tenant so empirical tenant_alpha workspace summary stays clean)
  const e2eApiKey = process.env.OCEANX_SYNTH_E2E_KEY || process.env.OCEANX_E2E_API_KEY;
  if (!e2eApiKey) {
    throw new Error('OCEANX_E2E_API_KEY environment variable is required to authenticate E2E runs.');
  }
  await expect(page.getByText('OceanX', { exact: true }).first()).toBeVisible();
  await page.getByTestId('auth-session-button').click();
  await page.locator('#oceanx-api-key-input').fill(e2eApiKey);
  await page.getByRole('button', { name: /Save Credentials/i }).click();
  await expect(page.getByTestId('auth-session-button')).toContainText('Session');

  const lsValue = await page.evaluate(() => window.localStorage.getItem('oceanx_session_credentials'));
  expect(lsValue).toBeNull();

  // 2. Dataset Explorer: authenticated dataset metadata, QC breakdown, and domain filtering
  await page.getByRole('button', { name: 'Dataset Explorer', exact: true }).click();
  await expect(page.getByText(/NOAA Daily Optimum Interpolation SST/i)).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/1,152,651\.66|1152651\.66/)).toBeVisible();
  await expect(page.getByText(/DATA QUALITY VS\. SCIENTIFIC INSTABILITY/i)).toBeVisible();

  await page.locator('#explorer-start-date').fill('2021-01-01');
  await page.locator('#explorer-end-date').fill('2021-01-10');
  await page.getByRole('button', { name: /Apply Domain & Dates/i }).click();
  await expect(page.getByText(/10 Avail \/ 0 Missing/i)).toBeVisible();

  // 3. Configure Experiment with Research Question & Multi-Dimension Suite
  await page.getByRole('button', { name: 'Configure Experiment', exact: true }).click();
  await expect(page.getByText(/Multi-Dimension Representation Suite/i)).toBeVisible();
  await page.locator('#exp-name').fill('Phase 4A Playwright E2E Run');
  await page.locator('#exp-research-question').fill('Does trend stability persist across spatial, temporal, and sampling scales?');
  await page.locator('#exp-synthetic-toggle').check();
  await page.locator('#exp-end-date').fill('2021-06-30');
  await page.locator('#exp-prot').fill('0.025');
  await page.locator('#exp-bootstraps').fill('20');
  await page.locator('#exp-min-obs').fill('4');
  await page.getByRole('button', { name: /Launch Experiment/i }).click();

  // 4. Execution Monitor: 10-stage backend checklist, COMPLETED status, active context strip
  await expect(page.getByTestId('monitor-stage-checklist')).toBeVisible();
  await expect(page.getByTestId('monitor-lifecycle-status')).toContainText('COMPLETED', { timeout: 180_000 });
  await expect(page.getByTestId('active-context-bar')).toContainText('Phase 4A Playwright E2E Run');

  // 5. Representations Explorer: filter by dimension & open baseline comparison drawer
  await page.getByRole('button', { name: 'Representations', exact: true }).click();
  await expect(page.getByTestId('seasonal-diagnostic-REP_0')).toBeVisible();
  await page.getByRole('button', { name: 'Sampling', exact: true }).click();
  await page.getByRole('button', { name: /Inspect vs REP_0/i }).first().click();
  await expect(page.getByTestId('rep-comparison-drawer')).toBeVisible();

  // 6. Stability Analysis & Multidimensional Attribution
  await page.getByRole('button', { name: 'Stability Analysis', exact: true }).click();
  await expect(page.getByText(/Configured Margin PROT: ±0\.025 °C\/yr/i)).toBeVisible();
  await expect(page.getByText('Sampling Sub-Index', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Attribution', exact: true }).click();
  await expect(page.getByText(/Multidimensional Sensitivity Attribution/i)).toBeVisible();
  await expect(page.getByText(/One-Factor-at-a-Time Design Scope/i)).toBeVisible();

  // 7. Reports: preview Markdown/JSON & download
  await page.getByRole('button', { name: 'Reports', exact: true }).click();
  await expect(page.getByTestId('report-evidence-banner')).toContainText(/SYNTHETIC DEMONSTRATION REPORT/i);
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: /Download JSON/i }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toContain('.json');

  // 8. Provenance & Live Replay Verification
  await page.getByRole('button', { name: 'Provenance', exact: true }).click();
  await expect(page.getByTestId('provenance-lineage-chain')).toBeVisible();
  await expect(page.getByText('REP_0_regional_timeseries.json')).toBeVisible();

  await page.getByTestId('trigger-replay-button').click();
  await expect(page.getByTestId('replay-verification-panel')).toBeVisible({ timeout: 120_000 });
  // The panel's fixed text always contains VERIFIED, so read the verdict in the heading.
  await expect(page.getByTestId('replay-verification-panel').getByRole('heading')).toHaveText(
    /Parity Verification: VERIFIED$/,
  );

  // 9. Historical Experiments Hub
  await page.getByRole('button', { name: 'Experiments', exact: true }).click();
  await expect(page.getByText(/Phase 4A Playwright E2E Run/i).first()).toBeVisible();
});
