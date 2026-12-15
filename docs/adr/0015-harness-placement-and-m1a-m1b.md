# ADR-0015: Harness component placement and the M1A/M1B subdivision

Status: **PROPOSED (2026-12-15) — awaiting owner approval.** Owner decisions O-1, O-2, O-10
(`proposals/m1-harness-architecture.md` §7). No code governed by this ADR exists. If approved it
revises `milestones/M1.md` (M1A/M1B; tool use moves from non-goal to M1B) and `ROADMAP.md`; it does
**not** change the modular-monolith decision (ADR-0001).

## Context
- Owner directives of 2026-12-15: the unified M1A–M1B harness specification (harness "primarily
  within the native iOS environment"), then the audit directive ("do not automatically migrate
  backend responsibilities onto the mobile device") and the master roadmap ("do not silently
  relocate existing server-side components to the iPhone"; evaluate placement per component;
  preserve the modular monolith; Memorilla integrates with the backend). Later directives prevail.
- Existing proposals place inference, history and authentication on the server (ADR-0011…0014).

## Decision (PROPOSED)
1. Placement per component as in `proposals/m1-harness-architecture.md` §4: conversation and
   context, inference adapters, `MemoryProvider`, personalization, warm storage, tool registry and
   router, internet gateway on the **backend** (modular monolith packages); native tool execution,
   native confirmation UI, streaming client and the security layer on the **iPhone**; the WebView
   stays display-only (no token, no persistent content).
2. M1 is subdivided into **M1A** (infrastructure, interfaces, fake inference) and **M1B**
   (personalization, storage tiers, internet, tools, first provider), both under v0.1.0. M1B starts
   only after owner acceptance of M1A. M2…M8 numbering unchanged.
3. Future extension points only: Haru as an inference adapter (M3), Lite Memory (M4) and Memorilla
   (M7) as `MemoryProvider` implementations; no runtime dependencies for them in M1.
4. Unfinished capabilities stay hidden behind the existing `/api/health` `features` flags.

## Alternative (not proposed)
Native-first harness (§8 of the proposal): needs a superseding ADR and explicit owner approval.

## Verification
pytest for the harness packages (fake adapter, synthetic data), XCTest for the native executor and
streaming bridge, Vitest/Playwright for the UI; device checks D-A1, D-A2 (M1A).
