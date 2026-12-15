import { test as base, expect, type Page } from '@playwright/test';

export const SCREENS = ['conversation', 'history', 'memory', 'settings'] as const;

/** Collects console errors, page errors and failed/4xx-5xx requests for every test. */
export const test = base.extend<{ problems: string[] }>({
  problems: async ({ page }, use) => {
    const problems: string[] = [];
    page.on('console', (m) => {
      if (m.type() === 'error') problems.push(`console: ${m.text()}`);
    });
    page.on('pageerror', (e) => problems.push(`pageerror: ${e.message}`));
    page.on('requestfailed', (r) =>
      problems.push(`requestfailed: ${r.url()} ${r.failure()?.errorText ?? ''}`),
    );
    page.on('response', (r) => {
      if (r.status() >= 400) problems.push(`http ${String(r.status())}: ${r.url()}`);
    });
    await use(problems);
    expect(problems, 'console errors / failed requests').toEqual([]);
  },
});
export { expect };

export async function setTheme(page: Page, theme: 'light' | 'dark'): Promise<void> {
  await page.addInitScript((t) => localStorage.setItem('aura.theme', t), theme);
}

export async function expectNoHorizontalOverflow(page: Page): Promise<void> {
  const overflow = await page.evaluate(() => {
    const w = document.documentElement.clientWidth;
    return [...document.querySelectorAll('body *')]
      .filter((el) => el.getBoundingClientRect().right > w + 1)
      .map((el) => `${el.tagName.toLowerCase()}.${el.className}`)
      .slice(0, 5);
  });
  expect(overflow, 'elements overflowing the viewport').toEqual([]);
}

/** Full-page captures stitch fixed elements at their first-viewport position; render the tab bar in flow instead. */
export const FULL_PAGE_STYLE =
  '.tabbar { position: static !important; transform: none !important; }';

/** Everything the page could have persisted: Web Storage, cookies, IndexedDB, Cache Storage. */
export async function persistedState(page: Page): Promise<string> {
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
