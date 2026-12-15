# ADR-0007: Secure backend transport and authentication before M1

Status: **IMPLEMENTED on `milestone/m01-security-gate` (2026-12-10); owner gate acceptance pending.**
Server authentication and the client transport guard (M0.1, below) are now completed by Keychain
storage, native pairing/revocation, HTTPS-only native transport and the Tailscale Serve deployment
guide (gate G-1…G-9: `docs/SECURITY.md`, `docs/DEPLOYMENT.md`, ADR-0010). Supersedes the "Exit" clause of
ADR-0003.

## Context
M0 allowed plain HTTP to a LAN server for an unauthenticated health check only (ADR-0003). M1 sends
provider credentials and conversation content. The iOS build has no App Transport Security
exception, so iOS already expects HTTPS for non-local servers.

## Decision
### 1. Authentication — IMPLEMENTED (server), `server/aura_server/auth.py`, `tokens.py`
- Per-device bearer tokens: 256-bit random (`secrets.token_urlsafe(32)`), issued on the server host
  with `python -m aura_server.tokens issue "<device>"` (printed **once**), listed and revoked with
  `list` / `revoke <id>`. In Docker: `docker compose exec aura python -m aura_server.tokens …`.
- Stored as SHA-256 digests only (no slow hash needed for 256-bit random secrets) in
  `AURA_TOKENS_FILE` (JSON, mode 0600, image default `/data/tokens.json` on the `aura-data` volume).
  Re-read when the file changes → revocation without restart.
- Every `/api/*` route except `/api/health` requires `Authorization: Bearer …`; unknown `/api/*` paths
  answer 401 (no route enumeration). **Fails closed**: no file / no tokens → 401 for all of them.
  `/api/session` (protected) returns the device id/name so a client can verify pairing.
- No leakage: tokens never logged or echoed; credentials in query strings rejected; uvicorn's access
  log has query strings redacted (`RedactQueryFilter`); constant-time digest comparison; CORS allows the
  `Authorization` header for the bundled-app origins only, no cookies.

### 2. Transport — client guard IMPLEMENTED; deployment PROPOSED
- `apps/web/src/lib/backend.ts` `credentialsAllowed` / `authHeaders`: a credential is only ever
  attached for `https:` or loopback `http:` (`localhost`, `127.0.0.1`, `[::1]`). Plain-HTTP LAN
  addresses still work for the unauthenticated M0 health check (ADR-0003 preserved) but never
  receive a token.
- **Recommended deployment (simplest, no new public infrastructure):** run the existing
  `docker compose` service on the owner's machine bound to `127.0.0.1` (the default), and publish it
  to the owner's own devices with **Tailscale Serve**: `tailscale serve --bg 8000`. VERIFIED from
  Tailscale docs (kb/1153, kb/1312, kb/1242; read 2026-12-09): Serve is reachable only "within your
  tailnet" (Funnel would be public; not used); HTTPS certificates for `<machine>.<tailnet>.ts.net`
  come from Let's Encrypt, with keys generated locally; device-to-device traffic is WireGuard
  end-to-end encrypted. Privacy caveat (VERIFIED): enabling HTTPS publishes machine names in
  Certificate Transparency logs → use a non-identifying machine name and the random tailnet name.
  UNVERIFIED: Tailscale iOS app availability/terms and plan limits for one user (owner to confirm).
  The app then uses `https://<machine>.<tailnet>.ts.net` — a publicly trusted certificate, so no
  ATS exception and no private CA on the phone.
- Alternatives: public domain + Caddy/Let's Encrypt + port forwarding (exposes the server to the
  internet; more setup); Cloudflare Tunnel (public exposure, TLS terminated by a third party —
  conversation data would be visible to it; rejected for privacy); private CA (must be installed and
  trusted on the iPhone; fragile). The owner decides; record the choice here.

### 3. Device credential storage — NOT IMPLEMENTED (M1 gate)
iOS Keychain / Android Keystore-backed storage, never `localStorage`; a pairing screen to enter the
token once. Provider API keys stay on the server.

## Tests (CI-authoritative)
- `tests/integration/test_auth.py` (28 tests): missing/malformed/wrong/revoked tokens → 401;
  fail-closed without file or tokens; unknown and percent-encoded `/api` paths protected; health and
  static client public; valid token → device identity; tokens file holds only digests, mode 0600;
  token entropy/uniqueness; query-string credentials rejected; no token in responses or server logs;
  **real `python -m aura_server` process**: access log shows `?[redacted]`, never the token (this
  test fails when the redaction is removed — checked locally); CORS on 401 for allowed origins only;
  preflight allows `Authorization`; CLI issue/list/revoke.
- `apps/web/src/lib/lib.test.ts`: `credentialsAllowed` — HTTPS and loopback only; LAN HTTP,
  `localhost.evil.example`, `127.0.0.1.nip.io`, non-http schemes refused.
- `ci.yml` docker job: the same flow against the **real image** (401 → issue → 200 → wrong/query 401
  → file mode 600, no plaintext → revoke → 401 → token absent from container logs).
- NOT RUN: TLS through Tailscale Serve, iPhone → HTTPS server (device step once deployed).

## Remaining before M1 (owner + agent)
1. Owner chooses the deployment (recommended: Tailscale Serve) and confirms it on the Mac/iPhone.
2. Implement device token storage (Keychain) and the pairing screen; device test.
3. Restrict ADR-0003 cleartext to Android debug builds only for distributed builds.
