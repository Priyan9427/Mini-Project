import fs from 'node:fs';
import path from 'node:path';

import {
  RUN_MARKER_NAME,
  RUN_MARKER_PURPOSE,
} from './runConstants';
import { repoRoot } from './python';

export { RUN_MARKER_PURPOSE };

export interface RunMarker {
  purpose: string;
  run_id: string;
  created_at_utc: string;
  cleaned_at_utc?: string;
}

export type CleanupOutcome = 'cleaned' | 'preserved' | 'refused';

function isPathInside(child: string, parent: string): boolean {
  const relative = path.relative(path.resolve(parent), path.resolve(child));
  return relative === '' || (!relative.startsWith('..') && !path.isAbsolute(relative));
}

export function readRunMarker(markerPath: string): RunMarker | null {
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

function writeRunMarker(markerPath: string, marker: RunMarker): void {
  const temporary = `${markerPath}.${process.pid}.partial`;
  fs.writeFileSync(temporary, JSON.stringify(marker, null, 2), 'utf8');
  fs.renameSync(temporary, markerPath);
}

const EMPTY_PLAYWRIGHT_DIRS = new Set(['test-results', 'playwright-report']);

function assertSafeRunRoot(runRoot: string): string {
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
  if (fs.existsSync(resolvedRoot)) {
    const stat = fs.lstatSync(resolvedRoot);
    if (!stat.isDirectory() || stat.isSymbolicLink()) {
      throw new Error(`Refusing to use '${resolvedRoot}' as an E2E run directory: not a plain directory.`);
    }
  }
  return resolvedRoot;
}

/**
 * Claim a run directory before fixture seeding. Playwright clears and creates
 * `test-results` (and possibly `playwright-report`) before global setup, so an
 * otherwise empty directory containing only those empty output dirs is allowed.
 * Any foreign entry means the directory is not ours and is refused.
 */
export function ensureRunMarker(options: { runRoot: string; runId: string }): RunMarker {
  const resolvedRoot = assertSafeRunRoot(options.runRoot);
  const markerPath = path.join(resolvedRoot, RUN_MARKER_NAME);
  const existing = readRunMarker(markerPath);
  if (existing) {
    if (existing.run_id !== options.runId) {
      throw new Error(
        `Refusing to reuse '${resolvedRoot}': it belongs to run '${existing.run_id}', not '${options.runId}'.`,
      );
    }
    return existing;
  }

  if (fs.existsSync(resolvedRoot)) {
    const foreign = fs.readdirSync(resolvedRoot).filter((name) => {
      if (name === RUN_MARKER_NAME) {
        return false;
      }
      const entry = path.join(resolvedRoot, name);
      const stat = fs.lstatSync(entry);
      if (!stat.isDirectory() || stat.isSymbolicLink() || !EMPTY_PLAYWRIGHT_DIRS.has(name)) {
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
  const marker: RunMarker = {
    purpose: RUN_MARKER_PURPOSE,
    run_id: options.runId,
    created_at_utc: new Date().toISOString(),
  };
  writeRunMarker(markerPath, marker);
  return marker;
}

/** Read the status Playwright records in `<outputDir>/.last-run.json`. */
export function readLastRunStatus(resultsDir: string): string | null {
  try {
    const parsed = JSON.parse(fs.readFileSync(path.join(resultsDir, '.last-run.json'), 'utf8')) as {
      status?: unknown;
    };
    return typeof parsed.status === 'string' ? parsed.status : null;
  } catch {
    return null;
  }
}

/**
 * Cleanup is deliberately conservative: only a verified passing run is cleaned,
 * and the explicit `keep` opt-out is always respected. A failed or interrupted
 * run leaves every file in place for evidence.
 */
export function shouldCleanupRunFixtures(options: { keep: boolean; passed: boolean }): boolean {
  return !options.keep && options.passed;
}

/**
 * Remove the disposable fixtures of an owned, passing run.
 *
 * Playwright's built-in LastRunReporter writes `<outputDir>/.last-run.json` after
 * global teardown, so removing the whole run directory at that point would make
 * Playwright recreate it. Instead, the fixtures are removed and the empty
 * `test-results` directory plus the ownership marker are retained. The marker
 * receives `cleaned_at_utc`, and the next run prunes the whole directory once
 * the process (and therefore any file lock) is gone.
 *
 * Refuses anything without the matching ownership marker, anything that is the
 * repository root or one of its ancestors, and the filesystem root.
 */
export function cleanupPassedRunDir(options: {
  runRoot: string;
  runId: string;
  passed: boolean;
  keep: boolean;
}): CleanupOutcome {
  if (!shouldCleanupRunFixtures({ keep: options.keep, passed: options.passed })) {
    return 'preserved';
  }

  const resolvedRoot = path.resolve(options.runRoot);
  let marker: RunMarker | null;
  try {
    assertSafeRunRoot(resolvedRoot);
    marker = readRunMarker(path.join(resolvedRoot, RUN_MARKER_NAME));
  } catch {
    return 'refused';
  }
  if (!marker || marker.run_id !== options.runId) {
    return 'refused';
  }

  for (const name of fs.readdirSync(resolvedRoot)) {
    if (name === RUN_MARKER_NAME) {
      continue;
    }
    const entry = path.join(resolvedRoot, name);
    try {
      if (name === 'test-results') {
        for (const child of fs.readdirSync(entry)) {
          fs.rmSync(path.join(entry, child), { recursive: true, force: true, maxRetries: 3, retryDelay: 100 });
        }
      } else {
        fs.rmSync(entry, { recursive: true, force: true, maxRetries: 3, retryDelay: 100 });
      }
    } catch (error) {
      // A locked file must not turn a passing test run into a failure. The
      // directory stays marked for pruning on the next run.
      console.warn(`Unable to remove E2E fixture '${entry}': ${String(error)}`);
    }
  }

  writeRunMarker(path.join(resolvedRoot, RUN_MARKER_NAME), {
    ...marker,
    cleaned_at_utc: new Date().toISOString(),
  });
  return 'cleaned';
}
