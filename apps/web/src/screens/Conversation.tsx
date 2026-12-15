import type { HealthResult } from '../lib/backend';
import { conversationBridge } from '../lib/conversation';
import { Chat, ChatUnavailable, useChatAvailability } from './Chat';
import { NativeConversation, useNativeSession } from './NativeConversation';
import { NotYet } from './NotYet';

export function Conversation({ health }: { health: HealthResult | null }) {
  const status =
    health === null ? 'Checking server…' : health.ok ? 'Server connected' : 'Server unreachable';
  // iOS shell: the microphone button drives the native session (same lifecycle as Siri).
  const native = useNativeSession();
  const availability = useChatAvailability(health);
  const bridge = conversationBridge();
  // M1A text chat (iOS) sits above the accepted M0.1 voice diagnostic, which is unchanged.
  const chat =
    availability === 'ready' && bridge ? (
      <Chat bridge={bridge} />
    ) : (
      <ChatUnavailable availability={availability} />
    );
  if (native)
    return (
      <>
        {availability !== 'off' && availability !== 'checking' && chat}
        <NativeConversation state={native} status={status} />
      </>
    );
  if (availability === 'browser')
    return (
      <section className="page">
        <h1 id="screen-title">Conversation</h1>
        {chat}
      </section>
    );
  return (
    <section className="conversation">
      <h1 id="screen-title" className="visually-hidden">
        Conversation
      </h1>
      <div className="orb-wrap" aria-hidden="true">
        <div className="orb" data-state="standby" />
      </div>
      <p className="state-label" aria-live="polite">
        Standby
      </p>
      <p className="muted small" data-testid="server-status">
        {status}
      </p>
      <button type="button" className="mic-button" disabled aria-describedby="mic-note">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3" />
        </svg>
        <span className="visually-hidden">Start talking</span>
      </button>
      <div id="mic-note">
        <NotYet milestone="M1–M3">
          Conversation is not implemented in this build. Text chat arrives in M1, voice in M2,
          full-duplex in M3.
        </NotYet>
      </div>
    </section>
  );
}
