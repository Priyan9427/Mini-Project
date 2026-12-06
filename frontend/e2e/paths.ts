import path from 'node:path';

import { repoRoot } from './python';

/** Shared E2E scratch paths and fixture-mode switch for the config and global setup. */
export const scratchRoot = path.join(repoRoot, 'scratch');
export const scratchDb = path.join(scratchRoot, 'e2e_pw.db');
export const scratchArtDir = path.join(scratchRoot, 'e2e_pw_artifacts');
export const scratchSourcesDir = path.join(scratchRoot, 'e2e_pw_sources');
export const scratchDataDir = path.join(scratchRoot, 'e2e_pw_data');

/**
 * Ordinary E2E runs use deterministic synthetic OISST fixtures. Set
 * OCEANX_E2E_REAL_FIXTURES=1 only when the untracked production research DB,
 * multisource catalog, and multi-year NOAA cache are present locally.
 */
export const realFixtures = process.env.OCEANX_E2E_REAL_FIXTURES === '1';
export const dataDir = realFixtures ? path.join(repoRoot, 'data') : scratchDataDir;
