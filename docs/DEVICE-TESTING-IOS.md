# Physical iPhone acceptance — M0 / M0.1 (primary acceptance gate)

Only the project owner records results here. Simulator or CI results never substitute.
Statuses: **PASSED · FAILED · RESTRICTED BY OS · NOT RUN · BLOCKED**.

## Prepare
1. Install Aura on the iPhone (iOS 26.0 or later) — via TestFlight or directly from Xcode:
   [IOS-DISTRIBUTION.md](IOS-DISTRIBUTION.md). Note the build (Settings tab → About → Version/Build).
2. Optional server check: the iOS app only reaches an **HTTPS** Aura server reliably; plain HTTP on
   the LAN may be blocked by iOS (App Transport Security / mixed content). No exception is added on
   purpose (secure transport is an M0.1 gate before M1, ADR-0007). Record what happens.
3. Siri must be enabled (*Settings → Siri*). For the Action button rows: *Settings → Action Button →
   Shortcut → Aura → Talk to Aura*.
4. After each session open the Talk tab → **Last session report** and copy the JSON into your report.
   It contains no audio and no device names (route port types only).

## U — shell and UI (both platforms share the UI; iOS specifics here)
| # | Step | Expected |
| --- | --- | --- |
| U-1 | Open Aura | Talk screen, "Standby", tabs Talk/History/Memory/Settings, light/dark per system |
| U-2 | Tap mic button first time | iOS microphone permission prompt with Aura's purpose text |
| U-3 | Theme → Dark, swipe Aura away, reopen; then install a newer build over it | Theme kept after relaunch **and** after update |
| U-4 | Settings → Run probe | JSON with `"platform": "ios"`, `captured: true`, `rmsDbfs` higher when speaking |

## S — Siri and audio activation matrix (record every row)
For each row record: device model, iOS version, Aura build, app state before the test, whether
iOS asked to unlock (Face ID/passcode), whether the microphone indicator / Aura "Microphone on"
appeared, whether the activation tone was heard, the session report JSON, and the status.

| # | Scenario | Procedure | Expected per design (hypothesis) |
| --- | --- | --- | --- |
| S-1 | Siri while Aura is open | Aura in foreground, idle. "Hey Siri, talk to Aura." | Session starts; "Listening · started by Siri or Shortcuts"; report `source: app-intent`, `startContext.applicationState: active` |
| S-2 | Siri while Aura is backgrounded | Open Aura, go Home. Say the phrase. | Aura comes to the foreground, session starts |
| S-3 | Siri while locked | Lock the phone (Aura backgrounded). Say the phrase. | iOS asks to unlock; after unlock Aura opens and starts. If it starts **without** unlock, record that explicitly |
| S-4 | Microphone after locked invocation | Continue S-3: speak for 10 s | Levels move; report `capture.frames > 0`; check `activationFailed` events |
| S-5 | Keep recording after locking | Start a session with the mic button, lock the phone, speak 20 s, unlock, end | Report shows `deviceLocked` event and `capture.lockedFrames > 0` (H3) — or `interrupted`/0 locked frames → RESTRICTED BY OS |
| S-6 | Siri after cold launch | Reboot or wait until Aura is not in memory; say the phrase | Aura launches and starts; `secondsSinceProcessStart` small (< ~5 s) |
| S-7 | Siri after force termination | Swipe Aura away in the app switcher; say the phrase | As S-6. (Force-quit apps may behave differently — record) |
| S-8 | Audio hand-off from Siri | Any of S-1…S-3: listen for overlap; read `events` | Siri finishes, tone plays, session active; `activationFailed` attempts (if any) then success |
| S-9 | Bluetooth / AirPods | (a) AirPods connected before start; (b) connect during a session | (a) `format.inputs` contains `BluetoothHFP`; (b) `routeChange` + `engineRestarted`, or session ends `interrupted` (record) |
| S-10 | Termination and mic release | End via button; separately say "Hey Siri, stop talking to Aura"; separately wait 120 s | Orange/mic indicator disappears; report `endReason` = `user` / `stop-intent` / `time-limit` |
| S-11 | Action button (only on iPhones that have one) | Assign shortcut (Prepare 3), press while unlocked, then while locked | Like S-1/S-3. Not applicable on devices without an Action button → NOT RUN |

