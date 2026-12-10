# Physical device testing

Only the project owner records results here. Automated/emulated results never substitute.

## M0 checklist (Android)

### Prepare
1. Start the server so the phone can reach it (same Wi-Fi):
   ```bash
   AURA_BIND=0.0.0.0 docker compose up --build -d
   # or: AURA_HOST=0.0.0.0 AURA_WEB_DIST=apps/web/dist uv run python -m aura_server   (after npm run build)
   ```
   Find the computer's LAN IP (e.g. `ip addr` / `ipconfig`). Allow port 8000 through its firewall.
   **Only do this on a trusted network** (plain HTTP, see SECURITY.md).
2. From a green CI run of the tested commit, download artifact `aura-android-debug-apk-<sha>`.
   It contains `aura-0.0.1-debug-<sha12>.apk`, `.sha256` and `badging.txt`. Verify:
   `sha256sum -c aura-0.0.1-debug-<sha12>.apk.sha256`.
3. Install: `adb install -r aura-0.0.1-debug-<sha12>.apk` (or copy to the phone and allow
   "install unknown apps"). If Android reports a signature conflict with an earlier debug build,
   uninstall Aura first (debug keys differ between CI runners; see ADR-0002).

### Steps and expected results
| # | Step | Expected |
| --- | --- | --- |
| 1 | Open Aura | Dark/light per system; "Standby" orb; bottom tabs Talk/History/Memory/Settings |
| 2 | Tap each tab | Each screen opens; unavailable features show a yellow "Not available yet · Mx" badge |
| 3 | Settings → Appearance → Light, Dark, System | Theme changes immediately |
| 4 | Settings → Server → enter `http://<LAN-IP>:8000` → Save & test | "Connected · server 0.0.1 · N ms" |
| 5 | Talk tab | "Server connected" |
| 6 | Settings → Run probe (first time) | Android microphone permission prompt |
| 7 | Deny, run again | Report shows `"permission": "denied"` (or prompt) and an error, no crash |
| 8 | Grant (app settings if needed), speak while probing | Report: `"platform": "android"`, `"captured": true`, `sampleRate` 48000 or 16000, `rmsDbfs` higher when speaking than in silence, `details.sdkInt`, `aecAvailable` |
| 9 | Swipe app away, reopen | Theme and server address kept |
| 10 | Turn server off, Save & test | "Not connected · …" with an error message, no crash |

### Also (PWA, optional)
Open `http://<LAN-IP>:8000` in Chrome on the phone. Installing a PWA normally needs HTTPS (or
localhost), so "Install app" may not be offered over LAN HTTP — that is expected; test via
`chrome://inspect` port-forwarding to `localhost:8000` or an HTTPS tunnel if you want to check installation.

### Report back
Device model, Android version, steps 1–10 pass/fail, and the probe JSON from steps 7–8
(it contains device model and audio capabilities, no audio).

## Results log
| Date | Commit | Device / OS | Tester | Result |
| --- | --- | --- | --- | --- |
| — | — | — | — | Pending |
