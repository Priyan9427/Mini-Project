import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

import { afterAll, describe, expect, it, vi } from 'vitest';

import * as lifecycle from '../../e2e/runLifecycle';
import * as paths from '../../e2e/paths';
import { readRunProgress, runProgressPassed, type RunProgress } from '../../e2e/runProgress';
import { repoRoot } from '../../e2e/python';

const createdDirs: string[] = [paths.runRoot];
const originalEnv = {
  runDir: process.env.OCEANX_E2E_RUN_DIR,
  runId: process.env.OCEANX_E2E_RUN_ID,
  runRoot: process.env.OCEANX_E2E_RUN_ROOT,
  realFixtures: process.env.OCEANX_E2E_REAL_FIXTURES,
};

function makeTemp(prefix: string): string {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), prefix));
  createdDirs.push(directory);
  return directory;
}

function restoreEnv(): void {
  for (const [key, value] of [
    ['OCEANX_E2E_RUN_DIR', originalEnv.runDir],
    ['OCEANX_E2E_RUN_ID', originalEnv.runId],
    ['OCEANX_E2E_RUN_ROOT', originalEnv.runRoot],
    ['OCEANX_E2E_REAL_FIXTURES', originalEnv.realFixtures],
  ] as const) {
    if (value === undefined) {
      delete process.env[key];
    } else {
      process.env[key] = value;
    }
  }
}

async function importPaths(runDir: string, runId = 'vitest-run') {
  process.env.OCEANX_E2E_RUN_DIR = runDir;
  process.env.OCEANX_E2E_RUN_ID = runId;
  vi.resetModules();
  return import('../../e2e/paths');
}

function ownedRunDir(runId = 'run-1'): string {
  const directory = makeTemp('oceanx-e2e-owned-');
  fs.writeFileSync(
    path.join(directory, '.oceanx-e2e-run.json'),
    JSON.stringify({
      purpose: 'oceanx-playwright-e2e',
      run_id: runId,
      created_at_utc: '2026-01-01T00:00:00+00:00',
    }),
    'utf8',
  );
  return directory;
}

function isInside(child: string, parent: string): boolean {
  const relative = path.relative(path.resolve(parent), path.resolve(child));
  return relative === '' || (!relative.startsWith('..') && !path.isAbsolute(relative));
}

afterAll(() => {
  restoreEnv();
  for (const directory of createdDirs) {
    fs.rmSync(directory, { recursive: true, force: true, maxRetries: 3, retryDelay: 50 });
  }
});

describe('E2E run path isolation', () => {
  it('places every writable path inside the configured run directory', async () => {
    delete process.env.OCEANX_E2E_REAL_FIXTURES;
    const runDir = makeTemp('oceanx-e2e-vitest-config-');
    const isolated = await importPaths(runDir);

    expect(isolated.runRoot).toBe(path.resolve(runDir));
    expect(isolated.runId).toBe('vitest-run');
    for (const candidate of [
      isolated.scratchDb,
      isolated.scratchArtDir,
      isolated.scratchSourcesDir,
      isolated.scratchDataDir,
      isolated.resultsDir,
      isolated.reportDir,
      isolated.runMarkerPath,
      isolated.runStatusPath,
    ]) {
      expect(isInside(candidate, runDir)).toBe(true);
    }
    expect(isInside(isolated.resultsDir, paths.repoTestResultsDir)).toBe(false);
    expect(isInside(isolated.scratchArtDir, paths.repoScratchRoot)).toBe(false);
    expect(isInside(isolated.scratchDb, path.join(repoRoot, 'data'))).toBe(false);
  });

  it('creates a unique directory per run when no explicit directory is supplied', async () => {
    const parent = makeTemp('oceanx-e2e-vitest-root-');
    delete process.env.OCEANX_E2E_REAL_FIXTURES;

    delete process.env.OCEANX_E2E_RUN_DIR;
    delete process.env.OCEANX_E2E_RUN_ID;
    process.env.OCEANX_E2E_RUN_ROOT = parent;
    vi.resetModules();
    const first = await import('../../e2e/paths');

    delete process.env.OCEANX_E2E_RUN_DIR;
    delete process.env.OCEANX_E2E_RUN_ID;
    vi.resetModules();
    const second = await import('../../e2e/paths');

    createdDirs.push(first.runRoot, second.runRoot);
    expect(first.runRoot).not.toBe(second.runRoot);
    expect(isInside(first.runRoot, parent)).toBe(true);
    expect(isInside(second.runRoot, parent)).toBe(true);
  });

  it('propagates the run identity to child processes through the environment', async () => {
    const runDir = makeTemp('oceanx-e2e-vitest-env-');
    const isolated = await importPaths(runDir, 'propagated-run');
    expect(process.env.OCEANX_E2E_RUN_DIR).toBe(isolated.runRoot);
    expect(process.env.OCEANX_E2E_RUN_ID).toBe('propagated-run');
  });
});

