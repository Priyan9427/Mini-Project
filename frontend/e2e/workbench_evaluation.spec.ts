import { test, expect, type Page } from '@playwright/test';

function requireE2EKey(): string {
  const key = process.env.OCEANX_E2E_API_KEY;
  if (!key) {
    throw new Error('OCEANX_E2E_API_KEY environment variable is required for Workbench & Evaluation E2E tests.');
  }
  return key;
}

async function authenticateViaModal(page: Page, apiKey: string, tenantId?: string): Promise<void> {
  const keyInput = page.locator('#oceanx-api-key-input');
  if (!(await keyInput.isVisible().catch(() => false))) {
    await page.getByTestId('auth-session-button').click();
  }
  await expect(keyInput).toBeVisible();
  await keyInput.fill(apiKey);
  await page.locator('#oceanx-tenant-id-input').fill(tenantId ?? '');
  await page.getByRole('button', { name: /Save Credentials/i }).click();
}

test.describe('Research Workbench & Evaluation Platform E2E Coverage', () => {
  test('Auth recovery, sub-annual validation error recovery, controlled investigation lifecycle, replay history, Section 11 report & Evaluation Platform', async ({
    page,
  }) => {
    test.setTimeout(240_000);
    const e2eApiKey = requireE2EKey();
    const runtimeErrors: string[] = [];
    page.on('pageerror', (err) => runtimeErrors.push(err.message));

    // 1. Unauthenticated guard on Evaluation Platform & Research Workbench
    await page.goto('/?tab=evaluation');
    await expect(
      page.getByText(/Session authentication is required to query evaluation metrics/i)
    ).toBeVisible({ timeout: 20_000 });

    await page.goto('/?tab=workbench');
    await expect(
      page.getByText(/Session authentication is required to register configurations/i)
    ).toBeVisible({ timeout: 20_000 });

    // 2. Authentication error (401) & valid credential recovery
    const badAuthPromise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/evidence/configurations') && res.status() === 401
    );
    await authenticateViaModal(page, 'invalid-workbench-key');
    await badAuthPromise;
    await expect(page.getByRole('alert').first()).toContainText(/Invalid or expired authentication credentials/i, {
      timeout: 15_000,
    });

    const goodAuthPromise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/investigations') && res.status() === 200
    );
    await authenticateViaModal(page, e2eApiKey);
    await goodAuthPromise;
    await expect(page.getByTestId('auth-session-button')).toContainText('Session');

    // 3. Validation error & recovery: sub-annual real observational span (< 365 days) must fail cleanly (422)
    const startInput = page.locator('input[type="date"]').first();
    const endInput = page.locator('input[type="date"]').nth(1);
    await startInput.fill('2023-01-01');
    await endInput.fill('2023-03-01');

    const badSpanPromise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/evidence/investigations/baseline') && res.status() === 422
    );
    await page.getByRole('button', { name: /Validate & Register Baseline/i }).click();
    await badSpanPromise;
    await expect(page.getByRole('alert').first()).toContainText(/365 days/i);

    // Recover by restoring full 2-year cached NOAA OISST span (2023-01-01 to 2024-12-31)
    await endInput.fill('2024-12-31');
    const regBasePromise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/evidence/investigations/baseline') && res.status() === 201
    );
    await page.getByRole('button', { name: /Validate & Register Baseline/i }).click();
    await regBasePromise;

    // 4. Representation Generation Protocol with both accepted and rejected configs (depth guard + 0.10° upsampling)
    await page.getByLabel('Test Depth Guard').check();
    const genPromise = page.waitForResponse(
      (res) => res.url().includes('/api/v1/representations/generate') && res.status() === 200
    );
    await page.getByRole('button', { name: /Generate & Validate/i }).click();
    await genPromise;
    const acceptedSummary = page.getByTestId('generation-summary-accepted');
    const rejectedSummary = page.getByTestId('generation-summary-rejected');
    await expect(acceptedSummary).toContainText(/Accepted configurations \([1-9]\d*\)/);
    await expect(rejectedSummary).toContainText(/Rejected \/ unsupported configurations \([1-9]\d*\)/);

    // 5. Launch Controlled Investigation, observe progress & completion, and inspect stability profile + evidence inspector
    const startInvPromise = page.waitForResponse(
      (res) => res.url().endsWith('/api/v1/investigations') && res.request().method() === 'POST' && res.status() === 202
    );
    await page.getByRole('button', { name: /Execute Controlled Investigation/i }).click();
    const startInvResp = await startInvPromise;
    const createdInv = (await startInvResp.json()) as { investigation_id: string };
    expect(createdInv.investigation_id).toBeTruthy();

    const stabilityProfile = page.getByTestId('workbench-stability-profile');
    await expect(stabilityProfile).toBeVisible({ timeout: 120_000 });
    await expect(page.getByText('COMPLETED', { exact: true }).first()).toBeVisible();
    await expect(stabilityProfile.getByText('NOT_ASSESSED', { exact: true }).first()).toBeVisible();

    // Open Evidence Inspector on an executed representation run
    const inspectBtns = page.getByRole('button', { name: 'Inspect', exact: true });
    await expect(inspectBtns.first()).toBeVisible();
    await inspectBtns.nth(1).click();
    await expect(page.getByTestId('evidence-inspector-panel')).toBeVisible();

    // 6. Replay execution, Replay History persistence & Section 11 Report integration
    const replayRespPromise = page.waitForResponse(
      (res) =>
        res.url().includes(`/api/v1/investigations/${createdInv.investigation_id}/replay`) &&
        res.request().method() === 'POST' &&
        res.status() === 200
    );
    const replayHistPromise = page.waitForResponse(
      (res) =>
        res.url().includes(`/api/v1/investigations/${createdInv.investigation_id}/replays`) &&
        res.request().method() === 'GET' &&
        res.status() === 200
    );
    const reportRefreshPromise = page.waitForResponse(
      (res) =>
        res.url().includes(`/api/v1/investigations/${createdInv.investigation_id}/report`) &&
        res.request().method() === 'GET' &&
        res.status() === 200
    );

    await page.getByRole('button', { name: /Verify Deterministic Replay/i }).click();
    await replayRespPromise;
    await replayHistPromise;
    const refreshedReportResp = await reportRefreshPromise;
    const refreshedReport = (await refreshedReportResp.json()) as {
      report?: {
        '11_provenance_and_replay'?: {
          replay_verification?: { replay_tier?: string; replay_verified?: boolean };
          replay_history?: unknown[];
        };
      };
      markdown?: string;
    };
    const sec11 = refreshedReport.report?.['11_provenance_and_replay'];
    expect(sec11?.replay_history?.length).toBeGreaterThanOrEqual(1);
    expect(sec11?.replay_verification?.replay_tier).toBe('EXACT_REPLAY');
    expect(sec11?.replay_verification?.replay_verified).toBe(true);

    const replayBanner = page.getByTestId('replay-tier-banner');
    await expect(replayBanner).toBeVisible();
    await expect(replayBanner).toContainText('EXACT_REPLAY');

    const historyPanel = page.getByTestId('workbench-replay-history');
    await expect(historyPanel).toBeVisible();
    await expect(historyPanel).toContainText('Persisted Replay Verification History');
    await expect(historyPanel).toContainText('EXACT_REPLAY');

    // Verify Markdown report preview renders Section 11 and JSON export downloads cleanly
    await expect(page.locator('pre')).toContainText(/## 11\. Provenance/i);
    const dlPromise = page.waitForEvent('download');
    await page.getByRole('button', { name: /Export JSON/i }).click();
    const dl = await dlPromise;
    expect(dl.suggestedFilename()).toContain('.json');

    // 7. Navigate to Evaluation Platform and verify synthetic benchmark vs empirical telemetry separation
    await page.getByRole('button', { name: 'Evaluation', exact: true }).click();
    await expect(page.getByTestId('evaluation-separation-banner')).toBeVisible({ timeout: 20_000 });
    await expect(page.getByText('SYNTHETIC GROUND TRUTH', { exact: true })).toBeVisible();
    await expect(page.getByText('EMPIRICAL ARCHIVE', { exact: true })).toBeVisible();
    await expect(page.getByText('100.0%').first()).toBeVisible();
    await expect(page.getByText(/Conventional Single-Run Workflow vs\. OceanX Platform/i)).toBeVisible();

    expect(runtimeErrors).toEqual([]);
  });
});
