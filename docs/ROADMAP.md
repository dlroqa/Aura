# Roadmap

**iOS primary, Android secondary** (owner directive 2026-12-09; see `docs/milestones/M0.1.md`).
~30 working-day **planning target** (not a deadline that overrides correctness). Each milestone must
yield an installable, usable app, preserve accepted functionality and pass physical-device
acceptance — on an iPhone first, Android where the milestone touches it.

| Milestone | Version | Branch | Scope | State |
| --- | --- | --- | --- | --- |
| M0 + M0.1 Foundation & iOS readiness | v0.0.1 | `milestone/m00-foundation` | Docs, UI shell, health API, PWA, Android APK, **iOS shell, Siri App Intent activation, native audio feasibility, TestFlight pipeline**, CI, mic probe, readiness gates (R1–R13) | **ACCEPTED 2026-12-10** (diagnostic foundation, `87b39c1`) |
| M1 entry security gate G-1…G-9 | (part of v0.1.0) | `milestone/m01-security-gate` | Keychain tokens, pairing/revocation, HTTPS deployment (Tailscale Serve), lock-screen privacy policy (`milestones/M0.1.md`) | **ACCEPTED 2026-12-14**, merged `d32a6dd` |
| **M1A** Lightweight conversational harness foundation | v0.1.0 | `milestone/m01-conversation` | Conversation and session lifecycle, context assembly and orchestration, SSE streaming, `InferenceAdapter` + deterministic fake, secure provider configuration, `MemoryProvider` null/fake, SQLite foundation + migrations + storage-manager and `ArchiveStore` interfaces, tool interfaces with test tools, native security and streaming bridge, authentication reassessment (ADR-0014), cancellation/recovery/timeouts/limits; synthetic data only; physical iPhone acceptance (`milestones/M1.md` §4) | PROPOSED — ADR-0011…0017 rev. 2 awaiting final approval; no code |
| **M1B** Personalized lightweight harness (starts only after M1A acceptance) | v0.1.0 | `milestone/m01-conversation` | Personalization manager, explicit preferences and instructions, basic memory retrieval, three-tier storage incl. protected bounded iPhone cache, optional CloudKit archive (feasibility + separate entitlement approval), remote internet gateway (live providers disabled until authorised), permission-controlled native and remote tools, first real provider last, measurements, physical acceptance (`milestones/M1.md` §5) | PLANNED |
| M2 Streaming voice | v0.2.0 | `milestone/m02-voice` | iOS native audio session → streaming STT/TTS, interruption; **Aura-owned on-device voice termination via the existing `AuraSessionController.stop` path (AURA-SESSION-001, ADR-0009; mandatory, owner decision 2026-12-10)**; AirPods microphone routing (KI-024, deferred from M0.1); Android parity | PLANNED |
| M3 Haru full-duplex | v0.3.0 | `milestone/m03-haru` | Haru adapter, duplex audio, AEC, provider switching. **Owner-approved M3 directive (2026-12-15): `proposals/m3-harukit-architecture.md`** — native MLX Swift/Metal evaluation (HaruKit / Aura Haru Lite), quantization benchmarks, Adaptive Vocabulary Optimization (English-first, optional multilingual profiles), installed-size targets, protected model installation, physical iPhone acceptance; supersedes the GPU-host assumption for evaluation (not yet reconciled into this row, an ADR or the M3 spec) | PLANNED — directive approved as planning direction; implementation deferred; technical acceptance pending |
| M4 Lite Memory | v0.4.0 | `milestone/m04-memory` | SQLite + FTS5 + semantic retrieval, correction/deletion, eval | PLANNED |
| M5 Hands-free activation | v0.5.0 | `milestone/m05-activation` | iOS: Siri/App Shortcuts/Action button hardening, L3 (`AudioRecordingIntent` + Live Activity) only if M0.1 device results justify it. Android: local wake word in a user-started mic foreground service | PLANNED |
| M6 Screen-off / locked use | v0.6.0 | `milestone/m06-background` | iOS: continuing an active session while locked (per M0.1 S-5 result). Android: mic FGS, Bluetooth, reconnection | PLANNED |
| M7 Native Memorilla (optional) | v0.7.0 | `milestone/m07-memorilla` | Memorilla backend + text recall bridge | PLANNED (needs 80 GB GPU) |
| M8 Daily-use RC | v0.8.0 | `milestone/m08-release` | Hardening, privacy, battery, release docs, App Store readiness | PLANNED |

Direction (ADR-0009; voice termination mandatory in M2 by owner decision 2026-12-10, mechanism not yet selected): Siri activates Aura; once a session is
active, Aura owns its lifecycle including on-device voice termination that works without Siri and
without the remote provider. Scheduled in M2; the mechanism needs an evidence spike and owner approval.

Rules: no continuous standby microphone on iOS; no background-execution workarounds; a cascaded
STT→LLM→TTS pipeline is not "full-duplex"; a single-request Siri intent is not a continuous conversation.
Milestone acceptance criteria: `docs/milestones/`.
