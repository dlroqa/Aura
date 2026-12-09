# M0 — locked-screen / background microphone feasibility (Android)

Status: **desk investigation from official documentation.** Nothing here has been measured on a
device yet. Physical verification is part of M6.

Sources read 2026-12-09:
- [FGS types](https://developer.android.com/develop/background-work/services/fgs/service-types)
- [Background start restrictions](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start)
- [Sharing audio input](https://developer.android.com/media/platform/sharing-audio-input)
- (`.../fgs/restrictions-while-in-use` returned 404; the content is on the restrictions page above.)

## VERIFIED FACTS (from the pages above)
1. A microphone foreground service on Android 14+ needs `android:foregroundServiceType="microphone"`,
   the `FOREGROUND_SERVICE` and `FOREGROUND_SERVICE_MICROPHONE` permissions, and a granted
   `RECORD_AUDIO` runtime permission; otherwise the system throws `SecurityException` when it starts.
2. `RECORD_AUDIO` is a while-in-use permission. "You cannot create a microphone foreground service
   while your app is in the background", even with the general FGS-start exemptions.
3. A microphone FGS cannot be launched from a `BOOT_COMPLETED` receiver (the docs mention "a few
   exceptions" but list none for the microphone) → **Aura cannot start listening automatically after reboot**; the user must open the app.
4. Two ordinary apps never capture at the same time; the app that loses gets **silence** without
   being stopped. Detect it with `AudioManager.AudioRecordingCallback` / `isClientSilenced()`.
   During a voice call, the call always receives audio.
5. The FGS type description covers "continue microphone capture from the background, such as voice
   recorders or communication apps".

## ENGINEERING HYPOTHESES (to verify on hardware in M5/M6)
- H1: An FGS of type `microphone` started while Aura's activity is visible keeps capturing after the
  screen turns off or locks. (The docs imply this but do not state it for locked screens.)
- H2: OEM battery managers on some devices may still kill the service; needs testing per device.
- H3: Wake-word standby therefore means "an ongoing notification plus FGS started from the app UI",
  never a silent always-on listener, and it cannot survive reboot without user action.

## What M0 actually tests
`AuraAudioProbe` (Kotlin) captures ~1 s with `AudioRecord` (`VOICE_COMMUNICATION` source, 48 kHz →
16 kHz fallback) **in the foreground activity only**, reports levels, AEC/NS/AGC availability,
routed device and SDK level. It does not test background or locked-screen capture.
