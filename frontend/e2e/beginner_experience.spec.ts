import { test, expect, type Page } from '@playwright/test';

/**
 * Beginner-friendly experience contract (Simple View / Research View).
 *
 * These tests hold the claims the phase makes:
 * - Simple View is the default and the only implementation of the beginner layer
 *   is the canonical glossary + screen-explanation registry;
 * - the preference persists, and switching it never refetches, recomputes or
 *   changes a scientific value;
 * - unsupported capabilities stay unsupported, RSI identities stay
 *   distinguishable, missing values stay truthful, and INCONCLUSIVE is never
 *   presented as stability, instability or a failed run;
 * - all 13 workflow steps and all 5 supporting tools carry an explanation;
 * - no viewport from 320 px to 1920 px gains horizontal document overflow.
 */

// SDR-010: the reported provisional RSI is the four-score mean; the other value is withdrawn.
const REPORTED_RSI = '0.5995581764290283';
const WITHDRAWN_RSI = '0.5959143907173985';

const ALL_TABS: Array<[string, string]> = [
  ['Overview', 'dashboard'],
  ['Dataset Explorer', 'dataset'],
  ['Representations', 'representations'],
  ['Stability Analysis', 'stability'],
  ['Attribution', 'attribution'],
  ['Multisource', 'sources'],
  ['Interpretation', 'interpretation'],
  ['Provenance', 'provenance'],
  ['Experiments', 'experiments'],
  ['Configure Experiment', 'configure'],
  ['Execution Monitor', 'monitor'],
  ['Reports', 'reports'],
  ['Research Workbench', 'workbench'],
  ['Evaluation', 'evaluation'],
];

async function signIn(page: Page): Promise<void> {
  const apiKey = process.env.OCEANX_E2E_API_KEY;
  if (!apiKey) throw new Error('OCEANX_E2E_API_KEY is required for the beginner E2E suite.');
  await page.addInitScript(
    ([key]) => {
      sessionStorage.setItem('oceanx_session_credentials', JSON.stringify({ apiKey: key }));
    },
    [apiKey],
  );
}

async function openStep(page: Page, step: number): Promise<void> {
  await page.goto(`/?step=${step}`);
  await expect(page.getByTestId('screen-guide')).toBeVisible();
}

async function openTab(page: Page, tab: string): Promise<void> {
  await page.goto(`/?tab=${tab}`);
  await expect(page.getByTestId('screen-guide')).toBeVisible();
}

test('Simple View is the default and every one of the 13 steps is explained', async ({ page }) => {
  await signIn(page);
  await openStep(page, 1);

  await expect(page.getByTestId('view-mode-toggle')).toHaveAttribute('data-view-mode', 'simple');
  await expect(page.getByTestId('view-mode-simple')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('view-mode-research')).toHaveAttribute('aria-pressed', 'false');

  const stored = await page.evaluate(() => window.localStorage.getItem('oceanx_view_mode'));
  expect(stored, 'a fresh profile stores no preference and must default to simple').toBeNull();

  const titles: string[] = [];
  for (let step = 1; step <= 13; step += 1) {
    await openStep(page, step);
    const guide = page.getByTestId('screen-guide');
    await expect(guide).toHaveAttribute('data-view-mode', 'simple');
    await expect(page.getByTestId('screen-guide-step')).toContainText(`Step ${step} of 13`);

    const title = (await guide.locator('h2').innerText()).trim();
    expect(title.length, `step ${step} must have a plain-language title`).toBeGreaterThan(10);
    titles.push(title);

    // Simple View keeps the formal method behind one click, never removed.
    await expect(guide.getByTestId('research-details')).not.toHaveAttribute('open', /.*/);
    await expect(page.getByTestId('next-step-guidance')).toBeVisible();
  }

  expect(new Set(titles).size, 'shared tabs explain their steps with one screen description').toBe(8);
});

test('the explanation level persists across reloads and navigation', async ({ page }) => {
  await signIn(page);
  await openStep(page, 7);

  await page.getByTestId('view-mode-research').click();
  await expect(page.getByTestId('screen-guide')).toHaveAttribute('data-view-mode', 'research');
  await expect(page.getByTestId('screen-guide')).toContainText(
    'TOST Equivalence Testing & Representation Stability Index',
  );

  await page.reload();
  await expect(page.getByTestId('screen-guide')).toHaveAttribute('data-view-mode', 'research');

  await openTab(page, 'reports');
  await expect(page.getByTestId('screen-guide')).toHaveAttribute('data-view-mode', 'research');

  const stored = await page.evaluate(() => window.localStorage.getItem('oceanx_view_mode'));
  expect(stored).toBe('research');

  await page.getByTestId('view-mode-simple').click();
  await expect(page.getByTestId('screen-guide')).toHaveAttribute('data-view-mode', 'simple');
});

