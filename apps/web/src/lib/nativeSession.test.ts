import { describe, expect, it } from 'vitest';
import {
  detailLabel,
  meterValue,
  nativeSessionAvailable,
  phaseLabel,
  type SessionState,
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
