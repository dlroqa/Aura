# Security and privacy

## Current controls (M0, VERIFIED by tests or CI config)
- No credentials exist in M0. `.gitignore` excludes `.env*`, keystores, `local.properties`.
- CORS allow-list (default: `https://localhost`, `capacitor://localhost`, Vite dev/preview
  origins); GET only; no credentials; unknown origins get no ACAO header and failed preflights.
- OpenAPI/docs endpoints disabled.
- Server binds `127.0.0.1` by default; Docker compose publishes on `127.0.0.1` unless `AURA_BIND` is set.
- Container runs as non-root (uid 10001), read-only root FS, `no-new-privileges`.
- Backend URL input accepts only `http(s)` without credentials, query or fragment.
- Android: `allowBackup="false"` (future transcripts/memories must not go to cloud backup implicitly).
- Mic probe: bounded (≤ 5 s), in-memory level stats only, nothing stored or sent.
- CI: actions pinned by SHA, `permissions: contents: read`. The only secrets in the project are the
  App Store Connect API key and team id, held as **environment secrets** of the protected
  `testflight` environment and used only by the manually dispatched `testflight` job; the key file is
  written with umask 077 to the runner temp dir and deleted in an `always()` step.
- `.gitignore` also excludes `*.p8`, `*.p12`, `*.mobileprovision`, `*.cer`.

## iOS (M0.1, VERIFIED by build/CI config; device behaviour pending)
- No App Transport Security exceptions: the iOS app does not allow plain-HTTP remote servers.
- Microphone: purpose string in `Info.plist`; permission requested only when a session starts;
  iOS microphone indicator + in-app "Microphone on" + activation tone; sessions bounded to 120 s;
  explicit end (button, "stop talking to Aura" intent); level statistics only — no audio buffer is
  retained, written or transmitted. Session reports record route **port types**, never device names.
- `StartConversationIntent` requires device authentication (`.requiresAuthentication`); only the
  stop intent is allowed while locked. No intent returns personal data.

## Accepted M0 risk — plain HTTP to a LAN server (ADR-0003)
The M0 debug APK sets Capacitor `android.allowMixedContent: true` and `server.cleartext: true`
(`network_security_config.xml` permits cleartext). This lets the phone reach an Aura server on the LAN
over HTTP for the health check. Android Lint flags it (`InsecureBaseConfiguration`).
**Gate:** must be removed or restricted to debug builds before M1 sends any credential or
conversation content. Until then only the health JSON travels over this link.

## Planned / gates
- **Before M1 (ADR-0007, PROPOSED):** HTTPS for non-local servers, device-token auth, Keychain/Keystore storage.
- Secret scanning (gitleaks CLI, full history) and full dependency audits (npm incl. dev, pip-audit):
  workflow drafted (`.github/workflows/security.yml`), awaiting owner decision — see HANDOFF.
- SSRF protection for user-supplied provider endpoints (M1); Android release signing with an
  owner-held keystore (before Android distribution).
