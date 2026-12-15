import { useCallback, useEffect, useId, useReducer, useRef, useState } from 'react';
import type { HealthResult } from '../lib/backend';
import {
  chatReducer,
  type ConversationBridge,
  conversationBridge,
  initialChat,
  messageLabel,
  rejectionCode,
  type TurnEvent,
} from '../lib/conversation';
import { pairing, type PairingStatus } from '../lib/pairing';

export type ChatAvailability =
  | 'checking'
  | 'browser' // no private history in the browser in M1 (D-8)
  | 'off' // the server does not offer text conversation
  | 'not-paired'
  | 'not-enrolled'
  | 'ready';

/** Whether text conversation can be used here, from the server's feature flag and the pairing. */
export function useChatAvailability(health: HealthResult | null): ChatAvailability {
  const native = conversationBridge() !== null;
  const [status, setStatus] = useState<PairingStatus | null>(null);
  useEffect(() => {
    if (!native) return;
    let live = true;
    void pairing()
      .status()
      .then((s) => {
        if (live) setStatus(s);
      });
    return () => {
      live = false;
    };
  }, [native, health]);
  if (health === null) return 'checking';
  if (!health.ok || !health.health.features.text_conversation) return 'off';
  if (!native) return 'browser';
  if (status === null) return 'checking';
  if (status.state !== 'paired') return 'not-paired';
  return status.enrolled ? 'ready' : 'not-enrolled';
}

/** Conversation to open next (set by History), kept in memory only. */
let requestedConversation: string | null = null;
export function requestConversation(id: string | null): void {
  requestedConversation = id;
}

interface ChatProps {
  bridge: ConversationBridge;
}

/** iOS text chat. Content lives in component memory only; the native layer owns every request. */
export function Chat({ bridge }: ChatProps) {
  const id = useId();
  const [state, dispatch] = useReducer(chatReducer, initialChat);
  const [draft, setDraft] = useState('');
  const [loadError, setLoadError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const busy = state.phase === 'sending' || state.phase === 'streaming';

  const open = useCallback(
    async (conversationId: string) => {
      try {
        dispatch({ type: 'loaded', conversation: await bridge.open({ id: conversationId }) });
        setLoadError(null);
      } catch (e) {
        setLoadError(rejectionCode(e));
      }
    },
    [bridge],
  );

  useEffect(() => {
    const wanted = requestedConversation;
    requestedConversation = null;
    if (!wanted) return;
    let live = true;
    bridge.open({ id: wanted }).then(
      (conversation) => {
        if (live) dispatch({ type: 'loaded', conversation });
      },
      (e: unknown) => {
        if (live) setLoadError(rejectionCode(e));
      },
    );
    return () => {
      live = false;
    };
  }, [bridge]);

  useEffect(() => {
    const handle = bridge.addListener('turnEvent', (event: TurnEvent) => {
      dispatch({ type: 'event', event });
    });
    return () => {
      void handle.then((h) => h.remove());
    };
  }, [bridge]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [state.messages.length, state.pending]);

  const send = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    let conversationId = state.conversationId;
    try {
      conversationId ??= (await bridge.create()).id;
    } catch (e) {
      dispatch({ type: 'send', conversationId: '', text: trimmed });
      dispatch({ type: 'sendRejected', code: rejectionCode(e) });
      return;
    }
    dispatch({ type: 'send', conversationId, text: trimmed });
    setDraft('');
    try {
      await bridge.send({ conversationId, text: trimmed });
    } catch (e) {
      dispatch({ type: 'sendRejected', code: rejectionCode(e) });
      setDraft(trimmed); // keep the draft (M1.md §11: invalid_request keeps it)
    }
  };

  const stop = () => {
    if (state.conversationId) void bridge.cancel({ conversationId: state.conversationId });
  };

  const reloadAfterLock = () => {
    if (state.conversationId) void open(state.conversationId);
  };

  return (
    <section className="card chat" aria-labelledby={`${id}-h`} data-testid="chat">
      <div className="chat-head">
        <h2 id={`${id}-h`}>Text conversation</h2>
        <button
          type="button"
          className="secondary"
          disabled={busy}
          onClick={() => {
            dispatch({ type: 'reset' });
            setDraft('');
          }}
        >
          New
        </button>
      </div>
      <div
        className="messages"
        role="log"
        aria-live="polite"
        aria-relevant="additions text"
        aria-label="Messages"
        data-testid="messages"
      >
        {state.messages.length === 0 && !state.pending && (
          <p className="muted small">
            Messages appear here. Replies come from the configured provider.
          </p>
        )}
        {state.messages.map((m) => {
          const label = messageLabel(m);
          return (
            <div key={m.id} className={`msg ${m.role}`} data-status={m.status}>
              <span className="visually-hidden">{m.role === 'user' ? 'You:' : 'Aura:'}</span>
              {m.content && <p>{m.content}</p>}
              {label && <p className="msg-note small">{label}</p>}
            </div>
          );
        })}
        {state.pending && (
          <div className="msg assistant" data-status="streaming" data-testid="pending-reply">
            <span className="visually-hidden">Aura:</span>
            <p>{state.pending}</p>
          </div>
        )}
        <div ref={endRef} />
      </div>
      {state.phase === 'sending' && (
        <p className="muted small" role="status">
          Sending…
        </p>
      )}
      {(state.error ?? loadError) && (
        <div className="chat-error" role="alert" data-testid="chat-error">
          <p>{state.error ? state.error.message : 'The conversation could not be loaded.'}</p>
          {state.phase === 'locked' && (
            <button type="button" className="secondary" onClick={reloadAfterLock}>
              Reload conversation
            </button>
          )}
          {state.error?.retryable && state.lastText && state.phase === 'error' && (
            <button
              type="button"
              className="secondary"
              onClick={() => void send(state.lastText ?? '')}
            >
              Try again
            </button>
          )}
        </div>
      )}
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          void send(draft);
        }}
      >
        <label htmlFor={`${id}-input`} className="visually-hidden">
          Message
        </label>
        <textarea
          id={`${id}-input`}
          rows={2}
          maxLength={8000}
          value={draft}
          placeholder="Message Aura"
          onChange={(e) => {
            setDraft(e.target.value);
          }}
          data-testid="composer"
        />
        {busy ? (
          <button type="button" onClick={stop} data-testid="stop">
            Stop
          </button>
        ) : (
          <button type="submit" disabled={!draft.trim()} data-testid="send">
            Send
          </button>
        )}
      </form>
    </section>
  );
}

/** What to show instead of the chat when it is not available. */
export function ChatUnavailable({ availability }: { availability: ChatAvailability }) {
  const text: Record<Exclude<ChatAvailability, 'ready' | 'off'>, string> = {
    checking: 'Checking text conversation…',
    browser:
      'Text conversations are available in the Aura iPhone app. This browser has no access to conversation history in this version.',
    'not-paired': 'Pair this iPhone with your Aura server in Settings → Security & pairing.',
    'not-enrolled':
      'Enroll this iPhone in Settings → Security & pairing to start text conversations.',
  };
  if (availability === 'ready' || availability === 'off') return null;
  return (
    <p className="notyet" data-testid="chat-unavailable">
      {text[availability]}
    </p>
  );
}
