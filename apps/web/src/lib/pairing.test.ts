// Gate G-2 / G-3 (browser path): synthetic fetch, jsdom storage. The iOS native path is covered by
// XCTest (SecurityGateTests.swift); the real-server browser flow by tests/e2e/pairing.spec.ts.
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createMemoryPairing, parseOrigin } from './pairing';

const TOKEN = 'Q'.repeat(20) + '_-' + 'z'.repeat(21); // 43 chars, base64url
const SESSION = { device_id: 'ab12cd34', device_name: 'Browser' };

function reply(status: number, body: unknown = SESSION): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  });
}

function storageDump(): string {
  const parts: string[] = [document.cookie];
  for (const s of [localStorage, sessionStorage]) {
    for (let i = 0; i < s.length; i++) {
      const k = s.key(i) ?? '';
      parts.push(k, s.getItem(k) ?? '');
    }
  }
  return parts.join('\n');
}

describe('parseOrigin', () => {
  it('accepts plain origins only', () => {
    expect(parseOrigin(' https://Aura.example.ts.net/ ')).toBe('https://aura.example.ts.net');
    expect(parseOrigin('http://127.0.0.1:8123')).toBe('http://127.0.0.1:8123');
    for (const bad of [
      '',
      'aura.example',
      'ftp://aura.example',
      'https://u:p@aura.example',
      'https://aura.example/api',
      'https://aura.example/?token=x',
      'https://aura.example/#x',
    ])
      expect(parseOrigin(bad), bad).toBeNull();
  });
});

describe('memory pairing (browser fallback)', () => {
  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
  });

  it('verifies with the server and never persists or returns the token', async () => {
    const fetchImpl = vi.fn(() => Promise.resolve(reply(200)));
    const p = createMemoryPairing(fetchImpl, () => 'https://app.example');
    const status = await p.pair({ origin: 'https://aura.example', token: ` ${TOKEN}\n` });
    expect(status).toEqual({
      state: 'paired',
      origin: 'https://aura.example',
      deviceId: 'ab12cd34',
      deviceName: 'Browser',
    });
    expect(JSON.stringify(status)).not.toContain(TOKEN);
    expect(JSON.stringify(await p.status())).not.toContain(TOKEN);
    expect(storageDump()).not.toContain(TOKEN);
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('https://aura.example/api/session');
    expect(init.headers).toMatchObject({ Authorization: `Bearer ${TOKEN}` });
    expect(init.redirect).toBe('error');
    expect(init.credentials).toBe('omit');
    expect(init.cache).toBe('no-store');
  });

  it('refuses to send a token over plain HTTP to a non-loopback host', async () => {
    const fetchImpl = vi.fn(() => Promise.resolve(reply(200)));
    const p = createMemoryPairing(fetchImpl, () => 'https://app.example');
    await expect(p.pair({ origin: 'http://192.168.1.20:8000', token: TOKEN })).rejects.toThrow(
      /HTTPS/,
    );
    expect(fetchImpl).not.toHaveBeenCalled();
    expect((await p.status()).state).toBe('unpaired');
  });

  it('rejects malformed tokens and bad origins before any request', async () => {
    const fetchImpl = vi.fn(() => Promise.resolve(reply(200)));
    const p = createMemoryPairing(fetchImpl, () => 'https://app.example');
    await expect(p.pair({ origin: 'https://aura.example', token: 'short' })).rejects.toThrow();
    await expect(p.pair({ origin: 'https://aura.example/x', token: TOKEN })).rejects.toThrow();
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it('does not pair when the server rejects the token', async () => {
    const p = createMemoryPairing(
      () => Promise.resolve(reply(401, { detail: 'Invalid token' })),
      () => 'https://app.example',
    );
    await expect(p.pair({ origin: 'https://aura.example', token: TOKEN })).rejects.toThrow(
      /rejected/,
    );
    expect((await p.status()).state).toBe('unpaired');
  });

  it('clears a revoked credential from state, and keeps it when merely unreachable', async () => {
    let next: () => Promise<Response> = () => Promise.resolve(reply(200));
    const p = createMemoryPairing(
      () => next(),
      () => 'https://app.example',
    );
    await p.pair({ origin: 'https://aura.example', token: TOKEN });
    next = () => Promise.reject(new TypeError('offline'));
    expect((await p.verify()).state).toBe('paired');
    next = () => Promise.resolve(reply(401));
    expect(await p.verify()).toEqual({ state: 'revoked', origin: 'https://aura.example' });
    next = vi.fn(() => Promise.resolve(reply(200)));
    expect((await p.verify()).state).toBe('revoked');
    expect(next).not.toHaveBeenCalled();
  });

  it('unpairs locally without contacting the server', async () => {
    const fetchImpl = vi.fn(() => Promise.resolve(reply(200)));
    const p = createMemoryPairing(fetchImpl, () => 'https://app.example');
    await p.pair({ origin: 'https://aura.example', token: TOKEN });
    expect((await p.unpair()).state).toBe('unpaired');
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });
});
