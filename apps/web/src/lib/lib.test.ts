import { describe, expect, it, vi } from 'vitest';
import {
  authHeaders,
  checkHealth,
  credentialsAllowed,
  isHealth,
  NO_SERVER_ERROR,
  normalizeBackendUrl,
} from './backend';
import { dbfs, levels } from './micProbe';
import { hashFor, screenFromHash } from './routes';
import { loadThemePreference, resolveTheme } from './theme';

const goodHealth = {
  status: 'ok',
  service: 'aura-server',
  version: '0.0.1',
  api_version: 1,
  features: { text_conversation: false },
};

describe('routes', () => {
  it('maps hashes to screens with conversation as fallback', () => {
    expect(screenFromHash('#/memory')).toBe('memory');
    expect(screenFromHash('#settings')).toBe('settings');
    expect(screenFromHash('')).toBe('conversation');
    expect(screenFromHash('#/nope')).toBe('conversation');
    expect(hashFor('history')).toBe('#/history');
  });
});

describe('theme', () => {
  it('resolves system preference', () => {
    expect(resolveTheme('system', true)).toBe('dark');
    expect(resolveTheme('system', false)).toBe('light');
    expect(resolveTheme('light', true)).toBe('light');
  });
  it('ignores invalid stored values', () => {
    expect(loadThemePreference({ getItem: () => 'purple' })).toBe('system');
    expect(loadThemePreference({ getItem: () => 'dark' })).toBe('dark');
  });
});

describe('normalizeBackendUrl', () => {
  it('accepts http(s) origins and strips trailing slashes', () => {
    expect(normalizeBackendUrl(' http://192.168.1.5:8000/ ')).toBe('http://192.168.1.5:8000');
    expect(normalizeBackendUrl('https://aura.example/base/')).toBe('https://aura.example/base');
    expect(normalizeBackendUrl('')).toBe('');
  });
  it('rejects other schemes, credentials, queries', () => {
    expect(normalizeBackendUrl('javascript:alert(1)')).toBeNull();
    expect(normalizeBackendUrl('ftp://x')).toBeNull();
    expect(normalizeBackendUrl('https://user:pw@x.example')).toBeNull();
    expect(normalizeBackendUrl('https://x.example/?a=1')).toBeNull();
    expect(normalizeBackendUrl('not a url')).toBeNull();
  });
});

describe('checkHealth', () => {
  it('reports a missing server address in the native shell without fetching', async () => {
    const spy = vi.fn();
    expect(await checkHealth('', spy, 5000, true)).toEqual({ ok: false, error: NO_SERVER_ERROR });
    expect(spy).not.toHaveBeenCalled();
  });

  it('validates the response shape', async () => {
    const ok = vi.fn().mockResolvedValue(new Response(JSON.stringify(goodHealth)));
    const r = await checkHealth('http://h', ok);
    expect(r.ok).toBe(true);
    expect(ok).toHaveBeenCalledWith('http://h/api/health', expect.anything());
  });
  it('rejects non-Aura responses and HTTP errors', async () => {
    const other = vi.fn().mockResolvedValue(new Response('{"status":"ok"}'));
    expect(await checkHealth('', other)).toEqual({
      ok: false,
      error: 'Unexpected response (not an Aura server)',
    });
    const err = vi.fn().mockResolvedValue(new Response('', { status: 503 }));
    expect(await checkHealth('', err)).toEqual({ ok: false, error: 'HTTP 503' });
  });
  it('reports network failures', async () => {
    const fail = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'));
    expect(await checkHealth('', fail)).toEqual({ ok: false, error: 'Failed to fetch' });
  });
  it('isHealth rejects null', () => {
    expect(isHealth(null)).toBe(false);
  });
});

describe('mic levels', () => {
  it('computes rms/peak and dBFS', () => {
    const l = levels(new Float32Array([0.5, -0.5, 0.5, -0.5]));
    expect(l.rms).toBeCloseTo(0.5);
    expect(l.peak).toBeCloseTo(0.5);
    expect(dbfs(1)).toBe(0);
    expect(dbfs(0)).toBe(-Infinity);
  });
});

describe('credentialsAllowed (ADR-0007)', () => {
  const page = 'capacitor://localhost';
  it('allows HTTPS and loopback HTTP only', () => {
    expect(credentialsAllowed('https://aura.tailnet-name.ts.net', page)).toBe(true);
    expect(credentialsAllowed('http://localhost:8000', page)).toBe(true);
    expect(credentialsAllowed('http://127.0.0.1:8000', page)).toBe(true);
    expect(credentialsAllowed('http://[::1]:8000', page)).toBe(true);
  });
  it('refuses plain HTTP to any other host, including LAN and look-alike names', () => {
    expect(credentialsAllowed('http://192.168.1.5:8000', page)).toBe(false);
    expect(credentialsAllowed('http://aura.local', page)).toBe(false);
    expect(credentialsAllowed('http://localhost.evil.example', page)).toBe(false);
    expect(credentialsAllowed('http://127.0.0.1.nip.io', page)).toBe(false);
    expect(credentialsAllowed('ws://localhost', page)).toBe(false);
    expect(credentialsAllowed('not a url', page)).toBe(false);
  });
  it('judges an empty address by the page origin', () => {
    expect(credentialsAllowed('', 'https://aura.example')).toBe(true);
    expect(credentialsAllowed('', 'http://192.168.1.5:8000')).toBe(false);
    expect(credentialsAllowed('', 'capacitor://localhost')).toBe(false);
  });
  it('never builds an Authorization header for an insecure URL', () => {
    expect(authHeaders('http://192.168.1.5:8000', 'secret', page)).toEqual({
      ok: false,
      error: 'Refusing to send credentials without HTTPS',
    });
    expect(authHeaders('https://aura.example', 'secret', page)).toEqual({
      ok: true,
      headers: { Authorization: 'Bearer secret' },
    });
  });
});
