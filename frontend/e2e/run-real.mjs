import { spawnSync } from 'node:child_process';

// Opt into the specs that require untracked production research fixtures.
process.env.OCEANX_E2E_REAL_FIXTURES = '1';

const result = spawnSync('npx', ['playwright', 'test'], {
  stdio: 'inherit',
  env: process.env,
  shell: process.platform === 'win32',
});

process.exit(result.status ?? 1);
