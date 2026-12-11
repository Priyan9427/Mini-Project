import { test, expect, type Page } from '@playwright/test';

function requireE2EKey(): string {
  const key = process.env.OCEANX_SYNTH_E2E_KEY || process.env.OCEANX_E2E_API_KEY;
  if (!key) {
    throw new Error('OCEANX_E2E_API_KEY environment variable is required for workflow E2E tests.');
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
  await page.locator('#oceanx-tenant-id-input').fill('');
  await page.getByRole('button', { name: /Save Credentials/i }).click();
  await expect(page.getByTestId('auth-session-button')).toContainText('Session');
}

const TABS: ReadonlyArray<{ tab: string; marker: RegExp }> = [
  { tab: 'dashboard', marker: /Representation-Aware Finding Stability Platform/i },
  { tab: 'dataset', marker: /NOAA Daily Optimum Interpolation SST/i },
  { tab: 'sources', marker: /Multisource Evidence, Depth Structure/i },
  { tab: 'experiments', marker: /Experiment History & Cross-Run Comparison/i },
  { tab: 'configure', marker: /Configure Controlled Representation Experiment/i },
  { tab: 'monitor', marker: /No Experiment Selected for Monitoring|EXECUTION TELEMETRY/i },
  { tab: 'representations', marker: /No Experiment Selected|Representation Ledger/i },
  { tab: 'stability', marker: /No Experiment Selected|Scientific Stability Evaluation/i },
  { tab: 'attribution', marker: /No Experiment Selected|Multidimensional Sensitivity Attribution/i },
  { tab: 'interpretation', marker: /No Experiment Selected|In-Depth Researcher Interpretation/i },
  { tab: 'provenance', marker: /No Experiment Selected|Provenance/i },
  { tab: 'reports', marker: /No Experiment Selected|Scientific Stability Report/i },
  { tab: 'workbench', marker: /Evidence Configuration, Repeated Analysis/i },
  { tab: 'evaluation', marker: /Synthetic Benchmark Evaluation/i },
];

test.describe('Prompt 4 workflow reliability', () => {
  test('all 14 workspace tabs render from direct URLs without runtime crashes', async ({ page }) => {
    test.setTimeout(180_000);
    const e2eApiKey = requireE2EKey();
    const runtimeErrors: string[] = [];
    page.on('pageerror', (err) => runtimeErrors.push(err.message));

    await page.goto('/?tab=dashboard');
    await authenticateViaModal(page, e2eApiKey);

    for (const { tab, marker } of TABS) {
      await page.goto(`/?tab=${tab}`);
      await expect(page).toHaveURL(new RegExp(`tab=${tab}`));
      await expect(page.getByText(marker).first()).toBeVisible({ timeout: 30_000 });
      // Every route must settle on a real state, never a permanently blank shell.
      await expect(page.getByTestId('active-context-bar')).toBeVisible();
    }

    expect(runtimeErrors).toEqual([]);
  });

  test('the tab strip switches all 14 views and keeps the URL in sync', async ({ page }) => {
    test.setTimeout(180_000);
    const e2eApiKey = requireE2EKey();
    const runtimeErrors: string[] = [];
    page.on('pageerror', (err) => runtimeErrors.push(err.message));

    await page.goto('/?tab=dashboard');
    await authenticateViaModal(page, e2eApiKey);

    const labels = [
      'Overview',
      'Dataset Explorer',
      'Multisource',
      'Experiments',
      'Configure Experiment',
      'Execution Monitor',
      'Representations',
      'Stability Analysis',
      'Attribution',
      'Interpretation',
      'Provenance',
      'Reports',
      'Research Workbench',
      'Evaluation',
    ];

    for (let index = 0; index < labels.length; index += 1) {
      const { tab, marker } = TABS[index];
      // The Execution Monitor tab carries an ACTIVE/RUNNING badge whenever an
      // experiment context exists, so its accessible name gains a suffix.
      const navButtonName = new RegExp(`^${labels[index]}(?:\\s+(?:ACTIVE|RUNNING))?$`);
      await page.getByRole('button', { name: navButtonName }).click();
      await expect(page).toHaveURL(new RegExp(`tab=${tab}`));
      await expect(page.getByText(marker).first()).toBeVisible({ timeout: 30_000 });
    }

    expect(runtimeErrors).toEqual([]);
  });

  test('Workbench persists the selected investigation across refresh and direct routes', async ({ page }) => {
    test.setTimeout(180_000);
    const e2eApiKey = requireE2EKey();
    const runtimeErrors: string[] = [];
    page.on('pageerror', (err) => runtimeErrors.push(err.message));

    await page.goto('/?tab=workbench');
    await authenticateViaModal(page, e2eApiKey);
    await expect(page.getByText(/Evidence Configuration, Repeated Analysis/i)).toBeVisible({
      timeout: 30_000,
    });

    const strip = page.getByTestId('workbench-active-investigation');
    if ((await strip.count()) === 0) {
      // A fresh synthetic database has no investigations; the empty state must be
      // explicit and must not pretend old evidence belongs to this workspace.
      await expect(page.getByTestId('workbench-investigations-empty')).toBeVisible({
        timeout: 30_000,
      });
      expect(runtimeErrors).toEqual([]);
      return;
    }

    const select = page.getByLabel('Select investigation in workbench');
    await expect(select).toBeVisible();
    const optionValues = await select.locator('option').evaluateAll((options) =>
      options.map((option) => (option as HTMLOptionElement).value)
    );
    expect(optionValues.length).toBeGreaterThan(0);

    // Select the first investigation explicitly so the URL records the choice.
    const chosen = optionValues[0];
    await select.selectOption(chosen);
    await expect(page).toHaveURL(new RegExp(`inv=${chosen}`));
    await expect(strip).toContainText(chosen);

    // Reload keeps the same evidence scope instead of silently jumping elsewhere.
    await page.reload();
    await expect(page).toHaveURL(new RegExp(`inv=${chosen}`));
    await expect(page.getByTestId('workbench-active-investigation')).toContainText(chosen);
    await expect(
      page.getByTestId('workbench-active-investigation').getByText(/SYNTHETIC EVIDENCE|EMPIRICAL EVIDENCE/)
    ).toBeVisible();

    // Direct links open the requested investigation, not the latest one by accident.
    const directTarget = optionValues[optionValues.length - 1];
    await page.goto(`/?tab=workbench&inv=${directTarget}`);
    await expect(page.getByTestId('workbench-active-investigation')).toContainText(directTarget);
    expect(await page.getByLabel('Select investigation in workbench').inputValue()).toBe(
      directTarget
    );

    // Switching must update the URL and selected-evidence strip, and must not
    // carry a prior replay verification result into the new investigation.
    if (optionValues.length > 1) {
      const other = optionValues.find((value) => value !== directTarget)!;
      await page.getByLabel('Select investigation in workbench').selectOption(other);
      await expect(page).toHaveURL(new RegExp(`inv=${other}`));
      await expect(page.getByTestId('workbench-active-investigation')).toContainText(other);
      await expect(page.getByTestId('workbench-active-investigation')).not.toContainText(
        directTarget
      );
      await expect(page.getByTestId('replay-tier-banner')).toHaveCount(0);
    }

    expect(runtimeErrors).toEqual([]);
  });

  test('stale Workbench investigation links recover or fail visibly', async ({ page }) => {
    test.setTimeout(120_000);
    const e2eApiKey = requireE2EKey();
    const runtimeErrors: string[] = [];
    page.on('pageerror', (err) => runtimeErrors.push(err.message));

    await page.goto('/?tab=workbench&inv=inv_stale_prompt4_missing');
    await authenticateViaModal(page, e2eApiKey);
    await expect(page.getByText(/Evidence Configuration, Repeated Analysis/i)).toBeVisible({
      timeout: 30_000,
    });

    // The selected-id strip can render before the detail query settles, so wait
    // for a terminal outcome: empty store, explicit error, or loaded evidence.
    await expect(
      page
        .getByTestId('workbench-investigations-empty')
        .or(page.getByTestId('workbench-investigation-error'))
        .or(page.getByTestId('workbench-active-investigation').filter({ hasText: /EVIDENCE/ }))
    ).toBeVisible({ timeout: 30_000 });

    if (await page.getByTestId('workbench-investigation-error').isVisible().catch(() => false)) {
      // With no investigations the failure is explicit and actionable, not blank.
      await expect(page.getByTestId('workbench-investigation-error')).toContainText(
        /was not found in the persisted store|Could not load investigation data/i
      );
      await expect(
        page.getByRole('button', { name: /Retry Loading Investigation/i })
      ).toBeVisible();
    } else {
      // With persisted investigations the stale link self-heals via replaceState.
      await expect(page).not.toHaveURL(/inv=inv_stale_prompt4_missing/);
      await expect(page.getByTestId('workbench-investigation-error')).toHaveCount(0);
    }

    expect(runtimeErrors).toEqual([]);
  });

  test('navigation during an active execution keeps the monitor recoverable', async ({ page }) => {
    test.setTimeout(120_000);
    const e2eApiKey = requireE2EKey();
    const runtimeErrors: string[] = [];
    page.on('pageerror', (err) => runtimeErrors.push(err.message));

    const experimentId = 'exp_prompt4_active';
    await page.route(`**/api/v1/experiments/${experimentId}/status`, (route) =>
      route.fulfill({
        json: {
          experiment_id: experimentId,
          status: 'RUNNING',
          is_terminal: false,
          events_count: 1,
          completed_representations: 2,
          total_representations: 5,
          completed_comparisons: 1,
          total_comparisons: 4,
          current_stage: 'WORKER_RUNNING',
          stage_label: 'Re-executing analysis inside isolated worker process',
          error_message: null,
        },
      })
    );
    await page.route(`**/api/v1/experiments/${experimentId}/events`, (route) =>
      route.fulfill({ json: [] })
    );

    await page.goto(`/?tab=monitor&exp=${experimentId}`);
    await authenticateViaModal(page, e2eApiKey);
    await expect(page.getByText(/EXECUTION TELEMETRY/i)).toBeVisible({ timeout: 30_000 });

    // Leave the monitor while the execution is still active; other routes must
    // keep working and the monitor must rehydrate when we return.
    for (const tab of ['workbench', 'experiments', 'reports', 'dashboard']) {
      await page.getByRole('button', {
        name:
          tab === 'workbench'
            ? 'Research Workbench'
            : tab === 'experiments'
              ? 'Experiments'
              : tab === 'reports'
                ? 'Reports'
                : 'Overview',
        exact: true,
      }).click();
      await expect(page).toHaveURL(new RegExp(`tab=${tab}`));
    }

    await page.getByRole('button', { name: /Execution Monitor/ }).click();
    await expect(page).toHaveURL(/tab=monitor/);
    await expect(page.getByText(/EXECUTION TELEMETRY/i)).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/RUNNING/).first()).toBeVisible();

    expect(runtimeErrors).toEqual([]);
  });
});
