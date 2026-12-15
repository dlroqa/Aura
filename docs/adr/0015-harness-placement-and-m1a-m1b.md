# ADR-0015: Harness component placement and the M1A/M1B subdivision

Status: **ACCEPTED — revision 2 (owner approval 2026-12-15, *Owner authorization — Begin M1A
Implementation*), as the architectural baseline for M1A and M1B, subject to the implementation
safeguards recorded in `milestones/M1.md` §12.1.** (Before approval: PROPOSED; direction approved for
reconciliation 2026-12-15.) The milestone sequence (M1A accepted before
M1B, both `v0.1.0`) and the placement direction are **owner directives of 2026-12-15** (O-1, O-2);
this ADR records them as architecture. It does **not** change the modular-monolith decision
(ADR-0001). Authoritative M1 specification: `milestones/M1.md`; design record:
`proposals/m1-harness-architecture.md`.

Revision history: rev. 1 (2026-12-15, `b062215`). Rev. 2 aligns the M1A/M1B lists with the owner's
*Unified M1A/M1B reconciliation* directive (native security and streaming bridge and authentication in
M1A; protected iPhone cache, optional CloudKit and measurements in M1B; first real provider last) and
adds the deployment separation rule.

## Context
- Owner directives of 2026-12-15: the unified harness specification (harness "primarily within the
  native iOS environment"), the audit directive ("do not automatically migrate backend
  responsibilities onto the mobile device"), the master roadmap ("do not silently relocate existing
  server-side components to the iPhone"; evaluate placement per component; preserve the modular
  monolith) and the reconciliation directive (keep provider orchestration, remote internet retrieval,
  tool routing and authoritative storage on the backend unless evidence justifies a change; keep
  native authentication, confirmations, device tools and protected local caching on iOS; no extra
  services or agent frameworks; all external content untrusted). Later directives prevail.
- ADR-0011…0014 already place inference, history and authentication decisions on the server.

## Decision (PROPOSED)
1. **Backend (FastAPI modular monolith; packages, not services):** `harness/` (conversation and
   context assembly, turn orchestration), `inference/` (ADR-0011), `memory/` (`MemoryProvider`),
   personalization (M1B), `storage/` (ADR-0013 warm tier, hot caps, `ArchiveStore`), `tools/`
   (ADR-0016 registry, validation, authorisation, routing), `internet/` (ADR-0017, M1B), access
   control (ADR-0010/0014).
2. **iPhone (native Swift):** proof keys and request signing (ADR-0014), streaming client and bridge
   (ADR-0012), native confirmation UI, native tool executor (re-validates its own tools), protected
   read-only cache (M1B), optional CloudKit bridge (M1B, O-5). The **WebView is display-only**: no
   token, no proof, no persistent content, cannot approve.
3. **Browser/PWA:** `general` routes only in M1 (ADR-0014 §7).
4. **Sequence:** M1A (foundation, interfaces, fake inference, native security and streaming bridge,
   authentication, limits, iPhone acceptance) → owner acceptance → M1B (personalization, basic memory
   retrieval, three-tier storage incl. iPhone cache and optional CloudKit, internet gateway, approved
   tools, first real provider last, measurements, iPhone acceptance). Lists: `milestones/M1.md` §4–§5.
   M2…M8 numbering and scope unchanged.
5. **Extension points only:** Haru as an `InferenceAdapter` (M3); Lite Memory (M4) and Memorilla (M7)
   as `MemoryProvider` implementations. No runtime dependency on them in M1. Aura works without Haru,
   Memorilla or the cold tier.
6. **Feature visibility:** unfinished capabilities stay hidden behind the existing `/api/health`
   `features` flags; clients check `api_version`.
7. **Deployments:** experimental builds use a development backend separate from the stable temporary
   backend that serves the accepted gate build (separate compose project and port, or another host),
   set up only after explicit infrastructure approval (O-11). No tailnet policy change follows from
   this ADR.

## Alternative (not proposed)
Native-first harness (proposal §8): needs a superseding ADR and explicit owner approval.

## Verification
pytest for the backend packages (fake adapter, synthetic data); XCTest for the native executor,
security and streaming bridge; Vitest/Playwright for the UI; device checks per `milestones/M1.md` §9.
