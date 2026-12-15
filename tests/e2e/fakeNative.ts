import type { Page } from '@playwright/test';

/**
 * TEST-ONLY stand-in for the **native side** of Capacitor's iOS bridge (Capacitor 9.1.1 core:
 * `getPlatformId` reads `window.webkit.messageHandlers.bridge`; native plugins are declared in
 * `Capacitor.PluginHeaders` and called through `Capacitor.nativePromise` / `nativeCallback`, which the
 * real iOS shell injects). The bundled web app and the real `@capacitor/core` run unchanged in a real
 * browser engine; only the Swift plugins are replaced by this script. Nothing here exists in the app
 * or in any build: it is injected by Playwright with `addInitScript` before the page loads.
 *
 * It is not evidence of native behaviour (Keychain, proofs, streaming, Secure Enclave): those are
 * covered by XCTest/XCUITest. It exercises what the shared UI does with native data in Chromium,
 * WebKit and Firefox: rendering, error rows and what the page could persist.
 */
export interface FakeNative {
  /** Calls the page made to the fake native plugins, in order. */
  calls(): Promise<{ plugin: string; method: string; options: unknown }[]>;
  /** The next call of `plugin.method` rejects with this Capacitor-style `{ code, message }`. */
  rejectNext(plugin: string, method: string, code: string): Promise<void>;
  /** Delivers a `turnEvent` for the current conversation, as the native SSE client forwards it. */
  emitTurn(event: Record<string, unknown>): Promise<void>;
}

export async function installFakeNative(page: Page): Promise<FakeNative> {
  await page.addInitScript(() => {
    interface Listener {
      plugin: string;
      event: string;
      callback: (data: unknown) => void;
    }
    const listeners = new Map<string, Listener>();
    const calls: { plugin: string; method: string; options: unknown }[] = [];
    const rejections = new Map<string, string>();
    let next = 1;
    let conversationId: string | null = null;

    const methods: Record<string, string[]> = {
      AuraPairing: [
        'status',
        'pair',
        'verify',
        'unpair',
        'getLockActivation',
        'setLockActivation',
        'enroll',
      ],
      AuraSession: [
        'getState',
        'start',
        'stop',
        'probe',
        'getDiagnostics',
        'copyDiagnostics',
        'clearDiagnostics',
      ],
      AuraConversation: [
        'list',
        'open',
        'create',
        'send',
        'cancel',
        'deleteConversation',
        'deleteAll',
      ],
    };
    const paired = {
      state: 'paired',
      origin: 'https://aura.example.ts.net',
      deviceId: 'synthetic-device',
      deviceName: 'Synthetic test iPhone',
      enrolled: true,
      keyId: '00000000000000000000000000000000',
    };
    const idle = { phase: 'idle', permission: 'granted' };
    const replies: Record<string, (options: Record<string, unknown>) => unknown> = {
      'AuraPairing.status': () => paired,
      'AuraPairing.verify': () => paired,
      'AuraPairing.getLockActivation': () => ({ enabled: false }),
      'AuraSession.getState': () => idle,
      'AuraSession.getDiagnostics': () => ({
        kind: 'aura-ki022-diagnostics',
        schema: 1,
        generatedAt: '2026-12-15T00:00:00Z',
        app: { version: '0.0.1', build: '0', bundleId: 'synthetic', iosVersion: '0' },
        currentProcess: {
          processId: 1,
          controllerInstanceId: 'synthetic',
          secondsSinceProcessStart: 1,
          applicationState: 'active',
          protectedDataAvailable: true,
        },
        session: idle,
        stopIntents: [],
        sessions: [],
      }),
      'AuraConversation.list': () => ({ conversations: [] }),
      'AuraConversation.create': () => {
        conversationId = `synthetic-conversation-${String(next++)}`;
        return {
          id: conversationId,
          title: '',
          updated_at: '2026-12-15T00:00:00Z',
          message_count: 0,
        };
      },
      'AuraConversation.open': (o) => ({
        id: o.id,
        title: '',
        updated_at: '2026-12-15T00:00:00Z',
        message_count: 0,
        messages: [],
        active_turn_id: null,
      }),
      'AuraConversation.send': () => ({ accepted: true }),
      'AuraConversation.cancel': () => ({ cancelled: true }),
    };

    const w = window as unknown as Record<string, unknown>;
    w.webkit = { messageHandlers: { bridge: { postMessage: () => undefined } } };
    w.Capacitor = {
      PluginHeaders: Object.entries(methods).map(([name, list]) => ({
        name,
        methods: [
          ...list.map((m) => ({ name: m, rtype: 'promise' })),
          { name: 'addListener', rtype: 'callback' },
          { name: 'removeListener', rtype: 'promise' },
        ],
      })),
      nativePromise: (plugin: string, method: string, options: Record<string, unknown> = {}) => {
        calls.push({ plugin, method, options });
        if (method === 'removeListener') {
          listeners.delete(String(options.callbackId));
          return Promise.resolve();
        }
        const key = `${plugin}.${method}`;
        const code = rejections.get(key);
        if (code !== undefined) {
          rejections.delete(key);
          return Promise.reject(Object.assign(new Error(`synthetic ${code}`), { code }));
        }
        const reply = replies[key];
        return Promise.resolve(reply ? reply(options) : {});
      },
      nativeCallback: (
        plugin: string,
        method: string,
        options: Record<string, unknown>,
        callback: (data: unknown) => void,
      ) => {
        calls.push({ plugin, method, options });
        const id = `listener-${String(next++)}`;
        listeners.set(id, { plugin, event: String(options.eventName), callback });
        return id;
      },
    };
    w.__auraFakeNative = {
      calls: () => calls,
      rejectNext: (plugin: string, method: string, code: string) =>
        rejections.set(`${plugin}.${method}`, code),
      emitTurn: (event: Record<string, unknown>) => {
        for (const l of listeners.values())
          if (l.plugin === 'AuraConversation' && l.event === 'turnEvent')
            l.callback({ conversationId, ...event });
      },
    };
    // The iOS app keeps its server address (configuration, not a secret) in localStorage.
    localStorage.setItem('aura.backendUrl', location.origin);
  });

  interface Fake {
    calls: () => { plugin: string; method: string; options: unknown }[];
    rejectNext: (plugin: string, method: string, code: string) => void;
    emitTurn: (event: Record<string, unknown>) => void;
  }
  return {
    calls: () =>
      page.evaluate(() =>
        (window as unknown as { __auraFakeNative: Fake }).__auraFakeNative.calls(),
      ),
    rejectNext: (plugin, method, code) =>
      page.evaluate(
        ([p, m, c]) => {
          (window as unknown as { __auraFakeNative: Fake }).__auraFakeNative.rejectNext(p, m, c);
        },
        [plugin, method, code] as const,
      ),
    emitTurn: (event) =>
      page.evaluate((e) => {
        (window as unknown as { __auraFakeNative: Fake }).__auraFakeNative.emitTurn(e);
      }, event),
  };
}
