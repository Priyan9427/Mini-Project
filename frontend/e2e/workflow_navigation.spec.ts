import { test, expect, type Page } from '@playwright/test';

/**
 * Phase 1 workflow-navigation contract.
 *
 * `step` is authoritative, the tab is derived, and every navigation action
 * creates exactly one history entry. These tests run against the production
 * build served by the API on the disposable synthetic schema-v7 database.
 */

const STEP_TAB = [
  'dashboard',
  'dashboard',
  'dataset',
  'representations',
  'representations',
  'representations',
  'stability',
  'attribution',
  'attribution',
  'sources',
  'sources',
  'interpretation',
  'provenance',
] as const;

const TAB_LABEL: Record<string, string> = {
  dashboard: 'Overview',
  dataset: 'Dataset Explorer',
  sources: 'Multisource',
  experiments: 'Experiments',
  configure: 'Configure Experiment',
  monitor: 'Execution Monitor',
  representations: 'Representations',
  stability: 'Stability Analysis',
  attribution: 'Attribution',
  interpretation: 'Interpretation',
  provenance: 'Provenance',
  reports: 'Reports',
  workbench: 'Research Workbench',
  evaluation: 'Evaluation',
};

const SHARED_STEPS = new Set([1, 2, 4, 5, 6, 8, 9, 10, 11]);

// Scientific sections first, in exact workflow order, then the supporting
// workspace tools. This mirrors WORKFLOW_TABS + WORKSPACE_TABS.
const WORKFLOW_NAV_ORDER = [
  'Overview',
  'Dataset Explorer',
  'Representations',
  'Stability Analysis',
  'Attribution',
  'Multisource',
  'Interpretation',
  'Provenance',
];

const WORKSPACE_NAV_ORDER = [
  'Experiments',
  'Configure Experiment',
  'Execution Monitor',
  'Reports',
  'Research Workbench',
  'Evaluation',
];

const NAV_ORDER = [...WORKFLOW_NAV_ORDER, ...WORKSPACE_NAV_ORDER];

const WORKFLOW_TAB_FIRST_STEP: Array<[string, number]> = [
  ['Overview', 1],
  ['Dataset Explorer', 3],
  ['Representations', 4],
  ['Stability Analysis', 7],
  ['Attribution', 8],
  ['Multisource', 10],
  ['Interpretation', 12],
  ['Provenance', 13],
];

async function authenticate(page: Page): Promise<void> {
  const apiKey = process.env.OCEANX_E2E_API_KEY;
  if (!apiKey) throw new Error('OCEANX_E2E_API_KEY is required for workflow navigation E2E.');
  await page.addInitScript(
    ([key]) => {
      sessionStorage.setItem('oceanx_session_credentials', JSON.stringify({ apiKey: key }));
    },
    [apiKey]
  );
}

function search(page: Page): URLSearchParams {
  return new URL(page.url()).searchParams;
}

async function expectStep(page: Page, step: number): Promise<void> {
  await expect(page.getByTestId('demonstration-stepper')).toContainText(`STEP ${step} OF 13`);
  const params = search(page);
  expect(params.get('step')).toBe(String(step));
  expect(params.get('tab')).toBe(STEP_TAB[step - 1]);
  await expect(
    page.locator('nav[aria-label="Primary sections"] button[aria-current="page"]')
  ).toContainText(TAB_LABEL[STEP_TAB[step - 1]]);
}

