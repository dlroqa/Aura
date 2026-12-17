# Changelog

## [Unreleased] — M1 text conversation harness (M1A automated validation complete, device acceptance pending; target 0.1.0)
### M1A implementation (branch `milestone/m01-conversation`; synthetic data and fake providers only)
- **Stage R-2 production corrections (2026-12-17, owner-authorised; GitHub Actions verification in `HANDOFF.md`):**
  KI-045 lease expiry enforced on renewal; lease watcher survives token-store read errors (KI-047); KI-043 committed
  terminal, bounded ended-turn records and three-way renewal (`409 turn_ended` / `409 lease_expired` / 404) on the
  server and in the native client; KI-046 exception recovery; suppressed adapter cancellation and turn deadline never
  stored as complete (KI-049); second stop during the final write ordered (KI-048); Stop after commit answers
  `409 turn_ended` and the app keeps the authoritative terminal (KI-050); fixed transport message and type-only
  storage-failure log (KI-051); KI-044 mitigation `Connection: close` on the turn stream only (not a resolution);
  A-6 backend-log safeguards in the iOS workflow (pattern-based, fail closed). Local: pytest 556 passed / 0 failed,
  Vitest 53, ruff/format/mypy clean; Swift not compiled locally. Independent audit at two gates. No deployment change.
- **Stage R-1B failing-first checkpoint `089e8bf` (2026-12-17, tests only; CI 37 intended failures, iOS 3, Security ✓):** KI-045 (renewal at/after the
  lease deadline must fail closed; 12 regression + 7 guard tests) and KI-046 (unexpected adapter exception must end
  the turn; 18 regression + 5 guard tests); GitHub Actions 37 failed / 345 passed as intended. No production change.
- **Stage R-1 failing-first checkpoint `81dbb30` (2026-12-17, tests only):** KI-043/KI-044 regression tests fail as
  intended in GitHub Actions (CI 7 pytest failures, iOS 3 XCTest failures; Security ✓). Renewal contract
  (`turn_ended` / `lease_expired`) approved and documented, not implemented. KI-045 and KI-046 recorded.
- **Path B resolution, Stage R-0/R-1 (2026-12-17, docs only in this entry):** KI-043 (terminal-event / lease-renewal
  race, confirmed from source; renewal `404` found ambiguous, `409 turn_ended` contract PROPOSED) and KI-044
  (second-turn transport failure in iOS run 49962866970; stale keep-alive reuse supported, not established)
  recorded. Failing-first regression tests prepared, not committed; no production change.
- **Step 11 device acceptance (in progress, owner-reported, candidate `54cb67e`, docs only):** development
  backend deployed on the Mac (arm64, loopback + Tailscale Serve 8444; step 6 INCOMPLETE, KI-040 IPv4-only
  exception); D-A1(a) pairing kept across the M1A install (same version numbers; G-1 condition open), D-A1(b)
  Secure Enclave enrollment, D-A2 synthetic conversation — PASS with recorded limitations. D-A2's "no 403"
  expectation corrected for the designed stale-epoch retry (`DEPLOYMENT-M1A-DEV.md` §4.4); KI-041 records its
  extra round trip (65–183 ms measured). No application change.
- **Step 11 M1-1 ACCEPTED by the owner (2026-12-17; M1-1 only, not M1A):** D-A2 accepted. Step 1 prerequisites and
  Step 2 profile selection (dev clone `providers.toml` → `synthetic-slow` written in place, inode kept; dev-only
  restart; credentials, enrollment and history unchanged; stable backend and Tailscale unchanged) PASS, closure
  confirmed. Step 3 on the iPhone: incremental rendering (owner-reported, sampled frames), one 20.677 s `complete
  stop` turn, 5 designed stale-epoch refusals each recovered once, 3 lease renewals, 19/19 exact stored-content
  checks, credential hashes MATCH, log-based stable isolation, no host sleep. Corrections: the recording contained a
  notification banner (content not retained); identical author identities do not establish single-writer
  provenance. KI-042 records host-sleep gaps in the temporary host's health logs. R2 (provider restore) deferred.
  Final candidate `54cb67e`: CI 49699946715, Security 49699946657, iOS 49699946751 ✓ (KI-038 close criterion met;
  KI-039 future-run masking verified). M1-2 procedure proposed. No application change.
