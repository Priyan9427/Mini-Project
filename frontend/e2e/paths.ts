import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

import { repoRoot } from './python';

import {
  RUN_MARKER_NAME,
  RUN_MARKER_PURPOSE,
  RUN_PROGRESS_NAME,
} from './runConstants';

const EMPTY_PLAYWRIGHT_DIRS = new Set(['test-results', 'playwright-report']);

interface RunMarker {
  purpose: string;
  run_id: string;
  created_at_utc: string;
  cleaned_at_utc?: string;
}

function isPathInside(child: string, parent: string): boolean {
  const relative = path.relative(path.resolve(parent), path.resolve(child));
  return relative === '' || (!relative.startsWith('..') && !path.isAbsolute(relative));
}

function readMarker(markerPath: string): RunMarker | null {
  try {
    const parsed = JSON.parse(fs.readFileSync(markerPath, 'utf8')) as Partial<RunMarker>;
    if (
      parsed.purpose !== RUN_MARKER_PURPOSE ||
      typeof parsed.run_id !== 'string' ||
      typeof parsed.created_at_utc !== 'string'
    ) {
      return null;
    }
    return parsed as RunMarker;
  } catch {
    return null;
  }
}

function writeMarker(runRoot: string, runId: string): void {
  const markerPath = path.join(runRoot, RUN_MARKER_NAME);
  const marker: RunMarker = {
    purpose: RUN_MARKER_PURPOSE,
    run_id: runId,
    created_at_utc: new Date().toISOString(),
  };
  const temporary = `${markerPath}.${process.pid}.partial`;
  fs.writeFileSync(temporary, JSON.stringify(marker, null, 2), 'utf8');
  fs.renameSync(temporary, markerPath);
}

/**
 * Claim the run directory before Playwright creates output dirs or starts the
 * web server. A directory may be empty or contain only empty Playwright output
 * dirs; any foreign content means it is not ours and is refused.
 */
function claimRunDirectory(runRoot: string, runId: string): void {
  const resolvedRoot = path.resolve(runRoot);
  const resolvedRepo = path.resolve(repoRoot);
  if (
    resolvedRoot === path.parse(resolvedRoot).root ||
    resolvedRoot === resolvedRepo ||
    isPathInside(resolvedRoot, resolvedRepo) ||
    isPathInside(resolvedRepo, resolvedRoot)
  ) {
    throw new Error(
      `Refusing to use '${resolvedRoot}' as an E2E run directory: it must be outside the repository.`,
    );
  }

  const markerPath = path.join(resolvedRoot, RUN_MARKER_NAME);
  const existing = readMarker(markerPath);
  if (existing) {
    if (existing.run_id !== runId) {
      throw new Error(
        `Refusing to reuse '${resolvedRoot}': it belongs to run '${existing.run_id}', not '${runId}'.`,
      );
    }
    return;
  }

  if (fs.existsSync(resolvedRoot)) {
    const stat = fs.lstatSync(resolvedRoot);
    if (!stat.isDirectory() || stat.isSymbolicLink()) {
      throw new Error(`Refusing to use '${resolvedRoot}' as an E2E run directory: not a plain directory.`);
    }
    const foreign = fs.readdirSync(resolvedRoot).filter((name) => {
      const entry = path.join(resolvedRoot, name);
      const entryStat = fs.lstatSync(entry);
      if (!entryStat.isDirectory() || entryStat.isSymbolicLink() || !EMPTY_PLAYWRIGHT_DIRS.has(name)) {
        return true;
      }
      return fs.readdirSync(entry).length > 0;
    });
    if (foreign.length > 0) {
      throw new Error(
        `Refusing to reset non-empty directory '${resolvedRoot}' without a matching ownership marker: ` +
          foreign.join(', '),
      );
    }
  }

  fs.mkdirSync(resolvedRoot, { recursive: true });
  writeMarker(resolvedRoot, runId);
}

/**
 * Remove previously cleaned sibling runs under an explicitly configured
 * `OCEANX_E2E_RUN_ROOT`. Only directories created by this harness (name prefix
 * `oceanx-e2e-`) that carry a matching ownership marker *and* a
 * `cleaned_at_utc` stamp are removed. Failed, interrupted, unowned, and the
 * current run are always preserved. The OS temporary directory is never pruned.
 */
