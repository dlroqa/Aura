# Roadmap

Android-first, ~30 working-day **planning target** (not a deadline that overrides correctness).
Each milestone must yield an installable, usable app and preserve accepted functionality.

| Milestone | Version | Branch | Scope | State |
| --- | --- | --- | --- | --- |
| M0 Installable foundation | v0.0.1 | `milestone/m00-foundation` | Docs, UI shell, health API, PWA, APK, CI, mic probe | see PROJECT-STATE |
| M1 Conversational harness | v0.1.0 | `milestone/m01-conversation` | Provider config, secure creds, OpenAI-compatible streaming text, history | PLANNED |
| M2 Streaming voice | v0.2.0 | `milestone/m02-voice` | Mic capture, streaming STT/TTS, interruption | PLANNED |
| M3 Haru full-duplex | v0.3.0 | `milestone/m03-haru` | Haru adapter, duplex audio, AEC, provider switching | PLANNED (needs GPU host) |
| M4 Lite Memory | v0.4.0 | `milestone/m04-memory` | SQLite + FTS5 + semantic retrieval, correction/deletion, eval | PLANNED |
| M5 Wake word | v0.5.0 | `milestone/m05-wake-word` | Local wake word, standby, privacy controls | PLANNED |
| M6 Locked-screen | v0.6.0 | `milestone/m06-background` | Android mic FGS, Bluetooth, reconnection | PLANNED |
| M7 Native Memorilla (optional) | v0.7.0 | `milestone/m07-memorilla` | Memorilla backend + text recall bridge | PLANNED (needs 80 GB GPU) |
| M8 Daily-use RC | v0.8.0 | `milestone/m08-release` | Hardening, privacy, battery, release docs | PLANNED |

Later: iOS (Swift/AVAudioSession), OS-approved activation on iOS, more providers.
Milestone acceptance criteria: see the directive summary in `docs/milestones/`.
