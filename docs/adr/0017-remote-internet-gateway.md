# ADR-0017: Remote internet gateway on the existing backend

Status: **ACCEPTED — revision 2 (owner approval 2026-12-15, *Owner authorization — Begin M1A
Implementation*), as the architectural baseline for M1A and M1B, subject to the implementation
safeguards recorded in `milestones/M1.md` §12.1.** (Before approval: PROPOSED; direction approved for
reconciliation 2026-12-15.) M1B only. **Live internet providers stay
disabled until the owner authorises them (O-8).** Requires D-3 (`httpx2` runtime; O-9 merged into
D-3). Depends on ADR-0015/0016. Authoritative M1 specification: `milestones/M1.md`.

Revision history: rev. 1 (2026-12-15, `b062215`). Rev. 2 adds the full destination list, the
DNS-rebinding requirement, decompression and port bounds, and prompt-injection safeguards.

## Context
- Owner specification: internet search, page retrieval and extraction, structured external APIs and
  citations, executed by the existing backend; no new service or public endpoint; provider credentials
  server-side; all external content untrusted.
- `SECURITY.md` *Planned*: SSRF protection. The temporary host also runs other services (Hermes,
  port 8735) reachable over loopback and the tailnet (KI-027); the gateway must never reach them.
- ADR-0011's `httpx2` rules (`trust_env=False`, no automatic redirects, explicit timeouts) apply.

## Decision (PROPOSED)
1. Package `server/aura_server/internet/`: provider protocol, deterministic fake providers, destination
   policy, bounded fetcher, stdlib HTML text extractor. Routes `/api/tools/{name}` are `sensitive`
   (proof required), rate-limited per device, and re-check the tool policy (ADR-0016).
2. **Destination restrictions**, applied to the initial URL and to every redirect hop: scheme `https`
   only; port 443 only (others only for owner-configured API providers); no userinfo in URLs; host
   normalised (IDNA, lower case, trailing dot removed); IP literals in any notation (decimal, octal,
   hex) parsed and checked like resolved addresses. **Every** resolved address must be public: refuse
   `0.0.0.0/8`, loopback, RFC 1918, CGNAT/tailnet `100.64.0.0/10`, link-local, `192.0.0.0/24`,
   benchmarking `198.18.0.0/15`, documentation ranges, multicast, `240.0.0.0/4`, broadcast,
   unspecified, IPv6 loopback/ULA/link-local/multicast, **IPv4-mapped and IPv4-compatible IPv6, NAT64
   `64:ff9b::/96`, 6to4 and Teredo** (checked on the embedded IPv4 address), cloud metadata addresses,
   and the host's own interface addresses.
3. **DNS-rebinding protection:** resolve once, check all addresses, then **connect only to a checked
   address** while sending the original host name in TLS SNI and `Host` (certificate validated against
   the name). A check-then-connect design with a second resolution is not acceptable here (unlike
   ADR-0011's owner-written profiles). How to pin the address with `httpx2` (custom transport or
   network backend) is UNVERIFIED and is verified in a spike before any gateway code (M1B step B6).
4. **Redirects:** followed manually, ≤ 3 hops, each hop re-validated by §2–§3; `https` → `http`
   downgrade refused; no credentials or cookies carried across hosts.
5. **Resource bounds:** 10 s total per fetch, connect and read timeouts, 2 MiB on the wire **and** 2 MiB
   after decompression (compression bombs), allowed content types only (`text/html`, `text/plain`,
   `application/json`), 20 000 extracted characters, per-device and global rate limits, at most 4
   fetches per turn (ADR-0016 bounds).
6. **Request hygiene:** no cookies stored, no client credentials forwarded, generic `User-Agent`;
   provider API keys from key files as in ADR-0011 §2; queries can reveal user data, so whether each
   outgoing query needs native confirmation is part of O-8 (proposed default: confirm).
7. **Prompt-injection safeguards:** results are untrusted data with source metadata (URL, retrieval
   time); passed to the model only inside delimited data blocks, never in the system/instruction
   block; they set the turn's taint flag (ADR-0016 §5), so consequential tools need native
   confirmation and no memory write happens without the user; links in results are never fetched
   automatically; results are never persisted server-side unless the user keeps them (ADR-0013 hot tier).
8. Live providers only after owner authorisation (O-8); CI uses fakes and a local controlled server.

## Verification
SSRF matrix for every refused range and notation, IPv4-mapped/NAT64 cases, redirect and DNS-rebinding
fixtures (a resolver that changes answers between calls), size, decompression, type and time limits,
port restriction, canary credential absence, rate limits, prompt-injection fixtures, fake-provider
determinism (pytest, CI only).
