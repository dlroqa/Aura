# ADR-0003: Temporary cleartext/mixed content in the M0 debug APK

Status: Accepted for the M0 Android debug build only, 2026-12-09. Exit superseded by ADR-0007
(PROPOSED). The iOS build has no cleartext exception.

- **Requirement:** M0 physical acceptance includes "connect to backend" from a phone. The Capacitor
  WebView origin is `https://localhost`; a developer server on the LAN is usually plain `http://`.
  Browsers block that as mixed content, and Android blocks cleartext by default since API 28.
- **Alternatives:** (a) require HTTPS (tunnel / reverse proxy with a trusted cert) — secure but raises
  setup effort for M0; (b) `androidScheme: 'http'` — changes the app origin permanently, affecting
  storage on upgrade; (c) allow mixed content + cleartext in the debug build — simplest, insecure.
- **Decision:** (c) for M0, since only the unauthenticated health JSON crosses the link. HTTPS servers work too.
- **Consequences/risk:** traffic is readable on the LAN. Lint `InsecureBaseConfiguration` warning.
- **Exit:** before any credential or conversation data flows (M1), restrict to debug builds or require HTTPS; record in a new ADR.
