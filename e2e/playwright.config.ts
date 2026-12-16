import path from 'node:path'

import { defineConfig, devices } from '@playwright/test'

import { E2E_ROOT, E2E_TOKEN, REAL_PORT, REAL_URL } from './support/env'

/**
 * Two projects:
 * - `mock`: the frontend dev server answered by MSW fixtures (pnpm dev:mock).
 * - `real-backend`: the built SPA served by the real FastAPI app (the `codeatlas serve` app
 *   with a known session token and a temporary CODEATLAS_HOME), importing a git copy of
 *   evals/fixtures/python through the UI.
 */
export default defineConfig({
  testDir: './tests',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  globalSetup: './support/global-setup.ts',
  globalTeardown: './support/global-teardown.ts',
  use: { headless: true, trace: 'retain-on-failure' },
  projects: [
    {
      name: 'mock',
      testIgnore: /real-backend\.spec\.ts/,
      use: { ...devices['Desktop Chrome'], baseURL: 'http://127.0.0.1:5173' },
    },
    {
      name: 'real-backend',
      testMatch: /real-backend\.spec\.ts/,
      use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 950 }, baseURL: REAL_URL },
    },
  ],
  webServer: [
    {
      command: 'pnpm --dir ../frontend dev:mock',
      url: 'http://127.0.0.1:5173',
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
    {
      // Keep Playwright's build alongside its temporary registry and import fixtures.
      command: `pnpm --dir ../frontend build --outDir "$CODEATLAS_E2E_STATIC" && cd .. && uv run uvicorn --app-dir e2e/support --factory serve:app --host 127.0.0.1 --port ${REAL_PORT} --no-access-log`,
      url: `${REAL_URL}/api/languages`,
      // Any HTTP answer means the server is up; /api answers 401 without the session cookie.
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        CODEATLAS_HOME: path.join(E2E_ROOT, 'home'),
        CODEATLAS_E2E_STATIC: path.join(E2E_ROOT, 'static'),
        CODEATLAS_SESSION_TOKEN: E2E_TOKEN,
        CODEATLAS_NO_BROWSER: '1',
        CODEATLAS_EMBEDDINGS: 'off',
        CODEATLAS_MOCK_PROVIDER: '1',
      },
    },
  ],
})
