// Gate G-2 / G-3 / G-8 in a real browser against the real FastAPI server (playwright.config.ts
// webServer) with real device tokens issued by `python -m aura_server.tokens`. This is the
// browser/PWA path (in-memory credential); the iOS Keychain path is covered by XCTest.
import { execFileSync } from 'node:child_process';
import { mkdirSync, rmdirSync } from 'node:fs';
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { FULL_PAGE_STYLE, setTheme } from './fixtures';
import { ROOT, TOKENS_FILE } from './paths';

/** Issues a real device token. A directory lock serialises concurrent workers (the CLI rewrites the file). */
function cli(...args: string[]): string {
  const lock = `${TOKENS_FILE}.lock`;
  for (let i = 0; ; i++) {
    try {
      mkdirSync(lock);
      break;
    } catch {
      if (i > 400) throw new Error('token file lock timeout');
      execFileSync('sleep', ['0.05']);
    }
  }
  try {
    return execFileSync('uv', ['run', '--frozen', 'python', '-m', 'aura_server.tokens', ...args], {
      cwd: ROOT,
      env: { ...process.env, AURA_TOKENS_FILE: TOKENS_FILE },
      encoding: 'utf8',
    });
  } finally {
    rmdirSync(lock);
  }
}

function issue(name: string): { id: string; token: string } {
  const out = cli('issue', name);
  return {
    id: out.split('Device id: ')[1].split(/\s/)[0],
    token: out.trim().split('\n').at(-1) ?? '',
  };
}

/** Everything the page could have persisted: Web Storage, cookies, IndexedDB, Cache Storage. */
async function persistedState(page: Page): Promise<string> {
  const inPage = await page.evaluate(async () => {
    const parts: string[] = [document.cookie];
    for (const s of [localStorage, sessionStorage])
      for (let i = 0; i < s.length; i++) {
        const k = s.key(i) ?? '';
        parts.push(k, s.getItem(k) ?? '');
      }
    for (const info of await indexedDB.databases()) {
      if (!info.name) continue;
      const name = info.name;
      parts.push(`idb:${name}`);
      const db = await new Promise<IDBDatabase>((resolve, reject) => {
        const req = indexedDB.open(name);
        req.onsuccess = () => {
          resolve(req.result);
        };
        req.onerror = () => {
          reject(new Error(String(req.error)));
        };
      });
      for (const store of Array.from(db.objectStoreNames)) {
        const all = await new Promise<unknown[]>((resolve) => {
          const req = db.transaction(store).objectStore(store).getAll();
          req.onsuccess = () => {
            resolve(req.result);
          };
        });
        parts.push(JSON.stringify(all));
      }
      db.close();
    }
    if ('caches' in window)
      for (const key of await caches.keys()) {
        const cache = await caches.open(key);
        for (const req of await cache.keys()) {
          parts.push(req.url, JSON.stringify([...req.headers]));
          const res = await cache.match(req);
          if (res) parts.push(await res.text());
        }
      }
    return parts.join('\n');
  });
  const cookies = JSON.stringify(await page.context().cookies());
  return `${inPage}\n${cookies}`;
}

async function pair(page: Page, origin: string, token: string): Promise<void> {
  await page.goto('/#/settings');
  const card = page.getByTestId('pairing');
  await expect(card.getByTestId('pairing-status')).toHaveText('Not paired');
  await card.getByLabel('Server address').fill(origin);
  await card.getByLabel('Pairing token').fill(token);
  await card.getByRole('button', { name: 'Pair' }).click();
}

