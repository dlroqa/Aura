# ADR-0012: M1 streaming transport (Server-Sent Events over the existing HTTPS origin)

Status: **ACCEPTED — revision 2 (owner approval 2026-12-15, *Owner authorization — Begin M1A
Implementation*), as the architectural baseline for M1A and M1B, subject to the implementation
safeguards recorded in `milestones/M1.md` §12.1.** (Before approval: PROPOSED; direction approved for
reconciliation 2026-12-15.) Revises `ARCHITECTURE.md` *Transport*
("WebSocket … initial candidate") **for M1 only**. Depends on ADR-0014 for authentication of streams.
M1A implements the whole transport, including the tool events with a fake native tool; M1B enables
real tools. Authoritative M1 specification: `milestones/M1.md`.

Revision history: rev. 1 (2026-12-14, `388ab06`; SDK facts `79977da`, `a7e386e`). Rev. 2 folds the
2026-12-15 note (`b062215`): tool and confirmation events, the tool-result route, lease expiry.

## Context
- M1 needs one-directional streaming of reply text. Voice (M2+) needs bidirectional audio and may
  still need WebSockets; that decision stays with M2.
- `SECURITY.md` → *Future transports*: native client on the bound origin, redirects refused, bearer
  header only, no tokens in query strings. The gate middleware refuses every `/api` WebSocket (1008).
- VERIFIED FACT (installed source): Uvicorn 0.56.0 reports ASGI HTTP `spec_version` "2.3". For that
  version, Starlette 1.10.0's `StreamingResponse` runs the body generator and a `http.disconnect`
  listener in one task group and cancels the generator when the client disconnects.
- Local preflight 2026-12-14 (not CI evidence): client disconnect after 3 events → Aura's
  generator got `CancelledError`, a shielded cleanup ran, and the upstream generator was cancelled.
- VERIFIED FACT (Capacitor 9.1.1 source, `CAPPlugin+Bridge.swift`): plugins push events to the
  WebView with `notifyListeners(_:data:)`.
- VERIFIED FACT (MDN `Response.body`): a `ReadableStream`, Baseline "widely available". The WebKit
  path is proven by Playwright in CI, not by this reference.
- VERIFIED FACT (iOS 27.2 SDK interface, CI spike run 49473104020): `URLSession.AsyncBytes`
  (`AsyncSequence`, `Sendable`, iOS 15.0+) with `lines`; and (run 49476327108)
  `func bytes(for request: URLRequest, delegate: (any URLSessionTaskDelegate)? = nil) async throws ->
  (URLSession.AsyncBytes, URLResponse)`. UNVERIFIED: that the per-task delegate's redirect refusal
  applies to this call (XCTest in step 3). Apple's
  developer pages render with JavaScript and could not be read by the agent.
- UNVERIFIED (device): whether Tailscale Serve forwards a streamed response incrementally or buffers
  it. Measured at M1-1 (time to first text vs. time to completion).

## Decision
1. **Transport:** `POST /api/conversations/{id}/turns` answers `text/event-stream` on the existing
   HTTPS origin. Headers: `Cache-Control: no-store`. No WebSocket in M1; the 1008 refusal stays.
2. **Events** (`event:` + one-line JSON `data:`): `turn.started {conversation_id, turn_id}`,
   `delta {text}`, `tool.request {call_id, name, arguments}` (native tools; answered by
   `POST /api/conversations/{id}/turns/{turn_id}/tool-results/{call_id}` with a proof, ADR-0014 §6),
   `tool.started` / `tool.result` (display summaries), `confirmation.required {call_id, description,
   arguments}` (consequential tools; answered by a native confirmation proof),
   `turn.completed {finish_reason, latency_ms, usage?}`, `turn.failed {error: {code, message,
   retryable}}` (incl. `lease_expired`), and comment heartbeats (`: hb`) every 15 s.
   The stream ends after exactly one terminal event. No `id:` and no `Last-Event-ID` replay: after an
   interruption the client reloads the conversation from the server (source of truth, ADR-0013).
3. **Server cancellation:** client disconnect, the cancel route, the ADR-0014 lease expiry and token
   revocation all cancel the turn task. The generator's cleanup runs shielded (anyio) and persists
   the turn as `cancelled` (or `partial` after an upstream interruption). One in-flight turn per
   conversation (second request → 409 `turn_in_progress`).
4. **iOS (primary):** the native `SecureServerClient` reads the byte stream on the bound origin with
   the same per-task redirect refusal, ephemeral session and header injection as the gate, parses
   SSE natively, and forwards parsed events to the WebView with `notifyListeners`. The token, raw
   HTTP and proofs (ADR-0014) never enter the WebView. No background streaming is claimed.
5. **Browser/PWA:** `fetch` with a streamed body, `redirect: 'error'`, `credentials: 'omit'`, bearer
   header from memory. `EventSource` is not used: the design requires `POST` and an `Authorization`
   header (whether `EventSource` can send either is not relied on). CORS adds `POST`, `DELETE` and
   `Content-Type` explicitly, with tests.

## Consequences
- One HTTP stack for M1 (no WebSocket authentication design yet). M2 decides its own transport.
- Proxies that buffer would remove incrementality, not correctness. M1-1 measures it on the
  deployed path.

## Verification
- pytest: event grammar and order, exactly one terminal event, heartbeat, disconnect → `cancelled`
  persisted and upstream closed, 409 on a second turn, WebSocket still 1008.
- XCTest: SSE parser (split chunks, multi-byte UTF-8 across chunks, comments), redirect refused on the
  streaming task, token absent from bridge payloads, cancellation.
- Playwright (5 browsers): streamed text appears before completion; no credential or content in
  WebView storage.
- Device M1-1: time to first text and to completion through Tailscale Serve (MEASURED).