- **KI-038 (owner-approved native lifecycle correction, `2397b75`):** per-stream identity for the reader,
  lease callback, cancel and tool results; the first terminal event ends the turn at once (next message
  accepted immediately, exactly one terminal outcome); Stop after completion does nothing; stale lease
  renewals ignored; `turn_in_progress` for a genuine refusal. 11 regression tests, committed first and
  MEASURED on the original implementation (iOS 49695393120: 9 failed as designed, 2 guards passed).
- **A-6:** two consecutive turns end to end; server-side completion evidence (audit lines + stored rows)
  replaces a bare POST log check.
- **CI hygiene (KI-023b, KI-039):** failure-only simulator diagnostics; uploads sanitized by
  `scripts/ci_redact_credentials.py` with a synthetic-canary self-test and fail-closed withholding; every
  credential mask on its own line (the full throwaway CI token had been printed in public job logs; logs
  preserved by owner decision); 8 affected artifacts deleted after sanitized evidence
  (`docs/evidence/`).
- **KI-037 (iOS test synchronisation, owner-approved Option A):** `testStreamedEventsReachTheWebViewAsDisplayDataOnly`
  waits, within the existing bound, for native stream cleanup after `turn.completed` before its
  assertions (iOS run 49682291573); all assertions unchanged, no production change. The investigation
  recorded **KI-038** (latent native lifecycle defects after the terminal event; fix awaits owner
  approval) and **KI-023b** (A-6 `app.launch()` terminate failure, simulator family, open). KI-035 and
  KI-036 validated by CI 49682291339 on `879f69e`.
- **KI-035 — schema migration 2, persisted ordering (owner-approved 2026-12-15; ADR-0013 *Schema revision
  addendum*):** CI run 49667759542 (`0ac6f35`) showed that conversations and messages were ordered by
  millisecond timestamps with random-UUID tie-breakers. New `messages.seq` and
  `conversations.activity_seq` (positive, NOT NULL, unique indexes) from one allocator inside each write's
  transaction; history, conversation and context-window reads order by them; timestamps unchanged.
  Forward-only migration 2 rebuilds both tables (child dropped before parent, FK reference rewritten),
  backfills deterministically from insertion order, keeps each turn's user row first; every migration now
  runs `foreign_key_check` before commit and uses the KI-033 rollback handling; `VACUUM` after a migration
  run that left free pages. Tests: `test_ordering.py` (15, all failing on `0ac6f35`), `test_migration_v2.py`
  (7), container v1→v2 check. Migration 1 and the original failing assertion unchanged.
