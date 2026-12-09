import { useEffect, useState } from 'react';
import {
  detailLabel,
  meterValue,
  NativeSession,
  nativeSessionAvailable,
  phaseLabel,
  type SessionState,
} from '../lib/nativeSession';
import { NotYet } from './NotYet';

/** Subscribes to the native session (iOS only). Returns null elsewhere. */
export function useNativeSession(): SessionState | null {
  const [available] = useState(nativeSessionAvailable);
  const [state, setState] = useState<SessionState | null>(null);
  useEffect(() => {
    if (!available) return;
    let cancelled = false;
    const handle = NativeSession.addListener('sessionState', (s) => {
      if (!cancelled) setState(s);
    });
    void NativeSession.getState().then((s) => {
      if (!cancelled) setState(s);
    });
    return () => {
      cancelled = true;
      void handle.then((h) => h.remove());
    };
  }, [available]);
  return available ? (state ?? { phase: 'idle', permission: 'unknown' }) : null;
}

export function NativeConversation({ state, status }: { state: SessionState; status: string }) {
  const [busy, setBusy] = useState(false);
  const active = state.phase === 'active';
  const toggle = async () => {
    setBusy(true);
    try {
      if (active) await NativeSession.stop();
      else await NativeSession.start();
    } finally {
      setBusy(false);
    }
  };
  const detail = detailLabel(state);
  return (
    <section className="conversation">
      <h1 id="screen-title" className="visually-hidden">
        Conversation
      </h1>
      <div className="orb-wrap" aria-hidden="true">
        <div className="orb" data-state={active ? 'listening' : 'standby'} />
      </div>
      <p className="state-label" aria-live="polite" data-testid="session-phase">
        {phaseLabel(state)}
      </p>
      {detail && (
        <p className={active ? 'mic-live small' : 'muted small'} data-testid="session-detail">
          {active && <span className="rec-dot" aria-hidden="true" />}
          {detail}
        </p>
      )}
      {active && (
        <meter
          className="level"
          min={0}
          max={100}
          value={meterValue(state.liveRmsDbfs)}
          aria-label="Microphone level"
        />
      )}
      <p className="muted small" data-testid="server-status">
        {status}
      </p>
      <button
        type="button"
        className="mic-button"
        data-active={active}
        aria-pressed={active}
        disabled={busy || state.phase === 'starting' || state.phase === 'stopping'}
        onClick={() => void toggle()}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3" />
        </svg>
        <span className="visually-hidden">{active ? 'End session' : 'Start talking'}</span>
      </button>
      <NotYet milestone="M1–M3">
        Voice session test only: Aura listens on this device and shows levels, but does not reply
        yet. Nothing is recorded or sent. Sessions end after {state.maxDurationSeconds ?? 120} s.
      </NotYet>
      {state.lastReport && state.phase === 'idle' && (
        <details className="card session-report">
          <summary>Last session report</summary>
          <pre className="report" data-testid="session-report">
            {JSON.stringify(state.lastReport, null, 2)}
          </pre>
        </details>
      )}
    </section>
  );
}
