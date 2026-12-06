import { execFileSync } from 'node:child_process';
import path from 'node:path';

import {
  dataDir,
  realFixtures,
  scratchArtDir,
  scratchDb,
  scratchSourcesDir,
} from './paths';
import { repoRoot, resolvePythonExecutable } from './python';

export default async function globalSetup() {
  const pythonExe = resolvePythonExecutable();
  const seedScript = path.join(repoRoot, 'scripts', 'seed_e2e_fixtures.py');
  const mode = realFixtures ? 'real' : 'synthetic';

  // Synthetic mode never reads untracked developer data: it copies the tracked
  // official mask and writes deterministic OISST days into scratch/e2e_pw_data.
  // Real mode is opt-in and copies the untracked production DB/catalog read-only.
  execFileSync(
    pythonExe,
    [
      seedScript,
      '--mode',
      mode,
      '--repo-root',
      repoRoot,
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
