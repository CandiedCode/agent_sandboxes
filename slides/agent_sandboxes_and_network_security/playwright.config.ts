// Smoke test for the built deck (dist/): `npm run build && npm test`, or `make slides/test`.
// BASE_PATH: the path the deck was built for (`slidev build --base`), default /. CI builds and
// tests with /agent_sandboxes/, the GitHub Pages path, so the tested deck is the deployed one.
import { defineConfig, devices } from '@playwright/test'

const PORT = 4173
const BASE = process.env.BASE_PATH || '/'
const URL = `http://localhost:${PORT}${BASE}`

export default defineConfig({
  testDir: 'tests',
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: URL,
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  // Serves dist/ as it would be deployed: a single-page app, every path falls back to index.html.
  webServer: {
    command: `npx vite preview --outDir dist --base ${BASE} --port ${PORT} --strictPort`,
    url: URL,
    reuseExistingServer: !process.env.CI,
  },
})
