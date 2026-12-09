# Known issues and limitations

| ID | Type | Description | Plan |
| --- | --- | --- | --- |
| KI-001 | KNOWN LIMITATION | No conversation, voice, memory or wake word in M0; UI marks them "Not available yet". | M1–M5 |
| KI-002 | SECURITY RISK (accepted for M0) | Debug APK allows cleartext + mixed content to reach a LAN HTTP server (ADR-0003). | Remove/restrict before M1 credentials |
| KI-003 | DEV-ONLY VULNERABILITIES | Full `npm audit`: 5 packages / 26 GHSAs (high: `tar` via `@capacitor/cli` 9.1.1 which pins `tar ^7`; moderate: `glob`/`minimatch` via `workbox-build` 7.4.1). Build-time only; no fixed upstream release. Exposure analysis: `docs/SECURITY.md`. Shipped deps: 0. Security workflow fails on any **new** advisory (`security/npm-audit-accepted.json`). | Re-check on each Capacitor / vite-plugin-pwa release |
| KI-004 | TOOL BUG | Android Lint 9.4.1 SARIF reporter crashes (`ArrayIndexOutOfBoundsException` in `SarifReporter.computeContext`). SARIF output disabled; checks still run; HTML/text reports kept. | Re-enable when AGP is updated |
| KI-005 | KNOWN LIMITATION | Android launcher icon and splash are Capacitor template assets; Lint warns (monochrome icon, unused resources, splash densities). | Replace with Aura assets before M8 |
| KI-006 | KNOWN LIMITATION | Microphone FGS cannot start from background or `BOOT_COMPLETED` (official docs) → no auto-listening after reboot. | Design around in M5/M6 |
| KI-007 | BLOCKED | Haru (≈12 GB NVIDIA GPU) and Memorilla (80 GB GPU, Python 3.11) cannot run in the current environment (no GPU). | Owner to provide GPU host for M3/M7 |
| KI-008 | OWNER DECISION | No LICENSE file: license choice belongs to the owner. Haru and Memorilla code are Apache-2.0. | Owner |
| KI-009 | KNOWN LIMITATION | Service-worker registration is only tested on Chromium. | — |
| KI-010 | KNOWN LIMITATION | iOS requires iOS 26.0+ (App Intents `supportedModes`); older iPhones cannot install Aura. | Owner to confirm test device OS |
| KI-011 | UNVERIFIED | Siri activation, locked-device behaviour, continued capture after locking, Bluetooth routing and Siri audio hand-off are untested on hardware. | `DEVICE-TESTING-IOS.md` |
| KI-012 | UNVERIFIED | Ordinary foreground intents need unlock to start the microphone (L1). The documented route (`AudioRecordingIntent` + Live Activity) is now implemented as an experiment (ADR-0008); whether it starts the microphone while locked is untested on hardware. | Device rows L-1…L-8 |
| KI-013 | KNOWN LIMITATION | The iOS app reaches only HTTPS servers (no ATS exception); the M0 LAN-HTTP health check works on Android only. | ADR-0007 |
| KI-014 | DESIGN RISK | `UIBackgroundModes audio` is declared for the S-5 experiment; Apple describes it as playback. Remove if unneeded or not justifiable under App Review 2.5.4. | After S-5 |
| KI-015 | KNOWN LIMITATION | iOS app icon and launch screen are Capacitor template assets. | Before M8 |
| KI-016 | TOOLING | `CapApp-SPM/Package.swift` uses Swift tools 6.2 (needed for `.iOS(.v26)`); Capacitor documents tools ≥ 6.0 as not officially supported. CI compiles it. | Re-check on Capacitor updates |
| KI-017 | DESIGN RISK | Lock-screen experiment conforms to both `AudioRecordingIntent` and `LiveActivityIntent`; Apple does not state whether both are required. | Device L-1/L-3; simplify if one suffices |
| KI-018 | KNOWN LIMITATION | Live Activity End button: Apple documents Live Activity buttons as inactive on a locked device until authentication. Locked termination = dismiss the Live Activity or "stop talking to Aura". | Device L-6 |
| KI-019 | PRIVACY GATE | `StartLockScreenCheckIntent` is `.alwaysAllowed` (anyone holding the locked phone can start the bounded, non-recording level check). Must be re-decided before any lock-screen start sends audio or conversation data (M1+). | Before M1 |
| KI-020 | NOT DONE | Persistent Android development signing: each runner/machine generates its own debug keystore, so a CI debug APK may not install over a previous one (uninstall loses app data). Needs an owner-generated development keystore held as a CI secret. | Owner decision |
| KI-021 | NOT DONE | ADR-0007 remainder: device token storage (Keychain/Keystore), pairing UI, validated HTTPS deployment. Server auth + client transport guard are done. | M1 gate |
| KI-022 | DEVICE FAILURE | Owner report 2026-12-09 (iPhone 15 Pro Max, `705d875`): "Hands-free termination: FAIL". Failing path(s) and session report not yet provided; root cause UNKNOWN. Hypotheses to test, none verified: (a) Siri treats "stop …" as a system/media command and does not run `StopConversationIntent`; (b) "Hey Siri" detection is unavailable or behaves differently while Aura holds the microphone in `.voiceChat`; (c) Siri's own audio interruption ends the session as `interrupted` before the stop intent, or fails to; (d) the Live Activity End button requires unlock (KI-018, documented by Apple). | Owner details → reproduce → fix → device re-test |
