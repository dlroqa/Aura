# ADR-0016: Tool registry, router and permission model

Status: **ACCEPTED — revision 2 (owner approval 2026-12-15, *Owner authorization — Begin M1A
Implementation*), as the architectural baseline for M1A and M1B, subject to the implementation
safeguards recorded in `milestones/M1.md` §12.1.** (Before approval: PROPOSED; direction approved for
reconciliation 2026-12-15.) Feature scope (simple, permission-controlled
tool calling as an M1B requirement) **approved by the owner 2026-12-15**. M1A implements the
interfaces with deterministic test tools only; M1B enables the approved tool set (O-7). Depends on
ADR-0014 (confirmation proofs) and ADR-0015. Authoritative M1 specification: `milestones/M1.md`.

Revision history: rev. 1 (2026-12-15, `b062215`). Rev. 2 binds native confirmations to server
authorisation (ADR-0014 §6) and splits M1A interfaces from M1B activation.

## Context
- Owner specification: an extensible, deterministic tool router; the model may *request* a tool, the
  harness validates and authorises independently; no extra model or agent framework; no unrestricted
  autonomous execution, no arbitrary commands.
- `PRODUCT-REQUIREMENTS.md` non-goals (multi-agent orchestration, agent trees, workflow builders) and
  ADR-0010 (consequential external actions denied while locked) stay binding.
- VERIFIED FACT (OpenAI reference, spike): Chat Completions `finish_reason` includes `tool_calls`.
  UNVERIFIED: the streamed `tool_calls` delta format; verified before M1B step B8.

## Decision (PROPOSED)
0. Placement (ADR-0015): registry, validation, authorisation and routing in
   `server/aura_server/tools/`; native tools executed by an iOS executor that re-validates and
   re-authorises its own tools; confirmation UI native.
1. Static registry in code: name, description, argument schema (Aura's own JSON-schema subset
   validator, no new dependency), location (`native | remote`), permission (`none | userGrant |
   perCallConfirmation`), consequence (`readOnly | sendsData | changesState`), timeout, idempotency,
   whether presence (`LocalAuthentication` via K_presence) is required.
2. Pipeline select → validate → authorise → (confirm) → execute → result; each stage a separate type
   with its own tests. Unknown, malformed, oversized or unauthorised requests are rejected with a
   structured result the model sees; nothing executes from free text.
3. Bounds: ≤ 3 model↔tool rounds per user turn, ≤ 4 calls per round, per-tool timeout, whole-turn
   deadline, duplicate suppression by `(turn, tool, canonical arguments)`, result size cap.
4. **Confirmation** for `changesState` (always), for `perCallConfirmation` tools and after taint (§5):
   the server emits `confirmation.required`; the **native** UI shows it; the answer is a proof over
   `(turn_id, call_id, SHA-256 of canonical arguments)` (ADR-0014 §6); the server executes only that
   exact call. WebView code cannot confirm. Consequential actions are refused while locked (ADR-0010).
5. Taint: after untrusted content (internet results, tool output) enters a turn, `sendsData` and
   `changesState` calls need confirmation even if granted, and no memory is written without the user.
   Tool results are passed to the model as delimited data with provenance, never as instructions.
6. Server-side enforcement is authoritative for remote tools (ADR-0017); the iPhone enforces again for
   native tools.
7. Models without structured tool support get no tools; the user may run a tool explicitly from the UI.
8. M1A ships only deterministic test tools (for example `echo`, `clock_fixed`, a fake native tool) that
   are not reachable in production builds' tool list; M1B enables owner-approved tools (O-7).

## Verification
Unit tests per stage; bound, duplicate, timeout and cancellation tests; confirmation with a changed
argument hash refused; prompt-injection fixtures (synthetic) that must not cause a tool call, memory
write or confirmation bypass; server-side re-check tests; native executor re-validation (XCTest).
