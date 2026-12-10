/**
 * Microphone feasibility probe (M0). Captures ~1 s of audio and reports what the platform
 * actually delivered. It does not stream or store audio anywhere.
 */
import { Capacitor, registerPlugin } from '@capacitor/core';
import { NativeSession, nativeSessionAvailable } from './nativeSession';

export interface ProbeReport {
  platform: 'web' | 'android' | 'ios';
  permission: 'granted' | 'denied' | 'prompt' | 'unknown';
  captured: boolean;
  sampleRate?: number;
  channelCount?: number;
  durationMs?: number;
  rmsDbfs?: number;
  peakDbfs?: number;
  echoCancellation?: boolean | string;
  noiseSuppression?: boolean | string;
  automaticGainControl?: boolean | string;
  details?: Record<string, string | number | boolean>;
  error?: string;
}

/** Android native plugin (apps/mobile/android, AuraAudioProbePlugin.kt). iOS uses nativeSession.ts. */
interface AuraAudioProbePlugin {
  probe(options: { durationMs: number }): Promise<ProbeReport>;
}
const NativeProbe = registerPlugin<AuraAudioProbePlugin>('AuraAudioProbe');

export function dbfs(x: number): number {
  return x > 0 ? Math.round(20 * Math.log10(x) * 10) / 10 : -Infinity;
}

export function levels(samples: Float32Array): { rms: number; peak: number } {
  let sum = 0;
  let peak = 0;
  for (const s of samples) {
    sum += s * s;
    const a = Math.abs(s);
    if (a > peak) peak = a;
  }
  return { rms: samples.length ? Math.sqrt(sum / samples.length) : 0, peak };
}

export async function runMicProbe(durationMs = 1000): Promise<ProbeReport> {
  const platform = Capacitor.getPlatform();
  if (platform === 'android' && Capacitor.isPluginAvailable('AuraAudioProbe')) {
    try {
      return await NativeProbe.probe({ durationMs });
    } catch (e) {
      return { platform: 'android', permission: 'unknown', captured: false, error: String(e) };
    }
  }
  if (nativeSessionAvailable()) {
    // iOS: the probe is a short session on the shared native lifecycle (no second audio engine).
    try {
      return await NativeSession.probe({ durationMs });
    } catch (e) {
      return { platform: 'ios', permission: 'unknown', captured: false, error: String(e) };
    }
  }
  return runWebProbe(durationMs);
}

async function runWebProbe(durationMs: number): Promise<ProbeReport> {
  const base: ProbeReport = { platform: 'web', permission: 'unknown', captured: false };
  if (typeof navigator === 'undefined' || !('mediaDevices' in navigator)) {
    return {
      ...base,
      error: 'navigator.mediaDevices is unavailable (requires HTTPS or localhost)',
    };
  }
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
  } catch (e) {
    const denied = e instanceof DOMException && e.name === 'NotAllowedError';
    return { ...base, permission: denied ? 'denied' : 'unknown', error: String(e) };
  }
  const ctx = new AudioContext();
  try {
    const track = stream.getAudioTracks()[0];
    const settings = track?.getSettings() ?? {};
    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 2048;
    source.connect(analyser);
    const buf = new Float32Array(analyser.fftSize);
    let rms = 0;
    let peak = 0;
    let n = 0;
    const started = performance.now();
    while (performance.now() - started < durationMs) {
      await new Promise((r) => setTimeout(r, 50));
      analyser.getFloatTimeDomainData(buf);
      const l = levels(buf);
      rms += l.rms * l.rms;
      peak = Math.max(peak, l.peak);
      n += 1;
    }
    return {
      ...base,
      permission: 'granted',
      captured: n > 0,
      sampleRate: ctx.sampleRate,
      ...(settings.channelCount !== undefined && { channelCount: settings.channelCount }),
      durationMs: Math.round(performance.now() - started),
      rmsDbfs: dbfs(Math.sqrt(rms / Math.max(n, 1))),
      peakDbfs: dbfs(peak),
      ...(settings.echoCancellation !== undefined && {
        echoCancellation: settings.echoCancellation,
      }),
      ...(settings.noiseSuppression !== undefined && {
        noiseSuppression: settings.noiseSuppression,
      }),
      ...(settings.autoGainControl !== undefined && {
        automaticGainControl: settings.autoGainControl,
      }),
    };
  } finally {
    stream.getTracks().forEach((t) => {
      t.stop();
    });
    await ctx.close();
  }
}
