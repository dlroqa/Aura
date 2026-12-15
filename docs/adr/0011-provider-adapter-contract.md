# ADR-0011: Inference provider adapter contract and runtime HTTP client

Status: **ACCEPTED — revision 2 (owner approval 2026-12-15, *Owner authorization — Begin M1A
Implementation*), as the architectural baseline for M1A and M1B, subject to the implementation
safeguards recorded in `milestones/M1.md` §12.1.** (Before approval: PROPOSED; direction approved for
reconciliation 2026-12-15.) Covers D-1 (provider architecture, decided:
OpenAI-compatible, fake first), D-2 (server-side profiles, decided) and D-3 (runtime HTTP dependency,
open). Evidence: `REFERENCE-VERIFICATION.md` → *M1 verification spike*. Authoritative M1
specification: `milestones/M1.md`.

**Milestone split (rev. 2):** M1A implements the protocol, the fake adapter and secure provider
configuration (§1 except `openai_compatible.py`, §2). **No HTTP client dependency is added in M1A.**
M1B adds `openai_compatible.py` and promotes `httpx2` (§3, D-3) as the last M1B step, after the
harness foundations; the internet gateway (ADR-0017) uses the same client rules.

Revision history: rev. 1 (2026-12-14, `388ab06`; spike updates `79977da`). Rev. 2 folds the
2026-12-15 note (`b062215`): tool-call event and capability, server-assembled context, M1A/M1B split.

## Context
- M1 adds text conversation (`milestones/M1.md`). `ARCHITECTURE.md` requires provider-specific logic
  to stay in adapters and the frontend never to depend on provider internals (ADR-0001).
- The owner decided (D-1, 2026-12-14): OpenAI-compatible architecture, **deterministic fake provider
  first**; the actual provider and model are **not chosen**. CI never calls a real provider and holds
  no provider key.
- The runtime has only FastAPI and Uvicorn. Calling a provider needs an async HTTP client with
  streaming and cancellation.
- VERIFIED FACT (OpenAI API reference, `developers.openai.com/api/reference/resources/chat`, read
  2026-12-14): `stream: true` streams "using server-sent events"; with `stream_options.include_usage`
  "an additional chunk will be streamed before the `data: [DONE]` message", whose `choices` "will
  always be an empty array"; "If the stream is interrupted, you may not receive the final usage
  chunk". Chunks are `chat.completion.chunk` with `choices[].delta.content` (string or null) and
  `finish_reason` in `stop | length | tool_calls | content_filter | function_call` (the last
  deprecated). `max_tokens` is "deprecated in favor of `max_completion_tokens`". **No error event or
  error format is documented for Chat Completions streams.**
- Other "OpenAI-compatible" servers are not bound by that reference. What a chosen provider supports
  is verified when D-1 is decided, not assumed.

## Decision

### 1. Adapter contract (server, `server/aura_server/inference/`)
- `InferenceAdapter` protocol: `capabilities() -> Capabilities` (streaming text, system prompt,
  context-size hint, `structured_tools`) and `stream_chat(request) -> AsyncIterator[Event]`, with
  `Event = TextDelta(text) | ToolCallRequested(id, name, arguments_json) | Completed(finish_reason,
  usage | None) | Failed(code, retryable)`. The request carries the context **already assembled by
  the server harness** (ADR-0015); adapters never read history, preferences or memories themselves.
  `ToolCallRequested` is only a request: validation and authorisation are ADR-0016's.
  Cancellation is task cancellation: when the consumer stops iterating, the adapter closes its
  upstream response (`async with` scope). No provider type, status text or body leaves the package.
- `fake.py`: scripted, deterministic adapter (fixed deltas, configurable delay, scripted failures:
  timeout, 401, 429, 5xx, malformed chunk, connection drop with and without `[DONE]`). Used by every
  CI test; all CI evidence from it is labelled **synthetic**.
- `openai_compatible.py` (**M1B**): Chat Completions streaming per the verified facts above. Parsing is strict:
  only `data:` lines are interpreted, `data: [DONE]` ends the stream normally, and an end of stream
  **without** `[DONE]` is `stream_interrupted` (reply stored as `partial`). Because no in-stream error
  format is documented, an unexpected JSON shape is a `provider_unavailable` failure, never shown
  raw. Usage is optional (`include_usage` only if the profile says the provider supports it). The
  token-limit field (`max_completion_tokens` or legacy `max_tokens`) is per profile.
