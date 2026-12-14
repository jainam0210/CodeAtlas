import path from 'node:path'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { msw } from 'msw/vite'
import { defineConfig } from 'vite'

// The dev server proxies /api to the FastAPI backend (make dev). With VITE_USE_MOCKS=1
// (make dev-mock) MSW answers /api in the browser instead.
export default defineConfig({
  // MSW serves /mockServiceWorker.js for `pnpm dev:mock`; `apply: 'serve'` keeps the mock
  // worker out of production builds.
  plugins: [react(), tailwindcss(), { ...msw({ mode: 'worker-only' }), apply: 'serve' }],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8765', changeOrigin: false },
      // `make dev`: the backend exchanges /?token=… for its HttpOnly session cookie and
      // redirects to /. Cookies are not port-specific, so the cookie then covers this server.
      '^/\\?token=': { target: 'http://127.0.0.1:8765', changeOrigin: false },
    },
  },
  build: {
    outDir: '../codeatlas/server/static',
    emptyOutDir: true,
  },
})
