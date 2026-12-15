/**
 * Device pairing (M1 entry security gate G-1…G-3, ADR-0007 / ADR-0010).
 *
 * iOS: the native `AuraPairing` plugin owns the credential. The token crosses the bridge once, as an
 * argument of `pair()`, is verified by native code over HTTPS and stored in the Keychain. No method
 * returns it; JavaScript only ever sees the state, the server origin and the device id/name.
 *
 * Browser / PWA: there is no secure persistent store, so the token is kept **in memory only** for
 * the life of the page (never in localStorage, sessionStorage, IndexedDB, cookies or the service
 * worker cache). Reloading the page forgets it.
 */
import { Capacitor, registerPlugin } from '@capacitor/core';
import { authHeaders } from './backend';

export type PairingStatus =
  | { state: 'unpaired' }
  | {
      state: 'paired';
      origin: string;
      deviceId: string;
      deviceName: string;
      /** iOS (M1A, ADR-0014): proof keys enrolled; `keyId` is the public K_unlock fingerprint. */
      enrolled?: boolean;
      keyId?: string;
      error?: string;
    }
  | { state: 'revoked'; origin: string }
  | { state: 'unavailable'; error: string };

interface AuraPairingPlugin {
  status(): Promise<PairingStatus>;
  pair(options: { origin: string; token: string }): Promise<PairingStatus>;
  verify(): Promise<PairingStatus>;
  unpair(): Promise<PairingStatus>;
  getLockActivation(): Promise<{ enabled: boolean }>;
  setLockActivation(options: { enabled: boolean }): Promise<{ enabled: boolean }>;
  /** iOS only: shows a native prompt for the server-issued enrollment code (never the WebView). */
  enroll(): Promise<PairingStatus>;
}

const NativePairing = registerPlugin<AuraPairingPlugin>('AuraPairing');

export function nativePairingAvailable(): boolean {
  return Capacitor.getPlatform() === 'ios' && Capacitor.isPluginAvailable('AuraPairing');
}

const TOKEN_PATTERN = /^[A-Za-z0-9_-]{43,256}$/;

/** Plain origin (`scheme://host[:port]`) or null. Rejects user info, paths, queries, fragments. */
export function parseOrigin(input: string): string | null {
  let url: URL;
  try {
    url = new URL(input.trim());
  } catch {
    return null;
  }
  if (url.protocol !== 'https:' && url.protocol !== 'http:') return null;
  if (url.username || url.password || url.search || url.hash) return null;
  if (url.pathname !== '/' && url.pathname !== '') return null;
  return url.origin;
}

interface SessionInfo {
  device_id: string;
  device_name: string;
}

function isSessionInfo(v: unknown): v is SessionInfo {
  if (typeof v !== 'object' || v === null) return false;
  const o = v as Record<string, unknown>;
  return typeof o.device_id === 'string' && typeof o.device_name === 'string';
}

export class PairingError extends Error {}

/**
 * Browser fallback. Exported for tests. Holds the credential in a closure; `status()` never
 * includes it.
 */
export function createMemoryPairing(
  fetchImpl: typeof fetch = (...args) => fetch(...args),
  pageOrigin: () => string = () => location.origin,
): AuraPairingPlugin {
  let current: { origin: string; token: string; deviceId: string; deviceName: string } | null =
    null;
  let revokedOrigin: string | null = null;

  const publicStatus = (): PairingStatus =>
    current
      ? {
          state: 'paired',
          origin: current.origin,
          deviceId: current.deviceId,
          deviceName: current.deviceName,
        }
      : revokedOrigin
        ? { state: 'revoked', origin: revokedOrigin }
        : { state: 'unpaired' };

  async function session(origin: string, token: string): Promise<Response> {
    const auth = authHeaders(origin, token, pageOrigin());
    if (!auth.ok) throw new PairingError(auth.error);
    return fetchImpl(`${origin}/api/session`, {
      headers: { ...auth.headers, Accept: 'application/json', 'Aura-Access-Context': 'unlocked' },
      credentials: 'omit',
      cache: 'no-store',
      redirect: 'error', // never forward the Authorization header to another location
      signal: AbortSignal.timeout(10_000),
    });
  }

  return {
    status: () => Promise.resolve(publicStatus()),
    async pair({ origin: rawOrigin, token: rawToken }) {
      const origin = parseOrigin(rawOrigin);
      if (origin === null) throw new PairingError('That is not a valid server address.');
      const token = rawToken.trim();
      if (!TOKEN_PATTERN.test(token))
        throw new PairingError('That does not look like an Aura pairing token.');
      let res: Response;
      try {
        res = await session(origin, token);
      } catch (e) {
        if (e instanceof PairingError) throw e;
        throw new PairingError('Could not reach the server.');
      }
      if (res.status === 401)
        throw new PairingError('The server rejected this token (revoked or invalid).');
      if (!res.ok) throw new PairingError(`Server error (HTTP ${String(res.status)}).`);
      const body: unknown = await res.json().catch(() => null);
      if (!isSessionInfo(body)) throw new PairingError('Unexpected response (not an Aura server).');
      current = { origin, token, deviceId: body.device_id, deviceName: body.device_name };
      revokedOrigin = null;
      return publicStatus();
    },
    async verify() {
      if (!current) return publicStatus();
      try {
        const res = await session(current.origin, current.token);
        if (res.status === 401) {
          revokedOrigin = current.origin;
          current = null; // clear the revoked credential from application state
          return publicStatus();
        }
        if (!res.ok)
          return { ...publicStatus(), error: `Server error (HTTP ${String(res.status)}).` };
        return publicStatus();
      } catch {
        return { ...publicStatus(), error: 'Could not reach the server.' } as PairingStatus;
      }
    },
    unpair() {
      current = null;
      revokedOrigin = null;
      return Promise.resolve(publicStatus());
    },
    getLockActivation: () => Promise.resolve({ enabled: false }),
    setLockActivation: () =>
      Promise.reject(new PairingError('Locked-screen activation exists only on iPhone.')),
    enroll: () =>
      Promise.reject(new PairingError('Enrollment needs the Secure Enclave of an iPhone.')),
  };
}

let browserPairing: AuraPairingPlugin | null = null;

/** The pairing implementation for this platform. */
export function pairing(): AuraPairingPlugin {
  if (nativePairingAvailable()) return NativePairing;
  browserPairing ??= createMemoryPairing();
  return browserPairing;
}

/** Error text from a rejected plugin call (Capacitor rejects with `{ message }`). */
export function errorMessage(e: unknown): string {
  if (e instanceof Error) return e.message;
  if (typeof e === 'object' && e !== null && 'message' in e && typeof e.message === 'string')
    return e.message;
  return 'Pairing failed.';
}
