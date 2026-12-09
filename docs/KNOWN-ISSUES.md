# Known issues and limitations

| ID | Type | Description | Plan |
| --- | --- | --- | --- |
| KI-001 | KNOWN LIMITATION | No conversation, voice, memory or wake word in M0; UI marks them "Not available yet". | M1–M5 |
| KI-002 | SECURITY RISK (accepted for M0) | Debug APK allows cleartext + mixed content to reach a LAN HTTP server (ADR-0003). | Remove/restrict before M1 credentials |
| KI-003 | DEV-ONLY VULNERABILITIES | `npm audit` reports 5 advisories (1 high: `tar` via `@capacitor/cli` which pins `tar ^7`; 4 moderate: `glob`/`minimatch` via `workbox-build` in `vite-plugin-pwa@2.0.0`). All are build-time tools; `npm audit --omit=dev` = 0 and is enforced in CI. | Re-check on each dependency update |
| KI-004 | TOOL BUG | Android Lint 9.4.1 SARIF reporter crashes (`ArrayIndexOutOfBoundsException` in `SarifReporter.computeContext`). SARIF output disabled; checks still run; HTML/text reports kept. | Re-enable when AGP is updated |
| KI-005 | KNOWN LIMITATION | Android launcher icon and splash are Capacitor template assets; Lint warns (monochrome icon, unused resources, splash densities). | Replace with Aura assets before M8 |
| KI-006 | KNOWN LIMITATION | Microphone FGS cannot start from background or `BOOT_COMPLETED` (official docs) → no auto-listening after reboot. | Design around in M5/M6 |
| KI-007 | BLOCKED | Haru (≈12 GB NVIDIA GPU) and Memorilla (80 GB GPU, Python 3.11) cannot run in the current environment (no GPU). | Owner to provide GPU host for M3/M7 |
| KI-008 | OWNER DECISION | No LICENSE file: license choice belongs to the owner. Haru and Memorilla code are Apache-2.0. | Owner |
| KI-009 | KNOWN LIMITATION | Service-worker registration is only tested on Chromium. | — |
| KI-010 | KNOWN LIMITATION | iOS not started; `capacitor://localhost` origin pre-allowed only. | Post-M8 |
