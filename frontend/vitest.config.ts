import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.ts',
    include: ['src/**/*.test.{ts,tsx}'],
    exclude: ['e2e/**', 'node_modules/**'],
    // jsdom environment startup is expensive and the view tests depend on
    // React Query hydration. Running files concurrently lets host load push
    // those async updates past Testing Library's deadline, which made the same
    // assertions pass or fail depending on machine speed. Files are isolated,
    // so serial execution is deterministic without weakening any assertion.
    fileParallelism: false,
    // jsdom environment creation on this host takes 4–8 s normally and can reach
    // 16 s under heavy load from concurrent backend test suites. The default 5 s
    // testTimeout is too short in those conditions; 10 s accommodates measured
    // startup behaviour without hiding genuine test failures.
    testTimeout: 10000,
  },
});
