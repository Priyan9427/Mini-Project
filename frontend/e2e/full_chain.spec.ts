/**
 * Full chain through the real UI, API, engine and worker processes, with no mocks:
 * dataset -> configure -> run -> results -> replay -> export.
 *
 * The stock synthetic data repeats one map every day, so its true trend is zero. This
 * spec starts its own backend with a time-varying synthetic profile whose trends are
 * known (tests/fixtures/synthetic_datasets.py, TREND_ANNUAL_E2E_TRUTH). The shared
 * Playwright backend is not touched and keeps the stock generator.
 */
import { execFileSync, spawn, type ChildProcess } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';

import { expect, test, type Download, type Locator, type Page } from '@playwright/test';

import { runRoot, scratchDataDir } from './paths';
import { repoRoot, resolvePythonExecutable } from './python';

const SUBDOMAIN_REP = 'REP_SUBDOMAIN_10p00_15p00_80p00_90p00';
const PROT = 0.01;
/** Half the equivalence margin: tight enough that a wrong trend cannot pass. */
const TREND_TOLERANCE = 0.005;
const RUN_TIMEOUT = 300_000;
const NOTHING_TO_VERIFY =
  'The original experiment produced no comparable finding, so there is nothing to verify. The replay reproduced the same outcome.';

const chainRoot = path.join(runRoot, 'full_chain');
const serverLog = path.join(chainRoot, 'server.log');
const apiKey = `pw-chain-${crypto.randomBytes(12).toString('hex')}`;

interface Truth {
  baseline: number;
  north: number;
  amplitude: number;
}

let server: ChildProcess | undefined;
let baseUrl = '';
let truth: Truth;

async function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.once('error', reject);
    probe.listen(0, '127.0.0.1', () => {
      const { port } = probe.address() as net.AddressInfo;
      probe.close(() => resolve(port));
    });
  });
}

/** True regional trends, from the planted values and the official mask only. */
function readTruth(): Truth {
  const code = [
    'import json',
    'from oceanx.oceanx_engine.preprocessing.masks import load_official_noaa_land_sea_mask as load',
    'from tests.fixtures.synthetic_datasets import TREND_ANNUAL_E2E_TRUTH as t, trend_annual_true_regional_trend as trend',
    'm = load()',
    'print(json.dumps({"baseline": trend(m), "north": trend(m, 10.0, 15.0), "amplitude": t["annual_amplitude_degC"]}))',
  ].join('\n');
  const out = execFileSync(resolvePythonExecutable(), ['-c', code], {
    cwd: repoRoot,
    encoding: 'utf8',
    env: {
      ...process.env,
      PYTHONPATH: repoRoot,
      OCEANX_DATA_DIR: path.join(chainRoot, 'data'),
      OCEANX_ENFORCE_TEST_ISOLATION: '1',
    },
  });
  return JSON.parse(out.trim().split(/\r?\n/).pop() ?? '') as Truth;
}

test.beforeAll(async () => {
  test.setTimeout(240_000);
  fs.mkdirSync(chainRoot, { recursive: true });
  // Own copy of the seeded synthetic cache and mask. The repository data is never used.
  fs.cpSync(scratchDataDir, path.join(chainRoot, 'data'), { recursive: true });
  truth = readTruth();

  const port = await freePort();
  baseUrl = `http://127.0.0.1:${port}`;
  const log = fs.openSync(serverLog, 'w');
  server = spawn(
    resolvePythonExecutable(),
    ['-m', 'uvicorn', 'oceanx.api.main:app', '--host', '127.0.0.1', '--port', String(port)],
    {
      cwd: repoRoot,
      stdio: ['ignore', log, log],
      env: {
        ...process.env,
        PYTHONPATH: [path.join(repoRoot, 'frontend', 'e2e', 'harness', 'time_varying_synthetic'), repoRoot].join(
          path.delimiter,
        ),
        OCEANX_E2E_SYNTHETIC_PROFILE: 'trend_annual',
        OCEANX_ENFORCE_TEST_ISOLATION: '1',
        OCEANX_DATA_DIR: path.join(chainRoot, 'data'),
        OCEANX_DB_PATH: path.join(chainRoot, 'chain.db'),
        OCEANX_ARTIFACT_DIR: path.join(chainRoot, 'artifacts'),
        OCEANX_SOURCES_DIR: path.join(chainRoot, 'sources'),
        OCEANX_API_KEYS: `${apiKey}:tenant_pw_chain:researcher`,
      },
    },
  );
  fs.closeSync(log);

  await expect
    .poll(
      async () => {
        if (server?.exitCode != null) {
          throw new Error(`Backend exited early. Log:\n${fs.readFileSync(serverLog, 'utf8').slice(-4000)}`);
        }
        return fetch(`${baseUrl}/api/v1/health`).then((r) => r.ok, () => false);
      },
      { timeout: 180_000, intervals: [500, 1000, 2000] },
    )
    .toBe(true);
});

