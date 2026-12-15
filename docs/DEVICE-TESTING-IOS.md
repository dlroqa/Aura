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

## M1 entry security gate — owner checklist (P-1…P-7, build from `milestone/m01-security-gate`)
Only gate items; foundation rows (U/S/L/D) are **not** repeated. Prerequisite: `docs/DEPLOYMENT.md`
§1–§2 done (Tailscale on the Mac and iPhone, server on loopback, `tailscale serve --bg`), and
`scripts/check-deployment.sh <origin>` output saved. Install: `IOS-DISTRIBUTION.md` → *Updating an
existing Xcode installation* (this build adds Swift files: use the `git stash` / `git stash pop`
step to keep your Team). Never put the token or the full ts.net address in a screenshot you share.

| # | Steps | Expected | Gate |
| --- | --- | --- | --- |
| P-1 | Settings → *Security & pairing*: enter `https://<machine>.<tailnet>.ts.net` and a freshly issued token → *Pair* | "Paired with https://… as “Owner iPhone”"; token field empty | G-1, G-3, G-9 |
| P-2 | Force-quit Aura, reopen → Settings | Still paired (Keychain); *Check connection* keeps it paired | G-1 |
| P-3 | Lock the iPhone for 1 min, unlock, open Aura → *Check connection* | Still paired | G-1 |
| P-4 | On the Mac: `… tokens revoke <id>` → in Aura *Check connection* | "The server no longer accepts this device (revoked)…"; pairing form shown again | G-3, G-8 |
| P-5 | Pair form with `http://<mac-lan-ip>:8000` + any token | "The server address must start with https://."; nothing paired | G-4 |
| P-6 | Without enabling it: Siri "start a lock screen check with Aura" while locked. Then Settings → enable *Voice activation while locked* and repeat; stop with the Action button / Shortcut while locked | Off: Siri reports that voice activation while locked is turned off, no microphone. On: session starts as in L-2/L-3; stop works while locked | G-7 |
| P-7 | Turn the Tailscale VPN **off** on the iPhone, use cellular, open the ts.net address in Safari | Does not load (not reachable outside the tailnet) | G-5 |

Report: iOS version, commit, P-1…P-7 PASS/FAIL with the on-screen text, and the
`check-deployment.sh` output (no tokens). P-1 also proves the `Authorization` header is sent by the
native client (a 200 from `/api/session` is impossible without it).

## Results log
| Date | Commit / build | Device / iOS | Tester | Result |
| --- | --- | --- | --- | --- |
| 2026-12-09 | `705d875` (build number not reported) | iPhone 15 Pro Max / iOS not reported | Owner | Summary report, verbatim: Installation PASSED; Application interface PASS; Appearance PASS; Microphone permission PASS; Microphone capture PASS; Siri activation PASS; Background audio PASS; Locked-screen activation PASS; Live Activity PASS; **Hands-free termination FAIL**. Per-row (U/S/L) mapping, session reports and the failure details are pending — see notes below |
| 2026-12-10 | `87b39c1` (Xcode physical-device build) | iPhone 15 Pro Max / iOS 26.6.2 | Owner | **U-1, U-2, U-3a, U-3b, U-4 PASSED.** U-1…U-3 owner-confirmed; U-4 instrumented (two probe reports). See *2026-12-10 — U-series on `87b39c1`* below |
| 2026-12-14 | Deployment of `80b5c2c` on the MacBook Air (temporary host); no app build involved | MacBook Air + iPhone 15 Pro Max (Safari) | Owner | **Deployment network verification (G-5): PASS (owner-reported).** P-7 observation matches the expected result. **No native app row (P-1…P-6) run yet.** See *2026-12-14 — deployment network verification* below |
| 2026-12-14 | `cb7bef5` (signed Xcode physical-device build; app and server code = `359f55b` = deployed `80b5c2c`) | iPhone 15 Pro Max / iOS 26.6.2 | Owner | **P-1…P-7 PASS (owner-reported observations).** See *2026-12-14 — M1 entry security gate P-1…P-7* below |
| 2026-12-14 | `cb7bef5` (same signed Xcode build, re-installed over itself) | iPhone 15 Pro Max / iOS 26.6.2 + MacBook Air | Owner | **E-1 PASSED, E-2 RESOLVED, E-3 PASSED (owner-reported).** See *2026-12-14 — supplementary evidence E-1…E-3* below |