function pruneCleanedRuns(parent: string, currentRoot: string): void {
  const resolvedParent = path.resolve(parent);
  const current = path.resolve(currentRoot);
  let entries: string[];
  try {
    entries = fs.readdirSync(resolvedParent);
  } catch {
    return;
  }
  for (const name of entries) {
    if (!name.startsWith('oceanx-e2e-')) {
      continue;
    }
    const candidate = path.join(resolvedParent, name);
    if (path.resolve(candidate) === current) {
      continue;
    }
    try {
      const stat = fs.lstatSync(candidate);
      if (!stat.isDirectory() || stat.isSymbolicLink()) {
        continue;
      }
      const marker = readMarker(path.join(candidate, RUN_MARKER_NAME));
      if (!marker || marker.run_id !== name || typeof marker.cleaned_at_utc !== 'string') {
        continue;
      }
      fs.rmSync(candidate, { recursive: true, force: true, maxRetries: 3, retryDelay: 50 });
    } catch {
      // Pruning is opportunistic; never fail a run because an old directory
      // could not be removed.
    }
  }
}

/**
 * Every Playwright run gets its own temporary run directory. Nothing is written
 * to the repository `scratch/` tree, the release database, backups, or
 * `frontend/test-results/`.
 *
 * Resolution order:
 * 1. `OCEANX_E2E_RUN_DIR` (explicit directory; reused only when empty or owned
 *    by this run).
 * 2. `OCEANX_E2E_RUN_ROOT` (parent for a freshly created unique directory).
 * 3. The operating-system temporary directory.
 *
 * The resolved directory and run id are exported through the environment so the
 * config, global setup/teardown, web server, and Playwright workers all agree on
 * the same paths even when modules are loaded in separate processes.
 */
function createRunDirectory(): { runRoot: string; runId: string } {
  const configuredDir = process.env.OCEANX_E2E_RUN_DIR?.trim();
  const configuredId = process.env.OCEANX_E2E_RUN_ID?.trim();

  if (configuredDir) {
    const resolved = path.resolve(configuredDir);
    const runId =
      configuredId ||
      `${new Date().toISOString().replace(/[:.]/g, '-')}-${crypto.randomBytes(4).toString('hex')}`;
    fs.mkdirSync(resolved, { recursive: true });
    claimRunDirectory(resolved, runId);
    process.env.OCEANX_E2E_RUN_DIR = resolved;
    process.env.OCEANX_E2E_RUN_ID = runId;
    return { runRoot: resolved, runId };
  }

  const parent = process.env.OCEANX_E2E_RUN_ROOT?.trim() || os.tmpdir();
  const explicitParent = Boolean(process.env.OCEANX_E2E_RUN_ROOT?.trim());
  fs.mkdirSync(parent, { recursive: true });
  const runRoot = fs.mkdtempSync(path.join(parent, 'oceanx-e2e-'));
  const runId = configuredId || path.basename(runRoot);
  claimRunDirectory(runRoot, runId);
  if (explicitParent) {
    pruneCleanedRuns(parent, runRoot);
  }
  process.env.OCEANX_E2E_RUN_DIR = runRoot;
  process.env.OCEANX_E2E_RUN_ID = runId;
  return { runRoot, runId };
}

const run = createRunDirectory();

/** Isolated directory for this run; fixtures are removed after a passing run. */
export const runRoot = run.runRoot;
export const runId = run.runId;
export const runStatusPath = path.join(runRoot, RUN_PROGRESS_NAME);

/** Disposable fixtures owned by this run. */
export const scratchDb = path.join(runRoot, 'e2e_pw.db');
export const scratchArtDir = path.join(runRoot, 'e2e_pw_artifacts');
export const scratchSourcesDir = path.join(runRoot, 'e2e_pw_sources');
export const scratchDataDir = path.join(runRoot, 'e2e_pw_data');

/** Playwright output stays inside the run directory, never `frontend/test-results`. */
export const resultsDir = path.join(runRoot, 'test-results');
export const reportDir = path.join(runRoot, 'playwright-report');

/**
 * Ordinary E2E runs use deterministic synthetic OISST fixtures. Set
 * OCEANX_E2E_REAL_FIXTURES=1 only when the untracked production research DB,
 * multisource catalog, and multi-year NOAA cache are present locally.
 */
export const realFixtures = process.env.OCEANX_E2E_REAL_FIXTURES === '1';
export const dataDir = realFixtures ? path.join(repoRoot, 'data') : scratchDataDir;

/** Ownership marker written when the run directory is claimed. */
export const runMarkerName = RUN_MARKER_NAME;
export const runMarkerPath = path.join(runRoot, runMarkerName);
export const repoScratchRoot = path.join(repoRoot, 'scratch');
export const repoTestResultsDir = path.join(repoRoot, 'frontend', 'test-results');
