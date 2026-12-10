/** Backend connectivity. M0 implements only the health check. */

export interface Health {
  status: 'ok';
  service: 'aura-server';
  version: string;
  api_version: number;
  features: Record<string, boolean>;
}

export type HealthResult =
  { ok: true; health: Health; latencyMs: number } | { ok: false; error: string };

const KEY = 'aura.backendUrl';

/** Stored backend base URL, or '' meaning "same origin as the web app". */
export function loadBackendUrl(storage: Pick<Storage, 'getItem'> = localStorage): string {
  return storage.getItem(KEY) ?? '';
}

export function saveBackendUrl(
  url: string,
  storage: Pick<Storage, 'setItem'> = localStorage,
): void {
  storage.setItem(KEY, url);
}

/** Validates and normalises a user-entered base URL. Returns null when it is not a usable http(s) URL. */
export function normalizeBackendUrl(input: string): string | null {
  const trimmed = input.trim();
  if (trimmed === '') return '';
  let url: URL;
  try {
    url = new URL(trimmed);
  } catch {
    return null;
  }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return null;
  if (url.username || url.password || url.search || url.hash) return null;
  return url.origin + url.pathname.replace(/\/+$/, '');
}

export function isHealth(value: unknown): value is Health {
  if (typeof value !== 'object' || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    v.status === 'ok' &&
    v.service === 'aura-server' &&
    typeof v.version === 'string' &&
    typeof v.api_version === 'number' &&
    typeof v.features === 'object' &&
    v.features !== null
  );
}

export const NO_SERVER_ERROR = 'No server address set (Settings → Server)';

/**
 * In the native shells the web app's own origin (`capacitor://localhost`, `https://localhost`) is
 * the bundled UI, not an Aura server, so an empty address means "not configured" there.
 */
export async function checkHealth(
  baseUrl: string,
  fetchImpl: typeof fetch = fetch,
  timeoutMs = 5000,
  nativeShell = false,
): Promise<HealthResult> {
  if (nativeShell && baseUrl === '') return { ok: false, error: NO_SERVER_ERROR };
  const started = performance.now();
  try {
    const res = await fetchImpl(`${baseUrl}/api/health`, {
      signal: AbortSignal.timeout(timeoutMs),
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) return { ok: false, error: `HTTP ${String(res.status)}` };
    const body: unknown = await res.json();
    if (!isHealth(body)) return { ok: false, error: 'Unexpected response (not an Aura server)' };
    return { ok: true, health: body, latencyMs: Math.round(performance.now() - started) };
  } catch (e) {
    if (e instanceof DOMException && e.name === 'TimeoutError')
      return { ok: false, error: 'Timed out' };
    return { ok: false, error: e instanceof Error ? e.message : 'Network error' };
  }
}

const LOOPBACK_HOSTS = new Set(['localhost', '127.0.0.1', '[::1]']);

/**
 * ADR-0007: a device credential may only be sent over HTTPS, or to this device itself (loopback).
 * Plain-HTTP LAN addresses remain usable for the unauthenticated M0 health check (ADR-0003) but must
 * never receive a token. An empty base URL means the web app's own origin.
 */
export function credentialsAllowed(baseUrl: string, pageOrigin: string): boolean {
  let url: URL;
  try {
    url = new URL(baseUrl === '' ? pageOrigin : baseUrl);
  } catch {
    return false;
  }
  if (url.protocol === 'https:') return true;
  return url.protocol === 'http:' && LOOPBACK_HOSTS.has(url.hostname);
}

/** Authorization header for a request, or an error when the transport is not secure. */
export function authHeaders(
  baseUrl: string,
  token: string,
  pageOrigin: string,
): { ok: true; headers: Record<string, string> } | { ok: false; error: string } {
  if (!credentialsAllowed(baseUrl, pageOrigin)) {
    return { ok: false, error: 'Refusing to send credentials without HTTPS' };
  }
  return { ok: true, headers: { Authorization: `Bearer ${token}` } };
}
