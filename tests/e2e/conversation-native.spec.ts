import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';
import { installFakeNative, type FakeNative } from './fakeNative';
import { expect, persistedState, test } from './fixtures';

// M1 acceptance A-3 (the client renders every error-model row, `milestones/M1.md` §11) and A-4 (no
// content, key or proof in web storage) in real browser engines (Chromium, WebKit, Firefox).
// The page runs as if inside the iOS shell: the Swift plugins are replaced by a TEST-ONLY script
// (`fakeNative.ts`); the production web build and `@capacitor/core` are unchanged. Synthetic text only.
// Native behaviour itself (proofs, Keychain, SSE, redirects) is covered by XCTest and XCUITest.

const healthOn = {
  status: 'ok',
  service: 'aura-server',
  version: '0.0.1',
  api_version: 1,
  features: { text_conversation: true, voice: false, duplex: false, memory: false },
};

async function openChat(page: Page): Promise<FakeNative> {
  await page.route('**/api/health', (route) => route.fulfill({ json: healthOn }));
  const fake = await installFakeNative(page);
  await page.goto('/');
  await expect(page.getByTestId('chat')).toBeVisible();
  return fake;
}

async function send(page: Page, fake: FakeNative, text: string): Promise<void> {
  const before = (await fake.calls()).filter((c) => c.method === 'send').length;
  await page.getByTestId('composer').fill(text);
  await page.getByTestId('send').click();
  await expect
    .poll(async () => (await fake.calls()).filter((c) => c.method === 'send').length)
    .toBe(before + 1);
}

test('streams a reply incrementally and the page persists no content, key or proof', async ({
  page,
  problems,
}) => {
  const fake = await openChat(page);
  await send(page, fake, 'Synthetic check one');
  const sent = (await fake.calls()).filter((c) => c.method === 'send');
  expect(Object.keys(sent[0].options as object).sort()).toEqual(['conversationId', 'text']);

  await fake.emitTurn({ type: 'turn.started', turnId: 'synthetic-turn' });
  await fake.emitTurn({ type: 'delta', text: 'Synthetic ' });
  const pending = page.getByTestId('pending-reply');
  await expect(pending).toContainText('Synthetic');
  await expect(page.getByTestId('stop')).toBeVisible(); // before completion: still streaming
  await fake.emitTurn({ type: 'delta', text: 'streamed reply.' });
  await expect(pending).toContainText('Synthetic streamed reply.');
  await fake.emitTurn({ type: 'turn.completed', finishReason: 'stop' });
  await expect(pending).toHaveCount(0);
  const reply = page.locator('.msg.assistant[data-status="complete"]');
  await expect(reply).toContainText('Synthetic streamed reply.');
  await expect(page.getByTestId('send')).toBeVisible();

  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);

  const persisted = await persistedState(page);
  for (const forbidden of [
    'Synthetic check one',
    'Synthetic streamed reply',
    'synthetic-conversation',
    'synthetic-device',
    'Authorization',
    'Bearer',
    'X-Aura-Proof',
  ])
    expect(persisted, `persisted: ${forbidden}`).not.toContain(forbidden);
  expect(problems).toEqual([]);
});

// Rows the server answers with an HTTP error before a turn starts (the native layer rejects `send`
// with the server's code). [code, fragment of the text the user sees, retry offered]
const REFUSED: [string, string, boolean][] = [
  ['unauthorized', 'no longer paired', false],
  ['locked', 'Unlock to continue', false],
  ['proof_required', 'Unlock to continue', false],
  ['proof_invalid', 'Unlock to continue', false],
  ['proof_stale', 'Unlock to continue', true],
  ['enrollment_required', 'Enroll this iPhone', false],
  ['invalid_request', 'could not be sent', false],
  ['turn_in_progress', 'still in progress', false],
  ['rate_limited', 'Too many messages', true],
  ['storage_full', 'Nothing was deleted automatically', false],
  ['provider_unavailable', 'could not be completed', true],
  ['provider_timeout', 'could not be completed', true],
  ['provider_auth', 'not set up correctly', false],
  ['provider_misconfigured', 'not set up correctly', false],
];

