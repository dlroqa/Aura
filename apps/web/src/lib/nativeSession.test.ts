import { describe, expect, it } from 'vitest';
import {
  detailLabel,
  type DiagnosticsReport,
  meterValue,
  nativeSessionAvailable,
  phaseLabel,
  type SessionState,
  type StopIntentRecord,
  stopIntentSummary,
} from './nativeSession';

const report = {
  sessionId: 'x',
  source: 'app-intent' as const,
  startedAt: '2026-12-09T10:00:00.000Z',
  endedAt: '2026-12-09T10:00:12.340Z',
  durationMs: 12340,
  endReason: 'user',
  startContext: {
    applicationState: 'active',
    protectedDataAvailable: true,
    secondsSinceProcessStart: 3,
  },
  capture: {
    frames: 1,
    buffers: 1,
    rmsDbfs: -40,
    peakDbfs: -20,
    backgroundFrames: 0,
    lockedFrames: 0,
  },
  events: [],
};

describe('native session labels', () => {
  it('labels each phase', () => {
    expect(phaseLabel({ phase: 'idle', permission: 'unknown' })).toBe('Standby');
    expect(phaseLabel({ phase: 'starting', permission: 'granted' })).toBe('Starting…');
    expect(phaseLabel({ phase: 'active', permission: 'granted' })).toBe('Listening');
    expect(phaseLabel({ phase: 'stopping', permission: 'granted' })).toBe('Ending…');
  });

  it('names the activation source while active', () => {
    const s: SessionState = { phase: 'active', permission: 'granted', source: 'app-intent' };
    expect(detailLabel(s)).toBe('Microphone on · started by Siri or Shortcuts');
    const locked: SessionState = { ...s, source: 'audio-recording-intent' };
    expect(detailLabel(locked)).toBe(
      'Microphone on · started by lock screen check (Siri or Shortcuts)',
    );
  });

  it('prefers the start error over the last report when idle', () => {
    expect(
      detailLabel({
        phase: 'idle',
        permission: 'denied',
        lastError: 'Microphone permission not granted',
        lastReport: report,
      }),
    ).toBe('Could not start: Microphone permission not granted');
    expect(detailLabel({ phase: 'idle', permission: 'granted', lastReport: report })).toBe(
      'Last session ended (user) after 12.3 s',
    );
    expect(detailLabel({ phase: 'idle', permission: 'granted' })).toBeNull();
  });

  it('maps dBFS to a bounded meter value', () => {
    expect(meterValue(undefined)).toBe(0);
    expect(meterValue(-999)).toBe(0);
    expect(meterValue(-60)).toBe(0);
    expect(meterValue(-30)).toBe(50);
    expect(meterValue(0)).toBe(100);
    expect(meterValue(3)).toBe(100);
  });

  it('is unavailable outside the iOS shell', () => {
    expect(nativeSessionAvailable()).toBe(false);
  });
});

describe('stop-intent diagnostics summary (KI-022)', () => {
  const record: StopIntentRecord = {
    invocationId: 'inv-1',
    intent: 'StopConversationIntent',
    invokedAt: '2026-12-09T10:00:00.000Z',
    completedAt: '2026-12-09T10:00:00.050Z',
    processId: 100,
    bundleId: 'io.github.dlroqa.aura',
    secondsSinceProcessStart: 42,
    executionMode: 'background',
    applicationState: 'background',
    protectedDataAvailable: false,
    deviceLock: 'locked',
    controllerInstanceId: 'ctl-A',
    controllerPhase: 'idle',
    sessionFound: false,
    liveActivityCoupled: false,
    liveActivitiesBefore: 0,
    terminationRequested: true,
    microphoneStopped: false,
    liveActivitiesAfter: 0,
    liveActivityTermination: 'not-applicable',
    outcome: 'no-active-session',
    resultMessage: 'No active Aura session was found, so nothing was stopped. Diagnostic inv-1.',
  };
  const base: DiagnosticsReport = {
    kind: 'aura-ki022-diagnostics',
    schema: 1,
    generatedAt: '2026-12-09T10:01:00.000Z',
    app: { version: '0.0.1', build: '1', bundleId: 'io.github.dlroqa.aura', iosVersion: '26.6.2' },
    currentProcess: {
      processId: 100,
      controllerInstanceId: 'ctl-A',
      secondsSinceProcessStart: 100,
      applicationState: 'active',
      protectedDataAvailable: true,
    },
    session: { phase: 'idle', permission: 'granted' },
    stopIntents: [],
    sessions: [],
  };

  it('reports that nothing was recorded yet', () => {
    expect(stopIntentSummary(base)).toBeNull();
  });

  it('states a missing session plainly, never as a successful stop', () => {
    const text = stopIntentSummary({ ...base, stopIntents: [record] });
    expect(text).toContain('no active session found');
    expect(text).not.toContain('session stopped');
    expect(text).toContain('background, background, locked');
    expect(text).toContain('ran in this process and controller');
  });

  it('uses the latest record and reports a successful stop', () => {
    const stopped: StopIntentRecord = {
      ...record,
      invocationId: 'inv-2',
      sessionFound: true,
      microphoneStopped: true,
      outcome: 'stopped',
    };
    expect(stopIntentSummary({ ...base, stopIntents: [record, stopped] })).toContain(
      'session stopped',
    );
  });

  it('flags an intent that ran in another process or controller instance', () => {
    const other = { ...record, processId: 200 };
    expect(stopIntentSummary({ ...base, stopIntents: [other] })).toContain(
      'ran in another process (200)',
    );
    const otherController = { ...record, controllerInstanceId: 'ctl-B' };
    expect(stopIntentSummary({ ...base, stopIntents: [otherController] })).toContain(
      'ran in this process, another controller',
    );
  });
});
