# Project state

| Field | Value |
| --- | --- |
| Current milestone | M0 + M0.1 — Foundation & iOS-first readiness (`docs/milestones/M0.1.md`) |
| Platforms | **iOS primary**, Android secondary, PWA |
| Version | 0.0.1 (release candidate) |
| Branch | `milestone/m00-foundation` (not merged; no PR opened) |
| Acceptance state | **DEVICE ACCEPTANCE PENDING** (iPhone primary; Android checklist also pending) |
| Last accepted release | none |
| M1 | **Not started** — needs owner acceptance or explicit authorisation, and ADR-0007 (secure transport + auth) |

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

Not run anywhere: Siri, real microphone, locked device, Bluetooth, TestFlight upload, signed build,
Android emulator, secret scanning, full dependency audit, benchmarks.

## Device acceptance
PENDING. Owner: install via Xcode or TestFlight (`docs/IOS-DISTRIBUTION.md`), run
`docs/DEVICE-TESTING-IOS.md` (U-1…U-4, S-1…S-11). Android: `docs/DEVICE-TESTING.md`.

## Blockers
- TestFlight: owner account setup (App ID, App Store Connect record, API key, `testflight` environment) and per-run authorisation.
- Secret scanning workflow: drafted (`.github/workflows/security.yml`, uncommitted) — owner decision (see HANDOFF).
- ADR-0007 (secure transport + auth) not implemented — M1 gate.
- Haru / Memorilla execution needs a GPU host (KI-007). Not needed for M0/M0.1.

## Immediate next action
Owner: (1) confirm test iPhone model and iOS version (≥ 26.0 required); (2) install and run the iPhone
matrix; (3) decide on the secret-scanning workflow; (4) optionally complete TestFlight setup and
authorise an upload. Agent: wait; do not start M1.
