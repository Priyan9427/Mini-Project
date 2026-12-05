import crypto from 'node:crypto';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from '@playwright/test';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '..');
const pythonExe =
  process.platform === 'win32'
    ? path.join(repoRoot, '.venv', 'Scripts', 'python.exe')
    : path.join(repoRoot, '.venv', 'bin', 'python');
const scratchDb = path.join(repoRoot, 'scratch', 'e2e_pw.db');
const scratchArtDir = path.join(repoRoot, 'scratch', 'e2e_pw_artifacts');
const scratchSourcesDir = path.join(repoRoot, 'scratch', 'e2e_pw_sources');
const dataDir = path.join(repoRoot, 'data');
const e2eApiKey = process.env.OCEANX_E2E_API_KEY || `pw-e2e-${crypto.randomBytes(12).toString('hex')}`;
const e2eSynthApiKey = process.env.OCEANX_SYNTH_E2E_KEY || `pw-synth-${crypto.randomBytes(12).toString('hex')}`;
process.env.OCEANX_E2E_API_KEY = e2eApiKey;
process.env.OCEANX_SYNTH_E2E_KEY = e2eSynthApiKey;

export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/globalSetup.ts',
  timeout: 120_000,
  expect: {
    timeout: 15_000,
  },
  fullyParallel: false,
  workers: 1,
  reporter: 'list',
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
