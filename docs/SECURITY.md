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
- CI: actions pinned by SHA, `permissions: contents: read`, no secrets used.

## Accepted M0 risk — plain HTTP to a LAN server (ADR-0003)
The M0 debug APK sets Capacitor `android.allowMixedContent: true` and `server.cleartext: true`
(`network_security_config.xml` permits cleartext). This lets the phone reach an Aura server on the LAN
over HTTP for the health check. Android Lint flags it (`InsecureBaseConfiguration`).
**Gate:** must be removed or restricted to debug builds before M1 sends any credential or
conversation content. Until then only the health JSON travels over this link.

## Planned
Credential storage design (M1), HTTPS requirement for non-local servers, SSRF protection for
user-supplied provider endpoints (M1), secret scanning in CI, dependency scanning, release signing (M8).
