import AxeBuilder from '@axe-core/playwright';
import { expect, test } from './fixtures';

// M1A in the browser (owner decision D-8: no private history in the browser in M1; ADR-0014 §7).
// The real test server has no database or provider, so `text_conversation` is false and the screens
// stay as accepted (visual baselines unchanged). Here `/api/health` is answered with the flag on, as
// a server with text conversation would; the browser must then explain that conversations are
// available in the iPhone app, without any conversation request and without storing anything.

const healthOn = {
  status: 'ok',
  service: 'aura-server',
  version: '0.0.1',
  api_version: 1,
  features: { text_conversation: true, voice: false, duplex: false, memory: false },
};

test('with text conversation offered, the browser shows the iPhone-only notice', async ({
  page,
  problems,
}) => {
  const conversationRequests: string[] = [];
  page.on('request', (r) => {
    if (r.url().includes('/api/conversations')) conversationRequests.push(r.url());
  });
  await page.route('**/api/health', (route) => route.fulfill({ json: healthOn }));
  await page.goto('/');
  const notice = page.getByTestId('chat-unavailable');
  await expect(notice).toContainText('available in the Aura iPhone app');
  await expect(page.locator('#screen-title')).toHaveText('Conversation');
  await page.getByTestId('nav-history').click();
  await expect(page.getByTestId('chat-unavailable')).toContainText(
    'available in the Aura iPhone app',
  );
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
  expect(conversationRequests).toEqual([]);
  const stored = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }));
  expect(stored).not.toContain('conversation');
  expect(problems).toEqual([]);
});

test('without the feature flag, Talk and History stay as before', async ({ page, problems }) => {
  await page.goto('/');
  await expect(page.getByText('Standby')).toBeVisible();
  await expect(page.getByTestId('chat-unavailable')).toHaveCount(0);
  await page.getByTestId('nav-history').click();
  await expect(page.getByText('No conversations yet.')).toBeVisible();
  await expect(page.getByTestId('chat-unavailable')).toHaveCount(0);
  expect(problems).toEqual([]);
});
