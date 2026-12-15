import { execFileSync } from 'node:child_process';
import path from 'node:path';

import {
  dataDir,
  realFixtures,
  runId,
  runRoot,
  scratchArtDir,
  scratchDb,
  scratchSourcesDir,
} from './paths';
import { repoRoot, resolvePythonExecutable } from './python';
import { ensureRunMarker } from './runLifecycle';

export default async function globalSetup() {
  const pythonExe = resolvePythonExecutable();
  const seedScript = path.join(repoRoot, 'scripts', 'seed_e2e_fixtures.py');
  const mode = realFixtures ? 'real' : 'synthetic';

  // Claim the run directory before seeding. Playwright has already created an
  // empty output directory, which is allowed; any other content is refused.
  ensureRunMarker({ runRoot, runId });

  // Synthetic mode never reads untracked developer data: it copies the tracked
  // official mask and writes deterministic OISST days into the run-specific
  // temporary directory. Real mode is opt-in and copies the untracked
  // production DB/catalog read-only. Both modes refuse to reset any directory
  // that lacks this run's ownership marker.
  execFileSync(
    pythonExe,
    [
      seedScript,
      '--mode',
      mode,
      '--repo-root',
      repoRoot,
      '--run-root',
      runRoot,
      '--run-id',
      runId,
      '--data-dir',
      dataDir,
      '--db-path',
      scratchDb,
      '--artifact-dir',
      scratchArtDir,
      '--sources-dir',
      scratchSourcesDir,
    ],
    { cwd: repoRoot, stdio: 'inherit' },
  );
}
