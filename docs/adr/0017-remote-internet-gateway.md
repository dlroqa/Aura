# ADR-0017: Remote internet gateway on the existing backend

Status: **PROPOSED (2026-12-15) — awaiting owner approval.** Owner decisions O-8 (providers, query
confirmation) and O-9 (`httpx2` runtime). Depends on ADR-0015/0016. Detail:
`proposals/m1-harness-architecture.md` §3 (C-1…C-9), §4 and §5; SSRF, bounds and providers as below.

## Context
- Owner specification: internet search, page retrieval and extraction, structured external APIs and
  citations, executed by the existing backend; no new service or public endpoint; provider
  credentials server-side; live providers disabled until authorised.
- `SECURITY.md` *Planned*: SSRF protection. The temporary host also runs other services (Hermes,
  port 8735) reachable over loopback and the tailnet (KI-027).
- ADR-0011's `httpx2` rules (`trust_env=False`, no automatic redirects, explicit timeouts) apply.

## Decision (PROPOSED)
1. Package `server/aura_server/internet/` with a provider protocol, deterministic fake providers,
   a destination policy, a bounded fetcher and a stdlib HTML text extractor. Routes
   `/api/tools/{name}` are `sensitive`, rate-limited per device, and re-check the tool policy.
2. Destination policy per request and per redirect hop: `https` only; refuse loopback, private,
   ULA, link-local, CGNAT/tailnet `100.64.0.0/10`, multicast, unspecified and metadata addresses;
   connect to the checked address; ≤ 3 manual redirects. The pinning mechanism is verified in the
   M1A spike before code (UNVERIFIED today).
3. Bounds: 10 s total, 2 MiB body, allowed content types, 20 000 extracted characters.
4. Results are untrusted data with source metadata; never instructions; never persisted server-side.
5. Live providers only after owner authorisation (M1B); CI uses fakes and a local controlled server.

## Verification
SSRF matrix, redirect and rebinding fixtures, size and type limits, canary credential absence,
rate limits, fake-provider determinism (pytest, CI only).
