import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Build stamp: git short SHA + timestamp, rendered via ?debug=1 footer.
import { execSync } from 'node:child_process';

function buildId() {
  try {
    const sha = execSync('git rev-parse --short HEAD').toString().trim();
    return `${sha}-${new Date().toISOString().replace(/[:.]/g, '-')}`;
  } catch {
    return `local-${Date.now()}`;
  }
}
const BUILD_ID = buildId();

// Pure React frontend for Spendora.
// Dev server proxies /api + auth routes to the existing Express backend (default port 3000).
// No backend logic lives here — this app only consumes the existing API.
export default defineConfig({
  plugins: [react()],
  define: {
    __BUILD_ID__: JSON.stringify(BUILD_ID)
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:3000',
        changeOrigin: true
      },
      '/auth': {
        target: 'http://127.0.0.1:3000',
        changeOrigin: true
      },
      '/login': {
        target: 'http://127.0.0.1:3000',
        changeOrigin: true
      }
    }
  },
  preview: {
    port: 4173
  }
});
