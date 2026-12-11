import { test, expect, type Page } from '@playwright/test';

const REAL_EXPERIMENT_ID = 'exp_noaa_oisst_20210101_20251231';

function requireE2EKey(): string {
  const key = process.env.OCEANX_E2E_API_KEY;
  if (!key) {
    throw new Error('OCEANX_E2E_API_KEY environment variable is required for real-fixture E2E tests.');
  }
  return key;
}

async function authenticateViaModal(page: Page, apiKey: string): Promise<void> {
  const keyInput = page.locator('#oceanx-api-key-input');
  if (!(await keyInput.isVisible().catch(() => false))) {
    try {
      // Protected queries can auto-open the session dialog on 401 while this
      // click is in flight; a short timeout avoids stalling on the overlay.
      await page.getByTestId('auth-session-button').click({ timeout: 5_000 });
    } catch {
      // The session dialog is already open.
    }
  }
  await expect(keyInput).toBeVisible({ timeout: 15_000 });
  await keyInput.fill(apiKey);
  await page.locator('#oceanx-tenant-id-input').fill('tenant_alpha');
  await page.getByRole('button', { name: /Save Credentials/i }).click();
  await expect(page.getByTestId('auth-session-button')).toContainText('Session');
}

test.describe('Prompt 4 real-fixture report and provenance reliability', () => {
  test('reports expose download feedback for repeated exports and recover after each action', async ({
    page,
  }) => {
    test.setTimeout(180_000);
    const e2eApiKey = requireE2EKey();
    const runtimeErrors: string[] = [];
    page.on('pageerror', (err) => runtimeErrors.push(err.message));

    await page.goto(`/?tab=reports&exp=${REAL_EXPERIMENT_ID}`);
    await authenticateViaModal(page, e2eApiKey);
    await expect(page.getByText(/Scientific Stability Report/i)).toBeVisible({ timeout: 60_000 });

    const buttons: Array<{ label: RegExp; extension: string }> = [
      { label: /Download JSON/i, extension: '.json' },
      { label: /Download CSV/i, extension: '.csv' },
      { label: /Download Markdown/i, extension: '.md' },
    ];

    for (const { label, extension } of buttons) {
      const button = page.getByRole('button', { name: label });
      await expect(button).toBeEnabled({ timeout: 30_000 });
      const [download] = await Promise.all([page.waitForEvent('download'), button.click()]);
      expect(download.suggestedFilename().toLowerCase()).toContain(extension);
      const notice = page.getByTestId('report-download-notice');
      await expect(notice).toBeVisible({ timeout: 30_000 });
      await expect(notice).toContainText(/Downloaded /i);
      await expect(button).toBeEnabled();
    }

    await expect(page.getByText(/Failed generating report|Download failed/i)).toHaveCount(0);
    expect(runtimeErrors).toEqual([]);
  });

  test('provenance exports and artifact downloads confirm success repeatedly', async ({ page }) => {
    test.setTimeout(180_000);
    const e2eApiKey = requireE2EKey();
    const runtimeErrors: string[] = [];
    page.on('pageerror', (err) => runtimeErrors.push(err.message));

    await page.goto(`/?tab=provenance&exp=${REAL_EXPERIMENT_ID}`);
    await authenticateViaModal(page, e2eApiKey);
    await expect(page.getByText(/Provenance/i).first()).toBeVisible({ timeout: 60_000 });

    const exportButton = page.getByRole('button', { name: /Export JSON/i });
    await expect(exportButton).toBeEnabled({ timeout: 30_000 });
    const [firstDownload] = await Promise.all([
      page.waitForEvent('download'),
      exportButton.click(),
    ]);
    expect(firstDownload.suggestedFilename()).toContain('.json');
    await expect(page.getByTestId('provenance-download-notice')).toContainText(/Downloaded /i);

    // Repeat the same export: success feedback must be re-issued, not silently
    // swallowed by stale busy state.
    const [secondDownload] = await Promise.all([
      page.waitForEvent('download'),
      exportButton.click(),
    ]);
    expect(secondDownload.suggestedFilename()).toContain('.json');
    await expect(page.getByTestId('provenance-download-notice')).toContainText(/Downloaded /i);
    await expect(exportButton).toBeEnabled();

    // Registered artifacts, when present, must either download with feedback or
    // surface the server's explicit failure. The real-fixture seeder copies
    // artifact rows but not files, so stored paths point outside the isolated
    // scratch artifact root and the API correctly answers 403.
    const artifactDownload = page.getByRole('button', { name: 'Download', exact: true }).first();
    if (await artifactDownload.isVisible().catch(() => false)) {
      const downloadPromise = page
        .waitForEvent('download', { timeout: 15_000 })
        .catch(() => null);
      await artifactDownload.click();
      const artifactFile = await downloadPromise;
      if (artifactFile) {
        expect(artifactFile.suggestedFilename().length).toBeGreaterThan(0);
        await expect(page.getByTestId('provenance-download-notice')).toContainText(/Downloaded /i);
      } else {
        const failure = page.getByText(/Download failed:/i);
        await expect(failure).toBeVisible({ timeout: 30_000 });
        await expect(failure).toContainText(/Artifact access forbidden|not found/i);
        // A failed download must release the busy state for the export buttons.
        await expect(exportButton).toBeEnabled();
      }
    }

    // The copied production study has no replay rows, so replay history may be
    // legitimately absent. The page must still render its artifacts/manifest
    // sections instead of collapsing after the export actions.
    await expect(page.getByText(/Registered Result Artifacts/i)).toBeVisible();
    await expect(page.getByText(/Provenance Manifest Inspector/i)).toBeVisible();
    expect(runtimeErrors).toEqual([]);
  });
});
