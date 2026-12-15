/**
 * Text conversation in the shared UI (M1A; ADR-0012, ADR-0014, ADR-0015).
 *
 * iOS: the native `AuraConversation` plugin makes every request (signed with the device's Secure
 * Enclave keys) and streams parsed events to this layer as **display data**. The WebView never sees a
 * token, a proof or raw HTTP, keeps conversation content in memory only, and cannot approve tool
 * confirmations (those are native prompts).
 *
 * Browser / PWA: no access to private history in M1 (owner decision D-8): the UI explains that text
 * conversations are available in the iPhone app.
 */
import { Capacitor, registerPlugin, type PluginListenerHandle } from '@capacitor/core';

export type MessageStatus = 'complete' | 'partial' | 'cancelled' | 'failed';

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  status: MessageStatus;
  errorCode?: string | null;
}

export interface ConversationSummary {
  id: string;
  title: string;
  updated_at: string;
  message_count: number;
}

export interface ConversationDetail extends ConversationSummary {
  messages: {
    id: string;
    role: 'user' | 'assistant';
    content: string;
    status: MessageStatus;
    error_code: string | null;
  }[];
  active_turn_id: string | null;
}

export interface TurnError {
  code: string;
  message: string;
  retryable: boolean;
}

/** Events forwarded by the native layer (display data only). */
export type TurnEvent = { conversationId: string } & (
  | { type: 'turn.started'; turnId: string }
  | { type: 'delta'; text: string }
  | { type: 'turn.completed'; finishReason: string }
  | { type: 'turn.failed'; error: TurnError }
  | {
      type: 'tool.request' | 'tool.started' | 'tool.result' | 'confirmation.required';
      name: string;
    }
  | { type: 'locked' | 'cancelled' | 'stream.interrupted' }
);

export interface ConversationBridge {
  list(): Promise<{ conversations: ConversationSummary[] }>;
  open(options: { id: string }): Promise<ConversationDetail>;
  create(): Promise<ConversationSummary>;
  send(options: { conversationId: string; text: string }): Promise<{ accepted: boolean }>;
  cancel(options: { conversationId: string }): Promise<{ cancelled: boolean }>;
  deleteConversation(options: { id: string }): Promise<{ deleted: boolean }>;
  deleteAll(): Promise<{ deleted: number }>;
  addListener(
    event: 'turnEvent',
    listener: (event: TurnEvent) => void,
  ): Promise<PluginListenerHandle>;
  addListener(event: 'revoked', listener: () => void): Promise<PluginListenerHandle>;
}

const NativeConversation = registerPlugin<ConversationBridge>('AuraConversation');

/** The native bridge on iOS, otherwise null (browsers have no access to history in M1). */
export function conversationBridge(): ConversationBridge | null {
  return Capacitor.getPlatform() === 'ios' && Capacitor.isPluginAvailable('AuraConversation')
    ? NativeConversation
    : null;
}

/** Client texts for the M1 error model (`milestones/M1.md` §11). */
export function errorText(code: string): string {
  switch (code) {
    case 'unauthorized':
      return 'This iPhone is no longer paired. Pair again in Settings.';
    case 'locked':
    case 'proof_required':
    case 'proof_invalid':
    case 'proof_stale':
      return 'Unlock to continue.';
    case 'enrollment_required':
      return 'Enroll this iPhone in Settings → Security & pairing to start conversations.';
    case 'invalid_request':
      return 'The message could not be sent. Check it and try again.';
    case 'turn_in_progress':
      return 'A reply is still in progress.';
    case 'rate_limited':
      return 'Too many messages. Try again in a moment.';
    case 'lease_expired':
      return 'The reply stopped because the connection to this iPhone lapsed. Try again.';
    case 'cancelled':
      return 'Reply stopped.';
    case 'storage_full':
      return 'Storage is full. Delete conversations in History to continue. Nothing was deleted automatically.';
    case 'provider_unavailable':
    case 'provider_timeout':
    case 'turn_deadline':
      return 'The reply could not be completed. Try again.';
    case 'provider_auth':
    case 'provider_misconfigured':
      return 'The server’s model provider is not set up correctly.';
    case 'stream_interrupted':
    case 'network':
      return 'The connection was interrupted. Try again.';
    case 'presence_cancelled':
      return 'Not confirmed. Nothing was deleted.';
    default:
      return 'Something went wrong. Try again.';
  }
}

const RETRYABLE = new Set([
  'proof_stale',
  'rate_limited',
  'lease_expired',
  'provider_unavailable',
  'provider_timeout',
  'turn_deadline',
  'stream_interrupted',
  'network',
]);

