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

## Report back (template)
```
Device: <model>, iOS <version>, Aura <version> build <n> (<TestFlight|Xcode>)
U-1..U-4: <status each>
S-n: <status> | app state before: … | unlock asked: yes/no | mic indicator: yes/no | tone: yes/no
     report: <paste JSON>
Notes:
```

## Results log
| Date | Commit / build | Device / iOS | Tester | Result |
| --- | --- | --- | --- | --- |
| — | — | — | — | NOT RUN |

Android remains secondary: its M0 checklist is [DEVICE-TESTING.md](DEVICE-TESTING.md).
