import { defineConfig, devices } from '@playwright/test';
import { TOKENS_FILE } from './paths';

// The suite runs against the production build served by the real FastAPI server,
// the same way the Docker image serves it. Build first: `npm run build`.
const PORT = 8123;
const root = new URL('../../', import.meta.url).pathname;

export default defineConfig({
  testDir: '..',
  testMatch: ['e2e/**/*.spec.ts', 'visual/**/*.spec.ts'],
  testIgnore: '**/*.fake.spec.ts', // only the chromium-fake-mic project runs these
  outputDir: `${root}test-results/playwright`,
  snapshotPathTemplate: '{testDir}/visual/__screenshots__/{projectName}/{arg}{ext}',
  // Fresh, test-only token store per run (pairing.spec.ts issues real tokens into it).
  globalSetup: './global-setup.ts',
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: [
    ['list'],
    ['html', { outputFolder: `${root}test-results/playwright-report`, open: 'never' }],
    ['junit', { outputFile: `${root}test-results/playwright-junit.xml` }],
  ],
  use: { baseURL: `http://127.0.0.1:${PORT}`, trace: 'retain-on-failure' },
  expect: {
    toHaveScreenshot: { maxDiffPixelRatio: 0.002, animations: 'disabled' },
  },
  projects: [
    {
      name: 'chromium-fake-mic',
      testMatch: 'e2e/**/*.fake.spec.ts',
      testIgnore: [],
      use: {
        ...devices['Desktop Chrome'],
        permissions: ['microphone'],
        launchOptions: {
          args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'],
        },
      },
    },
    {
      name: 'chromium-mobile-small',
      use: {
        ...devices['Desktop Chrome'],
        viewport: { width: 360, height: 640 },
        isMobile: true,
        hasTouch: true,
      },
    },
    { name: 'chromium-mobile-large', use: { ...devices['Pixel 7'] } },
    {
      name: 'chromium-desktop',
      use: {
        ...devices['Desktop Chrome'],
        viewport: { width: 1280, height: 800 },
      },
    },
    {
      name: 'webkit-mobile',
      use: { ...devices['iPhone 15'] },
      testIgnore: ['visual/**', '**/*.fake.spec.ts'],
    },
    {
      name: 'firefox-desktop',
      use: { ...devices['Desktop Firefox'] },
      testIgnore: ['visual/**', '**/*.fake.spec.ts'],
    },
  ],
  webServer: {
    command: 'uv run --frozen python -m aura_server',
    cwd: root,
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: !process.env.CI,
    env: {
      AURA_PORT: String(PORT),
      AURA_WEB_DIST: `${root}apps/web/dist`,
      AURA_TOKENS_FILE: TOKENS_FILE,
    },
    timeout: 60_000,
  },
});