describe('E2E run ownership marker', () => {
  it('claims a fresh directory containing only empty Playwright output dirs', () => {
    const runDir = makeTemp('oceanx-e2e-claim-');
    fs.mkdirSync(path.join(runDir, 'test-results'), { recursive: true });
    const marker = lifecycle.ensureRunMarker({ runRoot: runDir, runId: 'run-claim' });
    expect(marker.purpose).toBe('oceanx-playwright-e2e');
    expect(marker.run_id).toBe('run-claim');
    expect(fs.existsSync(path.join(runDir, '.oceanx-e2e-run.json'))).toBe(true);
  });

  it('refuses foreign files or non-empty output directories', () => {
    const foreignFile = makeTemp('oceanx-e2e-foreign-file-');
    fs.writeFileSync(path.join(foreignFile, 'keep.txt'), 'keep', 'utf8');
    expect(() => lifecycle.ensureRunMarker({ runRoot: foreignFile, runId: 'run-1' })).toThrow(
      /non-empty directory/,
    );
    expect(fs.existsSync(path.join(foreignFile, 'keep.txt'))).toBe(true);

    const foreignOutput = makeTemp('oceanx-e2e-foreign-output-');
    fs.mkdirSync(path.join(foreignOutput, 'test-results'));
    fs.writeFileSync(path.join(foreignOutput, 'test-results', 'trace.zip'), 'trace', 'utf8');
    expect(() => lifecycle.ensureRunMarker({ runRoot: foreignOutput, runId: 'run-1' })).toThrow(
      /non-empty directory/,
    );
  });

  it('refuses a marker owned by another run and directories inside the repository', () => {
    const runDir = ownedRunDir('other-run');
    expect(() => lifecycle.ensureRunMarker({ runRoot: runDir, runId: 'run-1' })).toThrow(
      /belongs to run/,
    );
    expect(() =>
      lifecycle.ensureRunMarker({
        runRoot: path.join(repoRoot, 'scratch', 'e2e-not-a-real-run'),
        runId: 'run-1',
      }),
    ).toThrow(/outside the repository/);
  });
});

describe('E2E run progress', () => {
  function progress(overrides: Partial<RunProgress> = {}): RunProgress {
    return {
      purpose: 'oceanx-playwright-e2e',
      run_id: 'run-1',
      phase: 'running',
      total: 3,
      completed: 3,
      pending: 0,
      failures: 0,
      errors: 0,
      final_status: null,
      updated_at_utc: '2026-01-01T00:00:00+00:00',
      ...overrides,
    };
  }

  it('accepts only a complete, failure-free progress snapshot for the same run', () => {
    expect(runProgressPassed(progress(), 'run-1')).toBe(true);
    expect(runProgressPassed(progress({ pending: 1 }), 'run-1')).toBe(false);
    expect(runProgressPassed(progress({ failures: 1 }), 'run-1')).toBe(false);
    expect(runProgressPassed(progress({ errors: 1 }), 'run-1')).toBe(false);
    expect(runProgressPassed(progress({ total: 0 }), 'run-1')).toBe(false);
    expect(runProgressPassed(progress(), 'other-run')).toBe(false);
    expect(runProgressPassed(null, 'run-1')).toBe(false);
  });

  it('rejects malformed progress files instead of trusting them', () => {
    const runDir = makeTemp('oceanx-e2e-progress-');
    const file = path.join(runDir, 'e2e-run-status.json');
    expect(readRunProgress(file)).toBeNull();
    fs.writeFileSync(file, '{not-json', 'utf8');
    expect(readRunProgress(file)).toBeNull();
    fs.writeFileSync(file, JSON.stringify({ ...progress(), pending: '0' }), 'utf8');
    expect(readRunProgress(file)).toBeNull();
    fs.writeFileSync(file, JSON.stringify(progress()), 'utf8');
    expect(readRunProgress(file)).toEqual(progress());
  });
});