test.afterAll(async () => {
  const child = server;
  if (!child?.pid || child.exitCode != null) return;
  const exited = new Promise<void>((resolve) => child.once('exit', () => resolve()));
  if (process.platform === 'win32') {
    // Also ends worker processes, so the run directory can be removed afterwards.
    execFileSync('taskkill', ['/pid', String(child.pid), '/T', '/F'], { stdio: 'ignore' });
  } else {
    child.kill('SIGTERM');
  }
  await exited;
});

async function signIn(page: Page) {
  await page.goto(baseUrl);
  await page.getByTestId('auth-session-button').click();
  await page.locator('#oceanx-api-key-input').fill(apiKey);
  await page.getByRole('button', { name: /Save Credentials/i }).click();
  await expect(page.getByTestId('auth-session-button')).toContainText('Session');
}

const openTab = (page: Page, name: string) => page.getByRole('button', { name, exact: true }).click();

/** Wording that would present these software runs as validated or observed science. */
const FORBIDDEN_CLAIMS = [
  /SCIENTIFICALLY_VALIDATED\s*[=:]\s*[1-9]/,
  /\bCALIBRATION_ACCEPTED\b/,
  /calibration (?:is|was|has been) accepted/i,
  /\b(?:is|are|was|were|been) (?:now )?(?:scientifically|empirically) validated/i,
  /scientifically validated (?:finding|result|conclusion|trend)/i,
  /\bEMPIRICAL EVIDENCE\b/,
  /EMPIRICAL OBSERVATIONAL REPORT/,
];

/** The run is labelled synthetic, the governance status is shown, and nothing claims validation. */
async function expectHonestLabels(page: Page) {
  await expect(page.getByTestId('active-context-bar')).toContainText('SYNTHETIC EVIDENCE');
  const scope = page.getByTestId('scientific-scope-disclosure').first();
  await expect(scope).toContainText('STATUS: INCONCLUSIVE');
  await expect(scope).toContainText('CALIBRATION_NOT_ACCEPTED');
  await expect(scope).toContainText('SCIENTIFICALLY_VALIDATED = 0');
  const text = await page.locator('body').innerText();
  for (const claim of FORBIDDEN_CLAIMS) expect(text).not.toMatch(claim);
}

/** Configure and launch through the form: REP_0 against weekly, monthly and a northern subdomain. */
async function launch(page: Page, options: { name: string; endDate: string; minObservations: string }) {
  await openTab(page, 'Configure Experiment');
  await page.locator('#exp-name').fill(options.name);
  await page.locator('#exp-synthetic-toggle').check();
  await page.locator('#exp-start-date').fill('2021-01-01');
  await page.locator('#exp-end-date').fill(options.endDate);
  await page.locator('#exp-prot').fill(String(PROT));
  await page.locator('#exp-bootstraps').fill('50');
  await page.locator('#exp-min-obs').fill(options.minObservations);
  await page.locator('#exp-diag-bootstraps').fill('99');
  for (const name of [/^Spatial 0\.50°/, /^Spatial 1\.00°/, /^Sampling 75%/, /^Sampling 50%/, /^Sampling 25%/]) {
    await page.getByRole('checkbox', { name }).uncheck();
  }
  await expect(page.getByRole('checkbox', { name: /^Temporal Weekly/ })).toBeChecked();
  await expect(page.getByRole('checkbox', { name: /^Temporal Monthly/ })).toBeChecked();
  await page.locator('#exp-subdomain-lat-min').fill('10');
  await page.locator('#exp-subdomain-lat-max').fill('15');
  await page.locator('#exp-subdomain-lon-min').fill('80');
  await page.locator('#exp-subdomain-lon-max').fill('90');
  await page.getByRole('button', { name: 'Add Subdomain' }).click();
  await expect(page.getByTestId('configure-representation-counts')).toContainText(
    'Currently selected: 4 representation(s) = REP_0 + 3 alternative(s).',
  );
  await page.getByRole('button', { name: /Launch Experiment/i }).click();
  await expect(page.getByTestId('monitor-stage-checklist')).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId('active-context-bar')).toContainText(options.name, { timeout: 60_000 });
}