test.describe('pairing (browser, real server)', () => {
  test('pairs over loopback and keeps the token out of every persistent store, log and the DOM', async ({
    page,
    baseURL,
  }, testInfo) => {
    const { token } = issue(`e2e-${testInfo.project.name}`);
    const origin = new URL(baseURL ?? '').origin;
    const logs: string[] = [];
    page.on('console', (m) => logs.push(m.text()));
    const sessionRequests: { url: string; auth: string | undefined }[] = [];
    page.on('request', (r) => {
      if (r.url().includes('/api/session'))
        sessionRequests.push({ url: r.url(), auth: r.headers().authorization });
    });

    await setTheme(page, 'light');
    await pair(page, origin, token);
    const card = page.getByTestId('pairing');
    await expect(card.getByTestId('pairing-status')).toHaveText(
      `Paired with ${origin} as “e2e-${testInfo.project.name}”`,
    );

    expect(sessionRequests).toEqual([{ url: `${origin}/api/session`, auth: `Bearer ${token}` }]);
    expect(await persistedState(page)).not.toContain(token);
    expect(await page.content()).not.toContain(token);
    expect(logs.join('\n')).not.toContain(token);

    const axe = await new AxeBuilder({ page })
      .include('[data-testid="pairing"]')
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
      .analyze();
    expect(axe.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([]);

    const dir = `test-results/screenshots/${testInfo.project.name}`;
    await card.scrollIntoViewIfNeeded();
    await testInfo.attach('pairing-paired.png', {
      body: await card.screenshot({ animations: 'disabled', path: `${dir}/pairing-paired.png` }),
      contentType: 'image/png',
    });

    // Reload: the browser keeps nothing, so the pairing is gone.
    await page.reload();
    await expect(page.getByTestId('pairing-status')).toHaveText('Not paired');
    expect(await persistedState(page)).not.toContain(token);
  });

  test('a token revoked on the server is cleared from the app state', async ({ page, baseURL }) => {
    const { id, token } = issue('e2e-revoke');
    const origin = new URL(baseURL ?? '').origin;
    await pair(page, origin, token);
    const card = page.getByTestId('pairing');
    await expect(card.getByTestId('pairing-status')).toContainText('Paired with');
    cli('revoke', id);
    await card.getByRole('button', { name: 'Check connection' }).click();
    await expect(card.getByTestId('pairing-status')).toHaveText(
      'The server no longer accepts this device (revoked). Pair again to continue.',
    );
    await expect(card.getByLabel('Pairing token')).toHaveValue('');
  });

  test('local unpairing does not revoke the token on the server', async ({
    page,
    baseURL,
    request,
  }) => {
    const { id, token } = issue('e2e-unpair');
    const origin = new URL(baseURL ?? '').origin;
    await pair(page, origin, token);
    const card = page.getByTestId('pairing');
    await expect(card.getByTestId('pairing-status')).toContainText('Paired with');
    await expect(card).toContainText(`python -m aura_server.tokens revoke ${id}`);
    await card.getByRole('button', { name: 'Unpair this browser' }).click();
    await expect(card.getByTestId('pairing-status')).toHaveText('Not paired');
    await expect(card.getByTestId('pairing-message')).toContainText('still valid on the server');
    const r = await request.get('/api/session', { headers: { Authorization: `Bearer ${token}` } });
    expect(r.status()).toBe(200);
    cli('revoke', id);
  });

  test('rejected tokens and insecure addresses never pair', async ({ page, baseURL }, testInfo) => {
    const origin = new URL(baseURL ?? '').origin;
    const lanRequests: string[] = [];
    page.on('request', (r) => {
      if (r.url().startsWith('http://192.168.')) lanRequests.push(r.url());
    });
    await setTheme(page, 'dark');
    await pair(page, origin, 'x'.repeat(43));
    const card = page.getByTestId('pairing');
    await expect(card.getByTestId('pairing-message')).toHaveText(
      'The server rejected this token (revoked or invalid).',
    );
    await expect(card.getByTestId('pairing-status')).toHaveText('Not paired');

    await card.getByLabel('Server address').fill('http://192.168.1.20:8000');
    await card.getByLabel('Pairing token').fill('y'.repeat(43));
    await card.getByRole('button', { name: 'Pair' }).click();
    await expect(card.getByTestId('pairing-message')).toHaveText(
      'Refusing to send credentials without HTTPS',
    );
    expect(lanRequests).toEqual([]);

    const dir = `test-results/screenshots/${testInfo.project.name}`;
    await card.scrollIntoViewIfNeeded();
    await testInfo.attach('pairing-rejected-dark.png', {
      body: await card.screenshot({
        animations: 'disabled',
        path: `${dir}/pairing-rejected-dark.png`,
        style: FULL_PAGE_STYLE,
      }),
      contentType: 'image/png',
    });
  });
});