test.describe('workflow navigation contract', () => {
  test.beforeEach(async ({ page }) => {
    await authenticate(page);
  });

  test('all 13 direct step URLs resolve to their canonical tab and exact step', async ({ page }) => {
    test.setTimeout(240_000);

    for (let step = 1; step <= 13; step += 1) {
      await page.goto(`/?step=${step}`);
      await expectStep(page, step);

      const banner = page.getByTestId('shared-step-banner');
      if (SHARED_STEPS.has(step)) {
        await expect(banner).toHaveAttribute('data-active-step', String(step));
      } else {
        await expect(banner).toHaveCount(0);
      }
    }
  });

  test('Next and Previous traverse all steps with one history entry each way', async ({ page }) => {
    test.setTimeout(300_000);

    await page.goto('/?step=1');
    await expectStep(page, 1);

    for (let step = 2; step <= 13; step += 1) {
      await page.getByTitle('Next Step').click();
      await expectStep(page, step);
    }

    await expect(page.getByTitle('Next Step')).toBeDisabled();

    // Browser history walks the same sequence in both directions.
    for (let step = 12; step >= 1; step -= 1) {
      await page.goBack();
      await expectStep(page, step);
    }
    for (let step = 2; step <= 13; step += 1) {
      await page.goForward();
      await expectStep(page, step);
    }

    // Previous is an explicit navigation action and therefore pushes new
    // entries, walking back down the workflow.
    for (let step = 12; step >= 1; step -= 1) {
      await page.getByTitle('Previous Step').click();
      await expectStep(page, step);
    }

    await expect(page.getByTitle('Previous Step')).toBeDisabled();
  });

  test('refresh restores the exact step and selected tab', async ({ page }) => {
    await page.goto('/?step=9&exp=exp_phase1&inv=inv_phase1');
    await expectStep(page, 9);

    await page.reload();
    await expectStep(page, 9);
    expect(search(page).get('exp')).toBe('exp_phase1');
    expect(search(page).get('inv')).toBe('inv_phase1');
  });

  test('legacy and conflicting URLs canonicalize without adding history entries', async ({ page }) => {
    await page.goto('/?step=3');
    await expectStep(page, 3);

    // Legacy tab-only link: upgraded to the canonical first step in place.
    const beforeLegacy = await page.evaluate(() => window.history.length);
    await page.evaluate(() => {
      window.history.pushState({}, '', '/?tab=attribution');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    await expectStep(page, 8);
    expect(await page.evaluate(() => window.history.length)).toBe(beforeLegacy + 1);

    // A valid step wins over a conflicting tab.
    const beforeConflict = await page.evaluate(() => window.history.length);
    await page.evaluate(() => {
      window.history.pushState({}, '', '/?tab=provenance&step=5&exp=exp_keep');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    await expectStep(page, 5);
    expect(search(page).get('exp')).toBe('exp_keep');
    expect(await page.evaluate(() => window.history.length)).toBe(beforeConflict + 1);

    // Invalid step and tab recover to dashboard step 1 via replaceState only.
    const beforeInvalid = await page.evaluate(() => window.history.length);
    await page.evaluate(() => {
      window.history.pushState({}, '', '/?tab=bogus&step=99&inv=inv_keep');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    await expectStep(page, 1);
    expect(search(page).get('inv')).toBe('inv_keep');
    expect(await page.evaluate(() => window.history.length)).toBe(beforeInvalid + 1);
    await expect(page.getByTestId('demonstration-stepper')).toContainText('STEP 1 OF 13');
  });

  test('workflow tab clicks open the canonical first step', async ({ page }) => {
    test.setTimeout(120_000);
    await page.goto('/?step=1');
    await expectStep(page, 1);

    for (const [label, step] of WORKFLOW_TAB_FIRST_STEP) {
      await page.locator('nav button').filter({ hasText: label }).first().click();
      await expectStep(page, step);
    }
  });

  test('workspace tabs stay independent and hide workflow progress', async ({ page }) => {
    test.setTimeout(120_000);

    await page.goto('/?step=10&exp=exp_phase1&inv=inv_phase1');
    await expectStep(page, 10);

    await page.locator('nav button').filter({ hasText: 'Reports' }).first().click();
    await expect(page.getByTestId('workspace-context-bar')).toBeVisible();
    await expect(page.getByTestId('workspace-context-bar')).toContainText('Reports');
    await expect(page.getByTestId('demonstration-stepper')).toHaveCount(0);
    await expect(page.locator('body')).not.toContainText('STEP 10 OF 13');

    const params = search(page);
    expect(params.get('tab')).toBe('reports');
    expect(params.has('step')).toBe(false);
    expect(params.get('exp')).toBe('exp_phase1');
    expect(params.get('inv')).toBe('inv_phase1');

    // Resume workflow returns to a workflow tab without duplicating workbench UI.
    await page.getByTestId('workspace-workflow-resume').selectOption('9');
    await expectStep(page, 9);
    await expect(page.getByTestId('workspace-context-bar')).toHaveCount(0);
    expect(search(page).get('exp')).toBe('exp_phase1');
    expect(search(page).get('inv')).toBe('inv_phase1');
  });

  test('scientific sections follow the workflow order and tools are grouped separately', async ({
    page,
  }) => {
    test.setTimeout(120_000);

    await page.goto('/?step=13');
    await expectStep(page, 13);

    const nav = page.locator('nav[aria-label="Primary sections"]');
    const workflowGroup = page.getByTestId('workflow-nav-group');
    const workspaceGroup = page.getByTestId('workspace-nav-group');

    const labelsOf = (locator: typeof nav) =>
      locator
        .locator('button')
        .evaluateAll((buttons) =>
          buttons.map((button) => (button.textContent ?? '').replace(/\s+/g, ' ').trim())
        );

    const workflowLabels = await labelsOf(workflowGroup);
    const workspaceLabels = await labelsOf(workspaceGroup);

    // Scientific sections appear in exact workflow order ...
    expect(workflowLabels).toEqual(WORKFLOW_NAV_ORDER);
    // ... and the supporting tools follow, in their own group.
    expect(workspaceLabels).toEqual(WORKSPACE_NAV_ORDER);
    expect([...workflowLabels, ...workspaceLabels]).toEqual(NAV_ORDER);

    // The groups are genuinely separate, not merely reordered.
    expect(workspaceLabels).not.toContain('Multisource');
    expect(workflowLabels).not.toContain('Execution Monitor');
    expect(workflowLabels).not.toContain('Reports');

    // A visible divider separates the two groups in DOM order.
    await expect(page.getByTestId('navigation-group-divider')).toHaveCount(1);
    const sequence = await nav.evaluate((el) =>
      Array.from(el.querySelectorAll('[data-nav-tab], [data-testid="navigation-group-divider"]')).map(
        (node) => node.getAttribute('data-nav-tab') ?? 'DIVIDER'
      )
    );
    expect(sequence.indexOf('DIVIDER')).toBe(WORKFLOW_NAV_ORDER.length);
    expect(sequence.filter((entry) => entry !== 'DIVIDER')).toEqual(
      [
        'dashboard',
        'dataset',
        'representations',
        'stability',
        'attribution',
        'sources',
        'interpretation',
        'provenance',
        'experiments',
        'configure',
        'monitor',
        'reports',
        'workbench',
        'evaluation',
      ]
    );
  });

  test('workspace tabs keep their order and horizontal overflow is controllable', async ({ page }) => {
    test.setTimeout(180_000);

    await page.goto('/?step=13');
    await expectStep(page, 13);

    const nav = page.locator('nav[aria-label="Primary sections"]');
    const labels = await nav.locator('button').evaluateAll((buttons) =>
      buttons.map((button) => (button.textContent ?? '').replace(/\s+/g, ' ').trim())
    );
    expect(labels).toEqual(NAV_ORDER);

    for (const width of [1024, 1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: 900 });
      await page.waitForTimeout(350);

      const metrics = await nav.evaluate((el) => ({
        scrollWidth: el.scrollWidth,
        clientWidth: el.clientWidth,
        scrollLeft: el.scrollLeft,
        documentWidth: document.documentElement.scrollWidth,
      }));
      expect(metrics.documentWidth, `document overflow at ${width}px`).toBeLessThanOrEqual(
        width + 1
      );

      // Labels must never wrap onto a second line.
      const tops = await nav.locator('button').evaluateAll((buttons) =>
        buttons.map((button) => Math.round(button.getBoundingClientRect().top))
      );
      expect(Math.max(...tops) - Math.min(...tops), `tab wrapping at ${width}px`).toBeLessThanOrEqual(1);

      const overflow = metrics.scrollWidth - metrics.clientWidth > 1;
      const left = page.getByTestId('tab-scroll-left');
      const right = page.getByTestId('tab-scroll-right');
      if (overflow) {
        await expect(left, `left control at ${width}px`).toBeVisible();
        await expect(right, `right control at ${width}px`).toBeVisible();

        // The active workflow tab must be fully revealed. Because the eight
        // scientific sections come first, the strip can legitimately start at
        // scroll position 0 with the active tab already visible; in that case
        // the left control is correctly disabled. The right control must always
        // work, and scrolling right must enable the left control.
        await expect(right).toBeEnabled();
        const scrollLeftBefore = await nav.evaluate((el) => el.scrollLeft);
        if (scrollLeftBefore > 1) {
          await expect(left).toBeEnabled();
        } else {
          await expect(left).toBeDisabled();
        }

        const activeBox = await nav
          .locator('button[aria-current="page"]')
          .boundingBox();
        const navBox = await nav.boundingBox();
        expect(activeBox).not.toBeNull();
        expect(navBox).not.toBeNull();
        expect(activeBox!.x).toBeGreaterThanOrEqual(navBox!.x - 1);
        expect(activeBox!.x + activeBox!.width).toBeLessThanOrEqual(
          navBox!.x + navBox!.width + 1
        );

        const beforeScroll = await nav.evaluate((el) => el.scrollLeft);
        await right.click();
        await page.waitForTimeout(450);
        const afterRight = await nav.evaluate((el) => el.scrollLeft);
        expect(afterRight).toBeGreaterThan(beforeScroll);

        await left.click();
        await page.waitForTimeout(450);
        expect(await nav.evaluate((el) => el.scrollLeft)).toBeLessThan(afterRight);
      } else {
        await expect(left).toHaveCount(0);
        await expect(right).toHaveCount(0);
      }
    }
  });

  test('keyboard scrolling moves the tab strip without layout overflow', async ({ page }) => {
    await page.setViewportSize({ width: 1024, height: 900 });
    await page.goto('/?step=13');
    await expectStep(page, 13);

    const nav = page.locator('nav[aria-label="Primary sections"]');
    const metrics = await nav.evaluate((el) => ({
      scrollWidth: el.scrollWidth,
      clientWidth: el.clientWidth,
    }));
    test.skip(metrics.scrollWidth - metrics.clientWidth <= 1, 'no overflow at 1024px');

    await nav.focus();
    await page.keyboard.press('Home');
    await page.waitForTimeout(250);
    expect(await nav.evaluate((el) => el.scrollLeft)).toBe(0);

    await page.keyboard.press('End');
    await page.waitForTimeout(250);
    const maxScroll = metrics.scrollWidth - metrics.clientWidth;
    expect(await nav.evaluate((el) => el.scrollLeft)).toBeGreaterThanOrEqual(maxScroll - 2);
  });
});