test('every refused send shows its error row, keeps the draft and offers a retry only when useful', async ({
  page,
  problems,
}) => {
  const fake = await openChat(page);
  const error = page.getByTestId('chat-error');
  for (const [code, fragment, retry] of REFUSED) {
    await fake.rejectNext('AuraConversation', 'send', code);
    await send(page, fake, `Synthetic draft for ${code}`);
    await expect(error, code).toContainText(fragment);
    await expect(page.getByTestId('composer'), code).toHaveValue(`Synthetic draft for ${code}`);
    await expect(page.locator('.msg.user'), code).toHaveCount(0); // nothing was stored
    await expect(error.getByRole('button', { name: 'Try again' }), code).toHaveCount(retry ? 1 : 0);
    await page.getByRole('button', { name: 'New' }).click();
    await expect(error).toHaveCount(0);
  }
  expect(problems).toEqual([]);
});

test('failures during a reply: partial text kept and marked, lock hides pending text', async ({
  page,
  problems,
}) => {
  const fake = await openChat(page);
  const error = page.getByTestId('chat-error');
  const pending = page.getByTestId('pending-reply');
  const fresh = async () => {
    await page.getByRole('button', { name: 'New' }).click();
    await expect(error).toHaveCount(0);
  };

  // provider_timeout / provider_unavailable after output (`turn.failed`): partial text stays, marked.
  await send(page, fake, 'Synthetic one');
  await fake.emitTurn({ type: 'turn.started', turnId: 't1' });
  await fake.emitTurn({ type: 'delta', text: 'Synthetic partial ' });
  await expect(pending).toContainText('Synthetic partial');
  await fake.emitTurn({
    type: 'turn.failed',
    error: { code: 'provider_timeout', message: 'synthetic', retryable: true },
  });
  const kept = page.locator('.msg.assistant').last();
  await expect(kept).toContainText('Synthetic partial');
  await expect(kept).not.toHaveAttribute('data-status', 'complete');
  await expect(error).toContainText('could not be completed');
  await expect(error.getByRole('button', { name: 'Try again' })).toHaveCount(1);
  await fresh();

  // lease_expired (`turn.failed`): reload/retry offered.
  await send(page, fake, 'Synthetic two');
  await fake.emitTurn({ type: 'turn.started', turnId: 't2' });
  await fake.emitTurn({
    type: 'turn.failed',
    error: { code: 'lease_expired', message: 'synthetic', retryable: true },
  });
  await expect(error).toContainText('lapsed');
  await expect(error.getByRole('button', { name: 'Try again' })).toHaveCount(1);
  await fresh();

  // stream_interrupted (detected by the client's native layer).
  await send(page, fake, 'Synthetic three');
  await fake.emitTurn({ type: 'turn.started', turnId: 't3' });
  await fake.emitTurn({ type: 'stream.interrupted' });
  await expect(error).toContainText('interrupted');
  await expect(error.getByRole('button', { name: 'Try again' })).toHaveCount(1);
  await fresh();

  // Cancelled by the server or the native layer: marked "Stopped".
  await send(page, fake, 'Synthetic four');
  await fake.emitTurn({ type: 'turn.started', turnId: 't4' });
  await fake.emitTurn({ type: 'delta', text: 'Synthetic before stop ' });
  await fake.emitTurn({ type: 'cancelled' });
  await expect(page.locator('.msg.assistant').last()).toContainText('Stopped');
  await fresh();

  // locked mid-reply: the pending text disappears at once; reload is offered, nothing sensitive shown.
  await send(page, fake, 'Synthetic five');
  await fake.emitTurn({ type: 'turn.started', turnId: 't5' });
  await fake.emitTurn({ type: 'delta', text: 'Synthetic pending secret' });
  await expect(pending).toContainText('Synthetic pending secret');
  await fake.emitTurn({ type: 'locked' });
  await expect(pending).toHaveCount(0);
  await expect(page.getByText('Synthetic pending secret')).toHaveCount(0);
  await expect(error).toContainText('Unlock to continue');
  await expect(error.getByRole('button', { name: 'Reload conversation' })).toBeVisible();
  expect(problems).toEqual([]);
});
