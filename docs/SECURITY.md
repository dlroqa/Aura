# Security and privacy

## Current controls (M0, VERIFIED by tests or CI config)
- No provider credentials exist in M0/M0.1 (device tokens: see below). `.gitignore` excludes `.env*`, keystores, `local.properties`.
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
- `StartConversationIntent` requires device authentication (`.requiresAuthentication`). The stop
  intent and the **experimental** `StartLockScreenCheckIntent` (ADR-0008) are allowed while locked.
  The experiment starts only the bounded, non-recording level check with a visible Live Activity and
  the system recording indicator; its policy must be re-decided before M1 (KI-019). No intent
  returns personal data. The Live Activity shows status and timing only, never conversation content.

## Backend authentication (ADR-0007, IMPLEMENTED server-side; VERIFIED by tests)
- Per-device bearer tokens (256-bit), stored as SHA-256 digests in a 0600 file on a volume; every
  `/api/*` route except `/api/health` requires one; fails closed; revocation is immediate.
- No token in logs, responses or URLs: query-string credentials rejected, uvicorn access log query
  strings redacted (tested against a real server process and in the CI container).
- Client sends a token only over HTTPS or to loopback (`credentialsAllowed`).
- Not yet: Keychain/Keystore storage and pairing UI on devices; validated HTTPS deployment.

## Accepted M0 risk — plain HTTP to a LAN server (ADR-0003)
The M0 debug APK sets Capacitor `android.allowMixedContent: true` and `server.cleartext: true`
(`network_security_config.xml` permits cleartext). This lets the phone reach an Aura server on the LAN
over HTTP for the health check. Android Lint flags it (`InsecureBaseConfiguration`).
**Gate:** must be removed or restricted to debug builds before M1 sends any credential or
conversation content. Until then only the health JSON travels over this link.

## Secret scanning and dependency audits (`.github/workflows/security.yml`, IMPLEMENTED)
Runs on every push/PR to milestone branches and `main`, weekly, and on demand; `contents: read` only.
- **gitleaks 8.30.1** CLI (MIT; checksum-verified against the release checksum file) over the **full
  git history** with `--redact`; on findings a redacted SARIF is uploaded. First run 48285307156:
  10/10 commits scanned, no leaks.
- **actionlint 1.7.12** (MIT; checksum-verified) with shellcheck over all workflows: no findings.
- **npm audit**: shipped dependencies gated at `low` (0 findings). All dependencies incl. build tools:
  gated by `scripts/check-npm-audit.mjs` — fails on any advisory not reviewed in
  `security/npm-audit-accepted.json` or any critical one.
- **pip-audit** (pypa/gh-action-pip-audit v1.1.0) on the hashed `uv export` of all groups: 0 findings.
- Owner option: GitHub's built-in secret scanning and push protection (repository settings; the
  repository is public). Not enabled by the agent.

### Reviewed advisories (2026-12-09; all development/build-time only; nothing shipped)
| Package (path) | Severity | Advisories | Exposure | Remediation |
| --- | --- | --- | --- | --- |
| `tar` 7.5.24 (`@capacitor/cli` 9.1.1) | high (22 GHSAs: symlink escapes, PAX parsing, DoS) | listed in the accepted file | Used only by `cap add`/`cap sync`/`migrate` to extract Capacitor's **own** template archives shipped inside the integrity-locked npm package; no untrusted archive is processed. | No fix: latest `@capacitor/cli` (9.1.1) requires `tar ^7`, fixes are in 8.x. Forcing 8.x via `overrides` is a semver-major change inside the CLI — rejected. Re-check on each Capacitor release. |
| `glob` 11.1.0, `minimatch` 10.2.6/5.1.9 (`vite-plugin-pwa` 2.0.0 → `workbox-build` 7.4.1) | moderate (4 GHSAs: DoS, ignore-pattern bypass, escape mismatch) | listed | Build time, on repository-controlled patterns and files. | No fix: latest `workbox-build` requires `glob ^11`; npm's suggested "fix" is a downgrade to `vite-plugin-pwa` 1.1.0 — rejected. |

## Planned / gates
- **Before M1 (ADR-0007):** device credential storage + pairing UI; HTTPS deployment validated
  (recommended Tailscale Serve); restrict ADR-0003 cleartext to Android debug builds.
- SSRF protection for user-supplied provider endpoints (M1); Android release signing with an
  owner-held keystore (before Android distribution); persistent Android development signing (KI-020).
