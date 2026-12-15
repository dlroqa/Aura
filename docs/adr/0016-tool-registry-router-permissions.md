# ADR-0016: Tool registry, router and permission model

Status: **PROPOSED (2026-12-15) — awaiting owner approval.** Feature scope (tool calling as an M1B
requirement) **approved by the owner 2026-12-15**; this ADR's design is not yet approved. Owner decisions O-7 (tool set) and O-8
(internet defaults). Depends on ADR-0015. Design detail: `proposals/m1-harness-architecture.md` §4–§5.

## Context
- Owner specification: an extensible, deterministic tool router (the unified specification said
  Swift-based; the later master roadmap keeps server-side components on the server, so the router
  runs in the backend and Swift executes native tools); the model may *request*
  a tool, the harness validates and authorises independently; no extra model or agent framework.
- `PRODUCT-REQUIREMENTS.md` non-goals (multi-agent orchestration, agent trees, workflow builders) and
  ADR-0010 (consequential external actions denied while locked) stay binding.
- VERIFIED FACT (OpenAI reference, spike): Chat Completions `finish_reason` includes `tool_calls`.
  UNVERIFIED: the streamed `tool_calls` delta format; verified before M1B step 3.

## Decision (PROPOSED)
0. Placement (ADR-0015): registry, validation, authorisation and routing in
   `server/aura_server/tools/`; native tools executed by an iOS executor that re-validates and
   re-authorises its own tools; confirmation UI native.
1. Static registry in code: name, description, argument schema (Aura's own JSON-schema subset
   validator), location (`native | remote`), permission (`none | userGrant | perCallConfirmation`),
   consequence (`readOnly | sendsData | changesState`), timeout, idempotency.
2. Pipeline select → validate → authorise → execute → result; each stage a separate type with its
   own tests. Unknown, malformed, oversized or unauthorised requests are rejected with a structured
   result the model sees; nothing executes from free text.
3. Bounds: ≤ 3 model↔tool rounds per user turn, ≤ 4 calls per round, per-tool timeout, whole-turn
   deadline, duplicate suppression by `(turn, tool, canonical arguments)`.
4. Confirmation for `changesState` (always) and for `perCallConfirmation` tools is shown in **native**
   UI, never decided by WebView code; `LocalAuthentication` for the highest-risk ones (owner list).
5. Taint: after untrusted (internet) content enters a turn, `sendsData`/`changesState` calls need
   confirmation even if granted, and no memory is written without the user.
6. Server-side enforcement is authoritative for remote tools (ADR-0017); the iPhone enforces again
   for native tools.
7. Models without structured tool support get no tools; the user may run a tool explicitly from the
   UI.

## Verification
Unit tests per stage; bound, duplicate, timeout and cancellation tests; prompt-injection fixtures
(synthetic) that must not cause a tool call or memory write; server-side re-check tests.
