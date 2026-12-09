# Handoff

_Last updated: 2026-12-09, M0.1 iOS session._ Previous M0 context is summarised at the end.

## What this session did
Owner directives: iOS primary; Siri/App Intents activation; TestFlight; consolidated M0.1 readiness
requirements (`docs/milestones/M0.1.md`). Stayed inside M0/M0.1.

1. Research (VERIFIED, recorded in `docs/validation/m0.1-ios-siri-activation.md` and
   `REFERENCE-VERIFICATION.md`): Apple documentation JSON for App Intents, App Shortcuts, auth policies,
   intent modes (iOS 26+), AudioRecordingIntent (Live Activity required), AVAudioSession/AVAudioApplication,
   background modes, App Review 2.5.4/2.5.14; Capacitor 9.1.1 iOS source; runner-images README (`xcode-27`).
2. `npx cap add ios` (SPM template) → `apps/mobile/ios`; project edited once with the `xcodeproj` gem
   (sources, `AppTests`, `AppUITests`, shared scheme, iOS 26.0, version 0.0.1).
3. Swift: `Aura/Session` (controller, types), `Aura/Audio` (driver, levels, tone), `Aura/Intents`,
   `Aura/Bridge` (plugin, JSON, bridge VC). Web: `lib/nativeSession.ts`, `screens/NativeConversation.tsx`
   (iOS shell only), iOS probe routed through the native session.
4. `.github/workflows/ios.yml` (simulator build/test, metadata, screenshots, unsigned archive, gated TestFlight job).
5. Docs: ADR-0005/0006/0007, M0.1, feasibility study, `DEVICE-TESTING-IOS.md`, `IOS-DISTRIBUTION.md`;
   ROADMAP/ARCHITECTURE/PRODUCT-REQUIREMENTS/SECURITY/TEST-STRATEGY/KNOWN-ISSUES/AGENTS updated
   (Android-first statements removed).

## Defects found and fixed (capture → root cause → fix → regression evidence)
1. Test targets without `PRODUCT_NAME` ('.xctest' / '-Runner.app' "Multiple commands produce") — xcodeproj
   gem default. Fixed `7e183ed`.
2. **Duplicate-session race:** `start()` checked only the phase, which turns `.starting` when the start task
   runs, not when it is created → two concurrent activations started the audio driver twice. Caught by
   `testConcurrentStartsCreateOneSession` (run 48272171908); fixed `cb9d36b` (join the in-flight task); test
   passes in runs 48275803552 and 48279674552. `stop()` had the same window; fixed identically.
3. WebKit exposed the `aria-pressed` mic button as a Switch, so XCUITest found no button (hierarchy
   attachment, run 48275803552). Fixed `fa8871c` (no `aria-pressed`; label names the action).
4. Native shells with an empty server address fetched the bundled UI origin and showed WebKit's
   "The string did not match the expected pattern" (simulator screenshot). Fixed `fa8871c`: "No server
   address set"; unit test added; browser behaviour unchanged (CI e2e visual baselines pass).
5. `cap sync` writes `.iOS(.v26)`, which needs Swift tools 6.2 → `experimental.ios.spm.swiftToolsVersion` (KI-016).

## CI evidence
See `PROJECT-STATE.md` table. Green: iOS 48279674552 and CI 48279674489 on `fa8871c`.

## Not done / needs the owner
- **Secret scanning / full dependency audit:** `.github/workflows/security.yml` is drafted but **not
  committed**. It runs the MIT gitleaks CLI 8.30.1 (checksum-pinned) over full history, `npm audit`
  (prod gate + full report) and `pypa/gh-action-pip-audit` v1.1.0 on the hashed `uv export`. Running gitleaks
  and actionlint locally in this Codespace was refused by the session's permission policy, so the
  file is unvalidated. `gitleaks-action` was rejected because of its commercial EULA. Owner: approve
  committing it (CI then validates it), or choose an alternative (GitHub's built-in secret scanning and
  push protection are repository settings the owner can enable).
- TestFlight: owner steps in `IOS-DISTRIBUTION.md`; the agent must not trigger it without authorisation.
- ADR-0007 (HTTPS + device token) — M1 gate, PROPOSED.
- Device matrix: all rows NOT RUN.

## Next steps
1. Owner reports iPhone model/iOS version; installs; runs `DEVICE-TESTING-IOS.md`.
2. Record results; decide on `UIBackgroundModes audio` (KI-014) and L3 (KI-012) from S-3/S-5.
3. Implement ADR-0007 if authorised within M0.1; then owner acceptance → PR to `main`, tag `v0.0.1`.

## Earlier (M0) context
Codespace: 4 CPU, no GPU, Node 24.22.2, Python 3.14.2, Android SDK installed locally (cmdline-tools
17093898, platform 37). ADR-0001…0004. M0 defects 1–6 and CI runs 48226845590 / 48227310307 are recorded
in git history (`f4c98d2`) and `PROJECT-STATE.md`.