test('switching the explanation level never refetches or changes a result', async ({ page }) => {
  await signIn(page);
  await openStep(page, 7);

  const readGovernance = () =>
    page.evaluate(() => ({
      reported: document.querySelector('[data-testid="scientific-scope-reported-rsi"]')?.textContent,
      withdrawn: document.querySelector('[data-testid="scientific-scope-withdrawn-rsi"]')?.textContent,
      status: document.querySelector('[data-testid="scientific-scope-disclosure"]')?.textContent,
      stabilityHeader: document.querySelector('main h1')?.textContent,
      guide: document.querySelector('[data-testid="screen-guide"]')?.textContent,
    }));

  // Capability metadata loads asynchronously and is not part of the
  // presentation toggle. Wait for it to settle so this test compares two
  // stable snapshots instead of racing the initial fetch.
  await expect(page.getByTestId('scientific-scope-disclosure')).not.toContainText(
    'Capability metadata loading',
    { timeout: 30_000 }
  );

  const before = await readGovernance();

  let apiCalls = 0;
  const countApi = (request: { url: () => string }) => {
    if (request.url().includes('/api/v1/')) apiCalls += 1;
  };
  page.on('request', countApi);

  await page.getByTestId('view-mode-research').click();
  await expect(page.getByTestId('screen-guide')).toHaveAttribute('data-view-mode', 'research');
  await page.waitForTimeout(600);
  const after = await readGovernance();
  page.off('request', countApi);

  expect(after.reported).toBe(before.reported);
  expect(after.withdrawn).toBe(before.withdrawn);
  expect(after.reported).toBe(REPORTED_RSI);
  expect(after.status).toBe(before.status);
  expect(after.stabilityHeader).toBe(before.stabilityHeader);
  expect(apiCalls, 'a presentation-only toggle must not refetch scientific data').toBe(0);

  // The research level adds detail; it must not drop the limitations.
  expect(after.guide).toContain('What it does not establish');
  expect(after.guide).toContain('INCONCLUSIVE is not stability');
});

test('unsupported capabilities stay unsupported in both views', async ({ page }) => {
  await signIn(page);

  for (const mode of ['simple', 'research'] as const) {
    await openTab(page, 'sources');

    if (mode === 'research') {
      await page.getByTestId('view-mode-research').click();
    }
    await expect(page.getByTestId('screen-guide')).toHaveAttribute('data-view-mode', mode);

    const depth = page.getByTestId('scientific-scope-capability-depth_regime');
    await expect(depth).toHaveAttribute('data-capability', 'PARTIALLY_IMPLEMENTED');
    await expect(depth).toContainText('Partially executable');

    const composition = page.getByTestId('scientific-scope-capability-source_composition');
    await expect(composition).toHaveAttribute('data-capability', 'SCHEMA_ONLY');
    await expect(composition).toContainText('Schema only');

    await expect(page.getByTestId('scientific-scope-disclosure')).toContainText(
      'Depth regime is PARTIALLY_IMPLEMENTED: genuine ARGO/RAMA ingestion',
    );
    await expect(page.getByTestId('screen-guide-result')).toContainText(
      'depth stability statistical inference remains UNSUPPORTED',
    );
  }
});

test('RSI source identities stay distinguishable and missing values stay truthful', async ({
  page,
}) => {
  await signIn(page);
  await openStep(page, 1);

  const reported = page.getByTestId('scientific-scope-reported-rsi');
  const withdrawn = page.getByTestId('scientific-scope-withdrawn-rsi');
  await expect(reported).toHaveText(REPORTED_RSI);
  await expect(withdrawn).toHaveText(WITHDRAWN_RSI);
  await expect(reported).not.toHaveText(WITHDRAWN_RSI);
  await expect(page.getByTestId('scientific-scope-withdrawn-rsi-box')).toContainText(
    'Withdrawn value: no traceable origin (SDR-010)'
  );

  const disclosure = page.getByTestId('scientific-scope-disclosure');
  await expect(disclosure).toContainText('Reported provisional RSI');
  await expect(disclosure).not.toContainText('Canonical provisional RSI');
  await expect(disclosure).toContainText('STATUS: INCONCLUSIVE');
  await expect(disclosure).toContainText('CALIBRATION_NOT_ACCEPTED');
  await expect(disclosure).toContainText('SCIENTIFICALLY_VALIDATED = 0');

  // Missing evidence must be stated as missing, never filled with a number.
  for (const mode of ['simple', 'research'] as const) {
    await openStep(page, 7);
    if (mode === 'research') await page.getByTestId('view-mode-research').click();
    await expect(page.getByTestId('screen-guide')).toHaveAttribute('data-view-mode', mode);
    await expect(
      page.getByRole('heading', { name: 'No Experiment Selected' }),
    ).toBeVisible();
    await expect(page.getByText(/Baseline β:/)).toHaveCount(0);
    await expect(page.getByTestId('screen-guide')).not.toContainText(/RSI 0\.\d/);
  }
});

