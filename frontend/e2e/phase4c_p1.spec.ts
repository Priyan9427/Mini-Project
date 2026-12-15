import { test, expect } from '@playwright/test';

test('Phase 4C P1: 5Y empirical study (isolated DB copy) renders InterpretationView, ReportsView, and Stepper accurately without fallback hallucinations', async ({
  page,
}) => {
  test.setTimeout(180_000);
  const e2eApiKey = process.env.OCEANX_E2E_API_KEY;
  if (!e2eApiKey) {
    throw new Error('OCEANX_E2E_API_KEY is required for E2E verification.');
  }

  const runtimeErrors: string[] = [];
  page.on('pageerror', (err) => runtimeErrors.push(err.message));

  await page.goto('/');

  // Unauthenticated Dashboard Showcase must NOT claim static empirical results
  const showcaseCard = page.getByTestId('research-demonstration-card');
  await expect(showcaseCard).toBeVisible({ timeout: 20_000 });
  await expect(showcaseCard).toContainText(/AUTHENTICATE SESSION FOR LIVE ARCHIVE COUNTS/i);
  await expect(showcaseCard).not.toContainText(/97\.4%/);

  // Authenticate session with ephemeral E2E key
  await page.getByTestId('auth-session-button').click();
  await page.locator('#oceanx-api-key-input').fill(e2eApiKey);
  await page.getByRole('button', { name: /Save Credentials/i }).click();
  await expect(page.getByTestId('auth-session-button')).toContainText('Session');

  // Dashboard showcase hydrates dynamically from isolated DB and never shows stale 97.4% or 0.00760.
  // Under test isolation the first workspace-summary call scans all 1,826 cached days because the
  // per-server coverage cache starts cold; allow the measured cold scan to finish.
  await expect(showcaseCard).toContainText(/VERIFIED ARCHIVE \(1,826 \/ 1,826 DAYS\)/i, { timeout: 90_000 });
  await expect(showcaseCard).not.toContainText(/97\.4%/);
  await expect(showcaseCard).not.toContainText(/0\.00760/);

  // Activate the canonical 5-year Bay of Bengal empirical study directly via the Stepper Pilot button
  await page.getByTitle('Activate 5-Year BoB Observational Study').click();
  await expect(page.getByText(/Scientific Interpretation:/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/\+0\.08074 °C\/yr/).first()).toBeVisible();
  await expect(page.getByText(/0\.02540/).first()).toBeVisible();
  await expect(page.getByText(/Temporal 98\.2%/)).toBeVisible();
  await expect(page.getByText(/Spatial 1\.8%/)).toBeVisible();
  await expect(page.getByText(/Weekly \(W-MON\) · 0\.25°/)).toBeVisible();
  await expect(page.getByText(/Monthly \(MS\) · 0\.25°/)).toBeVisible();
  await expect(page.getByText(/Representation-Sensitive \(Provisional guidance\)/)).toBeVisible();
  await expect(page.getByText(/11 levels >2000 m/)).toBeVisible();
  await expect(page.getByText(/16 depths/)).toBeVisible();
  await expect(page.getByText(/MEAN BIAS \(ARGO - NOAA\)/)).toBeVisible();
  await expect(page.getByText(/\+0\.0729 °C/).first()).toBeVisible();
  await expect(page.getByTestId('interpretation-replay-card')).toContainText('NOT_RUN');

  // Verify zero legacy hallucinated fallbacks exist in DOM
  const bodyText = await page.locator('body').innerText();
  expect(bodyText).not.toContain('0.00760');
  expect(bodyText).not.toContain('3-Day Mean');
  expect(bodyText).not.toContain('97.4%');

  // Switch to Structured 18-Section ReportsView (verifying no bounding_box React crash & full schema)
  await page.getByRole('button', { name: /View Publication Report/i }).click();
  await expect(page.getByText(/1\. Project & Research Question/)).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/Region: Bay of Bengal \(5°N–15°N, 80°E–90°E\)/)).toBeVisible();
  await expect(page.getByText(/1517 \/ 1600 cells \(83 land excluded\)/)).toBeVisible();
  await expect(page.getByText(/PROT = ±0\.010 °C\/yr/)).toBeVisible();
  await expect(page.getByText(/\[0, 5\) m/).first()).toBeVisible();
  await expect(page.getByText(/\+11 levels >2000 m/)).toBeVisible();
  await expect(page.getByText(/28\.01 °C @ 1m/)).toBeVisible();
  await expect(page.getByTestId('report-replay-status-badge')).toContainText('Replay Status: NOT_RUN');

  // Verify StabilityAnalysisView surfaces provisional band guidance + Option A equations
  await page.getByRole('button', { name: 'Stability Analysis', exact: true }).click();
  await expect(page.getByText(/Provisional guidance \(DOC-SPEC-RSI Sec\. 3/i)).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/SDR-008 Option A Piecewise Scoring/i)).toBeVisible();

  // Stepper syncs to Stability Analysis (STEP 7 OF 13) and Next Step advances to STEP 8 OF 13
  await expect(page.getByTestId('demonstration-stepper')).toContainText('STEP 7 OF 13');
  await page.getByTitle('Next Step').click();
  await expect(page.getByTestId('demonstration-stepper')).toContainText('STEP 8 OF 13');

  expect(runtimeErrors).toEqual([]);
});