### 2026-12-14 — deployment network verification (owner, G-5)
Owner-reported on the MacBook Air (temporary test host, KI-027) and the iPhone 15 Pro Max. Screenshots
were captured by the owner and are not committed (they may show the ts.net address). Diagnostic data
only. This is **network evidence only**: Safari reachability does not exercise the native app, so it
does **not** count towards P-1…P-6.

`scripts/check-deployment.sh` on commit `80b5c2c`, exit code **0**:
- Docker backend running and healthy; listener `127.0.0.1:8000` only.
- Tailscale Serve HTTPS 443 configured for Aura; the existing Serve handler on port 8735 preserved;
  no Funnel.
- `/api/health` over HTTPS with normal certificate verification: PASS.
- `/api/session` without a token: HTTP 401.
- **LAN check: silently skipped** (`ipconfig getifaddr` returned nothing, so the loop printed nothing
  and the exit code stayed 0). Recorded as KI-028. Replaced by the manual checks below.

Supplementary LAN isolation (manual, owner): `ifconfig` showed `en0` active with a LAN IPv4 address
and an IPv6 link-local address.

| Check | Result |
| --- | --- |
| Loopback positive control (`http://127.0.0.1:8000/api/health`) | HTTP 200, curl exit 0 |
| LAN IPv4 address, port 8000 | HTTP 000, curl exit 7 (connection refused) |
| IPv6 link-local address, port 8000 | HTTP 000, curl exit 7 |
| Container health afterwards | healthy |
| iPhone on the same Wi-Fi, Tailscale disconnected, Safari to the Mac's LAN address | could not connect |

External reachability (owner, iPhone, Wi-Fi off, 5G cellular):

| Tailscale on iPhone | Safari to `https://<machine>.<tailnet>.ts.net/api/health` | Meaning |
| --- | --- | --- |
| Disconnected | "server could not be found" | **P-7 expected result observed** (not reachable outside the tailnet) |
| Connected | Expected JSON: `status` ok, `service` aura-server, `version` 0.0.1, `api_version` 1, `text_conversation` / `voice` / `duplex` / `memory` false | Positive control: endpoint reachable through the tailnet |

Status: G-5 owner evidence **complete (owner-reported)**: script output + manual LAN isolation + P-7.
P-7 is a Safari check by design and does not depend on the app build. P-1…P-6 were **NOT RUN** at
this point (run later the same day, next section).

### 2026-12-14 — M1 entry security gate P-1…P-7 (owner)
Owner-reported physical-device observations. Recorded as supplied: no screenshots, diagnostic
messages, build numbers or instrumented reports were provided, and none are added here. Signing
identifiers, the ts.net address and tokens are deliberately not recorded.

Environment (owner-reported): branch `milestone/m01-security-gate`, commit
`cb7bef5057eee7bd19c0678e2f1a1223153211b6`; iPhone 15 Pro Max, iOS 26.6.2; Xcode 27.2 (27B52);
direct signed Xcode physical-device build; Node.js 26.15.0 (arm64), npm 11.21.3; backend Aura Server
0.0.1 on the MacBook Air (temporary host, KI-027) behind private Tailscale Serve HTTPS. Code identity
(VERIFIED FACT, `git diff --name-only`): no file outside `docs/` and `*.md` differs between `359f55b`
(automated validation), `80b5c2c` (deployed server) and `cb7bef5` (installed app).

Installation (owner-reported): `npm ci`, production web build and `cap sync ios` succeeded;
lockfile unchanged. The existing Apple Developer Team was set on all four Xcode targets. The local
`project.pbxproj` diff was reviewed by the owner: 8 `DEVELOPMENT_TEAM` additions and 11 redundant
group-name deletions with their paths preserved; no application source, entitlements, bundle
identifier or deployment target change. This local diff is **not committed**. The Mac's original
`stash@{0}` is preserved. The signed app installed and launched.