- **KI-036 (CI test tool):** the post-restart storage status check writes to a file before `grep -q`
  (SIGPIPE under `pipefail` with the image's unbuffered Python; run 49676384576).
- **Step 11 preparation (owner-approved procedure 2026-12-15; nothing deployed or installed):**
  `d9129d5` — `synthetic-lease-probe` fake profile (≈ 120 s, within production limits) and
  `scripts/m1_9_timeline.py` (server-side M1-9 verdict from timestamped logs; ids/timings only);
  `a8fab23` — `scripts/check-dev-deployment.sh` (read-only preflight record and validation of the non-443
  development origin: certificate on the real port, IPv4/IPv6 LAN isolation with explicit `SKIP` → exit 2,
  stable-deployment comparison; `check-deployment.sh` unchanged, KI-028 open); `0ac6f35` (S11-4, KI-032) —
  `App-Diagnostic` scheme/`Diagnostic` configuration for M1-9 only, with iOS CI proving the diagnostic code
  absent from the Release archive and the normal Debug build (positive control in a Diagnostic build).
  `DEPLOYMENT-M1A-DEV.md` approved and completed (§5 schema 2, §6 one-step execution protocol with a
  read-only Mac preflight).
- **Step 1 — storage foundation (ADR-0013 §1–§2):** `server/aura_server/storage/`: SQLite connection
  manager with `journal_mode=DELETE`, `secure_delete=ON`, `foreign_keys=ON` set and read back,
  `quick_check`, `autocommit=False`; single worker thread (`AsyncDatabase`); `schema_version` with
  ordered forward-only migrations (v1: `conversations`, `messages`, STRICT tables), pre-migration
  online-backup snapshot, refusal of newer schemas and damaged files at start-up; `python -m
  aura_server.storage status|backup`. New setting `AURA_DATABASE_FILE` (image default
  `/data/aura.db`; unset = no storage, as before). pytest (17) + container storage check in CI.
- **Step 2 — inference contract, fake provider, secure configuration (ADR-0011 §1–§2):**
  `server/aura_server/inference/` (`InferenceAdapter` protocol and events, deterministic scripted
  `FakeAdapter` with timeout/401/429/5xx/malformed/drop/stall failures, adapter-independent stream
  guard with first-event/idle/total timeouts and one retry only before output), provider profiles from
  `AURA_PROVIDERS_FILE` (TOML; key file mode 0600 enforced, https-only URLs except allow-listed hosts,
  link-local/metadata literals refused, unknown fields refused, keys redacted from logs and never
  served). `openai_compatible` profiles are validated but unavailable in M1A (no HTTP client
  dependency). Shared M1 error model `errors.py`. pytest: `test_inference.py`, `test_providers.py`.
- **Step 3 — harness interfaces (ADR-0013 §8/§10, ADR-0015, ADR-0016):** `memory/` (`MemoryProvider`,
  null and fake), `storage/tiers.py` (`HotStore` with total/per-entry byte caps, TTL and LRU;
  `ArchiveStore` with a null implementation; `StorageManager`), `tools/` (JSON-schema subset validator,
  static registry — **empty in production** —, router pipeline select → validate → duplicate check →
  authorise → confirm → execute → result, confirmation bound to the SHA-256 of canonical arguments,
  native-tool rendezvous, timeouts and result cap). Deterministic test tools live only in
  `tests/support`. pytest: `test_tools.py`, `test_tiers.py`.
- **Step 4 — context assembly and turn orchestration (ADR-0012 §3, ADR-0013, ADR-0015, ADR-0016 §3):**
  `harness/context.py` (system prompt, memory data block, newest history within a character budget),
  `harness/repository.py` (conversations/messages on the SQLite store; delete one; delete all + VACUUM),
  `harness/turns.py` (turn task separate from the HTTP stream; exactly one terminal outcome persisted
  before the terminal event — `complete`, `partial`, `failed`, `cancelled` — shielded from
  cancellation; one in-flight turn per conversation; per-device turn rate; message, context and reply
  limits; whole-turn deadline; ≤ 3 tool rounds × ≤ 4 calls; revocation hook `cancel_device`). A turn
  cancelled before its first step still persists `cancelled` (asyncio never runs the body of a task
  cancelled that early: found by a hanging test, fixed). pytest: `test_turns.py`.
- **Step 5 — server authentication (ADR-0014 rev. 2 + rev. 2.1 addendum; D-3b `cryptography==51.0.1`):**
  `device_auth.py` (enrollment codes: 128-bit, hashed, token-bound, 10 min, 5 attempts, single use,
  consumed atomically under `flock`; P-256 keys; `ios`/`browser` client classes; separate
  `device-auth.json` so gate tokens keep their format), `proofs.py` (canonical string v1, server
  epochs, ±30 s timestamps, pre-start refusal, nonce cache with concurrent-replay protection, single-use
  operation-bound challenges, failure rate limit), middleware enforcement on `sensitive`/`admin`
  routes (browser → `forbidden_client`, unenrolled → `enrollment_required`, admin → K_presence over a
  challenge), `POST /api/device/keys` with proof of possession, `GET /api/auth/challenge`,
  `harness/leases.py` (watcher independent of events; expiry anchored to the epoch; revocation stops
  turns within a tick), CLI `tokens issue --browser | enroll | list | revoke` (revoke deletes keys),
  `/api/session` reports client class and enrollment, `AURA_PUBLIC_ORIGINS` (unset ⇒ fail closed),
  INFO audit lines with key redaction on handlers. Shared vectors `tests/vectors/proof-v1.json`.
  pytest `test_proofs.py`; container check `tests/container/proof_check.py` + image source check.
  Existing gate test `test_sensitive_and_admin_allowed_when_unlocked` superseded by design (token +
  `unlocked` header is no longer enough; now asserted refused, and allowed only with proofs).
- **Step 6 — conversation routes and SSE (ADR-0012, ADR-0013 §4, ADR-0014 §4–§6):**
  `conversation_api.py` — every M1A route of `milestones/M1.md` §10 with its access class
  (`GET /api/providers` general; conversations, turns, lease, cancel, tool results, delete one
  sensitive; delete all admin with a K_presence `delete_all` challenge); SSE event grammar with one
  terminal event, 15 s comment heartbeats, revocation check before every event and heartbeat, client
  disconnect → `cancelled`; deletes refused while a turn streams; validation errors mapped to the M1
  error model without echoing input; `/api/health` `text_conversation` true only with storage, an
  available provider and configured proof origins. pytest `test_conversations.py` (raw ASGI client for
  true streaming); container check `tests/container/conversation_check.py` (stream, restart, delete all
  with presence proof, canary absent from the database file).
- **Step 7 — native iOS security bridge (ADR-0014; A10/A11 native):** `Aura/Security/AuraProofs.swift`:
  canonical proof format identical to the server (shared vectors), Secure Enclave key factory with
  explicit `WhenUnlockedThisDeviceOnly` access control (K_unlock `.privateKeyUsage`, K_presence
  `+ .userPresence`), Keychain storage of the Enclave key blobs (this device only), `ProofSession`
  (enrollment with proof of possession; K_unlock-signed `sensitive` requests; privileged requests with a
  fetched single-use challenge and a new `LAContext` with no reuse window; one retry on `proof_stale`
  with the server's new epoch; 401 deletes credential and keys), `LeaseKeeper` (renewal; stop on
  lock/resign-active). Pairing bridge: native enrollment prompt, `enrolled`/`keyId` in results, keys
  forgotten on unpair, revocation and re-pairing. XCTest `ProofKeyTests` with **software P-256
  stand-ins** (not Secure Enclave evidence). Gate test `testBridgeResultsNeverContainTheToken` extended
  for the new public `enrolled`/`keyId` fields.
- **Step 8 — native iOS streaming bridge (ADR-0012 §4, ADR-0014 §4–§6, ADR-0016; A3/A10 native):**
  `Aura/Bridge/AuraConversationPlugin.swift` (JS `AuraConversation`): signed conversation requests;
  turn streams read with `URLSession.bytes(for:delegate:)` and the redirect-refusing delegate on the
  task; byte-level SSE parser (complete events only, so split UTF-8 is safe); display-only events to the
  WebView via `notifyListeners`; lease renewal at the server's `renew_interval`, stop on lock/resign
  (connection closed, UI told to hide pending text); client-detected `stream.interrupted`; native tool
  executor that re-validates its own registry (empty in production); native confirmation that
  recomputes the canonical-argument SHA-256 and declines anything it cannot reproduce; delete-all through
  a K_presence proof. Shared vector `tests/vectors/tool-arguments-v1.json` (pytest + XCTest). XCTest
  `ConversationStreamTests` (stub streams, software keys).
- **Step 9 — shared UI (A1 client, A13):** `lib/conversation.ts` (typed `AuraConversation` bridge,
  pure reducer for every turn transition incl. unlocked → locked mid-reply, M1 error texts), `Chat`
  (iOS text chat: polite live log, Stop while streaming, errors keep the draft with retry, locked hides
  pending text, content in memory only) placed above the unchanged M0.1 voice diagnostic, `History`
  (native list, delete one, delete all with confirmation then Face ID/passcode), Settings → Security &
  pairing enrollment (native code prompt, key fingerprint). Browser: unchanged with the feature off; with
  it on, an explicit "iPhone app only in this version" notice (D-8). One new `--danger` token. Vitest
  `conversation.test.ts`, `Chat.test.tsx`; Playwright `tests/e2e/conversation.spec.ts`.
- **A-6 end to end in the simulator:** XCUITest `ConversationEndToEndUITests` pairs with a local Aura
  server over HTTPS (throwaway CI CA added to the simulator), enrolls with a CLI code in the native
  (secure-entry) prompt, sends a synthetic message, sees the streamed fake-provider reply and finds it in
  History; runs in its own iOS workflow step after the launch screenshots; server log checked for
  credentials and content. Simulator builds use software P-256 keys (`SimulatorSoftwareKeyFactory`,
  `#if targetEnvironment(simulator)`); the archive check proves the type is absent from the device build.
  Enrollment code field is now secure entry. Workflow fix (`7f2a1f4`): binary checks read `strings`
  output from a file (`strings | grep -q` failed with SIGPIPE under pipefail).
- **Step 10 — acceptance audit A-1…A-15 and corrections (`16c761f`):**
  - **Fixed (KI-033):** after `SQLITE_FULL` the server's single SQLite connection could no longer commit
    until a restart, and the original error was hidden by a failing `rollback()`.
  - `storage_full` (507) is now produced: a full database refuses new conversations and turns, a reply
    that cannot be stored ends with `turn.failed storage_full`; nothing is deleted to make room.
  - Playwright `conversation-native.spec.ts`: the production web build in Chromium, WebKit and Firefox
    with a test-only stand-in for the native Capacitor plugins — incremental streaming, every
    client-visible error row, draft kept, retry only when useful, lock hides pending text, axe, nothing
    persisted in Web Storage, cookies, IndexedDB or Cache Storage.
  - pytest: `provider_misconfigured` over HTTP; Swift-signed canonical proof vectors verified by Python.
  - Docs: acceptance matrix (`REQUIREMENTS-TRACEABILITY.md`), step 11 procedure proposed
    (`DEPLOYMENT-M1A-DEV.md`, `docker-compose.dev.yml`, `deploy/dev/providers.toml`; **not executed**),
    `SECURITY.md` M1A controls, KI-032 (M1-9 switch), KI-034.
- **KI-031-F** (owner-approved corrective test change): deterministic time limit in
  `testSessionsAreTimeBounded` via an injected sleeper; new real-clock regression test.

### Owner decisions (2026-12-15)
- **M1A implementation authorised.** ADR-0011…0017 revision 2 accepted as the M1A/M1B baseline;
  `milestones/M1.md` approved; O-10 (M1A acceptance list incl. M1-9, M1-10), D-3b
  (`cryptography==51.0.1`, with conditions), KI-031-F and the O-11 deployment-separation requirement
  approved. Safeguards recorded in `milestones/M1.md` §12.1.

### Planning (branch `milestone/m01-conversation`, from `main` @ `d32a6dd`)
- **Unified M1A/M1B reconciliation (2026-12-15, docs only).** `milestones/M1.md` rewritten as the
  single authoritative M1 specification (status vocabulary, M1A/M1B scope, placement, security and
  storage summaries, acceptance criteria incl. M1-9 and M1-10, one consolidated owner-decision table,
  sequential implementation plan, decision trail of superseded statements). ADR-0011…0017 **revision 2**
  (pending-revision notes folded in; direction approved by the owner, final approval pending). ADR-0014
  rev. 2: CLI-issued single-use enrollment codes (closes the stolen-token enrollment race; gate tokens
  are not auto-enrolled), versioned canonical signing string, pre-restart replay refusal, server
  challenges with a fresh `LAContext` for privileged ops, lease timer independent of events, native
  confirmations bound to server authorisation, test-only bypass replaced by dependency injection.
  ADR-0013 rev. 2: record authority, deletion propagation, offline staleness, revocation purge, storage
  caps and archive failure recovery. ADR-0017 rev. 2: full destination list incl. IPv4-mapped/NAT64,
  connect-to-validated-address DNS-rebinding rule, decompression and port bounds. `ROADMAP.md`,
  `ARCHITECTURE.md`, `PRODUCT-REQUIREMENTS.md`, traceability (new AURA-SEC-007) aligned; the harness
  proposal is now the supporting design record. KI-031 investigated (pre-existing host-app main-thread
  stalls; not workflow-induced). No application code.
- ADR-0011 provider adapter contract + runtime HTTP client, ADR-0012 SSE streaming transport,
  ADR-0013 conversation persistence and deletion, ADR-0014 authentication reassessment
  (device-bound Secure Enclave proofs, stream leases, revocation during streams, user presence for
  delete-all): **PROPOSED**, awaiting owner approval.
- Verification spike: official references and installed sources recorded in
  `REFERENCE-VERIFICATION.md`; report-only CI steps for iOS SDK declarations, container SQLite/TLS
  and the candidate `cryptography` audit. No application code.
- M1A–M1B reconciliation (2026-12-15) of the unified harness specification, audit directive and
  master roadmap: `proposals/m1-harness-architecture.md` (audited baseline, M0–M8 status, conflicts
  C-1…C-9, per-component placement in the modular monolith, M1A/M1B scope and acceptance, owner
  decisions); ADR-0015 (placement, M1A/M1B), ADR-0016 (tool registry, router, permissions), ADR-0017
  (remote internet gateway) **PROPOSED**; revision notes on ADR-0011…0014. Report-only iOS CI step
  for the simulator SQLite runtime, file protection, CloudKit and LocalAuthentication declarations.
  No application code.
- Owner decision 2026-12-15: tool calling approved as an M1B feature requirement (scope only).
  Three-tier storage design for owner acceptance: server-authoritative SQLite, read-only iPhone cache,
  optional phone-bridged CloudKit archive (proposal §9).

## M1 entry security gate (owner-accepted 2026-12-14; merged to `main` as `d32a6dd`, PR #2)
### Security (branch `milestone/m01-security-gate`; merge to `main` authorised by the owner)
- **Owner acceptance (2026-12-14):** the owner formally accepted the M1 entry security gate G-1…G-9
  (code `359f55b` = device-tested `cb7bef5`; based on documentation head `9533674`), with recorded
  conditions: G-5 for the temporary diagnostic deployment only (KI-027); different-version Keychain
  upgrade persistence verified at the first M1 install over the paired gate build; KI-028 fixed
  before permanent hosting. KI-021 resolved. Merge through a pull request authorised, subject to
  all checks on the merge candidate. README Settings screenshots refreshed from CI run 49448392388
  (intentional *Security & pairing* card). Record: `docs/milestones/M0.1.md`.
- Docs (2026-12-14): evidence gaps closed by owner-reported evidence: **E-1 PASSED** (same-build
  install-over credential persistence; not a different-version upgrade), **E-2 RESOLVED** (certificate
  issuer Let's Encrypt YE1, expiry 2027-03-03), **E-3 PASSED** (tailnet admin console; KI-027 kept).
  Final status G-1…G-9 met, P-1…P-7 PASS; recommendation for owner acceptance in `HANDOFF.md`. Gate
  **not** accepted. PROPOSED (not started): M1 implementation specification (`docs/milestones/M1.md`)
  and backend hosting transition (`docs/proposals/backend-hosting.md`).
- Docs (2026-12-14): owner device checks **P-1…P-7 PASS** (owner-reported) on a signed Xcode build of
  `cb7bef5` (iPhone 15 Pro Max, iOS 26.6.2); CI 49448392388, Security 49448392359 and iOS 49448392259 ✓
  on the same commit. Final gate acceptance report with evidence gaps E-1…E-3 in `HANDOFF.md`. KI-029
  records the reviewed Xcode warnings (no code change). Gate **not** accepted.
- ADR-0010 lock-screen privacy and authorisation policy (written before implementation); **approved by the owner as written on 2026-12-14**, with future security requirements recorded (auth reassessment before sensitive features, unlocked→locked transition tests, opt-in locked activation, stop without unlock).
- Backend access classes (public / general / sensitive / admin) with an explicit public allow-list
  (`/api/health`); start-up fails on unclassified `/api` routes; sensitive/admin routes require an
  unlocked access context (unknown → denied); WebSocket under `/api` refused (1008).
- iOS native pairing: Keychain (`AfterFirstUnlockThisDeviceOnly`, not synchronisable), HTTPS-only
  origin binding, system certificate validation, redirects refused, ephemeral session without
  cookies or cache, revocation clears state, local unpair; `AuraPairing` plugin never returns the
  token. Lock-screen voice activation is off by default and enforced in the intent.
- Shared UI *Security & pairing* card (Settings); browser pairing is memory-only.
- Android: ADR-0003 cleartext/mixed-content allowance removed; debug + release APKs checked in CI.
- CI: transport-security source check; self-signed TLS server for the iOS certificate-rejection
  test; archive ATS check. Tailscale Serve deployment guide and `scripts/check-deployment.sh`.
- Release: PR #1 merged as `827677b`; annotated tag `v0.0.1` (`e596a72`).
- CI (2026-12-14): in the iOS workflow, the unsigned archive and its verification (incl. the archive
  ATS check) and the screenshot and packaging steps no longer skip after a simulator failure (KI-023).
  The job still fails. The screenshot step boots a shut-down simulator again with a warning. Status
  corrected: automated validation of the gate was not complete (the archive ATS check had not run).
  It is complete on `359f55b`: CI, Security and iOS ✓ (iOS 49292282558: 70/70, archive ATS check ✓).
- Docs (2026-12-14): `DEPLOYMENT.md` no longer says to replace an existing tailnet policy, warns that
  renaming the Mac breaks existing Serve handlers, and removes only Aura's port instead of
  `tailscale serve reset` (which would remove the owner's other Serve configuration).
- Evidence (2026-12-14): owner deployment network verification recorded for G-5 (check script exit 0, manual
  LAN isolation IPv4 + IPv6 link-local, P-7 on cellular). KI-028: the script's LAN check can skip silently.

## [0.0.1] — M0 + M0.1 diagnostic foundation (owner-accepted 2026-12-10)
### Accepted (2026-12-10, docs only)
- Owner formally accepted M0 + M0.1 as the completed diagnostic foundation (release candidate
  `87b39c1`, verified docs head `eb40948`). Not production readiness, conversation or completed
  security. All deferrals and open known issues preserved. Merge to `main`, tag `v0.0.1` and the M1
  entry security gate (G-1…G-9) authorised.
- README rewritten as the project landing page (vision, implemented vs planned, milestone table,
  architecture diagram, build/install, CI-verified evidence, CI-rendered screenshots in
  `docs/images/`, limitations, documentation index). Binding documentation-maintenance rule added
  to `AGENTS.md`, `CLAUDE.md` and `ENGINEERING-RULES.md`.
### Added (owner authorisation of 2026-12-09)
- Security workflow: gitleaks 8.30.1 full-history scan (redacted), actionlint 1.7.12, npm audit (shipped
  gate + full gate on reviewed advisories), pip-audit; all binaries/actions pinned and checksum-verified.
- Lock-screen feasibility experiment (ADR-0008): `StartLockScreenCheckIntent` (AudioRecordingIntent +
  LiveActivityIntent, background, no unlock), `AuraLiveActivity` widget extension, Live Activity coupled
  to the shared session controller in both directions, End button intent, launch-time cleanup.
- Backend device-token authentication (ADR-0007 part): `/api/*` protected except health, hashed tokens,
  `python -m aura_server.tokens`, `/api/session`, access-log query redaction; client HTTPS-only
  credential guard; `aura-data` volume.
### Device results (2026-12-09, docs only)
- KI-022 diagnostic report recorded: Siri termination does not work while a session is active (Siri
  unresponsive); Live Activity dismissal / End button, time limit and app button PASS. Follow-up
  tests D-1…D-5 added to `DEVICE-TESTING-IOS.md`. No code change.
- KI-022 investigation note (`docs/validation/m0.1-ki022-termination.md`): established behaviour by
  evidence type, D-test interpretation, supported termination paths, proposal (defer as a documented
  limitation under conditions, or keep as blocker — owner decides).
- D-1…D-6 owner results recorded (iOS 26.6.2, no JSON); KI-022 reassessed: the evidence points to the
  `StopConversationIntent` path (Action-button stop also fails), not to wake-word availability.
- ADR-0009 (PROPOSED): Siri as activation; Aura-owned in-session lifecycle and on-device voice
  termination for future milestones; candidates documented from Apple docs, none selected.
### Device results and owner disposition (2026-12-10, docs only)
- Retest on `87b39c1` (iPhone 15 Pro Max, iOS 26.6.2) recorded from extracted diagnostic JSON:
  six-row retest (D-4a FAILED, D-4b/D-5a/D-5b/L-2/L-3 PASS, D-6 AMBIGUOUS) and supplemental A–D
  (A–C PASS, D FAIL). `StopConversationIntent` ended sessions 6× (instrumented); D-4a and the
  Siri-voice stop recorded no invocation. Locked start via `AudioRecordingIntent` instrumented (L-2/L-3).
- Owner scope decisions recorded: KI-022 deferred limitation (Siri-voice stop → M2, D-4a kept
  FAILED); Aura-owned voice termination mandatory in M2 (ADR-0009); KI-024 → M2; TestFlight,
  Android device testing and KI-020 deferred; KI-025 removed/restricted before external distribution;
  Keychain/pairing/HTTPS moved to the mandatory **M1 entry security gate** (G-1…G-9, planned).
- M0.1 exit criteria updated; U-1…U-4 owner checklist and device-row reconciliation added. KI-024
  (inconsistent AirPods routing) and KI-025 (diagnostic code) added. Corrected the Security run job count (3).
### Device results (2026-12-10, U-series on `87b39c1`, docs only)
- U-1, U-2, U-3a, U-3b PASSED (owner-confirmed, no screenshots; U-3b = theme kept across the update
  `705d875` → `87b39c1`). U-4 PASSED (instrumented; both raw probe reports recorded; RMS −69.0 →
  −21.4 dBFS when speaking). M0.1 exit criterion 2 met; only owner acceptance (criterion 5) remains.
- Proposed (not started) M1 entry security gate implementation plan added to HANDOFF.
### Changed (2026-12-09, KI-022 diagnostic build `87b39c1`)
- `StopConversationIntent` records every invocation (process, mode, lock state, controller instance,
  session found, microphone and Live Activity termination, outcome) and reports success only when a
  session was stopped; "no active session" is now an error instead of a silent success. Stop logic
  unchanged; no audio configuration change; KI-022 unresolved.
- iOS Talk screen: "Stop diagnostics (KI-022)" panel with Copy diagnostic report / Refresh / Clear.
- Root `package.json` `engines.node` `>=24.0.0` (was `>=22.12.0`; `@capacitor/cli` requires 24).
### Changed (2026-12-09)
- iOS build number is `<run_number>.<run_attempt>` (re-runs no longer reuse a build number).
- `pip-audit` no longer passes the redundant `no-deps` flag.
### Added
- Native iOS shell (Capacitor 9.1.1, SPM, iOS 26.0+, bundle id `io.github.dlroqa.aura`).
- `AuraSessionController`: one idempotent, time-bounded native session lifecycle for the mic button,
  Siri / App Shortcuts / Action button (`StartConversationIntent`, `StopConversationIntent`,
  `AuraShortcuts`) and the mic probe.
- `NativeAudioSessionDriver`: AVAudioSession `.playAndRecord`/`.voiceChat` + AVAudioEngine level-only
  capture, activation tone, interruption/route/lifecycle/lock event recording; no audio retained or sent.
- `AuraSession` Capacitor plugin; iOS-only native session panel on the Talk screen with session reports.
- `.github/workflows/ios.yml`: Xcode 27.2 simulator build, XCTest + XCUITest, App Intents metadata
  check, screenshots, unsigned archive verification, gated TestFlight job (not run).
- Docs: ADR-0005 (iOS primary, Siri activation), ADR-0006 (TestFlight), ADR-0007 (secure transport,
  PROPOSED), M0.1 milestone, iOS feasibility study, iPhone device matrix, owner distribution guide.
### Changed
- Platform priority: iOS primary, Android secondary (roadmap M5/M6 re-scoped per platform).
- Native shells show "No server address set" instead of fetching the bundled UI origin.
### Fixed
- Duplicate-session race in `AuraSessionController` (concurrent activations started audio twice).
- Native mic button exposed as a Switch to accessibility (`aria-pressed` removed).
### Validation
- 2026-12-09 on `705d875`: CI 48289831782, Security 48289831852, iOS 48289832184 — all green
  (iOS 33/33 simulator tests; pytest 37; Vitest 20; Playwright 93 passed / 2 skipped). No device tests.
- iOS run 48279674552 and CI run 48279674489 on `fa8871c`: all green (iOS 20/20 tests, simulator only).

## [0.0.1] — M0 installable foundation (release candidate, not owner-accepted)
### Added
- FastAPI backend with `GET /api/health` (version, API version, feature flags all false), CORS allow-list, optional static web serving.
- React/TypeScript mobile-first PWA: Conversation, History, Memory, Settings; light/dark/system theme; server URL + health check; microphone feasibility probe.
- Capacitor 9 Android project (`io.github.dlroqa.aura`) with Kotlin `AuraAudioProbe` plugin.
- Docker image + compose file (non-root, read-only capable).
- GitHub Actions CI: web, backend, Playwright e2e/a11y/visual, Android APK, container smoke test.
- Project documentation, reference verification of Haru and Memorilla, ADRs 0001–0004.
