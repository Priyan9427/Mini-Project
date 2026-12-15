import fs from 'node:fs';

import {
  RUN_PROGRESS_NAME,
  RUN_PROGRESS_PURPOSE,
} from './runConstants';

export { RUN_PROGRESS_NAME, RUN_PROGRESS_PURPOSE };

/**
 * Progress snapshot written by `runStatusReporter.ts` while Playwright runs.
 *
 * Playwright's own `<outputDir>/.last-run.json` is only written by the built-in
 * LastRunReporter in `onEnd`, which runs *after* global teardown. Teardown
 * therefore cannot use it; this snapshot is written after every test instead.
 */

export interface RunProgress {
  purpose: string;
  run_id: string;
  phase: 'running' | 'finished';
  total: number;
  completed: number;
  pending: number;
  failures: number;
  errors: number;
  final_status: string | null;
  updated_at_utc: string;
}

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value >= 0;
}

export function readRunProgress(filePath: string): RunProgress | null {
  try {
    const parsed = JSON.parse(fs.readFileSync(filePath, 'utf8')) as Partial<RunProgress>;
    if (
      parsed.purpose !== RUN_PROGRESS_PURPOSE ||
      typeof parsed.run_id !== 'string' ||
      (parsed.phase !== 'running' && parsed.phase !== 'finished') ||
      !isCount(parsed.total) ||
      !isCount(parsed.completed) ||
      !isCount(parsed.pending) ||
      !isCount(parsed.failures) ||
      !isCount(parsed.errors) ||
      (parsed.final_status !== null && typeof parsed.final_status !== 'string') ||
      typeof parsed.updated_at_utc !== 'string'
    ) {
      return null;
    }
    return parsed as RunProgress;
  } catch {
    return null;
  }
}

/**
 * A run is only eligible for cleanup when every planned test has finished
 * (nothing pending), no test failed, no global error was reported, and at least
 * one test actually ran. Interrupted runs leave pending tests and are preserved.
 */
export function runProgressPassed(progress: RunProgress | null, runId: string): boolean {
  return (
    !!progress &&
    progress.purpose === RUN_PROGRESS_PURPOSE &&
    progress.run_id === runId &&
    progress.total > 0 &&
    progress.pending === 0 &&
    progress.failures === 0 &&
    progress.errors === 0
  );
}
