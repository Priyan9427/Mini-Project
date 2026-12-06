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
  },
});
