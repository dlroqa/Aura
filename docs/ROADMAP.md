# Roadmap

**iOS primary, Android secondary** (owner directive 2026-12-09; see `docs/milestones/M0.1.md`).
~30 working-day **planning target** (not a deadline that overrides correctness). Each milestone must
yield an installable, usable app, preserve accepted functionality and pass physical-device
acceptance — on an iPhone first, Android where the milestone touches it.

| Milestone | Version | Branch | Scope | State |
| --- | --- | --- | --- | --- |
| M0 + M0.1 Foundation & iOS readiness | v0.0.1 | `milestone/m00-foundation` | Docs, UI shell, health API, PWA, Android APK, **iOS shell, Siri App Intent activation, native audio feasibility, TestFlight pipeline**, CI, mic probe, readiness gates (R1–R13) | see PROJECT-STATE |
| M1 Conversational harness | v0.1.0 | `milestone/m01-conversation` | Secure transport + auth (ADR-0007, if not closed in M0.1), provider config, secure creds, OpenAI-compatible streaming text, history | PLANNED |
| M2 Streaming voice | v0.2.0 | `milestone/m02-voice` | iOS native audio session → streaming STT/TTS, interruption; Android parity | PLANNED |
| M3 Haru full-duplex | v0.3.0 | `milestone/m03-haru` | Haru adapter, duplex audio, AEC, provider switching | PLANNED (needs GPU host) |
| M4 Lite Memory | v0.4.0 | `milestone/m04-memory` | SQLite + FTS5 + semantic retrieval, correction/deletion, eval | PLANNED |
| M5 Hands-free activation | v0.5.0 | `milestone/m05-activation` | iOS: Siri/App Shortcuts/Action button hardening, L3 (`AudioRecordingIntent` + Live Activity) only if M0.1 device results justify it. Android: local wake word in a user-started mic foreground service | PLANNED |
| M6 Screen-off / locked use | v0.6.0 | `milestone/m06-background` | iOS: continuing an active session while locked (per M0.1 S-5 result). Android: mic FGS, Bluetooth, reconnection | PLANNED |
| M7 Native Memorilla (optional) | v0.7.0 | `milestone/m07-memorilla` | Memorilla backend + text recall bridge | PLANNED (needs 80 GB GPU) |
| M8 Daily-use RC | v0.8.0 | `milestone/m08-release` | Hardening, privacy, battery, release docs, App Store readiness | PLANNED |

Proposed direction (ADR-0009, PROPOSED, not scheduled): Siri activates Aura; once a session is
active, Aura owns its lifecycle including on-device voice termination that works without Siri and
without the remote provider. Earliest useful milestone M2; needs owner approval and an evidence spike.

Rules: no continuous standby microphone on iOS; no background-execution workarounds; a cascaded
STT→LLM→TTS pipeline is not "full-duplex"; a single-request Siri intent is not a continuous conversation.
Milestone acceptance criteria: `docs/milestones/`.
