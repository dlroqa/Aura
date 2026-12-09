# Requirements traceability

Status values: PLANNED · IMPLEMENTED (code exists) · AUTO-VERIFIED (CI evidence) · DEVICE PENDING · ACCEPTED · BLOCKED.
A requirement is never ACCEPTED while device acceptance is pending.

| ID | Requirement | Milestone | Implementation | Test | Evidence | Status |
| --- | --- | --- | --- | --- | --- | --- |
| AURA-CORE-001 | Backend exposes versioned health endpoint with honest feature flags | M0 | `server/aura_server/app.py` | `tests/integration/test_api.py` | CI run 48227310307 | AUTO-VERIFIED |
| AURA-CORE-002 | Server config from environment only, safe defaults (localhost bind) | M0 | `server/aura_server/config.py` | `tests/unit/test_config.py` | CI run 48227310307 | AUTO-VERIFIED |
| AURA-UI-001 | Four primary screens with navigation | M0 | `apps/web/src/App.tsx`, `screens/` | `tests/e2e/app.spec.ts` (navigates…) | CI run 48227310307 | AUTO-VERIFIED |
| AURA-UI-002 | Accessible light and dark modes, persisted | M0 | `lib/theme.ts`, `styles.css` | Vitest theme; e2e theme + axe per screen/theme | CI run 48227310307 | AUTO-VERIFIED |
| AURA-UI-003 | Responsive mobile-first layout without overflow | M0 | `styles.css` | e2e overflow check × 5 projects | CI run 48227310307 | AUTO-VERIFIED |
| AURA-UI-004 | Unimplemented features clearly identified | M0 | `screens/NotYet.tsx` | e2e "Not available yet" | CI run 48227310307 screenshots | AUTO-VERIFIED |
| AURA-UI-005 | Backend connectivity from client, configurable server URL | M0 | `lib/backend.ts`, Settings | Vitest; e2e health status | CI; device step 4 | DEVICE PENDING |
| AURA-PWA-001 | Installable PWA (manifest, icons, SW) | M0 | `vite.config.ts`, `main.tsx` | e2e manifest + SW (Chromium) | CI `e2e` | DEVICE PENDING (install) |
| AURA-MOBILE-001 | Android APK packaging, stable app id | M0 | `apps/mobile/android`, `capacitor.config.ts` | CI aapt2 badging checks | CI `android` artifact | DEVICE PENDING |
| AURA-MOBILE-002 | Native microphone feasibility probe | M0 | `AuraAudioProbePlugin.kt`, `AudioLevels.kt`, `lib/micProbe.ts` | JUnit `AudioLevelsTest`; e2e fake-mic (web path, synthetic) | CI; device steps 6–8 | DEVICE PENDING |
| AURA-MOBILE-003 | Locked-screen feasibility investigation | M0 | `docs/validation/m0-locked-screen-feasibility.md` | Desk study (official docs) | Doc | DONE (desk); device tests M6 |
| AURA-CI-001 | CI: install, format, lint, types, unit, build | M0 | `.github/workflows/ci.yml` `web`,`backend` | — | CI run 48227310307 | AUTO-VERIFIED |
| AURA-CI-002 | CI: real browser rendering, screenshots, a11y, visual regression | M0 | `ci.yml` `e2e` | Playwright | CI run 48227310307 artifacts | AUTO-VERIFIED |
| AURA-CI-003 | CI: Android APK build + artifact verification | M0 | `ci.yml` `android` | aapt2/unzip checks | CI run 48227310307 APK | AUTO-VERIFIED |
| AURA-CI-004 | CI: backend container build + smoke test | M0 | `Dockerfile`, `ci.yml` `docker` | curl smoke test | CI run 48227310307 | AUTO-VERIFIED |
| AURA-SEC-001 | No secrets in repo/artifacts; least-privilege CI | M0 | `.gitignore`, `ci.yml` permissions | Review | — | IMPLEMENTED (no scanner yet) |
| AURA-SEC-002 | CORS allow-list, no docs exposure, non-root container | M0 | `app.py`, `Dockerfile` | `test_api.py`, docker job | CI run 48227310307 | AUTO-VERIFIED |
| AURA-SEC-003 | Remove M0 cleartext/mixed-content allowance before credentials | M1 | ADR-0003 | — | — | PLANNED |
| AURA-CONV-001 | OpenAI-compatible streaming text conversation | M1 | — | — | — | PLANNED |
| AURA-VOICE-001 | Interruptible streaming STT/TTS | M2 | — | — | — | PLANNED |
| AURA-DUPLEX-001 | Haru native full-duplex adapter | M3 | — | — | — | BLOCKED (no GPU host) |
| AURA-MEMORY-001 | Lite Memory with correction/deletion | M4 | — | — | — | PLANNED |
| AURA-WAKE-001 | Local wake word, no standby audio transmission | M5 | — | — | — | PLANNED |
| AURA-MOBILE-010 | Locked-screen conversation via mic FGS | M6 | — | — | — | PLANNED |
| AURA-MEMORY-010 | Optional native Memorilla backend | M7 | — | — | — | BLOCKED (no 80 GB GPU) |
