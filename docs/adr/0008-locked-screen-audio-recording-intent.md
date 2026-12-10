# ADR-0008: Lock-screen activation experiment — AudioRecordingIntent + Live Activity

Status (2026-12-10): locked start now gated by the owner setting *Voice activation while locked*
(default off; ADR-0010 §4, KI-019). Original status: **ACCEPTED as an M0.1 feasibility experiment** (owner authorisation 2026-12-09, item 2).
Implementation compiled and unit-tested in CI; **no physical-iPhone result exists.** Evidence and
device rows: [m0.1-locked-activation-feasibility.md](../validation/m0.1-locked-activation-feasibility.md).

## Context
`StartConversationIntent` (ADR-0005) uses `.requiresAuthentication` + `.foreground`: on a locked
iPhone, iOS asks to unlock first (capability L1). The owner asked whether Apple's supported
`AudioRecordingIntent` mechanism (Live Activity required for the whole recording) allows a Siri
start while the phone **stays locked** (L3), without private APIs, silent playback or other
unsupported background workarounds.

## Decision
1. Add a **separate** intent `StartLockScreenCheckIntent: AudioRecordingIntent, LiveActivityIntent`
   with `supportedModes = .background` and `authenticationPolicy = .alwaysAllowed`, and its own App
   Shortcut phrases ("Start a lock screen check with Aura"). The existing L1 intent is unchanged so
   both behaviours can be compared on one device.
2. Add a widget extension `AuraLiveActivity` (bundle id `io.github.dlroqa.aura.LiveActivity`) that
   renders only the Live Activity: status, microphone indicator, elapsed timer bounded by the
   session limit, an End button; **no conversation content** (no static attributes; content state is
   status + dates only). `NSSupportsLiveActivities = YES` in the app.
3. `LiveActivitySessionCoordinator` couples exactly one Live Activity to one
   `AuraSessionController` session. **No second audio engine:** the microphone is always started
   and stopped by the shared controller.
   - Live Activity is requested **before** the microphone; on failure the microphone never starts.
   - Session ends (any reason: time limit 120 s, Stop intent, app button, interruption, start
     failure) → Live Activity ends with `.immediate` dismissal.
   - Live Activity dismissed/ended by the person or system → session stops (`live-activity-ended`).
   - Live Activities left over from a previous process are ended at launch.
4. Termination controls: Live Activity **End** button (`EndAuraSessionIntent`, a `LiveActivityIntent`
   run in the app process); "Hey Siri, stop talking to Aura" (`.alwaysAllowed`); dismissing the Live
   Activity; the in-app button. Apple documents that Live Activity buttons are inactive on a
   locked device until the person authenticates, so End may require unlock — dismissal and the
   Siri Stop phrase are the unlocked-free paths (device row L-6).
5. Diagnostics: the session report (no audio) records `source: audio-recording-intent`, the
   lifecycle context (application state, protected-data availability = locked/unlocked), frame
   counts while locked, and `liveActivityStarted` / `liveActivityEnded` events.

## Alternatives rejected
- Switching the existing Siri intent to `.alwaysAllowed` + background: would change accepted L1
  behaviour before any device evidence; no comparison possible.
- Silent audio playback / keeping the engine alive artificially: prohibited by the owner and by
  App Review 2.5.4.
- Starting the Live Activity from the app only (`Activity.request` in the foreground): Apple
  documents that background requests need a `LiveActivityIntent`.

## Consequences / risks
- **Privacy:** with `.alwaysAllowed`, anyone holding the locked phone can start the bounded,
  non-recording microphone check. Acceptable for M0.1 (levels only, 120 s limit, visible Live
  Activity, system recording indicator). **Before M1 sends audio or conversation data, the
  authentication policy for any lock-screen start must be re-decided** (KI-019).
- New signing identifier: TestFlight/automatic signing must also provision
  `io.github.dlroqa.aura.LiveActivity` (docs/IOS-DISTRIBUTION.md).
- App Review: the intent must match its declared purpose (2.5.4); the Live Activity provides the
  visual indication 2.5.14 requires. Distribution acceptance of this experiment is UNVERIFIED.
- If device rows show the microphone cannot start while locked, the experiment is removed (or kept
  only as documentation) and KI-012 stays a KNOWN LIMITATION.