- Retry: at most one retry, only **before the first delta** and only for connect errors, timeouts and
  HTTP 429/5xx. Never after text was streamed (no duplicate text).

### 2. Provider profiles: server configuration only in M1 (D-2)
- A TOML file named by `AURA_PROVIDERS_FILE` (read with stdlib `tomllib`), owner-edited on the host:
  `id`, `display_name`, `kind` (`fake | openai_compatible`), `base_url`, `model`, `key_file`,
  timeouts (connect, first byte, idle between deltas, total), optional limits, `include_usage`,
  `token_limit_field`.
- The API key is read from `key_file` (for example a Docker secret, mode 0600, outside the
  repository; start-up refuses a key file readable by group or others). Never an environment
  variable, never a command-line argument, never logged, never returned (`GET /api/providers` gives
  `configured: true|false` only).
- No route creates or edits profiles in M1. Editing from the app needs a new ADR (it would be an
  `admin` route under ADR-0014).
- Endpoint rules, checked at load **and** per request: `https://` required, except a host
  explicitly listed in `allow_plain_http_hosts` (loopback or tailnet inference host only); redirects
  never followed; resolved addresses in link-local (`169.254.0.0/16`, `fe80::/10`) and cloud-metadata
  ranges refused. KNOWN LIMITATION: the address check and the connection resolve DNS separately (a
  rebinding window). Accepted because only the owner writes profiles (D-2).

### 3. Runtime HTTP client (M1B): promote `httpx2==2.18.1` from the dev group (D-3, owner approval needed)
| | |
| --- | --- |
| Package | `httpx2` 2.18.1, BSD-3-Clause, maintained by Pydantic Services Inc., "Production/Stable" (package metadata) |
| Why this one | Already the pinned, hash-locked test client (Starlette's `TestClient` uses it, `REFERENCE-VERIFICATION.md`). Async streaming (`AsyncClient.stream`, `aiter_lines`), anyio-based like FastAPI, so task cancellation closes the upstream stream (local preflight, below) |
| New runtime packages | `httpx2`, `httpcore2`, `truststore` (all already in `uv.lock` and in every pip-audit run, which audits **all** groups). `anyio`, `idna` and `h11` are already runtime dependencies. `httpx2-jsfetch` is installed only on Emscripten |
| Audit | pip-audit, Security workflow on the merge candidate of PR #2: no findings (run linked in `HANDOFF.md`) |
| Alternatives rejected | stdlib `urllib` in threads (blocking; no clean cancellation of a stream); `aiohttp` (a separate dependency tree, none of it in the lock today); the vendor SDK `openai` (adds a second HTTP stack and vendor coupling, which conflicts with D-1's provider-neutral design) |

Mandatory client configuration (VERIFIED FACT from the installed 2.18.1 source; enforced by tests):
- `trust_env=False`. The default `True` honours proxy environment variables and `SSL_CERT_FILE` /
  `SSL_CERT_DIR` (`httpcore2/_ssl.py`), which would let the host environment redirect or re-trust
  provider traffic that carries the API key.
- `follow_redirects=False` (the default; set explicitly so a library change cannot flip it).
- `verify` left at its default: on Linux, a client context with `VERIFY_X509_STRICT` and
  `VERIFY_X509_PARTIAL_CHAIN` loading OpenSSL's compiled-in CA paths (with fallbacks); on macOS, the
  `truststore` system trust store. MEASURED in the container (CI spike run 49473104227): OpenSSL
  3.0.22, `/usr/lib/ssl/cert.pem` and `/usr/lib/ssl/certs` present.
- An explicit `Timeout` per profile (the library default is 5 s for everything, too short for a first
  token) and a line-length cap (the `aiter_lines` default is 1 MiB).
- One `AsyncClient` per process, closed on shutdown.

## Consequences
- Adding a real provider later is a configuration change plus verification of that provider's
  streaming behaviour. Choosing it (D-1) also decides where prompts go: diagnostic or synthetic only
  until D-7.
- The runtime image grows by three pure-Python packages. Their advisories are already watched.

## Verification
- pytest with the fake adapter: event order, `[DONE]` and missing-`[DONE]` handling, each scripted
  failure mapped to the M1 error model, retry only before the first delta, cancellation closes
  upstream, canary key absent from responses, SSE events and logs, client built with
  `trust_env=False` and `follow_redirects=False`, rejected profile URLs.
- Local preflight 2026-12-14 (not CI evidence): FastAPI `StreamingResponse` relaying an `httpx2`
  upstream stream; a client disconnect cancelled Aura's generator and the upstream generator.
