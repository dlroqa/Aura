import { useId, useState } from 'react';
import { normalizeBackendUrl, saveBackendUrl, type HealthResult } from '../lib/backend';
import { runMicProbe, type ProbeReport } from '../lib/micProbe';
import type { ThemePreference } from '../lib/theme';
import { NotYet } from './NotYet';
import { Pairing } from './Pairing';

interface Props {
  themePref: ThemePreference;
  onThemeChange: (p: ThemePreference) => void;
  backendUrl: string;
  onBackendUrlChange: (url: string) => void;
  health: HealthResult | null;
  onRecheck: () => void;
}

export function Settings(props: Props) {
  return (
    <section className="page">
      <h1 id="screen-title">Settings</h1>
      <Appearance {...props} />
      <Server {...props} />
      <Pairing
        onPaired={(origin) => {
          saveBackendUrl(origin);
          props.onBackendUrlChange(origin);
        }}
      />
      <MicProbe />
      <section className="card" aria-labelledby="inference-h">
        <h2 id="inference-h">Inference, voice &amp; personality</h2>
        <NotYet milestone="M1–M3">Provider, model, voice and personality settings.</NotYet>
      </section>
      <section className="card" aria-labelledby="wake-h">
        <h2 id="wake-h">Wake word</h2>
        <NotYet milestone="M5">Local wake-word activation.</NotYet>
      </section>
      <section className="card" aria-labelledby="about-h">
        <h2 id="about-h">About</h2>
        <dl className="kv">
          <dt>Version</dt>
          <dd data-testid="app-version">{__AURA_VERSION__}</dd>
          <dt>Build</dt>
          <dd>
            <code>{__AURA_COMMIT__}</code>
          </dd>
        </dl>
      </section>
    </section>
  );
}

function Appearance({ themePref, onThemeChange }: Props) {
  const opts: ThemePreference[] = ['system', 'light', 'dark'];
  return (
    <fieldset className="card">
      <legend>
        <h2>Appearance</h2>
      </legend>
      <div className="segmented" role="radiogroup" aria-label="Theme">
        {opts.map((o) => (
          <label key={o} className="segment">
            <input
              type="radio"
              name="theme"
              value={o}
              checked={themePref === o}
              onChange={() => {
                onThemeChange(o);
              }}
            />
            <span>{o.charAt(0).toUpperCase() + o.slice(1)}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function Server({ backendUrl, onBackendUrlChange, health, onRecheck }: Props) {
  const id = useId();
  const [draft, setDraft] = useState(backendUrl);
  const [error, setError] = useState<string | null>(null);
  const save = (e: React.SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    const url = normalizeBackendUrl(draft);
    if (url === null) {
      setError('Enter an http:// or https:// address without credentials or query.');
      return;
    }
    setError(null);
    setDraft(url);
    saveBackendUrl(url);
    if (url === backendUrl) onRecheck();
    else onBackendUrlChange(url);
  };
  return (
    <section className="card" aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`}>Server</h2>
      <form onSubmit={save} className="row-form">
        <label htmlFor={`${id}-url`}>Aura server address</label>
        <input
          id={`${id}-url`}
          type="url"
          inputMode="url"
          autoComplete="off"
          placeholder="Same origin (leave empty)"
          value={draft}
          onChange={(e) => {
            setDraft(e.target.value);
          }}
          aria-invalid={error !== null}
          aria-describedby={`${id}-status`}
        />
        <button type="submit">Save &amp; test</button>
      </form>
      <p id={`${id}-status`} className="status" role="status" data-testid="health-status">
        {error ??
          (health === null
            ? 'Checking…'
            : health.ok
              ? `Connected · server ${health.health.version} · ${String(health.latencyMs)} ms`
              : `Not connected · ${health.error}`)}
      </p>
    </section>
  );
}

function MicProbe() {
  const [running, setRunning] = useState(false);
  const [report, setReport] = useState<ProbeReport | null>(null);
  const run = async () => {
    setRunning(true);
    setReport(null);
    try {
      setReport(await runMicProbe(1000));
    } finally {
      setRunning(false);
    }
  };
  return (
    <section className="card" aria-labelledby="probe-h">
      <h2 id="probe-h">Microphone feasibility probe</h2>
      <p className="muted small">
        Records about one second locally to check capture works. Nothing is sent or saved.
      </p>
      <button type="button" onClick={() => void run()} disabled={running}>
        {running ? 'Listening…' : 'Run probe'}
      </button>
      {report && (
        <pre className="report" data-testid="probe-report">
          {JSON.stringify(report, null, 2)}
        </pre>
      )}
    </section>
  );
}