export function isRetryable(code: string): boolean {
  return RETRYABLE.has(code);
}

// --- client turn state (M1 acceptance A-7) --------------------------------------------------------

export type Phase = 'idle' | 'sending' | 'streaming' | 'locked' | 'error';

export interface ChatState {
  conversationId: string | null;
  messages: ChatMessage[];
  phase: Phase;
  /** Reply text of the turn in progress; never stored anywhere but this in-memory state. */
  pending: string;
  error: { code: string; message: string; retryable: boolean } | null;
  /** The last text sent, so a retry or a rejected send does not lose it. */
  lastText: string | null;
}

export const initialChat: ChatState = {
  conversationId: null,
  messages: [],
  phase: 'idle',
  pending: '',
  error: null,
  lastText: null,
};

export type ChatAction =
  | { type: 'loaded'; conversation: ConversationDetail }
  | { type: 'reset' }
  | { type: 'send'; conversationId: string; text: string }
  | { type: 'sendRejected'; code: string }
  | { type: 'event'; event: TurnEvent };

let localIds = 0;
function localId(): string {
  localIds += 1;
  return `local-${String(localIds)}`;
}

function failure(code: string) {
  return { code, message: errorText(code), retryable: isRetryable(code) };
}

function endTurn(state: ChatState, status: MessageStatus, code: string | null): ChatState {
  const messages = [...state.messages];
  if (state.pending || status !== 'complete') {
    messages.push({
      id: localId(),
      role: 'assistant',
      content: state.pending,
      status: status === 'failed' && state.pending ? 'partial' : status,
      errorCode: code,
    });
  }
  return {
    ...state,
    messages,
    pending: '',
    phase: code === null ? 'idle' : 'error',
    error: code === null ? null : failure(code),
  };
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case 'reset':
      return initialChat;
    case 'loaded':
      return {
        ...initialChat,
        conversationId: action.conversation.id,
        messages: action.conversation.messages.map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          status: m.status,
          errorCode: m.error_code,
        })),
      };
    case 'send':
      if (state.phase === 'sending' || state.phase === 'streaming') return state;
      return {
        ...state,
        conversationId: action.conversationId,
        messages: [
          ...state.messages,
          { id: localId(), role: 'user', content: action.text, status: 'complete' },
        ],
        phase: 'sending',
        pending: '',
        error: null,
        lastText: action.text,
      };
    case 'sendRejected':
      // The server did not accept the turn: nothing was stored, so the optimistic message goes and
      // the composer keeps the text (`lastText`).
      return {
        ...state,
        messages: state.messages.slice(0, -1),
        phase: 'error',
        error: failure(action.code),
      };
    case 'event': {
      const event = action.event;
      if (event.conversationId !== state.conversationId) return state;
      switch (event.type) {
        case 'turn.started':
          return { ...state, phase: 'streaming' };
        case 'delta':
          if (state.phase !== 'streaming' && state.phase !== 'sending') return state;
          return { ...state, phase: 'streaming', pending: state.pending + event.text };
        case 'turn.completed':
          return { ...endTurn(state, 'complete', null), lastText: null };
        case 'turn.failed':
          return endTurn(
            state,
            event.error.code === 'cancelled' ? 'cancelled' : 'failed',
            event.error.code,
          );
        case 'cancelled':
          return endTurn(state, 'cancelled', 'cancelled');
        case 'stream.interrupted':
          return endTurn(state, 'failed', 'stream_interrupted');
        case 'locked':
          // ADR-0010 / ADR-0014 §4: the phone locked mid-reply. Pending text is hidden at once and
          // not kept; after unlocking the conversation is reloaded from the server (cancelled turn).
          return {
            ...state,
            pending: '',
            phase: 'locked',
            error: failure('locked'),
          };
        default:
          return state; // tool and confirmation summaries are shown by the native layer
      }
    }
  }
}

export function messageLabel(message: ChatMessage): string | null {
  switch (message.status) {
    case 'partial':
      return 'Incomplete reply';
    case 'cancelled':
      return 'Stopped';
    case 'failed':
      return 'Reply failed';
    default:
      return null;
  }
}

/** Error code from a rejected plugin call (Capacitor rejects with `{ code, message }`). */
export function rejectionCode(e: unknown): string {
  if (typeof e === 'object' && e !== null && 'code' in e && typeof e.code === 'string')
    return e.code;
  return 'request_failed';
}
