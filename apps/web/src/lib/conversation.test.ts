import { describe, expect, it } from 'vitest';
import {
  type ChatState,
  chatReducer,
  type ConversationDetail,
  errorText,
  initialChat,
  isRetryable,
  messageLabel,
  rejectionCode,
  type TurnEvent,
} from './conversation';

// M1 acceptance A-7 (client reducer, every transition) and A-3 (client rendering of each error code).
// Synthetic data only.

const conversation: ConversationDetail = {
  id: 'c1',
  title: 'synthetic',
  updated_at: '2026-12-15T00:00:00Z',
  message_count: 2,
  active_turn_id: null,
  messages: [
    { id: 'm1', role: 'user', content: 'hello', status: 'complete', error_code: null },
    { id: 'm2', role: 'assistant', content: 'hi', status: 'complete', error_code: null },
  ],
};

type EventBody = TurnEvent extends infer E
  ? E extends unknown
    ? Omit<E, 'conversationId'>
    : never
  : never;

const ev = (event: EventBody, conversationId = 'c1') =>
  ({ type: 'event', event: { conversationId, ...event } }) as const;

function run(...actions: Parameters<typeof chatReducer>[1][]): ChatState {
  return actions.reduce(chatReducer, initialChat);
}

const loaded = { type: 'loaded', conversation } as const;
const send = { type: 'send', conversationId: 'c1', text: 'next' } as const;

describe('chat reducer', () => {
  it('loads a conversation', () => {
    const s = run(loaded);
    expect(s.conversationId).toBe('c1');
    expect(s.messages.map((m) => m.content)).toEqual(['hello', 'hi']);
    expect(s.phase).toBe('idle');
  });

  it('idle → sending → streaming → completed', () => {
    let s = run(loaded, send);
    expect(s.phase).toBe('sending');
    expect(s.messages.at(-1)).toMatchObject({ role: 'user', content: 'next' });
    s = chatReducer(s, ev({ type: 'turn.started', turnId: 't1' }));
    expect(s.phase).toBe('streaming');
    s = chatReducer(s, ev({ type: 'delta', text: 'Syn' }));
    s = chatReducer(s, ev({ type: 'delta', text: 'thetic' }));
    expect(s.pending).toBe('Synthetic');
    expect(s.messages).toHaveLength(3); // streamed text is shown before completion, not yet stored
    s = chatReducer(s, ev({ type: 'turn.completed', finishReason: 'stop' }));
    expect(s.phase).toBe('idle');
    expect(s.pending).toBe('');
    expect(s.messages.at(-1)).toMatchObject({
      role: 'assistant',
      content: 'Synthetic',
      status: 'complete',
    });
    expect(s.lastText).toBeNull();
  });

  it('a second send while busy is ignored', () => {
    const s = run(loaded, send, { ...send, text: 'again' });
    expect(s.messages.filter((m) => m.role === 'user')).toHaveLength(2);
  });

  it('failure after partial text keeps it, marked incomplete, with a retry', () => {
    const s = run(
      loaded,
      send,
      ev({ type: 'turn.started', turnId: 't1' }),
      ev({ type: 'delta', text: 'part' }),
      ev({
        type: 'turn.failed',
        error: { code: 'provider_unavailable', message: 'server text', retryable: true },
      }),
    );
    expect(s.phase).toBe('error');
    expect(s.messages.at(-1)).toMatchObject({ content: 'part', status: 'partial' });
    expect(s.error).toEqual({
      code: 'provider_unavailable',
      message: errorText('provider_unavailable'),
      retryable: true,
    });
    expect(s.lastText).toBe('next');
  });

  it('failure before any text records a failed reply', () => {
    const s = run(
      loaded,
      send,
      ev({ type: 'turn.failed', error: { code: 'provider_auth', message: '', retryable: false } }),
    );
    expect(s.messages.at(-1)).toMatchObject({
      content: '',
      status: 'failed',
      errorCode: 'provider_auth',
    });
    expect(s.error?.retryable).toBe(false);
  });

  it('cancel by the server or the native layer is marked stopped', () => {
    for (const end of [
      ev({ type: 'turn.failed', error: { code: 'cancelled', message: '', retryable: false } }),
      ev({ type: 'cancelled' }),
    ]) {
      const s = run(loaded, send, ev({ type: 'delta', text: 'a' }), end);
      expect(s.messages.at(-1)).toMatchObject({ content: 'a', status: 'cancelled' });
      const last = s.messages.at(-1);
      if (!last) throw new Error('no message');
      expect(messageLabel(last)).toBe('Stopped');
    }
  });

  it('unlocked → locked mid-reply hides pending text at once', () => {
    let s = run(
      loaded,
      send,
      ev({ type: 'turn.started', turnId: 't1' }),
      ev({ type: 'delta', text: 'secret' }),
    );
    expect(s.pending).toBe('secret');
    s = chatReducer(s, ev({ type: 'locked' }));
    expect(s.phase).toBe('locked');
    expect(s.pending).toBe('');
    expect(JSON.stringify(s.messages)).not.toContain('secret');
    expect(s.error?.code).toBe('locked');
    // Late deltas after the lock are not shown.
    s = chatReducer(s, ev({ type: 'delta', text: 'more secret' }));
    expect(s.pending).toBe('');
  });

  it('stream interruption is reported as retryable', () => {
    const s = run(
      loaded,
      send,
      ev({ type: 'delta', text: 'x' }),
      ev({ type: 'stream.interrupted' }),
    );
    expect(s.error).toMatchObject({ code: 'stream_interrupted', retryable: true });
    expect(s.messages.at(-1)?.status).toBe('partial');
  });

  it('a rejected send removes the optimistic message and keeps the text', () => {
    const s = run(loaded, send, { type: 'sendRejected', code: 'turn_in_progress' });
    expect(s.messages).toHaveLength(2);
    expect(s.lastText).toBe('next');
    expect(s.error?.code).toBe('turn_in_progress');
  });

  it('events of another conversation are ignored', () => {
    const s = run(loaded, send, ev({ type: 'delta', text: 'other' }, 'c2'));
    expect(s.pending).toBe('');
  });

  it('tool summaries do not change the transcript', () => {
    const s = run(loaded, send, ev({ type: 'tool.request', name: 'x' }));
    expect(s.messages).toHaveLength(3);
  });

  it('reset starts a new conversation', () => {
    expect(run(loaded, { type: 'reset' })).toEqual(initialChat);
  });
});

describe('error model rendering (M1.md §11)', () => {
  it('has a specific text for every code', () => {
    const codes = [
      'unauthorized',
      'locked',
      'proof_required',
      'proof_invalid',
      'proof_stale',
      'enrollment_required',
      'invalid_request',
      'turn_in_progress',
      'rate_limited',
      'lease_expired',
      'storage_full',
      'provider_unavailable',
      'provider_timeout',
      'provider_auth',
      'provider_misconfigured',
      'stream_interrupted',
      'presence_cancelled',
    ];
    const generic = errorText('something-unknown');
    for (const code of codes) expect(errorText(code), code).not.toBe(generic);
    expect(errorText('storage_full')).toContain('Nothing was deleted automatically');
  });

  it('marks only transient failures as retryable', () => {
    expect(isRetryable('provider_timeout')).toBe(true);
    expect(isRetryable('provider_auth')).toBe(false);
    expect(isRetryable('invalid_request')).toBe(false);
  });

  it('reads Capacitor rejection codes', () => {
    expect(rejectionCode({ code: 'locked', message: 'x' })).toBe('locked');
    expect(rejectionCode(new Error('x'))).toBe('request_failed');
  });
});
