# Changelog

## [0.0.1] — M0.1 iOS-first readiness (in progress on the same release candidate, not owner-accepted)
### Added
- Native iOS shell (Capacitor 9.1.1, SPM, iOS 26.0+, bundle id `io.github.dlroqa.aura`).
- `AuraSessionController`: one idempotent, time-bounded native session lifecycle for the mic button,
  Siri / App Shortcuts / Action button (`StartConversationIntent`, `StopConversationIntent`,
  `AuraShortcuts`) and the mic probe.
- `NativeAudioSessionDriver`: AVAudioSession `.playAndRecord`/`.voiceChat` + AVAudioEngine level-only
  capture, activation tone, interruption/route/lifecycle/lock event recording; no audio retained or sent.
- `AuraSession` Capacitor plugin; iOS-only native session panel on the Talk screen with session reports.
- `.github/workflows/ios.yml`: Xcode 27.2 simulator build, XCTest + XCUITest, App Intents metadata
  check, screenshots, unsigned archive verification, gated TestFlight job (not run).
- Docs: ADR-0005 (iOS primary, Siri activation), ADR-0006 (TestFlight), ADR-0007 (secure transport,
  PROPOSED), M0.1 milestone, iOS feasibility study, iPhone device matrix, owner distribution guide.
### Changed
- Platform priority: iOS primary, Android secondary (roadmap M5/M6 re-scoped per platform).
- Native shells show "No server address set" instead of fetching the bundled UI origin.
### Fixed
- Duplicate-session race in `AuraSessionController` (concurrent activations started audio twice).
- Native mic button exposed as a Switch to accessibility (`aria-pressed` removed).
### Validation
- iOS run 48279674552 and CI run 48279674489 on `fa8871c`: all green (iOS 20/20 tests, simulator only).

## [0.0.1] — M0 installable foundation (release candidate, not owner-accepted)
### Added
- FastAPI backend with `GET /api/health` (version, API version, feature flags all false), CORS allow-list, optional static web serving.
- React/TypeScript mobile-first PWA: Conversation, History, Memory, Settings; light/dark/system theme; server URL + health check; microphone feasibility probe.
- Capacitor 9 Android project (`io.github.dlroqa.aura`) with Kotlin `AuraAudioProbe` plugin.
- Docker image + compose file (non-root, read-only capable).
- GitHub Actions CI: web, backend, Playwright e2e/a11y/visual, Android APK, container smoke test.
- Project documentation, reference verification of Haru and Memorilla, ADRs 0001–0004.