| # | Result | Owner observations (as reported) |
| --- | --- | --- |
| P-1 | **PASS** | Native HTTPS pairing succeeded; device identified as "Owner iPhone"; server connection successful; backend version 0.0.1; initial connection latency 567 ms; pairing form no longer displayed |
| P-2 | **PASS** | Force-quit and reopened; pairing persisted; *Check connection* succeeded; no new token required |
| P-3 | **PASS** | Locked 60 s, unlocked, *Check connection*: still paired |
| P-4 | **PASS** | Server-side token revocation; the native app rejected the revoked credential; no backend restart needed |
| P-5 | **PASS** | Pairing with an insecure `http://` address and a dummy token: address rejected |
| P-6 | **PASS** | OFF: voice activation blocked, no Aura microphone capture. ON: voice activation works, Live Activity appears, *Stop Aura* works while locked |
| P-7 | **PASS** | Recorded earlier the same day (previous section): Tailscale off on cellular → not reachable; on → reachable |

Not reported, so not claimed: the exact on-screen texts of P-4 and P-5 (checklist expected texts
are in the table above), whether the pairing form reappeared after P-4, the Siri response text in
P-6 OFF, and certificate details (issuer, validity) for G-9. P-1 implies that the `Authorization`
header was sent (KI-026): `/api/session` returns 401 without it (CI-verified, pytest).

Observed Xcode warnings (owner-reported; non-blocking): see KI-029. The four compiler warnings also
appear in the iOS CI build log of run 49448392259 (VERIFIED FACT).

