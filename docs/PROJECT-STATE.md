# Project state

| Field | Value |
| --- | --- |
| Current milestone | M0 + M0.1 — Foundation & iOS-first readiness (`docs/milestones/M0.1.md`) |
| Platforms | **iOS primary**, Android secondary, PWA |
| Version | 0.0.1 (release candidate) |
| Branch | `milestone/m00-foundation` (not merged; no PR opened) |
| Acceptance state | **DEVICE ACCEPTANCE PENDING** (M0.1 **not** accepted). **All M0.1 exit criteria except owner acceptance (criterion 5) are met** (criteria 3 and 4 by owner scope decision, not by completed work). **U-1…U-4 PASSED on `87b39c1`** (2026-12-10, iOS 26.6.2, Xcode install): U-1, U-2, U-3a, U-3b owner-confirmed (no screenshots); U-4 instrumented (two probe reports, RMS −69.0 → −21.4 dBFS). 2026-12-10 retest on `87b39c1` (iOS 26.6.2, ten instrumented tests: 7 PASS / 2 FAIL / 1 AMBIGUOUS): `StopConversationIntent` ended sessions 6× (Shortcuts, Action button unlocked/locked, locked with Live Activity); **D-4a FAILED** (kept, unresolved); Siri-voice stop: no invocation recorded; L-2/L-3 locked start PASSED (instrumented, warm process); D-6 AMBIGUOUS. **Owner scope decisions 2026-12-10** (`milestones/M0.1.md`): KI-022 deferred limitation (Siri-voice stop → M2), KI-024 → M2, security → M1 entry gate. Remaining: owner acceptance. Earlier: D-1…D-6 (2026-12-09, iOS 26.6.2): D-5 Action-button stop FAILED; KI-022 now points to the stop intent (validation/m0.1-ki022-termination.md §7). Earlier: first owner results 2026-12-09 (iPhone 15 Pro Max, `705d875`): 9 categories PASS, **hands-free termination FAILED** (KI-022). Diagnostic report same day: only **Siri** termination fails (Siri does not respond while a session is active, locked and unlocked); Live Activity dismissal, End button, time limit, app button PASS. Android checklist pending |
| Last accepted release | none |
| Release candidate | **`87b39c1`** (KI-022 diagnostic build; docs-only commits after it). Automated validation: CI ✓ (48398465449), Security ✓, iOS ✓ 44/44 on code-identical `0b287f0` (48441090018); earlier iOS attempts hit KI-023. Previous: `705d875` (installed on the owner's iPhone) |
| M1 | **Not started** — needs owner acceptance or explicit authorisation; then the **mandatory M1 entry security gate** G-1…G-9 must pass before any conversation work or real conversational data |

## Implementation status
M0: see `docs/milestones/M0.md`. M0.1 requirement table R1–R13: `docs/milestones/M0.1.md`.
Conversation, voice replies, memory and wake word are **not implemented**. On iOS, a "session" is an
on-device audio diagnostic (levels only, nothing recorded or sent), started by the mic button or Siri.

## Verified build & test status (GitHub Actions — authoritative)
| Run | Commit | Result |
| --- | --- | --- |
| CI [48227310307](https://github.com/dlroqa/Aura/actions/runs/48227310307) | `330b2dc` | M0: 5/5 jobs ✓ (Playwright 93 passed / 2 skipped) |
| iOS [48270742074](https://github.com/dlroqa/Aura/actions/runs/48270742074) | `32cd10f` | ✗ build: test targets had no product name (fixed `7e183ed`) |
| iOS [48272171908](https://github.com/dlroqa/Aura/actions/runs/48272171908) | `7e183ed` | ✗ Swift compiled; 2 test failures: **duplicate-session race** found by `testConcurrentStartsCreateOneSession` (fixed `cb9d36b`) + UI button query |
| iOS [48275803552](https://github.com/dlroqa/Aura/actions/runs/48275803552) | `cb9d36b` | ✗ 19/20: mic button exposed as Switch (`aria-pressed`) (fixed `fa8871c`) |
| **iOS [48279674552](https://github.com/dlroqa/Aura/actions/runs/48279674552)** | **`fa8871c`** | **✓ 20/20 tests (18 XCTest + 2 XCUITest), 0 skipped; App Intents metadata ✓; unsigned archive ✓** |
| **CI [48279674489](https://github.com/dlroqa/Aura/actions/runs/48279674489)** | **`fa8871c`** | **✓ web, backend, e2e (browser visual baselines unchanged), Android, docker** |

| **Security [48285307156](https://github.com/dlroqa/Aura/actions/runs/48285307156)** | `9b714ca` | ✓ first run: gitleaks 10/10 commits no leaks; actionlint clean; npm prod 0; full npm 5 pkgs (dev-only) reported; pip-audit 0 |
| iOS [48286548821](https://github.com/dlroqa/Aura/actions/runs/48286548821) | `01fc7ea` | ✗ Live Activity experiment compiled, extension embedded, 32/33: `testIntentPoliciesMatchTheDesign` pinned 2 shortcuts (design deliberately → 3; test updated + strengthened `705d875`) |
| **CI [48289831782](https://github.com/dlroqa/Aura/actions/runs/48289831782)** | **`705d875`** | **✓ 5/5 jobs: pytest 37, Vitest 20, Playwright 93 passed / 2 skipped (baselines unchanged), Android, container incl. auth smoke test** |
| **Security [48289831852](https://github.com/dlroqa/Aura/actions/runs/48289831852)** | **`705d875`** | **✓ gitleaks 15/15 commits, no leaks; actionlint clean; npm prod 0; full npm: 26 reviewed GHSAs, 0 new; pip-audit 0** |
| **iOS [48289832184](https://github.com/dlroqa/Aura/actions/runs/48289832184)** | **`705d875`** | **✓ 33/33 tests (0 skipped) incl. 12 Live Activity coordinator tests and a real-ActivityKit simulator test; metadata incl. lock-screen intent; archive: app + `AuraLiveActivity.appex` (0.0.1, build 8.1)** |
| CI [48398465449](https://github.com/dlroqa/Aura/actions/runs/48398465449) | `87b39c1` | ✓ 5/5 jobs (Node v24.22.3): Vitest 24 (20 + 4 new), Playwright 93 passed / 2 skipped (baselines unchanged), pytest 37, Android, container |
| Security [48398465289](https://github.com/dlroqa/Aura/actions/runs/48398465289) | `87b39c1` | ✓ |
| iOS [48398465370](https://github.com/dlroqa/Aura/actions/runs/48398465370) | `87b39c1` | ✗ **43/44**: Swift compiled; 41/41 XCTest incl. 10 new `StopIntentDiagnosticsTests`; UI 2/3 — new diagnostics UI test ✓ (screenshots inspected), unchanged `testLaunchRendersSharedUIAndNavigates` ✗ at `app.launch()`: XCTest never attached, app idle per spindump (KI-023). Re-run/dispatch refused to the agent token (HTTP 403) |
| **iOS [48441090018](https://github.com/dlroqa/Aura/actions/runs/48441090018)** | **`0b287f0` (docs; code = `87b39c1`)** | **✓ 44/44, 0 skipped: 41 XCTest incl. 10 `StopIntentDiagnosticsTests`; 3 XCUITest incl. diagnostics panel + copy; metadata ✓; unsigned archive build 14.1; simulator app `aura-14.1-simulator-0b287f08a853.app.zip` sha256 `a11ca61e…5afca9c` (simulator only)** |
| **iOS [48457057213](https://github.com/dlroqa/Aura/actions/runs/48457057213)** · **CI [48457057225](https://github.com/dlroqa/Aura/actions/runs/48457057225)** · **Security [48457057323](https://github.com/dlroqa/Aura/actions/runs/48457057323)** | **`371bafa` (docs; code = `87b39c1`, `git diff` outside docs empty)** | **All ✓: iOS 44/44 (41 XCTest + 3 XCUITest, log-inspected), TestFlight job skipped (not authorised); CI 5/5 incl. Android (Maven 429 cleared); Security **3/3** jobs (dependency audit, workflow lint, secret scan; an earlier draft said 4 — corrected after `gh run view`)** |
| **iOS [48472993081](https://github.com/dlroqa/Aura/actions/runs/48472993081)** · CI [48472993125](https://github.com/dlroqa/Aura/actions/runs/48472993125) · **Security [48472993060](https://github.com/dlroqa/Aura/actions/runs/48472993060)** | `79943af` (docs: U-series; code = `87b39c1`) | iOS ✓ 44/44 (41 XCTest + 3 XCUITest, 0 failures, log-inspected), archive ✓, TestFlight skipped (not authorised); Security ✓ 3/3; CI ✗ **Android only**: Maven Central HTTP 429 during dependency resolution (external, as on `0b287f0`); web, backend, e2e, container ✓. Re-run refused to the agent token ("Resource not accessible by integration") |
| CI [48441089968](https://github.com/dlroqa/Aura/actions/runs/48441089968) | `0b287f0` (docs) | ✗ Android only: Maven Central HTTP 429 (Too Many Requests) during dependency resolution — external; web/e2e/backend/container ✓; Android ✓ on `87b39c1` and `2826dba`. Security 48441089987 ✓ |
| iOS [48436695638](https://github.com/dlroqa/Aura/actions/runs/48436695638) | `2826dba` (docs; code = `87b39c1`) | ✗ 43/44: 41/41 XCTest ✓; launch UI test ✓, diagnostics UI test ✓; mic UI test ✗ — WebView accessibility tree empty after relaunch (KI-023). CI 48436695717 ✓, Security 48436695673 ✓ |
| iOS [48328334550](https://github.com/dlroqa/Aura/actions/runs/48328334550) | `84b83f7` (docs; code = `705d875`) | ✗ (previously unrecorded) 31/31 XCTest ✓, both UI tests ✗ at launch — **same failure before the KI-022 change** → KI-023 is pre-existing |

iOS run 48289832184 (`705d875`): SDK interface lines printed for `AudioRecordingIntent` (iOS 18.0),
`LiveActivityIntent`, `supportedModes` (26.0), `Activity.request(attributes:content:pushType:)`,
`end(_:dismissalPolicy:)`. Archive: `io.github.dlroqa.aura` + `io.github.dlroqa.aura.LiveActivity`,
both 0.0.1 / 8.1, MinimumOSVersion 26.0, `NSSupportsLiveActivities` true, extension point
`com.apple.widgetkit-extension`, arm64. Simulator app `aura-8.1-simulator-705d8758965d.app.zip`
sha256 `cc7c6dca…c74d334c` (**simulator only**). Launch screenshots render the same UI as `fa8871c`.

iOS run 48279674552 details (from logs): Xcode 27.2 (27B52), Swift 6.4.2, macOS 27.0.1, iPhone 17
simulator iOS 27.2. `Metadata.appintents` contains `StartConversationIntent`, `StopConversationIntent`
and both "Talk to" / "Start a conversation with" phrases. Unsigned Release archive: bundle id
`io.github.dlroqa.aura`, version 0.0.1, build 4, MinimumOSVersion 26.0, display name Aura,
`UIBackgroundModes` audio, microphone purpose string present, arm64. This Xcode's `xcodebuild -help`
lists `-authenticationKeyPath/-ID/-IssuerID`, `-allowProvisioningUpdates` and `app-store-connect`.
Simulator UI test: mic button → native session **started** on simulated input and ended by the user
(screenshots `ios-session-active`, `ios-session-ended`); the level meter stayed empty. This is **not**
microphone, Siri or lock evidence.

Artifacts (run 48279674552): `ios-screenshots-<sha>` (UI-test screenshots of all screens and the
session, launch light/dark), `ios-test-results-<sha>` (xcresult, logs, `Metadata.appintents`,
archive Info.plist), `aura-ios-simulator-app-<sha>` (`aura-4-simulator-fa8871cc3048.app.zip`, sha256
`86eccdea…76915`; **simulator only, not installable on an iPhone**).

Not run anywhere: Siri, real microphone, locked device, lock-screen microphone start, Live Activity on
an iPhone, Bluetooth, TestFlight upload, signed build, HTTPS deployment, Android emulator, benchmarks.

## Device acceptance
PENDING (owner acceptance only). Current evidence and row-by-row reconciliation: `DEVICE-TESTING-IOS.md` →
*2026-12-10* sections, including *U-series on `87b39c1`* (U-1…U-4 PASSED, both raw probe reports). Original instructions: install via Xcode or TestFlight (`docs/IOS-DISTRIBUTION.md`), run
`docs/DEVICE-TESTING-IOS.md` (U-1…U-4, S-1…S-11, **L-1…L-8** lock-screen experiment). Android:
`docs/DEVICE-TESTING.md`. Owner summary of 2026-12-09 (iPhone 15 Pro Max, `705d875`): installation, interface, appearance,
microphone permission, microphone capture, Siri activation, background audio, locked-screen
activation, Live Activity — PASS; **hands-free termination — FAIL**. Recorded verbatim in
`DEVICE-TESTING-IOS.md` → Results log. Per-row mapping (which U/S/L rows), iOS version, build number
and session reports are still needed; acceptance cannot be recorded while a row has FAILED.

## Blockers
- TestFlight: **deferred until needed** (owner decision 2026-12-10; Xcode install is the fallback). Setup when needed: App IDs (`io.github.dlroqa.aura`, `…aura.LiveActivity`), App Store Connect
  record, API key (Admin role per forum reports, UNVERIFIED), `testflight` environment (does not exist
  yet) — and per-run upload authorisation.
- ADR-0007 remainder (KI-021): device token storage, pairing/revocation, HTTPS deployment (preferred:
  Tailscale Serve, deployment-agnostic) — **mandatory M1 entry security gate** (owner decision 2026-12-10).
- Android persistent development signing not done (KI-020) — **explicitly deferred** with Android device testing; required before Android distribution.
- Haru / Memorilla execution needs a GPU host (KI-007). Not needed for M0/M0.1.

## Remaining M0.1 exit items (2026-12-10, after owner scope decisions)
Exit criteria: `docs/milestones/M0.1.md` (updated 2026-12-10).
- Criterion 1 (iOS CI green on the RC): **met** (iOS 48457057213, code = `87b39c1`).
- Criterion 3 (R9): **met by scope decision**: moved to the M1 entry security gate; holds only while
  M0.1 stays diagnostic-only. Not completed security work.
- Criterion 4 (KI-022 disposition): **met by scope decision** (Siri-voice stop → M2; D-4a kept FAILED).
- Criterion 2: **met** (2026-12-10). U-1, U-2, U-3a, U-3b PASSED (owner-confirmed observations, no
  screenshots; U-3b on the real update `705d875` → `87b39c1`). U-4 PASSED (instrumented: two probe
  reports, RMS +47.6 dB, peak +55.2 dB when speaking). Optional, not required by any criterion: S-5
  owner status (D-5b evidence exists), L-5 Live Activity content confirmation.
- Criterion 5: **open**. Owner acceptance recorded here. Merge, tag and M1 then each need separate
  authorisation.

Deferred by owner decision 2026-12-10: Siri-voice termination → M2 (mandatory Aura-owned voice
termination); KI-024 → M2; TestFlight → when needed; Android device testing + KI-020 → before Android
distribution; KI-025 diagnostics → removed or restricted before external distribution. Still open:
KI-023 (CI flake), KI-019 (decided inside gate item G-7), KI-014/KI-017 (M5/M6 hardening).

## Immediate next action
Owner: decide on M0.1 acceptance (criterion 5). Merge to `main`, tag `v0.0.1` and starting M1 each
need separate explicit authorisation. No further device tests are requested. Agent: wait. The
proposed M1 entry security gate plan is in `HANDOFF.md` → *Proposed M1 entry-gate plan*; it is a
proposal only, nothing is started.
Previous next action (completed 2026-12-10): owner U-series checklist on `87b39c1`.
Previous next action (superseded):
KI-022 diagnostic build `87b39c1` (owner-authorised; diagnostic only, no fix): owner updates the
Xcode install (`IOS-DISTRIBUTION.md` → *Updating an existing Xcode installation*; Node ≥ 24) and runs
`DEVICE-TESTING-IOS.md` → *KI-022 diagnostic retest* (D-4a/b, D-5a/b, L-2/L-3, D-6), pasting the
copied diagnostic report after each row. Agent then interprets with validation note §8.1 and proposes
the smallest evidenced fix. KI-023 (pre-existing intermittent UI-launch failure, also on `705d875` code): the owner may re-run failed iOS jobs from the Actions UI; the agent token cannot.
Previous state (before the diagnostic build):
KI-022 (unresolved), D-1…D-6 results 2026-12-09 (iOS 26.6.2, owner-reported, no JSON): "Hey Siri"
responds during a session (D-1), Action button → Stop Aura FAILED (D-5), D-4 not run, D-2/D-3 blocked
(Type to Siri). Evidence now points to the `StopConversationIntent` path, not wake-word availability
(hypothesis). Proposed next step, **awaiting owner approval**: a diagnostic-only change to the stop
intent (record whether a session was found + intent mode; visible "no session" result), then
D-4/D-5 with JSON. Locked activation (D-6 PASS) is owner-reported only and needs an L-2/L-3
session report. Previous plan: owner runs D-1…D-5 (`DEVICE-TESTING-IOS.md`) with session reports and reports
the iOS version. These separate "voice trigger blocked while Aura's voice-processing session is
active" (hypothesis, forum-reported, not Apple-documented) from an intent defect. No code or
audio-configuration change until a root cause is evidenced. Agent then completes
`docs/validation/m0.1-ki022-termination.md` and the **owner decides** blocker vs documented
limitation (agent proposal: deferral only under the §5 conditions). ADR-0009 (Aura-owned session
lifecycle, on-device voice termination) is PROPOSED for future milestones, not scheduled.
Owner: (1) confirm iPhone model and iOS version (≥ 26.0); (2) install `705d875` (Xcode, or TestFlight
after setup + authorising an upload run) and run U, S and L rows; (3) choose the HTTPS deployment
(ADR-0007); (4) optionally enable GitHub secret scanning/push protection; (5) decide KI-020.
Agent: wait; do not start M1.
