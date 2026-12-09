# ADR-0005: iOS is the primary platform; Siri App Intents are the preferred hands-free activation

Status: Accepted for M0.1 (owner directive 2026-12-09). Device behaviour UNVERIFIED until the
owner runs `docs/DEVICE-TESTING-IOS.md`.

## Context
The owner confirmed iOS as the primary platform (physical iPhone, Mac and Apple Developer Program
membership available). iOS does not allow a third-party always-listening wake word, so hands-free
activation has to come from a system surface. Siri can run an app's App Intent; it does not hand
over its microphone stream or conversation context.

## Decision
1. **Platforms:** iOS primary, Android secondary. Both use the shared React UI (Capacitor 9.1.1);
   each has its own native audio code (Swift / Kotlin). No new frameworks or services.
2. **Activation:** a single native `AuraSessionController` owns the session lifecycle on iOS.
   Every entry point calls it: the in-app microphone button (`AuraSession` plugin),
   `StartConversationIntent` (Siri phrase, Shortcuts app, Spotlight, Action button) and the mic
   probe. It is idempotent: repeated or concurrent starts join the existing session, stop is a
   no-op when idle, and every session is time-bounded (120 s in M0.1) and ends on audio interruption.
3. **App Intents configuration (VERIFIED against Apple documentation, compiled in CI):**
   - `StartConversationIntent`: `supportedModes = .foreground` (iOS 26+), `authenticationPolicy =
     .requiresAuthentication`. The system runs `perform()` after bringing Aura forward, so the
     microphone is started by a visible app, and a locked iPhone asks the person to unlock first.
   - `StopConversationIntent`: `.background`, `.alwaysAllowed`. Stopping exposes no data.
   - `AuraShortcuts` (`AppShortcutsProvider`): "Talk to ${applicationName}", "Start a conversation
     with ${applicationName}", plus stop phrases. No Siri entitlement is needed: Apple requires it
     only for Intents app extensions that handle non-shortcut Siri requests.
4. **Deployment target iOS 26.0.** `IntentModes`/`supportedModes` are iOS 26.0+, and the
   replacement for them (`openAppWhenRun`) is deprecated in iOS 26. Capacitor 9 itself supports iOS 16.
   Consequence: CapApp-SPM needs Swift tools 6.2 (`experimental.ios.spm.swiftToolsVersion`).
5. **Audio transport on iOS:** `AVAudioSession` (`.playAndRecord`, `.voiceChat`,
   `.defaultToSpeaker`, `.allowBluetoothHFP`) + `AVAudioEngine` with voice processing requested.
   In M0.1 the engine only measures levels (no audio retained or sent) and plays an activation tone.
6. **`UIBackgroundModes = [audio]`** is declared so that an *already running* session can be tested
   for continuation after locking (matrix row 5). Apple describes this mode as "plays audible
   content", so whether it keeps capture alive is an ENGINEERING HYPOTHESIS. If the device test
   shows it is not needed or not justified under App Review 2.5.4, it is removed.
7. **Not adopted in M0.1:** `AudioRecordingIntent` (iOS 18+) is the documented way for an intent
   to own audio recording, but Apple requires a Live Activity for the whole recording ("If you
   don't start a Live Activity, the audio recording stops"), i.e. a Widget extension. It is the
   candidate for capability level L3 (see `docs/validation/m0.1-ios-siri-activation.md`) and is
   only built if the device results for L1/L2 justify it.
8. **No continuous standby microphone on iOS.** Wake-word capability is platform-specific:
   iOS → Siri / Action button / Shortcuts; Android → local wake word inside a user-started
   microphone foreground service (M5/M6, unchanged).

## Alternatives rejected
- Silent audio playback or other background-execution tricks to keep the mic open: prohibited
  (App Review 2.5.4, project rules).
- A SiriKit Intents extension: legacy for this use; App Intents is Apple's current framework.
- Native SwiftUI app instead of Capacitor: duplicates the UI; Capacitor already hosts native Swift.

## Consequences
- iPhones that cannot run iOS 26 cannot install Aura. Owner to confirm the test iPhone's iOS version.
- "Hey Siri, talk to Aura" on a locked phone is expected to require unlocking (L1). A locked,
  no-unlock start is **not claimed** until a device test shows it.
- Simulator CI cannot test Siri or a real microphone; the physical iPhone is the acceptance gate.
