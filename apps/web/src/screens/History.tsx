import { useCallback, useEffect, useId, useState } from 'react';
import type { HealthResult } from '../lib/backend';
import {
  type ConversationBridge,
  conversationBridge,
  type ConversationSummary,
  errorText,
  rejectionCode,
} from '../lib/conversation';
import { hashFor } from '../lib/routes';
import { ChatUnavailable, requestConversation, useChatAvailability } from './Chat';
import { NotYet } from './NotYet';

export function History({ health = null }: { health?: HealthResult | null }) {
  const availability = useChatAvailability(health);
  const bridge = conversationBridge();
  if (availability === 'ready' && bridge) return <HistoryList bridge={bridge} />;
  return (
    <section className="page">
      <h1 id="screen-title">History</h1>
      <div className="empty">
        {availability === 'off' || availability === 'checking' ? (
          <>
            <p>No conversations yet.</p>
            <NotYet milestone="M1">
              Conversation history is stored once text conversation exists.
            </NotYet>
          </>
        ) : (
          <ChatUnavailable availability={availability} />
        )}
      </div>
    </section>
  );
}

/** Kept on the server until deleted (D-4). Deleting removes it from Aura's database; earlier backups
 * of the server's disk may still contain it (ADR-0013 §5). */
export function HistoryList({ bridge }: { bridge: ConversationBridge }) {
  const id = useId();
  const [items, setItems] = useState<ConversationSummary[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setItems((await bridge.list()).conversations);
    } catch (e) {
      setMessage(errorText(rejectionCode(e)));
    }
  }, [bridge]);

  useEffect(() => {
    let live = true;
    bridge.list().then(
      (r) => {
        if (live) setItems(r.conversations);
      },
      (e: unknown) => {
        if (live) setMessage(errorText(rejectionCode(e)));
      },
    );
    return () => {
      live = false;
    };
  }, [bridge]);

  const remove = async (item: ConversationSummary) => {
    if (!window.confirm(`Delete “${item.title || 'Untitled'}”? This cannot be undone.`)) return;
    setBusy(true);
    setMessage(null);
    try {
      await bridge.deleteConversation({ id: item.id });
      setMessage('Conversation deleted.');
      await load();
    } catch (e) {
      setMessage(errorText(rejectionCode(e)));
    } finally {
      setBusy(false);
    }
  };

  const removeAll = async () => {
    if (
      !window.confirm('Delete all conversations? You will be asked for Face ID or your passcode.')
    )
      return;
    setBusy(true);
    setMessage(null);
    try {
      const { deleted } = await bridge.deleteAll();
      setMessage(`Deleted ${String(deleted)} conversation${deleted === 1 ? '' : 's'}.`);
      await load();
    } catch (e) {
      setMessage(errorText(rejectionCode(e)));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="page" aria-labelledby={`${id}-h`}>
      <h1 id={`${id}-h`}>History</h1>
      {message && (
        <p className="status" role="status" data-testid="history-message">
          {message}
        </p>
      )}
      {items === null ? (
        <p className="muted">Loading…</p>
      ) : items.length === 0 ? (
        <div className="empty">
          <p>No conversations yet.</p>
        </div>
      ) : (
        <ul className="history-list" data-testid="history-list">
          {items.map((item) => (
            <li key={item.id} className="card history-item">
              <a
                href={hashFor('conversation')}
                onClick={() => {
                  requestConversation(item.id);
                }}
              >
                <span className="history-title">{item.title || 'Untitled'}</span>
                <span className="muted small">
                  {new Date(item.updated_at).toLocaleString()} · {String(item.message_count)}{' '}
                  messages
                </span>
              </a>
              <button
                type="button"
                className="secondary"
                disabled={busy}
                aria-label={`Delete ${item.title || 'Untitled'}`}
                onClick={() => void remove(item)}
              >
                Delete
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="button-row">
        <button
          type="button"
          className="danger"
          disabled={busy || !items?.length}
          onClick={() => void removeAll()}
          data-testid="delete-all"
        >
          Delete all
        </button>
      </div>
      <p className="muted small">
        Deleting removes conversations from Aura’s database. Copies in earlier backups of the
        server’s disk are not removed by Aura.
      </p>
    </section>
  );
}
