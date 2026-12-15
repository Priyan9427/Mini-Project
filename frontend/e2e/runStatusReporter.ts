import fs from 'node:fs';
import path from 'node:path';

import type {
  FullConfig,
  FullResult,
  Reporter,
  Suite,
  TestCase,
  TestResult,
} from '@playwright/test/reporter';

import {
  RUN_PROGRESS_NAME,
  RUN_PROGRESS_PURPOSE,
} from './runConstants';
import {
  readRunProgress,
  runProgressPassed,
  type RunProgress,
} from './runProgress';
import { cleanupPassedRunDir } from './runLifecycle';

/**
 * Writes `<runRoot>/e2e-run-status.json` after every test so global teardown and
 * post-run cleanup can decide whether the run passed. Playwright's built-in
 * `.last-run.json` is written after global teardown and is therefore unusable
 * for that decision.
 *
 * `onEnd` runs after every teardown hook, including the web server plugin, so it
 * is the first point at which fixture files are guaranteed to be unlocked. The
 * disposable fixtures are removed there, while the ownership marker and an
 * empty `test-results` directory are retained for Playwright's LastRunReporter.
 * The next run prunes the retained directory.
 *
 * The reporter never creates a run directory of its own: when
 * `OCEANX_E2E_RUN_DIR` is unset it is a no-op, so importing it from other
 * tooling cannot claim a new temporary directory.
 */
export default class RunStatusReporter implements Reporter {
  private readonly runRoot: string | null;
  private readonly runId: string;
  private suite: Suite | null = null;
  private errors = 0;
  private cleaned = false;

  constructor() {
    const configured = process.env.OCEANX_E2E_RUN_DIR?.trim();
    this.runRoot = configured ? path.resolve(configured) : null;
    this.runId = process.env.OCEANX_E2E_RUN_ID?.trim() ?? '';
  }

  onBegin(_config: FullConfig, suite: Suite): void {
    this.suite = suite;
    this.write('running', null);
  }

  onTestEnd(_test: TestCase, _result: TestResult): void {
    this.write('running', null);
  }

  onError(): void {
    this.errors += 1;
    this.write('running', null);
  }

  onEnd(result: FullResult): void {
    this.write('finished', result.status);
    if (!this.runRoot || this.cleaned) {
      return;
    }
    const progress = readRunProgress(path.join(this.runRoot, RUN_PROGRESS_NAME));
    const passed =
      result.status === 'passed' && runProgressPassed(progress, this.runId);
    const keep = process.env.OCEANX_E2E_KEEP_RUN_DIR === '1';
    const outcome = cleanupPassedRunDir({
      runRoot: this.runRoot,
      runId: this.runId,
      passed,
      keep,
    });
    this.cleaned = outcome === 'cleaned';
    if (outcome === 'cleaned') {
      console.log(`Removed disposable E2E fixtures; retained run status in: ${this.runRoot}`);
    } else if (!keep) {
      console.log(
        `Preserving isolated E2E run directory (${outcome}, status=${result.status}): ${this.runRoot}`,
      );
    }
  }

  private write(phase: RunProgress['phase'], finalStatus: string | null): void {
    if (!this.runRoot) {
      return;
    }
    const tests = this.suite?.allTests() ?? [];
    const progress: RunProgress = {
      purpose: RUN_PROGRESS_PURPOSE,
      run_id: this.runId,
      phase,
      total: tests.length,
      completed: tests.filter((test) => test.results.length > 0).length,
      pending: tests.filter(
        (test) => test.results.length === 0 && test.expectedStatus !== 'skipped',
      ).length,
      failures: tests.filter((test) => test.outcome() === 'unexpected').length,
      errors: this.errors,
      final_status: finalStatus,
      updated_at_utc: new Date().toISOString(),
    };

    const target = path.join(this.runRoot, RUN_PROGRESS_NAME);
    const temporary = `${target}.${process.pid}.partial`;
    try {
      fs.mkdirSync(this.runRoot, { recursive: true });
      fs.writeFileSync(temporary, JSON.stringify(progress, null, 2), 'utf8');
      fs.renameSync(temporary, target);
    } catch (error) {
      // A status write must never mask the actual test result.
      console.warn(`Unable to write E2E run status to '${target}': ${String(error)}`);
    }
  }
}