test('INCONCLUSIVE is never presented as stability, instability or a failed run', async ({
  page,
}) => {
  await signIn(page);

  for (const mode of ['simple', 'research'] as const) {
    // The governance disclosure is present on every screen that can be viewed
    // before an experiment exists.
    await openStep(page, 1);
    if (mode === 'research') await page.getByTestId('view-mode-research').click();
    const disclosure = page.getByTestId('scientific-scope-disclosure');
    await expect(disclosure).toContainText('STATUS: INCONCLUSIVE');
    await expect(disclosure).toContainText('CALIBRATION_NOT_ACCEPTED');
    await expect(disclosure).toContainText('SCIENTIFICALLY_VALIDATED = 0');
    await expect(disclosure).not.toContainText(/SCIENTIFICALLY_VALIDATED = [1-9]/);

    // The stability screen explains what INCONCLUSIVE does and does not mean,
    // in both explanation levels.
    await openStep(page, 7);
    if (mode === 'research') await page.getByTestId('view-mode-research').click();
    await expect(page.getByTestId('screen-guide')).toHaveAttribute('data-view-mode', mode);

    const guide = page.getByTestId('screen-guide-result');
    await expect(guide).toContainText('INCONCLUSIVE is not stability, not instability');
    await expect(guide).toContainText('not "no change", and not a failed execution');
    await expect(guide).not.toContainText(/INCONCLUSIVE is (a )?stable/i);
    await expect(guide).not.toContainText(/INCONCLUSIVE (means|proves) (the )?method/i);
  }
});

test('every scientific section and workspace tool carries a page explanation', async ({ page }) => {
  await signIn(page);

  for (const [label, id] of ALL_TABS) {
    await openTab(page, id);
    const guide = page.getByTestId('screen-guide');
    await expect(guide, `${label} must explain itself`).toHaveAttribute('data-screen', id);
    await expect(page.getByTestId('view-mode-toggle')).toBeVisible();
    await expect(page.getByTestId('next-step-guidance')).toBeVisible();
    await expect(guide.getByTestId('why-this-matters')).toBeVisible();
    await expect(guide.locator('[data-testid="plain-language-explanation"]').first()).toBeVisible();
  }
});

test('glossary wording is identical in both views and reaches every term', async ({ page }) => {
  await signIn(page);
  await openStep(page, 7);

  const term = page.getByTestId('term-help').first();
  await term.click();
  const panel = page.getByTestId('term-help-panel').first();
  const simpleText = await panel.getByTestId('term-help-simple').innerText();
  const researchText = await panel.getByTestId('term-help-research').innerText();
  expect(simpleText.length).toBeGreaterThan(30);
  expect(researchText.length).toBeGreaterThan(30);
  expect(researchText).not.toBe(simpleText);

  await page.getByTestId('view-mode-research').click();
  await expect(page.getByTestId('screen-guide')).toHaveAttribute('data-view-mode', 'research');
  const researchAgain = await page
    .getByTestId('term-help-panel')
    .first()
    .getByTestId('term-help-research')
    .innerText();
  expect(researchAgain, 'one glossary, two display levels').toBe(researchText);

  const chips = await page.getByTestId('term-help').count();
  expect(chips, 'the stability screen must surface its key terms').toBeGreaterThanOrEqual(8);
});

test('the beginner layer adds no overflow from 320 px to 1920 px', async ({ page }) => {
  await signIn(page);

  for (const width of [320, 390, 1024, 1280, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    await openStep(page, 7);
    await page.waitForTimeout(300);

    const metrics = await page.evaluate(() => {
      const toggle = document.querySelector('[data-testid="view-mode-toggle"]');
      const guide = document.querySelector('[data-testid="screen-guide"]');
      const nav = document.querySelector('nav[aria-label="Primary sections"]');
      return {
        docWidth: document.documentElement.scrollWidth,
        viewport: window.innerWidth,
        toggleVisible: Boolean(toggle && toggle.getBoundingClientRect().width > 0),
        labels: Array.from(toggle?.querySelectorAll('button span') ?? [])
          .filter((span) => span.offsetParent !== null)
          .map((span) => (span.textContent || '').trim()),
        guideBox: guide ? guide.getBoundingClientRect().toJSON() : null,
        navGroups: nav?.querySelectorAll('[role="group"]').length ?? 0,
        navTabs: document.querySelectorAll('[data-nav-tab]').length,
      };
    });

    expect(metrics.docWidth, `document overflow at ${width}px`).toBeLessThanOrEqual(width + 1);
    expect(metrics.toggleVisible, `view toggle must be reachable at ${width}px`).toBe(true);
    expect(metrics.labels, `both level labels must be readable at ${width}px`).toEqual([
      'Simple View',
      'Research View',
    ]);
    expect(metrics.guideBox).not.toBeNull();
    expect(metrics.guideBox!.x).toBeGreaterThanOrEqual(-1);
    expect(metrics.guideBox!.x + metrics.guideBox!.width).toBeLessThanOrEqual(width + 1);
    expect(metrics.navGroups).toBe(2);
    expect(metrics.navTabs).toBe(14);

    // Research View must be equally contained.
    await page.getByTestId('view-mode-research').click();
    await page.waitForTimeout(300);
    const researchWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(researchWidth, `research view overflow at ${width}px`).toBeLessThanOrEqual(width + 1);
    await page.getByTestId('view-mode-simple').click();
  }
});