Notes on the 2026-12-09 report (agent, no interpretation added to the owner's statuses):
- The summary categories are not mapped onto individual rows until the owner confirms which
  procedure each covered. In particular "Locked-screen activation" may be S-3 (Siri, then unlock) or
  L-2/L-3 (lock-screen check without unlock) — these are different capability levels (L1 vs L3).
- "Hands-free termination: FAIL" is recorded as **FAILED**; the path(s) that failed (Siri "stop talking
  to Aura", swiping the Live Activity away, End button, time limit) and the session report
  `endReason`/`events` are needed to reproduce and find the root cause (KI-022).

### 2026-12-14 — supplementary evidence E-1…E-3 (owner)
Owner-reported, recorded as supplied. Closes the evidence gaps of the final gate report
(`HANDOFF.md`). No screenshots, tokens, signing identifiers or the ts.net address are recorded.
Diagnostic data only.

**E-1 — token persistence across an install-over (G-1): PASSED.**
- Mac preflight: local commit `cb7bef5`; only `project.pbxproj` locally modified (signing; not
  committed); original `stash@{0}` preserved; Aura Docker container running and healthy; backend
  bound to `127.0.0.1:8000`.
- iPhone preflight: Tailscale connected; the pairing form was showing before the test; voice
  activation while locked OFF.
- Procedure: a fresh diagnostic token was issued; Aura was paired; the same validated build was
  re-installed through Xcode **without deleting the existing app**.
- Result: the owner confirms Aura **remained paired** afterwards.
- Classification: **owner-confirmed same-build install-over credential persistence.** This is **not**
  a different-version upgrade test. No *Check connection* or other connection-check result after the
  re-install was reported, so none is recorded.

**E-2 — certificate evidence (G-9): RESOLVED** (previously established, owner-reported).
Issuer Let's Encrypt YE1; expires 2027-03-03 04:17:37 GMT; normal HTTPS certificate validation
succeeded; HTTPS `/api/health` returned 200; native authenticated pairing succeeded (P-1). No
additional certificate test was required or run.

**E-3 — tailnet administration (G-5, KI-027): PASSED** (owner, admin console). No outstanding user
invitations; no users besides the owner, including users without devices; one human owner; device
approval required; no pending device approvals visible; the Mac is not shared with external users.
KI-027 stands: the temporary tailnet configuration does **not** enforce device-specific network
isolation.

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

### 2026-12-10 — KI-022 diagnostic retest on `87b39c1` + supplemental tests A–D (owner)
Device iPhone 15 Pro Max, **iOS 26.6.2**, commit **`87b39c1`** installed from Xcode (physical
device), app version 0.0.1 build 1. No rebuild and no code change between rows. Process ID **2435**
and controller instance **`D5AA98E5-FA87-4BE7-93D4-B75FFB157DE9`** for all rows. Timestamps are UTC,
2026-12-10.

**Evidence type.** Every value below was **extracted** from the diagnostic JSON that the owner copied
in the app after each test (session reports and `stopIntents` records) and supplied with the
owner's observations. These are extracts, **not complete verbatim raw JSON files**. The owner cleared
the diagnostics between tests, so the historical reports are **not** assumed to be still on the
phone. Tally of the ten tests: 7 PASS, 2 FAIL (D-4a, D), 1 AMBIGUOUS (D-6). Six active sessions
were ended by an external stop intent (D-5a, D-5b, L-2/L-3, A, B, C).

#### Six-row retest (run first, in this order)

| ID | Test | Owner result | Key evidence (extracted) |
| --- | --- | --- | --- |
| **D-4a** | Unlocked, session started with the app button, Shortcuts → Stop Aura | **FAILED.** Microphone did not stop, no iOS message | Session `9742852E-EA2E-4302-83BE-34070FF58949`, `source: app-button`, 03:10:48.028Z → 03:12:38.354Z (110326 ms), `endReason: user` (owner ended it). Frames 1716224, background 1019904, locked 0. Initial route **BluetoothHFP → BluetoothHFP**, 16000 Hz, `.voiceChat`, voice processing true. **`stopIntents: []`**. Report 03:12:45.826Z. Route events below |
| D-4b | Unlocked, **no** session, Shortcuts → Stop Aura | **PASS.** "No active Aura session was found, so nothing was stopped." | Invocation `81205E8E-A24D-48F8-8EC2-5CFCF525F9C2`, 03:33:29.297Z → .299Z (2 ms), mode `background`, app state `background`, controller `idle`, `sessionFound: false`, `terminationRequested: true`, `microphoneStopped: false`, outcome `no-active-session`. Same process and controller as the active sessions. No false success |
| D-5a | Unlocked, app-button session, Home, **Action button** | **PASS.** Mic stopped, "Aura stopped listening." | Session `160414D6-2348-479F-B3AA-AE4D737B47C8` (16907 ms, frames 782400, background 441600, locked 0, MicrophoneBuiltIn → Speaker, 48 kHz). Invocation `754FFCD1-3433-4023-BADC-48F4966B055F`, 03:38:16.855Z → .975Z (120 ms), `sessionFound: true`, `microphoneStopped: true`, `stopped` / `stop-intent`, active = ended session id |
| D-5b | App-button session, **locked**, Action button while locked | **PASS.** Mic stopped without unlocking, "Aura stopped listening." | Session `E30A8E7E-B610-4BA0-B152-08D8F646EFC5` (25054 ms, frames 1171200, background 1032000, **locked 1027200**, device-lock event at 3.531 s, MicrophoneBuiltIn → Speaker, 48 kHz). Invocation `D0375FB3-9E2E-43E6-9A2E-3A6A6C50C4B0`, 03:42:17.223Z → .357Z (134 ms), `deviceLock: locked`, `protectedDataAvailable: false`, `stopped` / `stop-intent` |
| L-2/L-3 | Locked: "Hey Siri, start a lock screen check with Aura." Speak, then Action button (still locked) | **PASS.** Mic started while locked, no unlock, Live Activity appeared; Action button stopped mic, Live Activity ended, "Aura stopped listening." | Session `4F8EF59C-4DC0-4B1C-A5E9-78255A2A322F`, `source: audio-recording-intent`, start app state `background`, **`protectedDataAvailable: false` at start**, 03:45:12.395Z → 03:45:43.057Z (30662 ms). Frames 1444800 = background 1444800 = **locked 1444800**, 301 buffers, peak −9.4 dBFS, RMS −26.5 dBFS, MicrophoneBuiltIn → Speaker, 48000 Hz × 1 ch, `.playAndRecord` / `.voiceChat`, voice processing true. Events: 0.270 s routeChange reason 3, 0.271 s routeChange reason 8 (both in=[MicrophoneBuiltIn] out=[Speaker]), 0.272 s `liveActivityStarted`, 0.405 s `engineRestarted` 48000 Hz × 1 ch. Stop: invocation `D79BE4FB-A337-4EA4-8DC0-A9C48728F216`, 03:45:42.941Z → 03:45:43.117Z (176 ms), mode/app state `background`, controller `active`, locked, `protectedDataAvailable: false`, `sessionFound: true`, `microphoneStopped: true`, Live Activities 1 → 0, coupled, termination `completed`, `stopped` / `stop-intent`, active = ended session id. Report 03:46:53.887Z |
| D-6 | Locked: "Hey Siri, talk to Aura." | **AMBIGUOUS / PARTIAL.** Mic did not start while locked; unlock required; Siri asked "Do you want to use Aura or Phone?" | `sessions: []`, `stopIntents: []`, controller `idle`; `lastReport` still the L-2/L-3 session. Report 03:50:23.144Z. Because of the Siri disambiguation prompt, the authentication behaviour of `StartConversationIntent` **cannot be verified** from this row |

D-4a route events (session-relative): 2.156 s routeChange reason 3, 2.160 s reason 4, 2.161 s
reason 1 (all in=[BluetoothHFP] out=[BluetoothHFP]); 2.269 s `engineRestarted` 16000 Hz × 1 ch;
11.741 s `enteredBackground`; **33.235 s routeChange reason 4 in=[MicrophoneBuiltIn]
out=[BluetoothHFP]**; 75.598 s `enteringForeground`. Reason codes are the raw values Aura records
and are not interpreted here.

#### Supplemental tests A–D (run after the six rows)

| ID | Test | Owner result | Session ID | Invocation ID | Route in → out | Session ms / frames / background frames | Invoked → completed (exec ms) | Outcome / endReason |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | Active session, Shortcuts → Stop Aura, built-in audio | **PASS** — mic stopped, iOS showed "Aura stopped listening." | `208CFDED-9D8F-465D-86FD-08D115603865` | `0AF4FEEB-9E46-40F7-B7A8-E5DB9779E193` | MicrophoneBuiltIn → Speaker, 48 kHz | 16956 / 782400 / 480000 | 03:53:36.447Z → 03:53:36.639Z (192) | `stopped` / `stop-intent`; session found, mic stopped; active = ended session id |
| B | AirPods connected, Shortcuts → Stop Aura | **PASS** (termination). Bluetooth audio: **inconclusive** — not an HFP microphone test | `4B73B3A2-9AFC-4BD1-BD6B-0C79B363F12B` | `A95E2589-B685-4CE2-85CA-0AFBB66EB0F4` | MicrophoneBuiltIn → Speaker, 48 kHz | 45645 / 2160000 / 1387200 | 03:57:27.069Z → 03:57:27.199Z (130) | `stopped` / `stop-intent` |
| C | AirPods routing verification, Shortcuts → Stop Aura | **PASS** (termination) | `B47E0062-F95B-41FC-80B2-192D7C590926` | `C93F1909-12A0-480D-B36C-D654CA616DEA` | MicrophoneBuiltIn → **BluetoothHFP**, 48 kHz, `.voiceChat`, voice processing true | 13810 / 590400 / 364800 | 04:01:33.869Z → 04:01:34.182Z (313) | `stopped` / `stop-intent` |
| D | "Hey Siri, stop talking to Aura." Built-in audio, session started with the app button, then Aura sent to background | **FAIL** — Siri did not respond, no iOS response, mic kept running; owner ended it manually | `A1B0922C-AEFA-46D3-8864-41E7CC147691` | — (**`stopIntents: []`**, no invocation recorded) | MicrophoneBuiltIn → Speaker, 48 kHz, `.voiceChat`, voice processing true | 26051 / 1219200 / 796800 (locked 0) | Started 04:06:26.443Z; background at 4.909 s; foreground at 21.518 s; ended 04:06:52.494Z; report 04:06:55.889Z | — / `user` |

C route events: 1.039 s routeChange reason 3, 1.040 s reason 8 (both in=[MicrophoneBuiltIn]
out=[BluetoothHFP]); 1.188 s `engineRestarted` 48000 Hz × 1 ch; 5.936 s `enteredBackground`. Final
recorded format MicrophoneBuiltIn → BluetoothHFP, 48000 Hz, `.voiceChat`, voice processing true. C
does **not** establish AirPods microphone capture or Bluetooth conversational playback.

#### Agent reading (owner statuses unchanged; analysis in `validation/m0.1-ki022-termination.md` §9)
- **D-4a stays FAILED.** No stop-intent invocation was recorded. The successful retests below are
  recorded separately and do not change it. Cause unresolved. Monitor for recurrence (KI-022).
- `StopConversationIntent` worked in six active-session terminations (MEASURED RESULT,
  instrumented): Shortcuts (A, B, C: 130–313 ms), Action button unlocked (D-5a, 120 ms), locked
  (D-5b, 134 ms) and locked with a coupled Live Activity (L-2/L-3, 176 ms). D-4b shows no false
  success without a session. These results show the intent works under the tested conditions. They
  do not rule out every intermittent Aura defect: D-4a remains unexplained.
- D and D-4a: `stopIntents: []` means **no invocation was recorded**. Because `perform()` writes a
  `pending` record before stopping, this is strong evidence that Aura's intent code did not run.
  It is not absolute proof: a failure of the instrumentation or of its persistence cannot be
  categorically excluded.
- Bluetooth: D (Siri voice stop) failed with built-in audio, so Bluetooth is **not necessary** for
  the Siri-voice failure. Whether the HFP route played a role in D-4a is **unresolved**.
- L-2/L-3: instrumented locked-screen **initialisation** in a warm process (same pid 2435 as the
  earlier rows). It is not only the continuation of a session started while unlocked. A cold-process
  locked start is not covered.
- D-5b also gives instrumented evidence for S-5 (capture continues after locking a running
  session: `lockedFrames` 1027200).
- KI-024: AirPods routing is inconsistent. D-4a started with an HFP input; B used the built-in mic with
  AirPods connected. D-4a (33.2 s) and C ended up with built-in in → HFP out. Deferred to M2.

### Owner checklist — U-1…U-4 on `87b39c1` (exit criterion 2) — completed 2026-12-10, results in the next section
VERIFIED from source: between `705d875` and `87b39c1` neither the theme code
(`apps/web/src/lib/theme.ts`, `localStorage` key `aura.theme`) nor `Info.plist` (microphone purpose
text) changed (`git diff 705d875 87b39c1` empty for both).

| # | Do (about 3 minutes in total) | Record |
| --- | --- | --- |
| U-1 | Open Aura | Talk screen, "Standby", tabs Talk/History/Memory/Settings, light/dark follows the system: PASS/FAIL |
| U-2 | Nothing to run: iOS shows the permission prompt only once per installation, and it was already granted on `705d875`. Confirm that the 2026-12-09 "Microphone permission PASS" meant the iOS prompt with Aura's purpose text appeared on the first mic-button tap | yes / no / don't remember |
| U-3a | Settings → Theme → **Dark**, swipe Aura away in the app switcher, reopen | Still dark: PASS/FAIL. Then set the theme back as you like |
| U-3b | Theme kept when a newer build is installed over the existing one | See below |
| U-4 | Settings → **Run probe**, once silent, once speaking | `"platform": "ios"`, `captured: true`, `rmsDbfs` higher when speaking: PASS/FAIL (paste the two JSON results) |

**U-3b (update persistence).** No record shows that a non-default theme was set on `705d875` and
was still set after `87b39c1` was installed over it. This cannot be established afterwards from the
existing evidence. Relaunch persistence (U-3a) is a different property and does not substitute.
Smallest options (owner chooses):
1. **Verify now (about 2 minutes, no new code):** with Dark set, install the current branch head
   from Xcode over the installed app (Run, without deleting the app), then open Aura. Still dark →
   *install-over persistence PASS (same app code)*. This exercises the same install-over path and
   bundle id, but not a code change, so it is recorded with that limitation.
2. **Defer explicitly:** record U-3b as DEFERRED to the first install of the next milestone build
   over `87b39c1`, which is a real version update.

(Outcome: neither option was needed. The owner confirmed U-3b directly for the real update
`705d875` → `87b39c1`. See below.)

### 2026-12-10 — U-series on `87b39c1` (owner)
Device iPhone 15 Pro Max, **iOS 26.6.2**, installed commit **`87b39c1`**, installed with an **Xcode
physical-device build**. Owner statement: "All U-series UI acceptance requirements have now been
satisfied."

| # | Owner result | Evidence type | Notes |
| --- | --- | --- | --- |
| U-1 | **PASSED** — application launch | Owner-confirmed observation; no screenshot | — |
| U-2 | **PASSED** — microphone permission prompt | Owner-confirmed observation; no screenshot | iOS shows the prompt once per installation. The checklist asked the owner to confirm the first-tap prompt with Aura's purpose text, and the owner confirmed it. Both probe reports show `permission: granted`. This supports the permission **state**, not the prompt itself |
| U-3a | **PASSED** — theme kept after relaunch | Owner-confirmed observation; no screenshot | — |
| U-3b | **PASSED** — theme kept when `87b39c1` was installed over `705d875` | Owner-confirmed observation; no screenshot | A real version update, Xcode install-over. This supersedes the earlier note that U-3b "cannot be established from the existing evidence": the owner has now supplied the observation |
| U-4 | **PASSED** — native audio probe | **Instrumented**: two probe JSON reports (verbatim below); owner confirmed speaking throughout the second probe | See the measurements below |

**U-4 raw reports (verbatim, as supplied by the owner; key order as pasted).**

Baseline probe:
```json
{
  "permission": "granted",
  "channelCount": 1,
  "platform": "ios",
  "peakDbfs": -56.2,
  "sampleRate": 48000,
  "durationMs": 1416,
  "details": {
    "outputs": "Speaker",
    "events": 3,
    "frames": 38400,
    "mode": "AVAudioSessionModeVoiceChat",
    "endReason": "probe-complete",
    "category": "AVAudioSessionCategoryPlayAndRecord",
    "inputs": "MicrophoneBuiltIn"
  },
  "captured": true,
  "echoCancellation": true,
  "rmsDbfs": -69
}
```

Speaking probe (owner confirmed speaking throughout):
```json
{
  "details": {
    "outputs": "Speaker",
    "inputs": "MicrophoneBuiltIn",
    "frames": 43200,
    "mode": "AVAudioSessionModeVoiceChat",
    "endReason": "probe-complete",
    "category": "AVAudioSessionCategoryPlayAndRecord",
    "events": 3
  },
  "platform": "ios",
  "captured": true,
  "permission": "granted",
  "durationMs": 1541,
  "rmsDbfs": -21.4,
  "sampleRate": 48000,
  "peakDbfs": -1,
  "channelCount": 1,
  "echoCancellation": true
}
```

**U-4 measurements (MEASURED RESULT, from the reports above).**

| Measurement | Baseline | Speaking | Increase |
| --- | ---: | ---: | ---: |
| RMS dBFS | −69.0 | −21.4 | +47.6 dB |
| Peak dBFS | −56.2 | −1.0 | +55.2 dB |
| Captured frames (48 kHz) | 38400 (0.80 s) | 43200 (0.90 s) | — |

U-4 expected `"platform": "ios"`, `captured: true` and a higher `rmsDbfs` when speaking. All three are
met. Both probes ended `probe-complete` on `MicrophoneBuiltIn` → `Speaker`, `.playAndRecord` /
`.voiceChat`, 48 kHz × 1 ch, with no `error` key.

Interpretation limits (agent; the owner's statuses are unchanged):
- `echoCancellation: true` is serialised from the session's `voiceProcessing` flag
  (`SessionJSON.swift` `probe`). It shows that voice processing was **enabled**. It does not measure
  how well echo cancellation works.
- The probe reports contain no commit or build identifier. The link to `87b39c1` is the owner's
  statement about the installed build.
- The speaking peak of −1.0 dBFS is close to full scale, so the loudest samples may have clipped.
  No M0.1 requirement concerns peak level. Recorded as an observation for M2 voice-input tuning,
  not as a failure.
- Frames divided by the sample rate (0.80 s / 0.90 s) are shorter than `durationMs` (1416 / 1541 ms).
  The reports do not show where the gap comes from. ENGINEERING HYPOTHESIS, not verified: session
  start-up and the engine restart (3 events each) account for it. This does not affect U-4.

### Device checklist reconciliation (all owner evidence to 2026-12-10)
Statuses are the owner's, where given. "Evidence" names the source; *owner summary* = the
2026-12-09 category summary on `705d875`, not mapped to rows.

| Row | Evidence | Status recorded |
| --- | --- | --- |
| U-1, U-2, U-3a, U-3b | Owner-confirmed observations on `87b39c1`, 2026-12-10 (U-3b: update `705d875` → `87b39c1`); no screenshots | **PASSED** (owner-confirmed) |
| U-4 | Two probe JSON reports on `87b39c1`, 2026-12-10 (RMS +47.6 dB when speaking) | **PASSED** (instrumented) |
| S-1 | Owner summary "Siri activation PASS" (`705d875`); D-6 on `87b39c1` hit a Siri disambiguation prompt ("Aura or Phone?") | Owner-reported PASS (`705d875`), not instrumented; **ambiguity on `87b39c1` noted** |
| S-2, S-4, S-6, S-7, S-8 | None | NOT RUN |
| S-3 | Owner summary "Locked-screen activation PASS" (unmapped: S-3 or L-2); D-6 AMBIGUOUS | **AMBIGUOUS** |
| S-5 | D-5b (button start, locked, `lockedFrames` 1027200, instrumented). Speaking during the locked period not stated | Evidence available; owner status not given → **owner confirms** |
| S-9(a) | B: built-in mic with AirPods connected; D-4a: HFP input at start; owner: Bluetooth inconclusive | **INCONCLUSIVE → DEFERRED to M2 (KI-024, owner decision 2026-12-10)** |
| S-9(b) | Not run as specified (C's and D-4a's route changes were not a controlled connect-during-session test) | NOT RUN → DEFERRED to M2 with S-9(a) |
| S-10 button | 2026-12-09 report (instrumented), D-4a/D ended `user` | PASSED |
| S-10 Siri | FAILED 2026-12-09 (×2, owner) and D (instrumented, no invocation) | **FAILED → DEFERRED LIMITATION to M2 (KI-022, owner decision)** |
| S-10 time limit | 2026-12-09 owner-reported PASS, no JSON | Owner-reported PASS |
| S-11 | Action button **stop** verified (D-5a/b). Action-button **activation** ("Talk to Aura", what S-11 specifies) not tested on `87b39c1` | **NOT RUN** (the stop path is covered by D-5) |
| L-1, L-4, L-7, L-8 | None (L-2/L-3 session lasted 30.7 s, not the 60 s of L-4) | NOT RUN |
| L-2, L-3 | Retest row L-2/L-3 (instrumented, warm process) | **PASSED** |
| L-5 | Live Activity appeared (L-2/L-3; summary "Live Activity PASS"); content/privacy check not stated | Owner-reported partial → **owner confirms** the content shown |
| L-6a, L-6b, L-6d | 2026-12-09 owner-reported PASS (`705d875`), no JSON; L-6b unlock prompt not stated | Owner-reported PASS |
| L-6c | Siri voice stop: as S-10 Siri | **FAILED → DEFERRED to M2** |
| L-6 (Action button) | L-2/L-3 stop: mic + Live Activity ended together, locked (instrumented) | PASSED (additional path) |
| D-4a / D-4b / D-5a / D-5b / D-6 | Above | FAILED / PASS / PASS / PASS / AMBIGUOUS |
| Earlier D-5a/b (2026-12-09, `705d875`) | Owner-reported FAILED, no JSON | FAILED (history; not overwritten by the `87b39c1` results) |

NOT RUN rows are allowed by exit criterion 2 ("any status, honestly"). They stay NOT RUN unless the
owner runs them.

Android remains secondary: its M0 checklist is [DEVICE-TESTING.md](DEVICE-TESTING.md).