describe('E2E teardown safety', () => {
  it('only cleans up a verified passing, non-preserved run', () => {
    expect(lifecycle.shouldCleanupRunFixtures({ keep: false, passed: true })).toBe(true);
    expect(lifecycle.shouldCleanupRunFixtures({ keep: false, passed: false })).toBe(false);
    expect(lifecycle.shouldCleanupRunFixtures({ keep: true, passed: true })).toBe(false);
  });

  it('removes disposable fixtures but retains the status directory after a passing run', () => {
    const runDir = ownedRunDir('run-1');
    fs.mkdirSync(path.join(runDir, 'test-results'));
    fs.writeFileSync(path.join(runDir, 'e2e_pw.db'), 'db', 'utf8');
    fs.mkdirSync(path.join(runDir, 'e2e_pw_artifacts'));
    fs.writeFileSync(path.join(runDir, 'e2e_pw_artifacts', 'artifact.bin'), 'artifact', 'utf8');
    fs.writeFileSync(path.join(runDir, 'test-results', 'trace.zip'), 'trace', 'utf8');
    fs.writeFileSync(path.join(runDir, 'e2e-run-status.json'), '{}', 'utf8');

    const outcome = lifecycle.cleanupPassedRunDir({
      runRoot: runDir,
      runId: 'run-1',
      passed: true,
      keep: false,
    });
    expect(outcome).toBe('cleaned');
    expect(fs.existsSync(runDir)).toBe(true);
    expect(fs.existsSync(path.join(runDir, 'e2e_pw.db'))).toBe(false);
    expect(fs.existsSync(path.join(runDir, 'e2e_pw_artifacts'))).toBe(false);
    expect(fs.readdirSync(path.join(runDir, 'test-results'))).toEqual([]);
    expect(fs.existsSync(path.join(runDir, 'e2e-run-status.json'))).toBe(false);
    const marker = lifecycle.readRunMarker(path.join(runDir, '.oceanx-e2e-run.json'));
    expect(marker?.cleaned_at_utc).toEqual(expect.any(String));
  });

  it('preserves a failed run for evidence', () => {
    const runDir = ownedRunDir('run-1');
    fs.writeFileSync(path.join(runDir, 'trace.zip'), 'trace', 'utf8');
    const outcome = lifecycle.cleanupPassedRunDir({
      runRoot: runDir,
      runId: 'run-1',
      passed: false,
      keep: false,
    });
    expect(outcome).toBe('preserved');
    expect(fs.existsSync(path.join(runDir, 'trace.zip'))).toBe(true);
  });

  it('honours the keep opt-out', () => {
    const runDir = ownedRunDir('run-1');
    fs.writeFileSync(path.join(runDir, 'trace.zip'), 'trace', 'utf8');
    const outcome = lifecycle.cleanupPassedRunDir({
      runRoot: runDir,
      runId: 'run-1',
      passed: true,
      keep: true,
    });
    expect(outcome).toBe('preserved');
    expect(fs.existsSync(path.join(runDir, 'trace.zip'))).toBe(true);
  });

  it('refuses directories without a matching ownership marker', () => {
    const unowned = makeTemp('oceanx-e2e-unowned-');
    fs.writeFileSync(path.join(unowned, 'evidence.txt'), 'keep', 'utf8');
    expect(
      lifecycle.cleanupPassedRunDir({
        runRoot: unowned,
        runId: 'run-1',
        passed: true,
        keep: false,
      }),
    ).toBe('refused');
    expect(fs.existsSync(path.join(unowned, 'evidence.txt'))).toBe(true);

    const mismatched = ownedRunDir('other-run');
    expect(
      lifecycle.cleanupPassedRunDir({
        runRoot: mismatched,
        runId: 'run-1',
        passed: true,
        keep: false,
      }),
    ).toBe('refused');
    expect(fs.existsSync(mismatched)).toBe(true);
  });

  it('refuses the repository root, its ancestors, and run directories inside it', () => {
    expect(
      lifecycle.cleanupPassedRunDir({
        runRoot: repoRoot,
        runId: 'run-1',
        passed: true,
        keep: false,
      }),
    ).toBe('refused');
    expect(
      lifecycle.cleanupPassedRunDir({
        runRoot: path.join(repoRoot, 'scratch', 'e2e-not-a-real-run'),
        runId: 'run-1',
        passed: true,
        keep: false,
      }),
    ).toBe('refused');
  });

  it('reads Playwright last-run status and markers defensively', () => {
    const runDir = makeTemp('oceanx-e2e-status-');
    expect(lifecycle.readLastRunStatus(runDir)).toBeNull();
    fs.mkdirSync(path.join(runDir, 'test-results'), { recursive: true });
    fs.writeFileSync(
      path.join(runDir, 'test-results', '.last-run.json'),
      JSON.stringify({ status: 'passed', failedTests: [] }),
      'utf8',
    );
    expect(lifecycle.readLastRunStatus(path.join(runDir, 'test-results'))).toBe('passed');
    expect(lifecycle.readRunMarker(path.join(runDir, 'missing.json'))).toBeNull();
    fs.writeFileSync(path.join(runDir, 'bad.json'), '{not-json', 'utf8');
    expect(lifecycle.readRunMarker(path.join(runDir, 'bad.json'))).toBeNull();
  });
});