async function replay(page: Page): Promise<Locator> {
  await openTab(page, 'Provenance');
  const trigger = page.getByTestId('trigger-replay-button');
  await expect(trigger).toBeEnabled({ timeout: 60_000 });
  await trigger.click();
  const panel = page.getByTestId('replay-verification-panel');
  await expect(panel).toBeVisible({ timeout: RUN_TIMEOUT });
  return panel;
}

async function cells(row: Locator): Promise<string[]> {
  await expect(row).toBeVisible({ timeout: 60_000 });
  return (await row.getByRole('cell').allInnerTexts()).map((text) => text.trim());
}

const comparisonRow = (page: Page, rep: string) =>
  page.getByRole('row').filter({ hasText: `${rep} vs REP_0` }).first();

async function download(page: Page, button: string): Promise<string> {
  const [file] = (await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: button }).click(),
  ])) as [Download, void];
  return fs.readFileSync(await file.path(), 'utf8');
}

const signed = (value: number, digits: number) => `${value > 0 ? '+' : ''}${value.toFixed(digits)}`;

test('known trend, planted instability, replay and export agree from configuration to download', async ({ page }) => {
  test.setTimeout(900_000);
  const name = 'Full chain known-trend run';
  await signIn(page);

  // 1. Dataset available.
  await openTab(page, 'Dataset Explorer');
  await expect(page.getByText(/NOAA Daily Optimum Interpolation SST/i)).toBeVisible({ timeout: 60_000 });
  await page.locator('#explorer-start-date').fill('2021-01-01');
  await page.locator('#explorer-end-date').fill('2021-01-10');
  await page.getByRole('button', { name: /Apply Domain & Dates/i }).click();
  await expect(page.getByText(/10 Avail \/ 0 Missing/i)).toBeVisible({ timeout: 60_000 });

  // 2-3. Configure and run.
  await launch(page, { name, endDate: '2023-12-31', minObservations: '30' });
  await expect(page.getByTestId('monitor-lifecycle-status')).toHaveText('COMPLETED', { timeout: RUN_TIMEOUT });

  // 4a. Baseline: trend, uncertainty and annual cycle against the planted values.
  await openTab(page, 'Representations');
  const base = await cells(page.getByRole('row').filter({ hasText: /REP_0\s*\(/ }).first());
  const shownTrend = Number(base[3]);
  const shownSe = Number(base[4]);
  const [ciLow, ciHigh] = JSON.parse(base[5]) as [number, number];
  expect(Math.abs(shownTrend - truth.baseline)).toBeLessThan(TREND_TOLERANCE);
  expect(shownSe).toBeGreaterThan(0);
  expect(shownSe).toBeLessThan(TREND_TOLERANCE);
  expect(ciLow).toBeLessThan(shownTrend);
  expect(ciHigh).toBeGreaterThan(shownTrend);
  expect(Math.abs(Number(base[6]) - truth.amplitude)).toBeLessThan(0.05);
  await expectHonestLabels(page);

  // 4b. Labels: averaging in time keeps the trend; the northern subdomain changes it.
  await openTab(page, 'Stability Analysis');
  await expect(page.getByText(`Baseline β: ${base[3]} °C/yr`)).toBeVisible({ timeout: 60_000 });
  const shown: Record<string, string[]> = {};
  for (const [rep, label, trueDelta] of [
    ['REP_1', 'STABLE', 0],
    ['REP_2', 'STABLE', 0],
    [SUBDOMAIN_REP, 'UNSTABLE', truth.north - truth.baseline],
  ] as const) {
    const row = await cells(comparisonRow(page, rep));
    shown[rep] = row;
    expect(Math.abs(Number(row[2]) - trueDelta), `${rep} trend difference`).toBeLessThan(TREND_TOLERANCE);
    expect(parseFloat(row[3]), `${rep} effective SE`).toBeGreaterThan(0);
    const [low, high] = JSON.parse(row[5]) as [number, number];
    const insideMargin = low > -PROT && high < PROT;
    expect(insideMargin, `${rep} 90% CI inside the margin`).toBe(label === 'STABLE');
    expect(row[7], `${rep} label`).toBe(label);
  }
  await expectHonestLabels(page);

  // 4c. The instability is tied to the dimension that was changed.
  await openTab(page, 'Attribution');
  const attribution = await cells(page.getByRole('row').filter({ hasText: SUBDOMAIN_REP }).first());
  expect(attribution[1]).toBe('spatial_subdomain');
  expect(attribution[5]).toBe('UNSTABLE');
  await expectHonestLabels(page);

  // 5. Replay. The panel always contains the word VERIFIED, so check the heading and the flags.
  const panel = await replay(page);
  await expect(panel.getByRole('heading')).toHaveText(/Parity Verification: VERIFIED$/);
  await expect(page.getByTestId('replay-numerical-parity')).toHaveText('MATCHED');
  await expect(page.getByTestId('replay-classification-parity')).toHaveText('MATCHED');
  await expect(panel).not.toContainText('Observed Numerical / Classification Mismatches');
  await expectHonestLabels(page);

  // 6. Exports hold the values that were on screen.
  const json = JSON.parse(await download(page, 'Export JSON')).experiment;
  expect(json.summary.name).toBe(name);
  expect(json.summary.execution_mode).toBe('synthetic');
  expect(json.summary.latest_replay_status).toBe('VERIFIED');
  expect(signed(json.representations.REP_0.regional_trend, 4)).toBe(base[3]);
  expect(json.representations.REP_0.hac_se.toFixed(4)).toBe(base[4]);

  const [header, ...lines] = (await download(page, 'Export CSV')).trim().split(/\r?\n/);
  const columns = header.split(',');
  expect(lines).toHaveLength(3);
  for (const line of lines) {
    const row = Object.fromEntries(line.split(',').map((value, i) => [columns[i], value]));
    const screen = shown[row.alternative_id];
    expect(signed(Number(row.delta_trend_degC_yr), 5)).toBe(screen[2]);
    expect(Number(row.effective_se).toFixed(5)).toBe(screen[3].split(/\s/)[0]);
    expect(row.stability_status).toBe(screen[7]);
  }

  await openTab(page, 'Reports');
  await expect(page.getByTestId('report-evidence-banner')).toContainText('SYNTHETIC DEMONSTRATION REPORT', {
    timeout: 60_000,
  });
  // The report words a VERIFIED replay as PASSED.
  await expect(page.getByTestId('report-replay-status-badge')).toContainText('Replay Status: PASSED');
  await expectHonestLabels(page);
  const markdown = await download(page, 'Download Markdown');
  expect(markdown).toMatch(/synthetic/i);
  for (const claim of FORBIDDEN_CLAIMS) expect(markdown).not.toMatch(claim);
});

test('an experiment without a finding is never shown as verified', async ({ page }) => {
  test.setTimeout(900_000);
  await signIn(page);

  // One year of daily data has 365 observations, below the requested minimum of 1000.
  await launch(page, { name: 'Full chain no-finding run', endDate: '2021-12-31', minObservations: '1000' });
  await expect(page.getByTestId('monitor-lifecycle-status')).toHaveText('FAILED', { timeout: RUN_TIMEOUT });
  await expect(page.getByText(/Insufficient valid observations \(365\)/).first()).toBeVisible();

  await openTab(page, 'Stability Analysis');
  for (const rep of ['REP_1', 'REP_2', SUBDOMAIN_REP]) {
    expect((await cells(comparisonRow(page, rep)))[7], `${rep} label`).toBe('EVALUATION FAILED');
  }

  const panel = await replay(page);
  await expect(panel.getByRole('heading')).toHaveText(/Parity Verification: FAILED$/);
  await expect(panel).toContainText(NOTHING_TO_VERIFY);
  await expect(page.getByTestId('replay-numerical-parity')).toHaveText('NOT ASSESSED');
  await expect(page.getByTestId('replay-classification-parity')).toHaveText('NOT ASSESSED');
  await expect(panel).not.toContainText(/DIVERGED|MISMATCHED/);
  await expectHonestLabels(page);

  const json = JSON.parse(await download(page, 'Export JSON')).experiment;
  expect(json.summary.status).toBe('FAILED');
  expect(json.summary.latest_replay_status).toBe('FAILED');
  expect(json.representations.REP_0.regional_trend ?? null).toBeNull();

  await openTab(page, 'Reports');
  await expect(page.getByTestId('report-replay-status-badge')).toContainText('Replay Status: FAILED', {
    timeout: 60_000,
  });
});
