import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

/** Repository root, resolved independently of the process working directory. */
export const repoRoot = path.resolve(__dirname, '../..');

/**
 * Resolve the backend Python interpreter.
 *
 * Precedence:
 * 1. ``OCEANX_PYTHON`` (explicit CI or developer override).
 * 2. The repository ``.venv`` when it exists.
 * 3. ``python`` / ``python3`` from PATH (GitHub Actions setup-python).
 */
export function resolvePythonExecutable(): string {
  const configured = process.env.OCEANX_PYTHON?.trim();
  if (configured) {
    return configured;
  }

  const venvPython = path.join(
    repoRoot,
    '.venv',
    process.platform === 'win32' ? 'Scripts' : 'bin',
    process.platform === 'win32' ? 'python.exe' : 'python',
  );
  if (fs.existsSync(venvPython)) {
    return venvPython;
  }

  return process.platform === 'win32' ? 'python' : 'python3';
}
