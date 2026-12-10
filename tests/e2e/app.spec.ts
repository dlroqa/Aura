import AxeBuilder from '@axe-core/playwright';
import {
  expect,
  expectNoHorizontalOverflow,
  FULL_PAGE_STYLE,
  SCREENS,
  setTheme,
  test,
} from './fixtures';

test('starts, connects to the real backend and shows standby', async ({ page, problems }) => {
  const started = Date.now();
  await page.goto('/');
  await expect(page.getByText('Standby')).toBeVisible();
  test.info().annotations.push({
    type: 'startup-ms',
    description: String(Date.now() - started),
  });
  await expect(page.getByTestId('server-status')).toHaveText('Server connected');
  await expect(page.getByRole('button', { name: 'Start talking' })).toBeDisabled();
  await expect(page.getByText(/Not available yet/).first()).toBeVisible();
  expect(problems).toEqual([]);
});

test('navigates between the four screens', async ({ page, problems }) => {
  await page.goto('/');
  for (const [screen, heading] of [
    ['history', 'History'],
    ['memory', 'Memory'],
    ['settings', 'Settings'],
    ['conversation', 'Conversation'],
  ] as const) {
    await page.getByTestId(`nav-${screen}`).click();
    await expect(page).toHaveURL(new RegExp(`#/${screen}$`));
    await expect(page.getByTestId(`nav-${screen}`)).toHaveAttribute('aria-current', 'page');
    await expect(page.locator('#screen-title')).toHaveText(heading);
  }
  expect(problems).toEqual([]);
});

test('theme choice applies and persists across reload', async ({ page, problems }) => {
  await page.goto('/#/settings');
  await page.getByRole('radio', { name: 'Dark' }).check({ force: true });
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await page.getByRole('radio', { name: 'Light' }).check({ force: true });
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light');
  expect(problems).toEqual([]);
});

test('settings shows server health and rejects invalid addresses', async ({ page, problems }) => {
  await page.goto('/#/settings');
  await expect(page.getByTestId('health-status')).toContainText('Connected · server 0.0.1');
  const input = page.getByLabel('Aura server address');
  await input.fill('ftp://example.com');
  await page.getByRole('button', { name: 'Save & test' }).click();
  await expect(page.getByTestId('health-status')).toContainText('Enter an http:// or https://');
  await expect(page.getByTestId('app-version')).toHaveText('0.0.1');
  expect(problems).toEqual([]);
});

test('PWA manifest is served and valid', async ({ page, request, problems }) => {
  await page.goto('/');
  const href = await page.locator('link[rel="manifest"]').getAttribute('href');
  expect(href).toBeTruthy();
  const manifestUrl = new URL(href ?? '', page.url());
  const res = await request.get(manifestUrl.href);
  expect(res.ok()).toBe(true);
  const manifest = (await res.json()) as {
    display: string;
    icons: { src: string; purpose?: string }[];
  };
  expect(manifest.display).toBe('standalone');
  expect(manifest.icons.some((i) => i.purpose === 'maskable')).toBe(true);
  for (const icon of manifest.icons) {
    expect((await request.get(new URL(icon.src, manifestUrl).href)).ok()).toBe(true);
  }
  expect(problems).toEqual([]);
});

test('service worker registers', async ({ page, browserName }) => {
  test.skip(browserName !== 'chromium', 'service worker check runs on Chromium only');
  await page.goto('/');
  const scope = await page.evaluate(async () => (await navigator.serviceWorker.ready).scope);
  expect(scope).toMatch(/\/$/);
});

for (const theme of ['light', 'dark'] as const) {
  for (const screen of SCREENS) {
    test(`${screen} (${theme}): renders without overflow or accessibility violations`, async ({
      page,
      problems,
    }, testInfo) => {
      await setTheme(page, theme);
      await page.goto(`/#/${screen}`);
      await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
      await expect(page.locator('#screen-title')).toBeAttached();
      if (screen === 'settings')
        await expect(page.getByTestId('health-status')).toContainText('Connected');
      await expectNoHorizontalOverflow(page);
      const axe = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
        .analyze();
      await testInfo.attach(`axe-${screen}-${theme}.json`, {
        body: JSON.stringify(axe.violations, null, 2),
        contentType: 'application/json',
      });
      expect(axe.violations.map((v) => `${v.id}: ${v.help} (${String(v.nodes.length)})`)).toEqual(
        [],
      );
      const dir = `test-results/screenshots/${testInfo.project.name}`;
      await testInfo.attach(`${screen}-${theme}.png`, {
        body: await page.screenshot({
          animations: 'disabled',
          path: `${dir}/${screen}-${theme}.png`,
        }),
        contentType: 'image/png',
      });
      await testInfo.attach(`${screen}-${theme}-full.png`, {
        body: await page.screenshot({
          fullPage: true,
          animations: 'disabled',
          style: FULL_PAGE_STYLE,
          path: `${dir}/${screen}-${theme}-full.png`,
        }),
        contentType: 'image/png',
      });
      expect(problems).toEqual([]);
    });
  }
}
