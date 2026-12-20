import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
  ],
  build: {
    // Plotly is intentionally deferred behind a React.lazy boundary.
    // Its chunk (~4.6 MB pre-gzip, ~1.4 MB gzip) is only fetched when a chart
    // view mounts, so the warning is expected and suppressed here.
    chunkSizeWarningLimit: 5000,
    rollupOptions: {
      output: {
        manualChunks(id: string) {
          // Charting runtime is intentionally isolated; views load it on demand via
          // `PlotlyChart`'s lazy boundary.
          if (id.includes('plotly.js') || id.includes('react-plotly')) {
            return 'plotly';
          }
          if (id.includes('node_modules')) {
            // Lucide icons — tree-shaken per-view but keep the base in a stable
            // cached chunk so the icon glyphs survive between deploys.
            if (id.includes('/lucide-react/')) {
              return 'icons';
            }
            // Zod schema validation runtime — bundled separately so api/client
            // changes don't bust the validator cache.
            if (id.includes('/zod/')) {
              return 'zod';
            }
            if (
              id.includes('/react/') ||
              id.includes('/react-dom/') ||
              id.includes('@tanstack') ||
              id.includes('/axios/')
            ) {
              return 'vendor';
            }
          }
          return undefined;
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY_TARGET || 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
