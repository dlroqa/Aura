import { useCallback, useEffect, useState } from 'react';
import {
  detailLabel,
  type DiagnosticsReport,
  meterValue,
  NativeSession,
  nativeSessionAvailable,
  phaseLabel,
  type SessionState,
  stopIntentSummary,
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
        aria-label={active ? 'End session' : 'Start talking'}
        disabled={busy || state.phase === 'starting' || state.phase === 'stopping'}
        onClick={() => void toggle()}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3" />
        </svg>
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
      <StopDiagnostics />
    </section>
  );
}

/**
 * KI-022 diagnostics: what the "Stop Aura" intent (Siri, Shortcuts, Action button) observed.
 * Shown whether or not a session is active, so a stop request that found no session is visible.
 * Reads the on-device log through the native plugin; reloads when the log changes and when the
 * app returns to the foreground (the intent may have run while Aura was in the background).
 */
function StopDiagnostics() {
  const [report, setReport] = useState<DiagnosticsReport | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const load = useCallback(() => {
    NativeSession.getDiagnostics().then(setReport, (e: unknown) => {
      setStatus(`Could not read diagnostics: ${String(e)}`);
    });
  }, []);
  useEffect(() => {
    load();
    const handle = NativeSession.addListener('diagnosticsChanged', load);
    const onVisible = () => {
      if (document.visibilityState === 'visible') load();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      document.removeEventListener('visibilitychange', onVisible);
      void handle.then((h) => h.remove());
    };
  }, [load]);

  const copy = async () => {
    try {
      const result = await NativeSession.copyDiagnostics();
      setStatus(
        result.copied
          ? `Copied (${String(result.characters)} characters)`
          : 'Copy not confirmed (the pasteboard did not report a change); use the full report below',
      );
    } catch (e) {
      setStatus(`Copy failed: ${String(e)}`);
    }
  };
  const clear = async () => {
    setReport(await NativeSession.clearDiagnostics());
    setStatus('Diagnostics cleared');
  };

  const summary = report ? stopIntentSummary(report) : null;
  return (
    <section className="card diagnostics" aria-labelledby="diagnostics-title">
      <h2 id="diagnostics-title" className="small">
        Stop diagnostics (KI-022)
      </h2>
      <p className="muted small" data-testid="stop-intent-summary">
        {summary ?? 'No stop request recorded yet.'}
      </p>
      {report?.storageError && <p className="small">Storage problem: {report.storageError}</p>}
      <div className="row-form">
        <button type="button" onClick={() => void copy()}>
          Copy diagnostic report
        </button>
        <button type="button" onClick={load}>
          Refresh
        </button>
        <button type="button" onClick={() => void clear()}>
          Clear
        </button>
      </div>
      {status && (
        <p className="muted small" role="status" data-testid="diagnostics-status">
          {status}
        </p>
      )}
      {report && (
        <details>
          <summary>
            Full diagnostic report ({report.stopIntents.length} stop requests,{' '}
            {report.sessions.length} sessions)
          </summary>
          <pre className="report" data-testid="diagnostics-report">
            {JSON.stringify(report, null, 2)}
          </pre>
        </details>
      )}
    </section>
  );
}
