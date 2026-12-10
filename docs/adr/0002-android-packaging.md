# ADR-0002: Android packaging with Capacitor 9, Kotlin native code

Status: Accepted, 2026-12-09

- **Requirement:** installable Android app sharing the web UI, with native audio code.
- **Evidence:** `npx cap add android` (Capacitor 9.1.1) generated AGP 9.4.1 / Gradle 9.8.2 /
  SDK 37 / minSdk 26 / Java 21. Kotlin compiled with AGP's built-in Kotlin support — verified by a local
  `assembleDebug testDebugUnitTest lintDebug` with JDK 21 and SDK platform `android-37.0`.
- **Decisions:**
  - `appId = io.github.dlroqa.aura` — **permanent**; changing it breaks in-place upgrades.
  - Native project lives at `apps/mobile/android` (`android.path` in `apps/web/capacitor.config.ts`).
  - Generated files (`assets/public`, `capacitor.config.json`, `capacitor.plugins.json`, cordova plugins)
    are not committed; CI runs `npm run cap:sync` before Gradle.
  - Local plugin registration in `MainActivity.onCreate` before `super.onCreate` (verified in BridgeActivity source).
  - Service worker is not registered inside the native shell (stale-bundle risk after APK update).
  - `versionCode 1`, `versionName 0.0.1`; increase `versionCode` on every distributed build.
- **Consequences:** debug APK only (debug keystore generated per machine/runner → a debug APK from a
  different runner may require uninstalling first). Release signing is deferred (M8) and needs owner-held keys.
