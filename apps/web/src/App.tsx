import { Capacitor } from '@capacitor/core';
import { useEffect, useState } from 'react';
import { checkHealth, loadBackendUrl, type HealthResult } from './lib/backend';
import { hashFor, screenFromHash, SCREENS, type Screen } from './lib/routes';
import {
  loadThemePreference,
  resolveTheme,
  saveThemePreference,
  type ThemePreference,
} from './lib/theme';
import { Conversation } from './screens/Conversation';
import { History } from './screens/History';
import { Memory } from './screens/Memory';
import { Settings } from './screens/Settings';

const LABELS: Record<Screen, string> = {
  conversation: 'Talk',
  history: 'History',
  memory: 'Memory',
  settings: 'Settings',
};

const ICONS: Record<Screen, string> = {
  conversation: 'M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3',
  history: 'M12 7v5l3 2M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5',
  memory: 'M9 3h6l1 3h3v13H5V6h3zM9 11h6M9 15h4',
  settings:
    'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.8 1.2V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-2.8-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 3 14H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.2-2.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 10 3V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 2.8 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0 1.2 2.8H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
};

function useSystemDark(): boolean {
  const query = '(prefers-color-scheme: dark)';
  const [dark, setDark] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const mq = window.matchMedia(query);
    const on = (e: MediaQueryListEvent) => {
      setDark(e.matches);
    };
    mq.addEventListener('change', on);
    return () => {
      mq.removeEventListener('change', on);
    };
  }, []);
  return dark;
}

export function App() {
  const [screen, setScreen] = useState<Screen>(() => screenFromHash(location.hash));
  const [themePref, setThemePref] = useState<ThemePreference>(() => loadThemePreference());
  const systemDark = useSystemDark();
  const theme = resolveTheme(themePref, systemDark);
  const [backendUrl, setBackendUrl] = useState(() => loadBackendUrl());
  const [check, setCheck] = useState(0);
  const [health, setHealth] = useState<{ key: string; result: HealthResult } | null>(null);
  const healthKey = `${backendUrl}#${String(check)}`;
  const currentHealth = health?.key === healthKey ? health.result : null; // null while checking

  useEffect(() => {
    const on = () => {
      setScreen(screenFromHash(location.hash));
    };
    window.addEventListener('hashchange', on);
    return () => {
      window.removeEventListener('hashchange', on);
    };
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
  }, [theme]);

  useEffect(() => {
    let live = true;
    void checkHealth(backendUrl, fetch, 5000, Capacitor.isNativePlatform()).then((result) => {
      if (live) setHealth({ key: healthKey, result });
    });
    return () => {
      live = false;
    };
  }, [backendUrl, healthKey]);

  const changeTheme = (pref: ThemePreference) => {
    saveThemePreference(pref);
    setThemePref(pref);
  };

  return (
    <div className="app">
      <main className="screen" id="main" aria-labelledby="screen-title">
        {screen === 'conversation' && <Conversation health={currentHealth} />}
        {screen === 'history' && <History health={currentHealth} />}
        {screen === 'memory' && <Memory />}
        {screen === 'settings' && (
          <Settings
            themePref={themePref}
            onThemeChange={changeTheme}
            backendUrl={backendUrl}
            onBackendUrlChange={setBackendUrl}
            health={currentHealth}
            onRecheck={() => {
              setCheck((c) => c + 1);
            }}
          />
        )}
      </main>
      <nav className="tabbar" aria-label="Primary">
        {SCREENS.map((s) => (
          <a
            key={s}
            href={hashFor(s)}
            className="tab"
            aria-current={s === screen ? 'page' : undefined}
            data-testid={`nav-${s}`}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" className="tab-icon">
              <path d={ICONS[s]} />
            </svg>
            <span>{LABELS[s]}</span>
          </a>
        ))}
      </nav>
    </div>
  );
}
