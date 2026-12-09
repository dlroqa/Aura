# ADR-0007: Secure backend transport and authentication before M1

Status: **PROPOSED** (M0.1 exit requirement; not implemented). Supersedes the "Exit" clause of ADR-0003.

## Context
M0 allowed plain HTTP to a LAN server for an unauthenticated health check only (ADR-0003, Android
debug build). M1 sends provider credentials and conversation content. The owner directive makes
"secure backend transport and authentication before M1" an M0.1 readiness requirement.
The iOS build adds **no** App Transport Security exception, so the iOS app already expects HTTPS.

## Proposed design (to be implemented and verified before M1 starts)
1. **Transport:** HTTPS (TLS by a trusted certificate) for every non-loopback server address.
   The client rejects `http://` except `localhost`/`127.0.0.1`. Android: remove
   `allowMixedContent`/cleartext from builds that are distributed; iOS: keep ATS defaults.
   How the owner obtains a certificate for a home server (reverse proxy, tunnel, private CA)
   is an owner decision recorded when chosen.
2. **Authentication:** a per-device bearer token issued by the server in a one-time pairing step
   (token shown once on the server console, entered or scanned in the app). Server stores only a
   hash; every `/api/*` route except `/api/health` requires it; tokens are revocable.
3. **Credential storage on devices:** iOS Keychain, Android Keystore-backed storage — never
   `localStorage`. Provider API keys stay on the server, not on the phone.
4. **Tests:** reject-without-token, reject-wrong-token, reject-plain-HTTP-remote (client), TLS
   smoke test in CI with a test certificate, and a device step.

## Open questions for the owner
Where the Aura server will run for daily use (home machine, VPS, GPU host) and how it is reachable
from the iPhone outside the home network. This decides the certificate approach.
