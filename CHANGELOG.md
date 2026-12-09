# Changelog

## [0.0.1] — M0 installable foundation (release candidate, not owner-accepted)
### Added
- FastAPI backend with `GET /api/health` (version, API version, feature flags all false), CORS allow-list, optional static web serving.
- React/TypeScript mobile-first PWA: Conversation, History, Memory, Settings; light/dark/system theme; server URL + health check; microphone feasibility probe.
- Capacitor 9 Android project (`io.github.dlroqa.aura`) with Kotlin `AuraAudioProbe` plugin.
- Docker image + compose file (non-root, read-only capable).
- GitHub Actions CI: web, backend, Playwright e2e/a11y/visual, Android APK, container smoke test.
- Project documentation, reference verification of Haru and Memorilla, ADRs 0001–0004.
