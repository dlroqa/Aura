# Aura

[![CI](https://github.com/dlroqa/Aura/actions/workflows/ci.yml/badge.svg)](https://github.com/dlroqa/Aura/actions/workflows/ci.yml)
[![iOS](https://github.com/dlroqa/Aura/actions/workflows/ios.yml/badge.svg)](https://github.com/dlroqa/Aura/actions/workflows/ios.yml)
[![Security](https://github.com/dlroqa/Aura/actions/workflows/security.yml/badge.svg)](https://github.com/dlroqa/Aura/actions/workflows/security.yml)

A lightweight, voice-first personal AI companion with natural conversation, persistent memory,
configurable inference and private connectivity. **iOS-first.**

> **Status — v0.0.1 diagnostic foundation (M0 + M0.1, accepted 2026-12-10) plus the M1 entry
> security gate (accepted 2026-12-14).** Aura today is an installable app shell with native iOS
> audio-session diagnostics, Keychain-backed device pairing over HTTPS, a FastAPI backend and a
> CI/test pipeline. **M1A (text conversation harness, branch `milestone/m01-conversation`) is
> implemented and automatically validated, not yet accepted:** text conversations on iOS with a
> **fake provider and synthetic data only** — no real AI replies yet, no speech recognition, no
> synthesized speech, no conversational memory. Next: owner device acceptance of M1A, then M1B.
> Live status: [docs/PROJECT-STATE.md](docs/PROJECT-STATE.md).

## Vision

Aura is meant to be a companion you simply talk to throughout the day: say "Talk to Aura", speak
naturally, interrupt it, and end the conversation by voice, with the phone in your pocket or on the
table. It should remember what matters to you, under your control, and run against inference
providers you choose, over a private connection you own.

**iOS-first strategy.** The iPhone is the primary platform and the primary acceptance gate
(physical-device testing for every milestone). Android is secondary; the PWA is a convenience
client. Siri and App Intents *activate* Aura; once a session is running, Aura owns its lifecycle.
There is no continuous standby microphone on iOS.

## Core objectives

| Objective | State |
| --- | --- |
| Natural voice-first conversation (streaming STT → LLM → TTS first) | PLANNED (M1 text, M2 voice) |
| Configurable inference providers behind adapters (OpenAI-compatible first) | PLANNED (M1) |
| Lightweight modular-monolith architecture | IMPLEMENTED (foundation) |
| Native full-duplex speech via [Haru](https://github.com/higurashi-ai/Haru) | PLANNED integration (M3; needs a GPU host) |
| Independent persistent memory subsystem ("Lite Memory") | PLANNED (M4) |
| Optional [Memorilla](https://github.com/snap-stanford/memorilla) integration | PLANNED, optional (M7; needs an 80 GB GPU) |
| Hands-free activation and termination | PARTIAL: Siri/Shortcuts activation and Shortcuts/Action-button stop work under tested conditions; voice termination planned (M2) |
| Locked-screen and background conversational operation | PARTIAL: diagnostic capture only; conversation planned (M5/M6) |
| Private, secure connectivity | IMPLEMENTED (security gate, accepted 2026-12-14): Keychain pairing, revocation, HTTPS-only transport, lock-screen access policy, Tailscale Serve guide. Deployment accepted for a temporary diagnostic host only; permanent hosting pending |

Haru and Memorilla are **planned integrations**; neither is implemented or verified in Aura.

## What exists today (v0.0.1)

- Shared **React + TypeScript** UI (Talk, History, Memory, Settings; light/dark themes; accessible).
- **Native iOS shell** (Capacitor, Swift) and **Android shell** (Capacitor, Kotlin); **PWA**.
- **FastAPI backend**: health endpoint, per-device bearer-token authentication with hashed token
  storage (tokens issued from the server CLI).
- **Native iOS audio session** diagnostics: microphone capture with the `.voiceChat` mode and voice
  processing enabled; levels only — **nothing is recorded or sent**.
- **Diagnostic background capture** and **warm-process locked-screen microphone start**
  (`AudioRecordingIntent` + Live Activity), verified on an iPhone with instrumented reports.
- **Live Activity** lifecycle coupled to the session in both directions.
- Termination via **Shortcuts and the Action button** (`StopConversationIntent`), the in-app button,
  Live Activity dismissal and a time limit — under the tested conditions (see limitations).
- **GitHub Actions-first** build and test: web, backend, browser e2e/visual/a11y, Android APK, iOS
  simulator tests + unsigned archive, container smoke test, secret scan and dependency audits.

**M1A on the development branch (automated validation complete, device acceptance pending):** streamed
text conversation in the iOS app against the server's **deterministic fake provider** (synthetic data
only), server-side SQLite history with delete one / delete all, Secure Enclave proof keys enrolled with a
server-issued code, server-enforced stream leases and mid-stream revocation, tool interfaces with empty
production registries. The browser keeps no conversation history (iPhone app only).

Not implemented: a real inference provider, speech recognition, synthesized replies, memory, wake word,
production-ready locked-screen conversation.

## Screenshots

Rendered by the CI Playwright suite (WebKit, iPhone 15 viewport). Settings: security-gate commit
`cb7bef5`, artifact `screenshots-cb7bef5…` of
[CI run 49448392388](https://github.com/dlroqa/Aura/actions/runs/49448392388) (adds the *Security &
pairing* card). Talk, History, Memory: foundation commit `c5f2198`, artifact `screenshots-86bdd04…`
of [CI run 48538230444](https://github.com/dlroqa/Aura/actions/runs/48538230444); byte-identical in
the gate run. These are browser renderings of the shared UI, not device photos.

M1A on iOS (simulator, synthetic fake-provider conversation; XCUITest attachments of
[iOS run 49631446862](https://github.com/dlroqa/Aura/actions/runs/49631446862), commit `7f2a1f4`, artifact
`ios-screenshots-7f2a1f4…`; simulator, not a device photo):

| Talk with text conversation (dark) | History (dark) |
| --- | --- |
| <img src="docs/images/ios-m1a-chat-dark.png" width="160" alt="iOS Talk screen, dark theme: text conversation card with a synthetic message and the streamed synthetic reply from the fake provider, above the Standby orb"> | <img src="docs/images/ios-m1a-history-dark.png" width="160" alt="iOS History screen, dark theme: one synthetic conversation with Delete, a Delete all button and a note that server backups are not removed"> |

| Talk (light) | Talk (dark) | History (light) | Memory (dark) | Settings (light) | Settings (dark) |
| --- | --- | --- | --- | --- | --- |
| <img src="docs/images/talk-light.png" width="140" alt="Talk screen, light theme: Standby orb, server connected, microphone button, not-available-yet notice"> | <img src="docs/images/talk-dark.png" width="140" alt="Talk screen, dark theme"> | <img src="docs/images/history-light.png" width="140" alt="History screen, light theme, marked not available yet"> | <img src="docs/images/memory-dark.png" width="140" alt="Memory screen, dark theme, marked not available yet"> | <img src="docs/images/settings-light.png" width="140" alt="Settings screen, light theme: appearance, server address, security and pairing card"> | <img src="docs/images/settings-dark.png" width="140" alt="Settings screen, dark theme"> |

## Development progress

| Milestone | Status | Objective | Delivered / notes | Docs |
| --- | --- | --- | --- | --- |
| M0 — Foundation | **ACCEPTED** (2026-12-10) | Installable shell, backend, CI | UI shell, health API, PWA, Android APK, mic probe, CI | [M0](docs/milestones/M0.md) |
| M0.1 — iOS engineering readiness | **ACCEPTED** (2026-12-10, RC `87b39c1`) | iOS shell, Siri activation, native audio feasibility | iOS shell, App Intents, `.voiceChat` capture, Live Activity, locked start (warm), server auth, security workflow | [M0.1](docs/milestones/M0.1.md) |
| M1 entry security gate | **ACCEPTED** (2026-12-14, code `359f55b`) | Keychain tokens, pairing/revocation, HTTPS-only, private deployment (Tailscale Serve), lock-screen privacy policy (G-1…G-9) | CI ✓, Security ✓, iOS ✓ (66 + 4 tests, archive ATS check ✓) on `cb7bef5` [iOS 49448392259](https://github.com/dlroqa/Aura/actions/runs/49448392259); owner device checks P-1…P-7 PASS (iPhone 15 Pro Max, iOS 26.6.2) | [Acceptance](docs/milestones/M0.1.md#owner-acceptance-of-the-m1-entry-security-gate-2026-12-14) |
| M1A — Harness foundation | **AUTOMATED VALIDATION complete; DEVICE ACCEPTANCE PENDING** (steps 1–10, 2026-12-15; step 11 awaits owner approval) | Lifecycle, SSE streaming, fake inference, SQLite foundation, provider/memory/storage/tool interfaces, Secure Enclave proofs | CI ✓ · Security ✓ · iOS ✓ on `7f2a1f4` (pytest 277, Vitest 53, Playwright 138 + 2 skipped, iOS 98 XCTest + 5 XCUITest incl. the end-to-end conversation test) | [M1 specification](docs/milestones/M1.md) · [Acceptance matrix](docs/REQUIREMENTS-TRACEABILITY.md#m1a-acceptance-audit-a-1a-15-step-10-2026-12-15) |
| M1B — Personalized harness | PLANNED (starts only after M1A acceptance) | Personalization, storage tiers + iPhone cache, optional iCloud archive, internet gateway, tools, first real provider | — | [M1 specification](docs/milestones/M1.md) |
| M2 — Streaming voice & natural termination | PLANNED | Native audio → streaming STT/TTS; Aura-owned voice termination | — | [ADR-0009](docs/adr/0009-aura-owned-session-lifecycle.md) |
| M3 — Haru native full-duplex speech | PLANNED | Haru adapter, duplex audio | Needs a GPU host | [Roadmap](docs/ROADMAP.md) |
| M4 — Lite Memory | PLANNED | Local memory with correction/deletion | — | [Roadmap](docs/ROADMAP.md) |
| M5 — Supported activation | PLANNED | Siri/Shortcuts/Action-button hardening; Android wake word | — | [Roadmap](docs/ROADMAP.md) |
| M6 — Background conversation | PLANNED | Continuing sessions while locked / screen off | — | [Roadmap](docs/ROADMAP.md) |
| M7 — Optional Memorilla integration | PLANNED (optional) | Memorilla backend + recall bridge | Needs an 80 GB GPU | [Roadmap](docs/ROADMAP.md) |
| M8 — Daily-use Aura | PLANNED | Hardening, privacy, battery, release readiness | — | [Roadmap](docs/ROADMAP.md) |

## Architecture

A lightweight **modular monolith**: one shared UI, thin native layers, one backend process.
Provider-specific logic stays in adapters; memory is independent of inference. Dashed = planned.

```mermaid
flowchart LR
  subgraph Client["Client"]
    UI["Shared React UI<br/>(Web / PWA)"]
    subgraph Native["Native shells (Capacitor)"]
      IOS["iOS: App Intents, Live Activity,<br/>audio session (.voiceChat)"]
      AND["Android shell"]
    end
    UI --- IOS
    UI --- AND
  end
  TX["Secure transport<br/>device token (done) · HTTPS pairing (M1 gate)"]
  subgraph Server["FastAPI backend (single process)"]
    API["API + auth"]
    INF["Inference provider adapters"]
    MEM["Memory subsystem"]
  end
  HARU["Haru full-duplex speech"]
  MEMO["Memorilla (optional)"]
  Client --> TX --> API
  API --> INF
  API --> MEM
  INF -.-> HARU
  MEM -.-> MEMO
  classDef planned stroke-dasharray: 5 5
  class INF,MEM,HARU,MEMO planned
```

| Layer | Technology |
| --- | --- |
| UI / PWA | React 19, TypeScript, Vite, vite-plugin-pwa |
| iOS | Capacitor 9, Swift, App Intents, ActivityKit, AVAudioSession (iOS 26.0+) |
| Android | Capacitor 9, Kotlin |
| Backend | Python 3.14, FastAPI, uvicorn |
| Tests | Vitest, Playwright + axe, pytest, XCTest/XCUITest, Gradle unit/lint |
| CI | GitHub Actions (`ci.yml`, `ios.yml`, `security.yml`) |

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [ADRs](docs/adr/).

## Build and install

**Toolchain:** Node ≥ 24, Python 3.14, uv 0.13.13; iOS: Xcode 27.2 on macOS (CI runner
`xcode-27`), iOS 26.0+ device; Android: JDK 21 + Android SDK 37.

```bash
npm ci && uv sync --frozen               # install
uv run python -m aura_server             # backend on http://127.0.0.1:8000
npm run dev -w apps/web                  # UI on http://localhost:5173 (proxies /api)
docker compose up --build                # backend + built UI on http://127.0.0.1:8000 (loopback only)
```

- **Checks:** see [AGENTS.md → Everyday commands](AGENTS.md#everyday-commands).
- **PWA:** serve the built UI (`docker compose up --build`) and use the browser's install option.
- **iOS simulator:** the [iOS workflow](.github/workflows/ios.yml) builds and tests on the simulator;
  locally run `npm run cap:sync:ios` and open `apps/mobile/ios/App/App.xcodeproj` in Xcode.
- **iPhone (Xcode install):** [docs/IOS-DISTRIBUTION.md → A](docs/IOS-DISTRIBUTION.md#a-direct-install-from-xcode-fallback-no-app-store-connect-needed).
- **TestFlight:** pipeline prepared but **deferred** (not set up, no uploads).
- **Android APK:** download `aura-android-debug-apk-<sha>` from a green CI run;
  [docs/DEVICE-TESTING.md](docs/DEVICE-TESTING.md).
- **Secure HTTPS deployment:** Tailscale Serve, private to your tailnet:
  [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) (accepted for a temporary diagnostic host; permanent hosting pending). Never
  expose the backend beyond localhost otherwise.

## Latest verified validation

**M1A candidate `7f2a1f4`** (synthetic data, fake provider): CI ✓ [49631446861](https://github.com/dlroqa/Aura/actions/runs/49631446861)
(5/5 jobs: pytest 277, Vitest 53, Playwright 138 passed / 2 skipped by design, Android, container proof/conversation/storage checks),
Security ✓ [49631446894](https://github.com/dlroqa/Aura/actions/runs/49631446894) (3/3), iOS
[49631446862](https://github.com/dlroqa/Aura/actions/runs/49631446862) (✓ on re-run attempt 2: 98 XCTest + 4 UI tests + the end-to-end conversation XCUITest, archive verified; attempt 1 hit the known simulator launch flake KI-023). Simulator with
software keys ≠ iPhone with the Secure Enclave; device checks are pending.

Earlier (v0.0.1 and the security gate):

Foundation commit `c5f2198` (application code identical to the accepted release candidate
`87b39c1`), released as `v0.0.1`. Security gate branch `30c0e4c`: CI ✓ 5/5 (Vitest 31, Playwright
113 passed / 2 skipped, pytest 73, Android incl. APK cleartext check) [48550094094](https://github.com/dlroqa/Aura/actions/runs/48550094094),
Security ✓ [48550094166](https://github.com/dlroqa/Aura/actions/runs/48550094166), iOS tests ✓ 70/70 (run ✗: simulator shut down before the launch-screenshot/archive steps)
[48550094100](https://github.com/dlroqa/Aura/actions/runs/48550094100). On `359f55b` all three workflows ✓: CI [49292282605](https://github.com/dlroqa/Aura/actions/runs/49292282605), Security [49292282356](https://github.com/dlroqa/Aura/actions/runs/49292282356), iOS [49292282558](https://github.com/dlroqa/Aura/actions/runs/49292282558) (70/70, archive ATS check ✓). Gate head `cb7bef5` (same code): CI [49448392388](https://github.com/dlroqa/Aura/actions/runs/49448392388), Security [49448392359](https://github.com/dlroqa/Aura/actions/runs/49448392359), iOS [49448392259](https://github.com/dlroqa/Aura/actions/runs/49448392259) all ✓; this build passed the owner's P-1…P-7 device checks. All runs are GitHub Actions; simulator ≠ iPhone.

| Area | Result | Run |
| --- | --- | --- |
| Web (format, lint, types, Vitest, build) | ✓ Vitest 24 passed | [CI 48538230444](https://github.com/dlroqa/Aura/actions/runs/48538230444) |
| Browser e2e / visual / a11y (5 browser projects) | ✓ 93 passed, 2 skipped | same |
| Backend (ruff, mypy, pytest) | ✓ 37 passed | same |
| Android APK (build, unit, lint) | ✓ on the PR run; ✗ on the push run of the same commit: Maven Central HTTP 429 (external rate limit) | same · [48538201379](https://github.com/dlroqa/Aura/actions/runs/48538201379) |
| Container smoke + auth test | ✓ | same |
| iOS simulator (XCTest + XCUITest, metadata, unsigned archive) | ✓ 44 tests (41 XCTest + 3 XCUITest), 0 failures; App Intents metadata ✓; unsigned archive ✓ | [iOS 48538230442](https://github.com/dlroqa/Aura/actions/runs/48538230442) |
| Security (gitleaks, actionlint, npm/pip audit) | ✓ 3/3 jobs | [Security 48538230430](https://github.com/dlroqa/Aura/actions/runs/48538230430) |
| Physical iPhone (15 Pro Max, iOS 26.6.2, `87b39c1`) | U-1…U-4 PASSED; device rows in [DEVICE-TESTING-IOS](docs/DEVICE-TESTING-IOS.md) | owner + instrumented |
| Physical iPhone, security gate (`cb7bef5`, signed Xcode build) | P-1…P-7 PASS (pairing, persistence, revocation, HTTPS-only, lock-screen policy, private reachability) | owner-reported |
| Distribution | Unsigned archive only; no TestFlight, no signed build, no App Store | — |

## Known limitations

- **Siri voice termination** does not work during an active session; Shortcuts / Action-button stop
  does (one failure, D-4a, on a Bluetooth route remains open). Voice termination → M2 (KI-022).
- **AirPods microphone routing** is inconsistent → M2 (KI-024).
- **Cold-process locked activation** is not established; locked start is verified warm-process only (KI-012).
- **Temporary diagnostic host only**: the accepted HTTPS deployment runs on a temporary host without device-specific network isolation (KI-027); its check script has a silent LAN skip (KI-028). No real conversational data until the owner authorises it.
- **TestFlight** deferred; installation is via Xcode.
- **No real AI replies yet:** M1A converses only with a fake provider on synthetic data and is not yet
  accepted on a device; Secure Enclave locked-signing and Face ID behaviour are unverified until the
  owner's M1-9/M1-10 checks (KI-001, KI-032).
- Intermittent iOS simulator UI-launch failure in CI (KI-023).

Full list: [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md).

## Documentation

| Topic | File |
| --- | --- |
| Project state (start here) | [docs/PROJECT-STATE.md](docs/PROJECT-STATE.md) |
| Latest engineering handoff | [docs/HANDOFF.md](docs/HANDOFF.md) |
| Architecture | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Roadmap | [docs/ROADMAP.md](docs/ROADMAP.md) |
| Product requirements | [docs/PRODUCT-REQUIREMENTS.md](docs/PRODUCT-REQUIREMENTS.md) |
| Engineering rules | [docs/ENGINEERING-RULES.md](docs/ENGINEERING-RULES.md) |
| Requirements traceability | [docs/REQUIREMENTS-TRACEABILITY.md](docs/REQUIREMENTS-TRACEABILITY.md) |
| Milestone acceptance records | [docs/milestones/](docs/milestones/) |
| Device testing (iOS / Android) | [docs/DEVICE-TESTING-IOS.md](docs/DEVICE-TESTING-IOS.md) · [docs/DEVICE-TESTING.md](docs/DEVICE-TESTING.md) |
| iOS distribution | [docs/IOS-DISTRIBUTION.md](docs/IOS-DISTRIBUTION.md) |
| Security | [docs/SECURITY.md](docs/SECURITY.md) |
| Test strategy | [docs/TEST-STRATEGY.md](docs/TEST-STRATEGY.md) |
| Known issues | [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md) |
| Architectural decision records | [docs/adr/](docs/adr/) |
| Upstream reference verification | [docs/REFERENCE-VERIFICATION.md](docs/REFERENCE-VERIFICATION.md) |
| Changelog | [CHANGELOG.md](CHANGELOG.md) |
| Agent instructions | [AGENTS.md](AGENTS.md) · [CLAUDE.md](CLAUDE.md) |

## License

No license has been chosen yet; this is the project owner's decision (KI-008). Until a license is
added, no rights are granted beyond those of GitHub's terms of service.
