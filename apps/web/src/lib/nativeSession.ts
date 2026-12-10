/**
 * iOS native voice-session bridge (M0.1). The session lifecycle lives in Swift
 * (apps/mobile/ios/App/App/Aura/Session/AuraSessionController.swift) and is shared by the
 * in-app microphone button, Siri / App Shortcuts / Action button and the mic probe.
 * In M0.1 a session is an on-device audio diagnostic: levels only, nothing recorded or sent.
 */
import { Capacitor, registerPlugin, type PluginListenerHandle } from '@capacitor/core';
import type { ProbeReport } from './micProbe';

export type SessionPhase = 'idle' | 'starting' | 'active' | 'stopping';
export type ActivationSource = 'app-button' | 'app-intent' | 'audio-recording-intent' | 'probe';

export interface SessionReport {
  sessionId: string;
  source: ActivationSource;
  startedAt: string;
  endedAt: string;
  durationMs: number;
  endReason: string;
  startContext: {
    applicationState: string;
    protectedDataAvailable: boolean;
    secondsSinceProcessStart: number;
  };
  format?: {
    sampleRate: number;
    channelCount: number;
    voiceProcessing: boolean;
    category: string;
    mode: string;
    inputs: string[];
    outputs: string[];
  };
  capture: {
    frames: number;
    buffers: number;
    rmsDbfs: number;
    peakDbfs: number;
    backgroundFrames: number;
    lockedFrames: number;
  };
  events: { t: number; name: string; detail?: string }[];
  error?: string;
  processId?: number;
  controllerInstanceId?: string;
}

export interface SessionState {
  phase: SessionPhase;
  processId?: number;
  controllerInstanceId?: string;
  permission: 'granted' | 'denied' | 'prompt' | 'unknown';
  sessionId?: string;
  source?: ActivationSource;
  startedAt?: string;
  maxDurationSeconds?: number;
  liveRmsDbfs?: number;
  lastError?: string;
  lastReport?: SessionReport;
}

/** One StopConversationIntent invocation (KI-022 diagnostics; Swift `StopIntentRecord`). */
export interface StopIntentRecord {
  invocationId: string;
  intent: string;
  invokedAt: string;
  completedAt?: string;
  processId: number;
  bundleId: string;
  secondsSinceProcessStart: number;
  executionMode: string;
  canContinueInForeground?: boolean;
  applicationState: string;
  protectedDataAvailable: boolean;
  deviceLock: string;
  controllerInstanceId: string;
  controllerPhase: string;
  sessionFound: boolean;
  activeSessionId?: string;
  activeSessionSource?: string;
  liveActivityCoupled: boolean;
  liveActivitiesBefore: number;
  terminationRequested: boolean;
  microphoneStopped?: boolean;
  endedSessionId?: string;
  endReason?: string;
  liveActivitiesAfter?: number;
  liveActivityTermination: string;
  outcome:
    'pending' | 'stopped' | 'no-active-session' | 'stop-not-confirmed' | 'live-activity-remaining';
  resultMessage?: string;
}

export interface SessionLedgerEntry {
  sessionId: string;
  source: string;
  processId: number;
  controllerInstanceId: string;
  startedAt: string;
  applicationState: string;
  protectedDataAvailable: boolean;
  endedAt?: string;
  endReason?: string;
}

/** Complete KI-022 diagnostic report (Swift `SessionJSON.diagnostics`). */
export interface DiagnosticsReport {
  kind: 'aura-ki022-diagnostics';
  schema: number;
  generatedAt: string;
  app: { version: string; build: string; bundleId: string; iosVersion: string };
  currentProcess: {
    processId: number;
    controllerInstanceId: string;
    secondsSinceProcessStart: number;
    applicationState: string;
    protectedDataAvailable: boolean;
  };
  session: SessionState;
  stopIntents: StopIntentRecord[];
  sessions: SessionLedgerEntry[];
  storageError?: string;
}

interface AuraSessionPlugin {
  getState(): Promise<SessionState>;
  start(): Promise<{
    outcome: 'started' | 'already-active' | 'failed';
    state: SessionState;
    error?: string;
  }>;
  stop(): Promise<SessionState>;
  probe(options: { durationMs: number }): Promise<ProbeReport>;
  getDiagnostics(): Promise<DiagnosticsReport>;
  copyDiagnostics(): Promise<{ copied: boolean; characters: number }>;
  clearDiagnostics(): Promise<DiagnosticsReport>;
  addListener(
    event: 'sessionState',
    listener: (state: SessionState) => void,
  ): Promise<PluginListenerHandle>;
  addListener(event: 'diagnosticsChanged', listener: () => void): Promise<PluginListenerHandle>;
}

export const NativeSession = registerPlugin<AuraSessionPlugin>('AuraSession');

export function nativeSessionAvailable(): boolean {
  return Capacitor.getPlatform() === 'ios' && Capacitor.isPluginAvailable('AuraSession');
}

const SOURCE_LABELS: Record<ActivationSource, string> = {
  'app-button': 'microphone button',
  'app-intent': 'Siri or Shortcuts',
  'audio-recording-intent': 'lock screen check (Siri or Shortcuts)',
  probe: 'microphone probe',
};

/** Main status line for the Conversation screen. */
export function phaseLabel(state: SessionState): string {
  switch (state.phase) {
    case 'starting':
      return 'Starting…';
    case 'active':
      return 'Listening';
    case 'stopping':
      return 'Ending…';
    case 'idle':
      return 'Standby';
  }
}

/** Secondary line: who started the session, or why the last one ended. */
export function detailLabel(state: SessionState): string | null {
  if (state.phase === 'active' && state.source) {
    return `Microphone on · started by ${SOURCE_LABELS[state.source]}`;
  }
  if (state.phase === 'idle' && state.lastError) return `Could not start: ${state.lastError}`;
  if (state.phase === 'idle' && state.lastReport) {
    const r = state.lastReport;
    return `Last session ended (${r.endReason}) after ${(r.durationMs / 1000).toFixed(1)} s`;
  }
  return null;
}

/** Map a dBFS level (−60…0) to a 0–100 meter value; silence (−999) maps to 0. */
export function meterValue(dbfs: number | undefined): number {
  if (dbfs === undefined || dbfs <= -60) return 0;
  return Math.round(Math.min(100, ((dbfs + 60) / 60) * 100));
}

const OUTCOME_LABELS: Record<StopIntentRecord['outcome'], string> = {
  pending: 'did not finish',
  stopped: 'session stopped',
  'no-active-session': 'no active session found',
  'stop-not-confirmed': 'stop not confirmed',
  'live-activity-remaining': 'microphone stopped, Live Activity remains',
};

/**
 * One-line summary of the latest stop-intent invocation (KI-022), or null if none was recorded.
 * States whether the intent ran in the process/controller that is showing this screen.
 */
export function stopIntentSummary(report: DiagnosticsReport): string | null {
  const last = report.stopIntents.at(-1);
  if (!last) return null;
  const time = new Date(last.invokedAt).toLocaleTimeString();
  const sameProcess = last.processId === report.currentProcess.processId;
  const sameController = last.controllerInstanceId === report.currentProcess.controllerInstanceId;
  const where = sameProcess
    ? sameController
      ? 'this process and controller'
      : 'this process, another controller'
    : `another process (${String(last.processId)})`;
  return (
    `Last stop request ${time}: ${OUTCOME_LABELS[last.outcome]} · ` +
    `${last.executionMode}, ${last.applicationState}, ${last.deviceLock} · ran in ${where}`
  );
}
