import path from 'node:path';

import { runId, runRoot, runStatusPath } from './paths';
import { readRunProgress, runProgressPassed } from './runProgress';

/**
 * Global teardown runs before Playwright's reporter `onEnd` and before the web
 * server plugin is stopped, so it must not delete fixture files (the SQLite
 * database may still be open). It reports the verified status; the status
 * reporter cleans the fixtures afterwards in `onEnd`.
 */
export default async function globalTeardown() {
  const progress = readRunProgress(path.resolve(runStatusPath));
  const passed = runProgressPassed(progress, runId);
  const keep = process.env.OCEANX_E2E_KEEP_RUN_DIR === '1';
  if (passed && !keep) {
    console.log(`Verified passing E2E run; fixtures will be removed after teardown: ${runRoot}`);
  } else {
    const reason = keep ? 'keep requested' : 'not a verified passing run';
    console.log(`Preserving isolated E2E run directory (${reason}): ${runRoot}`);
  }
}
