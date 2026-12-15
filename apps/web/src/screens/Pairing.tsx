import { useEffect, useId, useState } from 'react';
import { errorMessage, nativePairingAvailable, pairing, type PairingStatus } from '../lib/pairing';

interface Props {
  /** Called with the paired server origin (not a secret) so health checks use it. */
  onPaired: (origin: string) => void;
}

/** Settings → Security: pairing with an Aura server and lock-screen activation (gate G-1…G-3, G-7). */
export function Pairing({ onPaired }: Props) {
  const id = useId();
  const native = nativePairingAvailable();
  const [status, setStatus] = useState<PairingStatus | null>(null);
  const [origin, setOrigin] = useState('');
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    void pairing()
      .status()
      .then((s) => {
        if (live) setStatus(s);
      });
    return () => {
      live = false;
    };
  }, []);

  const run = async (action: () => Promise<PairingStatus>, ok?: (s: PairingStatus) => string) => {
    setBusy(true);
    setMessage(null);
    try {
      const s = await action();
      setStatus(s);
      setMessage(ok ? ok(s) : 'error' in s && s.error ? s.error : null);
      return s;
    } catch (e) {
      setMessage(errorMessage(e));
      return null;
    } finally {
      setBusy(false);
    }
  };

  const pair = async (e: React.SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    const entered = token;
    setToken(''); // the token leaves UI state immediately, success or not
    const s = await run(() => pairing().pair({ origin, token: entered }));
    if (s?.state === 'paired') {
      setOrigin('');
      onPaired(s.origin);
    }
  };

  return (
    <section className="card" aria-labelledby={`${id}-h`} data-testid="pairing">
      <h2 id={`${id}-h`}>Security &amp; pairing</h2>
      <p className="status" role="status" data-testid="pairing-status">
        {describe(status)}
      </p>
      {status?.state === 'paired' ? (
        <>
          <p className="muted small">
            This device's credential is bound to this server. To use another server, unpair and pair
            again.
          </p>
          {native && (
            <Enrollment
              status={status}
              busy={busy}
              onEnroll={() => void run(() => pairing().enroll())}
            />
          )}
          <div className="button-row">
            <button
              type="button"
              disabled={busy}
              onClick={() => void run(() => pairing().verify())}
            >
              Check connection
            </button>
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() =>
                void run(
                  () => pairing().unpair(),
                  () =>
                    `Unpaired on this ${native ? 'iPhone' : 'browser'}. The token is still valid on the server until you revoke it there.`,
                )
              }
            >
              Unpair this {native ? 'iPhone' : 'browser'}
            </button>
          </div>
          <p className="muted small">
            Server-side revocation: on the server run{' '}
            <code>python -m aura_server.tokens revoke {status.deviceId}</code>.
          </p>
        </>
      ) : (
        <form
          onSubmit={(e) => void pair(e)}
          className="row-form stack"
          aria-describedby={`${id}-help`}
        >
          <label htmlFor={`${id}-origin`}>Server address</label>
          <input
            id={`${id}-origin`}
            type="url"
            inputMode="url"
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            placeholder="https://aura.example.ts.net"
            required
            value={origin}
            onChange={(e) => {
              setOrigin(e.target.value);
            }}
          />
          <label htmlFor={`${id}-token`}>Pairing token</label>
          <input
            id={`${id}-token`}
            className="secret"
            type="text"
            autoComplete="off"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            required
            value={token}
            onChange={(e) => {
              setToken(e.target.value);
            }}
            data-testid="pairing-token"
          />
          <button type="submit" disabled={busy}>
            {busy ? 'Pairing…' : 'Pair'}
          </button>
        </form>
      )}
      {message && (
        <p className="status" role="alert" data-testid="pairing-message">
          {message}
        </p>
      )}
      <p id={`${id}-help`} className="muted small">
        {native
          ? 'Create a token on the server with python -m aura_server.tokens issue "iPhone". It is stored only in this iPhone’s Keychain.'
          : 'This browser keeps the pairing only until the page is reloaded; nothing is saved.'}
      </p>
      {native && <LockActivation />}
    </section>
  );
}

/** ADR-0014 §2: Secure Enclave proof keys, enrolled with a single-use code typed into a native prompt. */
function Enrollment({
  status,
  busy,
  onEnroll,
}: {
  status: Extract<PairingStatus, { state: 'paired' }>;
  busy: boolean;
  onEnroll: () => void;
}) {
  if (status.enrolled)
    return (
      <p className="muted small" data-testid="enrollment">
        Enrolled. Key fingerprint <code>{status.keyId}</code> — it should match{' '}
        <code>python -m aura_server.tokens list</code> on the server.
      </p>
    );
  return (
    <div data-testid="enrollment">
      <p className="muted small">
        Not enrolled: conversations need this iPhone’s security keys. On the server run{' '}
        <code>python -m aura_server.tokens enroll {status.deviceId}</code>, then enter the code
        here.
      </p>
      <button type="button" disabled={busy} onClick={onEnroll}>
        Enroll this iPhone
      </button>
    </div>
  );
}

function describe(status: PairingStatus | null): string {
  if (status === null) return 'Checking…';
  switch (status.state) {
    case 'unpaired':
      return 'Not paired';
    case 'paired':
      return `Paired with ${status.origin} as “${status.deviceName}”`;
    case 'revoked':
      return `The server no longer accepts this device (revoked). Pair again to continue.`;
    case 'unavailable':
      return status.error;
  }
}

function LockActivation() {
  const id = useId();
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    void pairing()
      .getLockActivation()
      .then((r) => {
        setEnabled(r.enabled);
      });
  }, []);
  const change = async (next: boolean) => {
    setError(null);
    try {
      setEnabled((await pairing().setLockActivation({ enabled: next })).enabled);
    } catch (e) {
      setError(errorMessage(e));
    }
  };
  return (
    <div className="toggle-row">
      <input
        id={`${id}-lock`}
        type="checkbox"
        checked={enabled ?? false}
        disabled={enabled === null}
        onChange={(e) => void change(e.target.checked)}
        aria-describedby={`${id}-lock-help`}
      />
      <label htmlFor={`${id}-lock`}>Voice activation while locked</label>
      <p id={`${id}-lock-help`} className="muted small">
        Lets “start a lock screen check with Aura” open the microphone without unlocking. Off by
        default. Private history, memories and settings always need an unlocked iPhone; stopping
        always works.
      </p>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
