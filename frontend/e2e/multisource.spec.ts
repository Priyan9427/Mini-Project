import { test, expect } from '@playwright/test';

test('Multisource tab renders catalog and geographic overlay cleanly', async ({ page }) => {
  const e2eApiKey = process.env.OCEANX_SYNTH_E2E_KEY || process.env.OCEANX_E2E_API_KEY;
  if (!e2eApiKey) {
    throw new Error('OCEANX_E2E_API_KEY environment variable is required to authenticate E2E runs.');
  }

  await page.goto('/?tab=sources');
  await expect(page.getByText(/Multisource Evidence, Depth Structure & Compatibility Workspace/)).toBeVisible({ timeout: 20_000 });
  const authButton = page.getByTestId('auth-session-button');
  if (!(await page.locator('#oceanx-api-key-input').isVisible().catch(() => false))) {
    await authButton.click();
  }
  await page.locator('#oceanx-api-key-input').fill(e2eApiKey);
  await page.getByRole('button', { name: /Save Credentials/i }).click();
  await expect(authButton).toContainText('Session');
  await expect(page.getByText(/NOAA Daily OISST v2.1/)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/ARGO Profiling Floats/)).toBeVisible();
  await expect(page.getByText(/PMEL OceanSITES RAMA Moorings/)).toBeVisible();
  await expect(page.getByText(/Geographic Sensor & Grid Overlay/)).toBeVisible();
});
