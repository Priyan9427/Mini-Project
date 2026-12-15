import crypto from 'node:crypto';
import { defineConfig } from '@playwright/test';

import {
  dataDir,
  realFixtures,
  resultsDir,
  scratchArtDir,
  scratchDb,
  scratchSourcesDir,
} from './e2e/paths';
import { repoRoot, resolvePythonExecutable } from './e2e/python';

const pythonExe = resolvePythonExecutable();
const e2eApiKey = process.env.OCEANX_E2E_API_KEY || `pw-e2e-${crypto.randomBytes(12).toString('hex')}`;
const e2eSynthApiKey = process.env.OCEANX_SYNTH_E2E_KEY || `pw-synth-${crypto.randomBytes(12).toString('hex')}`;
process.env.OCEANX_E2E_API_KEY = e2eApiKey;
process.env.OCEANX_SYNTH_E2E_KEY = e2eSynthApiKey;

// Specs that require the untracked production research DB, production
// multisource catalog, or a multi-year genuine NOAA cache. They are opt-in via
// OCEANX_E2E_REAL_FIXTURES=1 and are documented in frontend/e2e/README.md.
const realFixtureSpecs = [
  /phase4c_p1\.spec\.ts/,
  /multisource_auth\.spec\.ts/,
  /workbench_evaluation\.spec\.ts/,
  /prompt4_real_reliability\.spec\.ts/,
];

export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/globalSetup.ts',
  globalTeardown: './e2e/globalTeardown.ts',
  // Keep all Playwright artifacts inside the isolated run directory. In
  // particular this prevents writes to `frontend/test-results/`.
  outputDir: resultsDir,
  timeout: 120_000,
  expect: {
    timeout: 15_000,
  },
  fullyParallel: false,
  workers: 1,
  // The status reporter records per-test progress for teardown and removes the
  // disposable fixtures in `onEnd`, after the web server has stopped. Keep it
  // last so no configured reporter needs those files afterwards.
  reporter: [['list'], ['./e2e/runStatusReporter.ts']],
  projects: [
    realFixtures
      ? { name: 'real-fixtures', testMatch: realFixtureSpecs }
      : { name: 'synthetic', testIgnore: realFixtureSpecs },
  ],
  use: {
    baseURL: 'http://127.0.0.1:8019',
    headless: true,
    acceptDownloads: true,
  },
  webServer: {
    command: `"${pythonExe}" -m uvicorn oceanx.api.main:app --host 127.0.0.1 --port 8019`,
    cwd: repoRoot,
    url: 'http://127.0.0.1:8019/api/v1/health',
    reuseExistingServer: false,
    timeout: 120_000,
    env: {
      ...process.env,
      OCEANX_DATA_DIR: dataDir,
      OCEANX_DB_PATH: scratchDb,
      OCEANX_ARTIFACT_DIR: scratchArtDir,
      OCEANX_SOURCES_DIR: scratchSourcesDir,
      OCEANX_ENFORCE_TEST_ISOLATION: '1',
      OCEANX_E2E_API_KEY: e2eApiKey,
      OCEANX_SYNTH_E2E_KEY: e2eSynthApiKey,
      OCEANX_API_KEYS: `${e2eApiKey}:tenant_alpha:researcher,${e2eSynthApiKey}:tenant_pw_synth:researcher`,
    },
  },
});
