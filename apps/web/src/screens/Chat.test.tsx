import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeAll, describe, expect, it } from 'vitest';
import type { ConversationBridge, TurnEvent } from '../lib/conversation';
import { Chat } from './Chat';

// Chat screen against a fake native bridge (synthetic events; no network, no native code).
// M1 acceptance A-3/A-4 (client) and A-7 rendering.

beforeAll(() => {
  Element.prototype.scrollIntoView = () => undefined; // not implemented by jsdom
});
afterEach(cleanup);

type Listener = (event: TurnEvent) => void;
type EventBody = TurnEvent extends infer E
  ? E extends unknown
    ? Omit<E, 'conversationId'>
    : never
  : never;

function fakeBridge(options: { sendError?: { code: string; message: string } } = {}) {
  const listeners: Listener[] = [];
  const calls: string[] = [];
  const bridge: ConversationBridge = {
    list: () => Promise.resolve({ conversations: [] }),
    open: () => Promise.reject(new Error('unused')),
    create: () => {
      calls.push('create');
      return Promise.resolve({ id: 'c1', title: '', updated_at: '', message_count: 0 });
    },
    send: ({ text }) => {
      calls.push(`send:${text}`);
      return options.sendError
        ? Promise.reject(
            Object.assign(new Error(options.sendError.message), { code: options.sendError.code }),
          )
        : Promise.resolve({ accepted: true });
    },
    cancel: () => {
      calls.push('cancel');
      return Promise.resolve({ cancelled: true });
    },
    deleteConversation: () => Promise.resolve({ deleted: true }),
    deleteAll: () => Promise.resolve({ deleted: 0 }),
    addListener: (_event: string, listener: Listener) => {
      listeners.push(listener);
      return Promise.resolve({ remove: () => Promise.resolve() });
    },
  };
  const emit = (event: EventBody) => {
    act(() => {
      for (const l of listeners) l({ conversationId: 'c1', ...event });
    });
  };
  return { bridge, emit, calls };
}

async function typeAndSend(text: string) {
  fireEvent.change(screen.getByTestId('composer'), { target: { value: text } });
  await act(async () => {
    fireEvent.click(screen.getByTestId('send'));
    await Promise.resolve();
  });
}

describe('Chat', () => {
  it('shows streamed text before completion, then the stored reply', async () => {
    const { bridge, emit, calls } = fakeBridge();
    render(<Chat bridge={bridge} />);
    await typeAndSend('synthetic hello');
    expect(calls).toEqual(['create', 'send:synthetic hello']);
    expect(screen.getByTestId('stop')).toBeTruthy();
    emit({ type: 'turn.started', turnId: 't1' });
    emit({ type: 'delta', text: 'Streaming ' });
    expect(screen.getByTestId('pending-reply').textContent).toContain('Streaming');
    emit({ type: 'delta', text: 'reply.' });
    emit({ type: 'turn.completed', finishReason: 'stop' });
    expect(screen.queryByTestId('pending-reply')).toBeNull();
    expect(screen.getByTestId('messages').textContent).toContain('Streaming reply.');
    expect(screen.getByTestId('send')).toBeTruthy();
  });

  it('the messages region is announced politely and controls are labelled', () => {
    const { bridge } = fakeBridge();
    render(<Chat bridge={bridge} />);
    const log = screen.getByRole('log');
    expect(log.getAttribute('aria-live')).toBe('polite');
    expect(screen.getByLabelText('Message')).toBeTruthy();
  });

  it('Stop asks the native layer to cancel', async () => {
    const { bridge, emit, calls } = fakeBridge();
    render(<Chat bridge={bridge} />);
    await typeAndSend('x');
    emit({ type: 'turn.started', turnId: 't1' });
    fireEvent.click(screen.getByTestId('stop'));
    expect(calls).toContain('cancel');
  });

  it('a refused send shows the error and keeps the draft', async () => {
    const { bridge } = fakeBridge({
      sendError: { code: 'invalid_request', message: 'native text' },
    });
    render(<Chat bridge={bridge} />);
    await typeAndSend('keep me');
    await act(async () => {
      await Promise.resolve();
    });
    expect(screen.getByTestId('chat-error').textContent).toContain('could not be sent');
    expect(screen.getByTestId<HTMLTextAreaElement>('composer').value).toBe('keep me');
  });

  it('locking mid-reply hides the pending text and offers a reload', async () => {
    const { bridge, emit } = fakeBridge();
    render(<Chat bridge={bridge} />);
    await typeAndSend('x');
    emit({ type: 'turn.started', turnId: 't1' });
    emit({ type: 'delta', text: 'synthetic private text' });
    emit({ type: 'locked' });
    expect(document.body.textContent).not.toContain('synthetic private text');
    expect(screen.getByTestId('chat-error').textContent).toContain('Unlock to continue');
    expect(screen.getByRole('button', { name: 'Reload conversation' })).toBeTruthy();
  });

  it('a retryable failure offers Try again', async () => {
    const { bridge, emit } = fakeBridge();
    render(<Chat bridge={bridge} />);
    await typeAndSend('x');
    emit({ type: 'delta', text: 'part' });
    emit({
      type: 'turn.failed',
      error: { code: 'provider_timeout', message: '', retryable: true },
    });
    expect(screen.getByRole('button', { name: 'Try again' })).toBeTruthy();
    expect(screen.getByTestId('messages').textContent).toContain('Incomplete reply');
  });

  it('keeps conversation content out of web storage', async () => {
    localStorage.clear();
    sessionStorage.clear();
    const { bridge, emit } = fakeBridge();
    render(<Chat bridge={bridge} />);
    await typeAndSend('synthetic secret message');
    emit({ type: 'delta', text: 'synthetic secret reply' });
    emit({ type: 'turn.completed', finishReason: 'stop' });
    const dump = (s: Storage) =>
      Array.from({ length: s.length }, (_, i) => {
        const key = s.key(i) ?? '';
        return `${key}=${s.getItem(key) ?? ''}`;
      }).join(';');
    const stored = dump(localStorage) + dump(sessionStorage);
    expect(stored).not.toContain('synthetic secret');
    expect(document.cookie).toBe('');
  });
});
