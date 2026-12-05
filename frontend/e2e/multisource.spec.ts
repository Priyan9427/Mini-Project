import { test, expect } from '@playwright/test';

test('Multisource tab renders catalog and geographic overlay cleanly', async ({ page }) => {
  await page.goto('/?tab=sources');
  await expect(page.getByText(/Multisource Evidence, Depth Structure & Compatibility Workspace/)).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(/NOAA Daily OISST v2.1/)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/ARGO Profiling Floats/)).toBeVisible();
  await expect(page.getByText(/PMEL OceanSITES RAMA Moorings/)).toBeVisible();
  await expect(page.getByText(/Geographic Sensor & Grid Overlay/)).toBeVisible();
});