## L — Lock-screen check experiment (ADR-0008; AudioRecordingIntent + Live Activity)
Separate phrase: **"Hey Siri, start a lock screen check with Aura"** (alternative: "Run the Aura
lock screen check"). It is an on-device level check like every M0.1 session: nothing recorded or
sent, ends after 120 s at most. Record for each row: unlock asked yes/no, orange recording
indicator yes/no, Live Activity visible yes/no (Lock Screen and Dynamic Island), tone heard yes/no,
session report JSON (open Aura afterwards → Talk → Last session report), status.
Before L-1: Settings → Aura → **Live Activities** must be on (default). L-8 turns it off.

| # | Scenario | Procedure | Expected per design (hypothesis) |
| --- | --- | --- | --- |
| L-1 | Siri invocation, unlocked | Aura closed/backgrounded, phone unlocked. Say the phrase | Siri runs the intent; Aura does **not** open; Live Activity "Aura · Microphone on" with timer appears; report `source: audio-recording-intent` |
| L-2 | Locked execution | Lock the phone, wait 10 s, say the phrase | **No unlock prompt** (Q2). If iOS asks to unlock, record it → RESTRICTED BY OS |
| L-3 | Locked microphone initialisation | Continue L-2: speak for 15 s, then end (L-6) | Report: `startContext.protectedDataAvailable: false`, `capture.frames > 0`, `capture.lockedFrames > 0`; no `startFailed`. If the session fails to start (error spoken by Siri, report `start-failed` with a Core Audio code such as `'!rec'`/`'!pri'`) → RESTRICTED BY OS (Q3) |
| L-4 | Session survives Lock-Screen idle | Start via L-2, do not touch the phone for 60 s (screen turns off) | `lockedFrames` keeps increasing; Live Activity timer runs; no `interrupted` |
| L-5 | Live Activity content and privacy | While L-2/L-4 runs, look at the Lock Screen and (if present) Dynamic Island | Shows only "Aura", "Microphone on · on-device check", mic icon, elapsed time, End button. **No conversation text** |
| L-6 | Termination paths (run each on a fresh session) | (a) Swipe the Live Activity away on the Lock Screen; (b) tap **End** (note whether iOS asks to unlock first); (c) "Hey Siri, stop talking to Aura"; (d) wait 120 s | Microphone indicator and Live Activity disappear **together**; `endReason` = (a) `live-activity-ended` (b) `live-activity-button` (c) `stop-intent` (d) `time-limit` |
| L-7 | Interruption | During a session, receive a phone call or start a Siri request | Session ends `interrupted`; Live Activity disappears |
| L-8 | Live Activities off | Settings → Aura → Live Activities **off**; say the phrase | Siri reports "Aura could not start listening. Live Activities are turned off…"; **no** microphone indicator. Turn it back on afterwards |

## Release candidate preparation (owner)
1. Use the commit named in `PROJECT-STATE.md` → *Release candidate*. Its iOS workflow run must be
   green (simulator tests, metadata, unsigned archive with the Live Activity extension).
2. Install it: **TestFlight** (preferred; `IOS-DISTRIBUTION.md` §B, needs your authorisation for the
   upload run) or **Xcode** (§A). Note version 0.0.1 and the build number shown by TestFlight or
   Settings → About.
3. Run U-1…U-4, S-1…S-11, L-1…L-8 in that order; paste results with the template below.
4. Only rows you ran with evidence can be PASSED; RESTRICTED BY OS is an acceptable, honest result.

## Report back (template)
```
Device: <model>, iOS <version>, Aura <version> build <n> (<TestFlight|Xcode>)
U-1..U-4: <status each>
L-n: <status> | unlock asked: yes/no | mic indicator: yes/no | Live Activity: yes/no
     report: <paste JSON>
S-n: <status> | app state before: … | unlock asked: yes/no | mic indicator: yes/no | tone: yes/no
     report: <paste JSON>
Notes:
```

## Results log
| Date | Commit / build | Device / iOS | Tester | Result |
| --- | --- | --- | --- | --- |
| 2026-12-09 | `705d875` (build number not reported) | iPhone 15 Pro Max / iOS not reported | Owner | Summary report, verbatim: Installation PASSED; Application interface PASS; Appearance PASS; Microphone permission PASS; Microphone capture PASS; Siri activation PASS; Background audio PASS; Locked-screen activation PASS; Live Activity PASS; **Hands-free termination FAIL**. Per-row (U/S/L) mapping, session reports and the failure details are pending — see notes below |

Notes on the 2026-12-09 report (agent, no interpretation added to the owner's statuses):
- The summary categories are not mapped onto individual rows until the owner confirms which
  procedure each covered. In particular "Locked-screen activation" may be S-3 (Siri, then unlock) or
  L-2/L-3 (lock-screen check without unlock) — these are different capability levels (L1 vs L3).
- "Hands-free termination: FAIL" is recorded as **FAILED**; the path(s) that failed (Siri "stop talking
  to Aura", swiping the Live Activity away, End button, time limit) and the session report
  `endReason`/`events` are needed to reproduce and find the root cause (KI-022).

### 2026-12-09 — KI-022 diagnostic report (owner)
Device iPhone 15 Pro Max, commit `705d875`, installed via **Xcode**; iOS version and build number not
provided. Owner statuses and observations verbatim:

| # | Path (row) | Owner status | Owner observation | Evidence type |
| --- | --- | --- | --- | --- |
| 1 | Siri termination, unlocked (S-10 Siri part / L-6c) | PENDING | "Siri not responding while Aura is still active listening" | Owner-reported only (no session report) |
| 2 | Siri termination, locked (L-6c) | PENDING | "Not responding but Aura active listening" | Owner-reported only (no session report) |
| 3 | Live Activity dismissal (L-6a) | PASS | — | Owner-reported only (no session report) |
| 4 | Live Activity End button (L-6b) | PASS | — (lock state and whether unlock was asked: not stated) | Owner-reported only (no session report) |
| 5 | Automatic timeout (S-10 / L-6d) | PASS | — (no report attached) | Owner-reported only (no session report) |
| 6 | Manual termination (S-10 button) | PASS | "It works" | Owner-reported **and** instrumented (session report below) |

Also stated: "Locked-screen activation: without unlock" (bearing on L-3 / KI-012; no session report
attached for it, so the L3 capability is recorded as an owner statement, not yet as a report-backed result).

One session report was attached. It belongs to **row 6 only** (not to a Siri attempt):
`source: app-button`, `endReason: user`, `durationMs` 75236, `startContext.applicationState: active`,
`format`: 48 kHz × 1 ch, `.playAndRecord`/`.voiceChat`, `voiceProcessing: true`, in
`MicrophoneBuiltIn`, out `Speaker`; `capture.frames` 3580800, `lockedFrames` 0, `backgroundFrames` 0,
peak −11.7 dBFS; events: 2 × `routeChange` (reason 3 and 8) and `engineRestarted` at ~0.3–0.45 s,
**no `interrupted` event**. This report supports row 6 as PASS (MEASURED RESULT on hardware).

Evidence types: *owner-reported* = the owner's observation on the physical iPhone (authoritative
for acceptance, but without lifecycle data); *instrumented* = an Aura session report (no audio)
from the same device, which records `source`, `endReason`, capture counters and audio events.
Rows 1–5 should get session reports when they are repeated, so the end path is confirmed by
`endReason` as well.

Agent reading (no owner status changed): rows 1–2 do not meet the expected result
(`endReason: stop-intent`); the owner left them PENDING. The observation is that **Siri itself did
not respond** — the stop phrase was never processed — while Aura kept capturing. See KI-022.

### KI-022 follow-up tests (D-1…D-5)
Each on a fresh session started with the mic button, phone **unlocked**, Aura in the foreground
unless stated. After each, end the session with the button if still running and paste the report —
its `events` show whether iOS sent Aura any interruption during the attempt.

| ID | Test | Separates |
| --- | --- | --- |
| D-1 | Say "Hey Siri" only (no command). Does the Siri orb appear? | Voice trigger blocked vs. Siri ignoring the phrase |
| D-2 | **Press and hold the side button**, then say "Stop talking to Aura". Siri UI appears? `endReason`? | Siri reachable by button while Aura listens; whether the intent then runs (`stop-intent`) |
| D-3 | Same as D-2, but go Home first (Aura backgrounded) | Foreground vs. background effect |
| D-4 | Shortcuts app → run **Stop Aura** (no Siri) | Whether `StopConversationIntent` itself works (`endReason: stop-intent`) |
| D-5 | Assign **Stop Aura** to the Action button; press it unlocked, then locked | Hands-free-ish physical stop path (S-11), independent of Siri |

Also report: iOS version; Settings → Siri → "Talk to Siri" / "Listen for" value; whether Siri
works normally when no Aura session is active.

### 2026-12-09 — D-1…D-6 results (owner)
Device iPhone 15 Pro Max, **iOS 26.6.2**, commit `705d875`, Xcode install. Owner gave the build as
`705d8758965d`, which is the commit SHA prefix, not a `CFBundleVersion`. Siri setting (Talk to Siri /
Listen for): "Siri or Hey Siri". **No session report JSON was provided for any row**, so every
result below is owner-reported. None is instrumented.

| ID | Test | Owner result | Owner observation (verbatim) | JSON |
| --- | --- | --- | --- | --- |
| D-1 | "Hey Siri" during active listening | PASS | "Listens" | Not provided |
| D-2 | Side-button Siri, Aura foreground | BLOCKED | "Siri with Keyboard only" | Not provided |
| D-3 | Side-button Siri, Aura background | BLOCKED | "Siri with Keyboard only" | Not provided |
| D-4 | Shortcuts app → Stop Aura | NOT RUN | Not recorded | Not provided |
| D-5a | Action button → Stop Aura, unlocked | FAILED | Not recorded | Not provided |
| D-5b | Action button → Stop Aura, locked | FAILED | Not recorded | Not provided |
| D-6 | Locked-screen activation without unlocking (owner-added row) | PASS | "Works via Siri handoff to Aura" | Not provided |

Agent reading (owner statuses unchanged; interpretation in
`docs/validation/m0.1-ki022-termination.md` §7):
- D-1 reports that the voice trigger responds while a session is active. This differs from the
  first report ("Siri not responding"). Whether "Listens" means the Siri orb appeared still needs
  confirming.
- D-2/D-3 were blocked by the side button opening Siri with the keyboard. That is a device
  setting, not an Aura result.
- D-5 failed **without Siri voice involved**, and D-4 was not run. It is not recorded whether the
  Action button was assigned to "Stop Aura" or what happened on screen.
- D-6: which intent ran, whether iOS asked to unlock, and whether the microphone captured while
  locked are not evidenced. The L-2/L-3 session report fields are needed (see §7.3 of the note).

### KI-022 diagnostic retest (build `87b39c1` or later docs-only commit)
Goal: evidence for D-4, D-5 and locked activation. Interpretation: `validation/m0.1-ki022-termination.md` §8.1.
Before you start: Settings → Action Button → **Shortcut** → Aura → **Stop Aura**; Settings → Aura →
Live Activities **on**. In Aura (Talk screen) → *Stop diagnostics (KI-022)* → **Clear**.
After **every** row: open Aura → **Copy diagnostic report** → paste it into your notes (the latest
session report is only kept until the next session). Write down any message iOS showed, verbatim.

| ID | Steps | Expected if the intent works |
| --- | --- | --- |
| D-4a | Unlocked. Start a session with the mic button. Shortcuts app → Aura → **Stop Aura** | Message "Aura stopped listening."; Aura shows Standby; record `outcome: stopped` |
| D-4b | Unlocked, **no** session. Shortcuts app → **Stop Aura** | Error "No active Aura session was found…" (no false success); record `no-active-session` |
| D-5a | Unlocked. Start with the mic button, go Home, press the **Action button** | As D-4a |
| D-5b | Start with the mic button, **lock**, wait 15 s, press the Action button (stay locked). Then unlock and open Aura | As D-4a, `deviceLock: locked` |
| L-2/L-3 | Locked, wait 10 s: "Hey Siri, start a lock screen check with Aura". Note any unlock prompt. Speak 15 s. End by pressing the Action button (still locked) | Session report: `source: audio-recording-intent`, `startContext.protectedDataAvailable: false`, `capture.lockedFrames > 0`; stop record `stopped`, Live Activity `completed` |
| D-6 | Locked, wait 10 s: "Hey Siri, talk to Aura". Note whether iOS asks to unlock | Unlock prompt expected (`.requiresAuthentication`); report says which `source` started it |

Report also: iOS version, how Aura was installed (Xcode) and the commit you built.

Android remains secondary: its M0 checklist is [DEVICE-TESTING.md](DEVICE-TESTING.md).
