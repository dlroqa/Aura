# Handoff

_Last updated: 2026-12-17, Stage R-2 production corrections (see first section); earlier: M1A step 11 device acceptance in progress on candidate `54cb67e` (owner-guided, one step
at a time): D-A1(a), D-A1(b) and D-A2 PASS with recorded limitations; G-1 different-version condition OPEN;
M1-1 onward not authorised. All step 11 records below are local commits (not pushed)._

## Stage R-2 (2026-12-17): owner-authorised production corrections — implemented, independently reviewed

Owner *R-1B Acceptance and R-2 Production Correction Authorization*: R-1B failing-first checkpoint `089e8bf` accepted
(not a green or M1A acceptance); eight proposed corrections plus items 9, 10, C, D, E and the committed-terminal
contract authorised; no deployment change; stop after the R-3 report.

**Preflight (VERIFIED):** local `1ee30cc` = remote `089e8bf` + 1 docs commit (ahead 1 / behind 0), clean tree, no
stash on this host; R-1B runs 50052221903 / 50052222009 / 50052222029 and all earlier failing-first runs attempt 1,
not re-run (re-read via `gh api`; table in `REFERENCE-VERIFICATION.md`). Baseline reproduced locally: 37 failed /
345 passed, identical inventory.

**Agents:** one independent auditor subagent at two review gates (isolated `--no-hardlinks` clone + own venv in
the session scratchpad, read-only on this checkout); the lead was the sole writer. The eight round-4 investigations,
scratch patches and reviews in the previous session's scratchpad were reused (B2 KI-045/KI-043 record, A3 ordering
tests and committed-terminal design, B3 write-wait, A4 KI-046 structure and swallow hardening, B4 watcher triage,
A1 native findings, B1 A-6 patch sha256 `14197999…2408`, A2 evidence data). No investigation was repeated.

**Commits (local):** `193c543` KI-045 · `b553948`/`7c8fb4e` item 9 (KI-047) · `a32c9ab` KI-043 server ·
`16c7364` KI-046 · `646a3bd`/`c61f431` item C (KI-049) · `698fc86`/`6844ac3` item B (KI-048) · `b92e2ad`/`bc6c738`
item E server · `d9fd57f` KI-044 · `e5f1942`/`1f4a688` item D server · `c25fab8` item E native · `1e52e97` KI-043
native · `2fe29e7` item D native · `20ce8f6` A-6 safeguards · gate-1 findings `6256b95` tests + `1fb0911` fix ·
this documentation commit.

**Failing-first evidence:** existing R-1/R-1B tests (GitHub Actions-measured) for KI-043/044/045/046. New findings,
MEASURED locally against the uncorrected code before each fix: item 9 4/4 failed; item C 6 + adapter-closure 1
failed (guard passed); item B 4/20 failed (raw task cancel — the `ActiveTurn.cancel` sources are already refused by
the committed terminal, B3 measured them failing on `089e8bf`); item E 1 failed; item D server 3 failed (2 guards
passed); auditor F1/F2 2 failed. New-API tests (records, ordering, three-way renewal) cannot run on the old code.
Swift: no toolchain here — the new XCTests and production Swift are compiled first by the iOS workflow (UNVERIFIED
locally).

**Local results (MEASURED, Python 3.14.6):** pytest **556 passed, 0 failed, 0 skipped**; ruff, ruff format, mypy (59
files) exit 0; `check-transport-security.sh` exit 0; Vitest 53/53, ESLint, tsc, prettier ✓; log-check self-test ✓;
`bash -n` on all 24 iOS workflow run blocks ✓. Not run locally: Playwright, Android, Swift, actionlint/shellcheck.

**Independent audit:** gate 1 (server, `1f4a688`): no blocker; KI-045, item 9, KI-043, KI-046, B, E, KI-044, D PASS;
F1 (swallowed turn deadline stored complete, item C) and F2 (lease lapse after commit answered `lease_expired`
then `turn_ended`) reproduced and fixed in `1fb0911`; N1 (default `stream_interrupted` without a stored row if
`_drive` raised after its try) hypothesis only, unreachable. Gate 2 (F1/F2, native, A-6): no blocker, no should-fix: F1/F2 fixes PASS (reproductions now pass; 556 passed in the auditor's clone); native Swift PASS on source review only (overloads unambiguous, `#if` branches well formed, only 409 **and** `turn_ended` keeps reading, lock/resign observers survive `turn_ended`, no system text crosses the bridge); A-6 PASS (fail-closed withholding, no console log, no temp-copy bypass, job result preserved). Nit F2b recorded as KI-052 (7) for the owner. Reports: session scratchpad `auditor/REVIEW-GATE1.md`, `REVIEW-GATE2.md`.

**Deployment:** untouched — no restart, rebuild or redeploy of the Mac backend, no iPhone action, provider
configuration (`synthetic-slow`) not restored, no physical testing. M1-1 stays accepted, M1-2 on hold.

## Stage R-1B verification (2026-12-17): failing-first evidence MEASURED in GitHub Actions — stopped for R-2 authorisation

Owner *R-1B Checkpoint Push Authorization*: the lead re-verified all 9 preconditions (remote `81dbb30`; 6 ahead / 0
behind; clean; inventory as approved; docs + tests only; 113/113 pre-existing test definitions identical, AppTests
unchanged; single author; `git diff --check` clean; preserved runs attempt 1), then pushed one fast-forward
`81dbb30..089e8bf301182cdc9b2b4f6d9fe6dfeb6e2211f8`. Runs on that SHA, all attempt 1, none re-run or cancelled
(verified by the lead and independently by agents A2 and B1):
- **CI [50052221903](https://github.com/dlroqa/Aura/actions/runs/50052221903) ✗ — intended.** Backend junit: 382
  tests, **37 failed, 0 errors, 0 skipped**, all 37 `AssertionError`; failure set identical to the local run = 7 R-1
  + 12 KI-045 + 18 KI-046, nothing else. ruff, format, mypy ✓. Web (Vitest 53), Playwright (138 passed / 2 skipped,
  same 2 as before), Android (build, unit, lint), container ✓.
- **Security [50052222009](https://github.com/dlroqa/Aura/actions/runs/50052222009) ✓** — gitleaks 174 commits no
  leaks; npm audit 0, pip-audit none; actionlint 1.7.12 + shellcheck ✓.
- **iOS [50052222029](https://github.com/dlroqa/Aura/actions/runs/50052222029) ✗ — intended.** `TEST BUILD
  SUCCEEDED`; xcresult 122 total, 119 passed, 3 failed, 0 skipped = exactly the 3 R-1 `ConversationStreamTests`
  (behaviour assertions, not compilation/simulator). A-6 ✓ (63.3 s; server outcomes complete=2, other=0; 4 complete
  rows). Redaction self-test, sanitization, `ARCHIVE SUCCEEDED`, archive verification (no `NSAppTransportSecurity`),
  diagnostic-build positive control (not uploaded), uploads (`include-hidden-files: false`) ✓; TestFlight skipped.
  4 AppIntentsLiveEntityService crash reports, Apple-only; two before Aura was installed → simulator service.
- **Artifact expiry (90-day maximum already set):** 49699946751 2027-03-16T02:15Z; 49962866970 2027-03-17T02:52Z;
  R-1 runs 2027-03-17T05:11Z; R-1B runs 2027-03-17T12:24Z. Preservation proposal (A2, not applied): docs table of
  run ids/attempts/counts/failing names + GitHub artifact SHA-256 digests; optional owner-held private copies of the
  iOS/CI test-result artifacts and job logs outside the repo; act before ≈ 2027-03-01; no new service.

**Interruption:** at ≈ 04:20 PST all eight round-4 agents stopped on the account's 5-hour usage limit (only fresh
clones existed). Owner *Supplemental Agent Revival*: the same eight sessions were resumed (none replaced); owner
*Multi-Agent Resource Optimization* then capped active agents at four (B1 and B3 narrowed; no new agent launched).

**Round-4 findings (scratch only; no production change):**
- Cancellation in progress (A3, B2, B4): a cancel request is NOT irreversible — MEASURED, a cancel accepted while a
  computed completion is being persisted still ends `turn.completed`. Irreversible point = where `_run` computes
  status/terminal (`turns.py:349-357`). Recommended: a committed-terminal flag set there; renewal of an owned refused
  turn → `unauthorized` 404; deadline or `lease_expired` → 409 `lease_expired`; committed allow-listed terminal → 409
  `turn_ended`; else 404. 9 ordering tests (scratch) pass. Gap cancel→outcome MEASURED 32–45 ms.
- KI-045 fix ready (B2): 19/19 KI-045 tests pass on `089e8bf`; invariants cited. KI-043 record (B2, scratch): R-1
  KI-043 server tests 6/6 and 42 security tests pass; eviction can occur before TTL (B2 corrected its earlier claim).
- KI-046: completed-then-cleanup-fails — nothing authoritative is committed before cleanup (A4 MEASURED, B4 VERIFIED);
  current `partial`/`stream_interrupted` expectation stands; no test change proposed. Recommended structure: A4r3
  (outer try/finally); B2 fix + A4r3 → 7 failed / 375 passed (B4).
- Lease watcher fails open if `device_valid` raises (B4 MEASURED: turn outlives its lease, bounded only by the 300 s
  deadline or stream end; needs host-side file fault). Not covered by any approved correction.
- Adapter swallowing cancellation (A4 MEASURED): stored `complete` with post-cancel text; not reachable in M1A.
- Second cancel during the final persist (B3, A3): row is never observed missing when the write succeeds (single DB
  worker); when it fails, the reply is lost, unlogged, and the client gets the wrong code. Reachable in M1A.
- Native Stop after the server ended the turn (A1, source): UI shows `cancelled` while the server stored `complete`.
- `localizedDescription` reaches the WebView and is shown on the pairing screen (A1, source); no written requirement
  violated (origin already known to JS); defence-in-depth.
- Exception text: `turns.py:379` traceback; SQLite messages fixed strings, no content (B4 MEASURED).
- Oversized tool arguments (B3): 4301-digit int passes the 8 KiB bound and orphans the turn; contained by the KI-046
  fix (`stream_interrupted`); tools empty in M1A.
- A-6 R-2D patch finalized with C1 (staging outside `logs/`) and C2 (B1): 67 original + 8 new tests ✓ (scratch).

## Stage R-1B preparation (2026-12-17): KI-045/KI-046 failing-first checkpoint prepared locally — stopped for push authorisation

Owner *Stage R-2 Authorization, Additional Security Regressions and GitHub Actions Recovery*: R-1 evidence on
`81dbb30` accepted; KI-043 server/client contract, KI-044 `Connection: close`, sanitized diagnostics, KI-045
correction and KI-046 recovery (each after additional failing-first verification) and a narrow A-6 artifact
correction approved in principle; renewal/POST retries, renew-interval and keep-alive changes, new public error
codes and the reset-on-reuse server in the shared workflow NOT approved. Immediate scope: R-1B test-only checkpoint,
stop before push.

**Baseline (VERIFIED):** `milestone/m01-conversation`; remote `81dbb3002d4daed073468338fdbdab460f9f278b`; local
`8c319f2` ahead 1 / behind 0; clean tree; single author. Runs 49962866970, 49981614861, 49981614833, 49981614918
preserved (all attempt 1, not re-run; artifacts expire 2027-03-16/17 — evidence-preservation risk, agent A2).

**Agents:** 8 real subagents (A1–A4, B1–B4), plus 4 follow-up rounds (B3 ×1, A2 review, B4 review). Each worked in
its own `git clone --no-hardlinks` + own `uv sync --frozen --offline` venv in the session scratchpad (recipe verified
by the lead first); the shared `.venv` was never used by an agent (editable `.pth` SHA-256 `31d59f2b…` unchanged at
start and end) — the round-2 shared-venv deviation did not recur. No downloads; `~/go/pkg/mod` 326 MB and
`~/.cache/uv` 297 MB untouched; scratch ≈ 0.9 GB. actionlint, shellcheck and Swift are not installed here.

**Checkpoint commits (local, not pushed):** `00e926d` KI-045 tests (B2; 12 REGRESSION + 7 GUARD), `976aa10` KI-046
tests (B3; 18 REGRESSION + 5 GUARD), `fe7cf80` / `fdd75b3` review nits (B4: assert one terminal before indexing;
storage privacy check must find the database file). Tests only, existing API only; every R-1 top-level definition
byte-identical (B4, AST comparison, 119/119).

**Local results (MEASURED, this host, Python 3.14.6):** baseline `8c319f2` 7 failed / 333 passed; checkpoint
`fdd75b3` **37 failed / 345 passed** = 7 R-1 + 12 KI-045 + 18 KI-046, each an `AssertionError` on the behaviour
(junit: 0 errors); 5 repeats and reversed order identical (B4). ruff, ruff format, mypy (57 files) exit 0. With both
scratch validation fixes (`leases.py` +9/−2, `turns.py` +17/−3; NOT committed): **7 failed / 375 passed** (R-1
only), reproduced by B4 and the lead.

**Findings this round (no change made):** AppIntentsLiveEntityService crash reports = Apple simulator-runtime service
fault, not Aura (same crash before Aura was installed in run 49962866970; A2). Out of scope, for owner triage
(A4/B2/A1): `router.py:147` lets a `ValueError` from huge integer tool arguments escape (tools empty in M1A); the lease
watcher dies if `device_valid` raises (fail-open); `turns.py:379` `log.exception` logs exception text; an adapter that
swallows cancellation can be stored `complete`; a second cancel during the shielded write lets the terminal event
precede the commit (`turns.py:376`); native `localizedDescription` (may contain the host) crosses into the WebView
(`AuraSecurity.swift:297`, `AuraProofs.swift:389`, `AuraConversationPlugin.swift:331`; not displayed); a native
cancel between `turn_ended` and the terminal event may drop the terminal (HYPOTHESIS). Capacity: worst case 140
records/device can be live in one TTL window (B4; ADR-0014 "≈120" is low); 128 with oldest-first eviction only
evicts records within ≈ 60 s of expiry.

## Stage R-1 verification (2026-12-17): failing-first evidence MEASURED in GitHub Actions — stopped for Stage R-2 authorisation

Pushed (one fast-forward, owner-authorised): `ee54363..81dbb30` = `e0c0c0b` (docs), `1d5b390` (approved-contract
docs), `81dbb30` (test-only; diff SHA-256 `45caeba2…69b5e` = the reviewed patch). No production, dependency,
workflow or infrastructure change. Runs on `81dbb3002d4daed073468338fdbdab460f9f278b`, all attempt 1, none re-run;
verified by the lead and independently by agent A2 (read-only):
- **CI [49981614861](https://github.com/dlroqa/Aura/actions/runs/49981614861) ✗ — intended.** Backend pytest:
  340 collected, **7 failed / 333 passed**, junit errors 0; exactly the 7 KI-043/KI-044 contract tests, each an
  `AssertionError` on the contract assertion (`None == 'close'`; `(404,'not_found') == (409,'turn_ended')` ×5 incl.
  the fixed body; `(404,'not_found') == (409,'lease_expired')`). ruff, format, mypy ✓. Web (Vitest 53), browser
  (Playwright 138 passed / 2 skipped), Android (build, unit, lint, G-6 both APKs), container (auth, proof,
  conversation, storage checks) ✓.
- **Security [49981614833](https://github.com/dlroqa/Aura/actions/runs/49981614833) ✓** — gitleaks 168 commits no
  leaks; npm audit 0, pip-audit none; actionlint + shellcheck ✓.
- **iOS [49981614918](https://github.com/dlroqa/Aura/actions/runs/49981614918) ✗ — intended.** *Build for testing*
  ✓ (`TEST BUILD SUCCEEDED`: the new Swift compiles). *Unit and UI tests*: xcresult **122 total, 119 passed, 3 failed,
  0 skipped, 0 expected failures**; `ConversationStreamTests` "Executed 32 tests, with 13 failures (0 unexpected)",
  no unexpected exit. Failures exactly `testATurnEndedRenewalBeforeTheCompletionStillDeliversTheReply`,
  `testATurnEndedRenewalAfterAConfirmedCancelStillDeliversTheCancelledOutcome`,
  `testAStreamEndingWithoutTerminalAfterATurnEndedRenewalIsInterrupted`, first assertion each
  `["turn.started","delta","locked"] ≠ ["turn.started","delta"]` ("turn_ended … treated as a refusal"). The 6 guard
  tests (404, 404+`turn_ended`, 401, 403, lock and resign-active after `turn_ended`) and all 113 pre-existing tests
  passed. A-6 e2e ✓ (80.6 s; server outcomes complete=2 other=0; stored rows 4× complete) — KI-044 did not recur
  in this run. Screenshots, redaction self-test, withholding, `ARCHIVE SUCCEEDED`, archive verification (no
  `NSAppTransportSecurity`), diagnostic-build positive control, packaging, uploads ✓; TestFlight skipped.
- **Correction of the R-1 proposal's arithmetic (lead error):** the checkpoint adds **9** XCTests (3 intended
  failures + **6** guards), not "10 … 7 guards" as written in *Path B resolution — Stage R-0/R-1* below and in the
  R-1 report; hence 122/119 instead of the predicted 123/120. Verified from the diff (9 new `func test`) and the
  xcresult; no test is missing.
- Observation, not investigated: the simulator diagnostics hold 3 `AppIntentsLiveEntityService-*.ips` crash
  reports (05:28:49, 05:28:54, 05:38:08 UTC); no test failed because of them.

**Round-2 findings (scratch only; no production change):** KI-045 (expired lease can be renewed before the watcher
runs; three independent MEASURED confirmations; ADR-0014 numeric bound holds) and KI-046 (unexpected turn exception
orphans the turn; not reachable in shipped M1A) recorded in `KNOWN-ISSUES.md`. Renewal vs keep-alive (A1,
raw sockets, not URLSession): the client's renewal gap is always 5 s + ε; with uvicorn's 5 s idle close a blind
reuse at ≥ 5.005 s was lost 50/50 (plain and TLS), at ≤ 4.995 s answered 50/50; the close had reached the client
first in every lost case ≥ 5.005 s, so URLSession behaviour decides (UNVERIFIED). The iPhone connects to Tailscale
Serve (no idle timeout), not to uvicorn. A-6 failure-log proposal (B1, scratch patch, workflow untouched) also
closes a gap: on the success path a content hit in the server log is not withheld today. Reset-on-reuse server
(B3): deterministic 30/30 per mode, plain and TLS; a future URLSession test design is in scratch only.
ADR-0014 rev. 2.2 note capacity corrected 64 → 128 per device (B2: ≈120 per device can end inside one TTL window).

**Environment deviation 2 (lead):** the round-2 brief told agents to symlink the shared `.venv` into their
copies; `uv run` from such a copy re-installed the shared editable `aura_server` pointing at the copy (B4, A4).
The lead restored it with `uv sync --frozen --offline` (editable install → this checkout; verified
`direct_url.json` and `.pth`). The lead's R-1 local pytest result predates round 2 and is unaffected; the CI
results above are authoritative.

## Stage R-1 authorisation (owner, 2026-12-17): contract approved, failing-first checkpoint authorised

Owner *Stage R-1 Contract Approval and GitHub Actions Failing-First Verification*: the renewal contract is
**APPROVED, not implemented** (recorded in ADR-0014 §4 rev. 2.2 note and M1.md §11 with the `turn_ended` outcome
allow-list, 60 s monotonic TTL and capacity 64/device, 1024 total). Checkpoint = `e0c0c0b` (docs) + this
contract-documentation commit + the test-only commit; one fast-forward push authorised; no production correction
until Stage R-2 authorisation. Pre-push checks (lead): remote `ee54363`; `e0c0c0b` = CHANGELOG, HANDOFF,
KNOWN-ISSUES, PROJECT-STATE only; working tree = the two test files only; patch SHA-256
`45caeba2ecbbb4742451babc380acbb1c57be5c8e22d4be9de7653bbbac69b5e` unchanged.

**Environment deviation (recorded per owner):** in round 1, agent B4 reported that fetching tailscale's pinned Go
toolchain (1.27.5) while reading tailscale's source put it into `~/go/pkg/mod` (326 MB, `golang.org/toolchain@v0.0.1-go1.27.5.linux-amd64`), outside the scratch area. Not deleted (owner: do not delete unrelated caches or change system tooling without approval). Round-2
agents run under a no-download rule.

**Round-2 investigations (isolated, running):** lease expiry vs the lease watcher (A3, B2, B4 independently,
injected-clock tests); unexpected turn exceptions (A4, B4); renewal/keep-alive timing (A1, isolated repro, no
mitigation authorised); sanitized A-6 failure-log proposal (B1, workflow not modified); reset-on-reuse server
(B3, scratch only). Results go to the Stage R-1 verification report.

## Path B resolution — Stage R-0/R-1 (2026-12-17; stopped at the R-1 checkpoint proposal)

Owner authorisation *Path B Resolution Authorization*: corrections 1 (three-way renewal result, subject to an
unambiguous contract), 2 (`Connection: close` on the turn stream only) and 3 (sanitized diagnostics) approved;
correction 4 (renewal retry) not approved; correction 5 conditional. Lead session = sole writer; eight agents
(A1–A4, B1–B4) ran as real subagents, read-only on this checkout, writing only to a scratch directory.

**Baseline (VERIFIED):** `milestone/m01-conversation`, local = `origin` = `ee54363f499c0ad04d977dff36e010297929bd8a`,
0/0 divergence, clean tree, no unexpected commit. iOS run 49962866970 attempt 1 preserved (not re-run).
`git stash list` is empty on this Linux host (the owner's `stash@{0}` is on the Mac checkout; not touched).

**R-0 findings.**
- KI-044 (run 49962866970): UI dump in the `ios-test-results` artifact shows "The connection was interrupted. Try
  again." with "Synthetic check two" kept in the composer → native `send` rejected with `network` (a `URLError`)
  before any response; server log: no second request. Host log: second request 4.86 s, failure 4.99 s after the
  turn-1 stream ended, no new TLS handshake; uvicorn idle keep-alive close = 5 s (default, `ios.yml` does not set
  it). Green run 49699946751: gap > 6.5 s, turn 2 on a new port. Locally MEASURED (uvicorn 0.56.0 / h11 0.16.0):
  idle close at 5.00 s; a request after it never reaches the app; with `Connection: close` the server closes right
  after the final chunk (last SSE event and chunk terminator delivered first). Alternatives refuted by the UI
  text/server log: `turn_in_progress`, lock/proof refusal, `proof_stale`, 401; epoch fetch failure and TLS/simulator
  networking not fully excludable (numeric code discarded). KI-043 played no role in this run.
- KI-043 response contract: **ambiguous** (`KNOWN-ISSUES.md` KI-043; full table by agent A3). The handler's
  `404 not_found` covers ended (any outcome), unknown, other-conversation and other-device turns.
- Tailscale Serve (upstream `ae1087cf`): `httputil.ReverseProxy`, ALPN `h2, http/1.1`, hop-by-hop headers removed
  → `Connection: close` affects only the first HTTP/1.1 hop; it does not reach the iPhone in production.
- Out-of-scope findings for owner review (no change made): (a) lease renewals run on the proof session and recur
  ≈5 s after the previous response, at uvicorn's idle close; a transport error there is a refusal → `locked`
  (HYPOTHESIS, unmeasured); (b) `LeaseManager.renew` has no `now >= expires_at` check (low severity; the proof
  anchor still bounds it); (c) `_run` catches only Timeout/Cancelled errors; another exception would leave no
  terminal event (latent; only the fake adapter exists today).

**PROPOSED contract (needs owner approval):** bounded (TTL 60 s, size cap, purged on revocation), device-scoped,
in-memory record of recently ended turns, written in the same synchronous step as `_release`. Renewal: own active
turn → 200; own ended turn → `409 turn_ended` (new code, fixed message, not retryable); own lease-expired turn →
`409 lease_expired`; unknown / other conversation / other device / expired record → `404 not_found` unchanged.
Client: 200 → renewed; 409 **and** code `turn_ended` → stop renewing without stopping the stream, keep
lock/resign-active observers until the terminal event or end of stream; everything else → refused. Requires an
M1.md §11 row and an ADR-0014 §4 revision note.

**R-1 checkpoint (working tree, NOT committed, NOT pushed).** Test-only; no production file changed.
- `tests/integration/test_conversations.py`: +10 tests. Expected to fail on unchanged code (7):
  `test_only_the_turn_stream_asks_the_client_to_close_the_connection`, `test_renewing_a_completed_turn_says_turn_ended`,
  `test_turn_ended_body_is_the_fixed_error_shape`, `test_renewing_a_cancelled_turn_says_turn_ended`,
  `test_another_devices_ended_turn_is_not_found` (other device 404 passes; own 409 fails),
  `test_an_ended_turn_is_forgotten_after_the_ttl` (injected clock, no sleep),
  `test_a_lease_expired_turn_is_not_reported_as_ended`. Guards that pass now (3):
  `test_an_ended_turn_under_another_conversation_id_is_not_found`, `test_renewing_an_unknown_turn_is_not_found`,
  `test_cancel_route_persists_exactly_the_streamed_partial_text_and_keeps_earlier_messages`.
- `apps/mobile/ios/App/AppTests/ConversationStreamTests.swift`: +10 XCTests (NOT compiled: no Swift toolchain here).
  Expected to fail (3): `testATurnEndedRenewalBeforeTheCompletionStillDeliversTheReply`,
  `testATurnEndedRenewalAfterAConfirmedCancelStillDeliversTheCancelledOutcome`,
  `testAStreamEndingWithoutTerminalAfterATurnEndedRenewalIsInterrupted`. Guards expected to pass (7): 404 / 404+
  `turn_ended` / 401 / 403 renewal refusals, lock and resign-active after `turn_ended`.
- Local results (MEASURED, this host): `uv run pytest -W error -q` → 7 failed, 333 passed, exit 1 (exactly the 7
  above, each an `AssertionError` on the new contract assertion); ruff check, ruff format --check, mypy (57 files),
  `scripts/check-transport-security.sh` → exit 0.
- Deferred to R-2 (new capability, no failing-first form): diagnostics tests (they need new API; adding them now
  would break compilation). B2's two unit tests (need new API).
- Isolated, not for the workflow: reset-on-reuse server (scratch, plain HTTP): 20/20 deterministic
  `RemoteDisconnected` (FIN) / `ConnectionResetError` (RST) with Python `http.client`; curl silently retried the
  POST 20/20. Does not exercise URLSession or TLS; does not prove KI-044.

## Step 11 execution — read-only Mac preflight (2026-12-16, owner-reported)
Final candidate for deployment: **`54cb67e`** — CI [49699946715](https://github.com/dlroqa/Aura/actions/runs/49699946715) ✓
(pytest 330; Playwright 138 passed / 2 skipped; container phases 1–2 and `schema_version 2`; Android G-6),
Security [49699946657](https://github.com/dlroqa/Aura/actions/runs/49699946657) ✓, iOS
[49699946751](https://github.com/dlroqa/Aura/actions/runs/49699946751) ✓ **113/113** (109 XCTest incl. the 11
KI-038 tests + 4 XCUITest), A-6 two turns passed (89.3 s) with `server turn outcomes: complete=2 other=0`
and stored `user:complete,assistant:complete,user:complete,assistant:complete`; redaction self-test passed,
0 files with remaining credential material, all uploaded credential "Type" lines redacted, raw A-6 bundle
not uploaded; no visible `::add-mask::` in the iOS or CI console; archive ✓ build 67.1 with *Verify archive
contents* ✓; Release `AURA_APP` only, Debug "no diagnostic marker", Diagnostic positive control. Logs and
artifacts inspected by the coordinator (artifact copies deleted after the scan).

`DEPLOYMENT-M1A-DEV.md` §6.1, run by the owner on the MacBook Air, evaluated by the agent (OWNER-REPORTED
EVIDENCE; nothing changed on the Mac):

| # | Result | Evidence (owner-reported) |
| --- | --- | --- |
| P-a | PASS | `arm64`; macOS 26.6.2 |
| P-b | PASS | Docker server 29.10.1 `arm64`; Compose v5.8.1; Tailscale 1.106.5; Xcode 27.2 (27B52, same as CI); Git 2.54.0 |
| P-c | PASS | `aura-aura-1`, `aura-server:0.0.1`, Up 25 h (healthy), `127.0.0.1:8000->8000/tcp`; health `status ok`, version 0.0.1, `text_conversation:false` |
| P-d | PASS | Serve 443 → `127.0.0.1:8000` and 8735 → `127.0.0.1:8735` (tailnet only, preserved); no 8444 handler; no Funnel |
| P-e | PASS | nothing listening on 8001; no `aura-m1a-dev` Compose project or volume |
| P-f | PASS | stable checkout at `cb7bef5`; only ` M apps/mobile/ios/App/App.xcodeproj/project.pbxproj` (signing); `stash@{0}` present |
| P-g | PASS — **storage advisory** | 16 GiB free of 460 GiB (97 % used); Docker images 344 MB, build cache 1.0 GB. Owner: no cleanup or deletion; free space re-checked before the arm64 build and the Xcode install (stop and report below ≈ 5 GiB) |
| P-h | PASS | Tailscale connected; Hermes running normally (not touched) |

§2.1 steps (owner-reported, evaluated by the agent):

| Step | Result | Evidence (owner-reported) |
| --- | --- | --- |
| 1 Clone | PASS | `~/aura-m1a-dev`, detached at `54cb67e`, clean; 16 GiB free |
| 2 Preflight record | PASS | `check-dev-deployment.sh preflight`: all PASS, exit 0; baseline `~/aura-m1a-baseline` (mode 600) + Serve JSON |
| 3 ARM64 build | PASS | 15 GiB free before; `aura-server:m1a-dev` 28/28 stages, **arch arm64 (MEASURED; was UNVERIFIED)**, 390 MB; stable image untouched; revision label blank |
| 4 Loopback start | PASS | `aura-m1a-dev-aura-1` healthy, `127.0.0.1:8001->8000/tcp`; volume `aura-m1a-dev_aura-dev-data`; health `text_conversation:true`; storage `schema_version 2`, journal `delete`, `secure_delete 1`; stable unchanged (`text_conversation:false`) |
| 5a Serve syntax (S11-2) | PASS | Tailscale 1.106.5 help: `--https value` = HTTPS server at the port, `--bg` background; full-URL target supported |
| 5b Publish | PASS | `tailscale serve --bg --https=8444 http://127.0.0.1:8001` exit 0; 443 → :8000 and 8735 → :8735 unchanged, 8444 → :8001 added, all tailnet only; no Funnel; HTTPS health dev `true`, stable `false` |
| 6 Validation | **INCOMPLETE — exit 2, 0 FAIL, 1 SKIP** | all checks PASS (tailnet-only DNS, IPv4 HTTPS 200 with verification, certificate valid and naming the host, 7 unauthenticated probes + invalid token → 401, no plain-HTTP API, loopback-only bind, 2 IPv4 + 14 IPv6 interface addresses refuse 8001, no Funnel/AllowFunnel, existing handlers unchanged, only 8444 added, stable id/image/start/mounts/health unchanged, dev arm64, no dev volume on stable) except **SKIP: no IPv6 address for the tailnet name; HTTPS over IPv6 not tested** |
| 6-diag (read-only) | observations | Mac has a tailnet IPv6 (`fd7a:115c:a1e0::/48`); no AAAA answer from the system resolver, MagicDNS 100.100.100.100 or default DNS (`+short`: empty answer vs failure not distinguished); HTTPS pinned to the tailnet IPv6 → `000`, empty remote IP (no TCP connection; not a TLS rejection) for **8444 and the stable 443 alike** |
| 6-diag-2 (read-only, owner-approved) | observations | Certificate/hostname verification on; output redacted. MagicDNS and default DNS: A `NOERROR` 1 answer; AAAA `NOERROR` 0 answers + SOA authority, `dig` exit 0; `dscacheutil` 1 IPv4 / 0 IPv6 → **AAAA absent (NODATA), not a resolver failure**. Pinned HTTPS 8444 and 443: IPv4 exit 0 / 200; IPv6 exit 28 / 000, empty remote IP, connect timeout ≈5 s. Serve 443/8735/8444 unchanged, tailnet only; no Funnel |

**Owner decision (2026-12-16, *KI-040 and conditional Step 11 continuation*; diagnostic reviewed and accepted):**
KI-040 recorded (`KNOWN-ISSUES.md`) as an environment-specific IPv6 HTTPS limitation of the temporary MacBook Air
deployment; cause UNVERIFIED (no claim that Serve is inherently IPv4-only or that the limitation is conclusively
pre-existing); IPv6 investigation **concluded**. Step 6 stays **INCOMPLETE — exit 2, 0 FAIL, 1 SKIP**. Limited
exception: physical iPhone installation and acceptance continue over the verified tailnet **IPv4** HTTPS path only
(record the actual device path; verify certificate validation, authentication, streaming, cancellation and all
approved acceptance items; re-run the development deployment validation before the final report; stop on any new
FAIL or security discrepancy). Preserved: stable backend/storage, Serve 443/8735/8444, Hermes, stable checkout
`cb7bef5`, local Xcode signing change, `stash@{0}`, candidate `54cb67e`; never Funnel. No application change, M1B,
M3, TestFlight, merge or release authorised; M1A unaccepted until the owner approves the device acceptance report.
**Pre-install storage recheck (owner-reported, 2026-12-16): PASS — storage advisory retained.** 15 GiB free of
460 GiB (409 GiB used, 97 %), consistent with the post-build measurement and above the ≈5 GiB stop threshold;
Xcode DerivedData 574 MB; no cleanup, deletion or configuration change. **iOS build preparation (owner-reported, 2026-12-16): PASS.** `~/aura-m1a-dev` at `54cb67e`, clean before
and after; Node v26.15.0, npm 11.21.3; `npm ci` exit 0 (578 packages; audit 5 = 4 moderate + 1 high, matching
the KI-003 dev/build-tool set; no fixes or script approvals); `npm run cap:sync:ios` exit 0 (Vite 8.4.2
production build, 35 modules; Capacitor iOS sync); `git status --short` empty; lockfile unchanged. Storage
14 GiB free (advisory retained). **Xcode signing configuration and audit (owner-reported, 2026-12-16): PASS.**
In `~/aura-m1a-dev` (candidate `54cb67e`): targets App, AppTests, AppUITests and AuraLiveActivity configured,
automatic signing; all 12 target configurations (Debug, Release, Diagnostic) have a Team; 1 distinct Developer
Team; bundle identifiers unchanged. Git audit: only `apps/mobile/ios/App/App.xcodeproj/project.pbxproj`
modified, textual diff 115 insertions / 114 deletions, 12 `DEVELOPMENT_TEAM` entries added. Semantic
comparison of the parsed project structures (ignoring `DEVELOPMENT_TEAM` and redundant `PBXGroup` names,
which Xcode rewrote): "PASS: project structure unchanged except signing and redundant group names". The
signing change is local and **not committed** (as in the stable checkout). Stable checkout `~/Aura` re-verified:
HEAD `cb7bef5`, only the existing `project.pbxproj` modification, `stash@{0}` "Preserve Mac Xcode signing
configuration before security gate" — matches the P-f record. No build or installation yet. KI-040 conditional
IPv4 continuation and the storage advisory remain in force.

**D-A1(a)-0 pre-install baseline (owner-reported, 2026-12-16; nothing changed on the iPhone):** original
server origin and paired device name visible (values kept private by the owner); *Security & pairing* shows
the existing pairing; server status "Connected · server 0.0.1 · 441 ms"; *Voice activation while locked* OFF;
Talk tab visible; app version/build not observed (the gate UI does not display it). *Check connection* tapped:
no distinct success or failure message; paired status unchanged. Revocation/token-issue hints displayed; no
command run. **Gate behaviour at `cb7bef5` (VERIFIED FACT, source):** *Check connection* calls the native
`AuraPairing.verify` (`AuraPairingPlugin.swift:39-52`), an authenticated `GET /api/session`. Success resolves
the unchanged paired state and the web layer shows **no message** (`Pairing.tsx` `run()`: no `ok` callback, no
`error` → `null`); only the button is briefly disabled. A transport/TLS failure keeps the paired state and
shows the error text as an alert; a 401 deletes the Keychain credential and switches the status to "…no longer
accepts this device (revoked)…" (`AuraSecurity.swift:409-420`). The observed result is therefore consistent
with success and excludes a 401; silent success means a network error alert would have been the only other
visible outcome. In the gate build only *Check connection* and pairing call `/api/session` (no other caller;
the "Connected · …" line is the unauthenticated `/api/health`). The stable server runs uvicorn at `log_level
"info"` (`__main__.py`), whose access log records method, path and status (query strings stripped; no token).
**D-A1(a)-0b stable access-log check (owner-reported, read-only): PASS.** `docker logs -t --since 3h
aura-aura-1` filtered to `GET /api/session`, timestamp and status only: `2026-12-16T03:55:20.667565085Z 200 OK`
and `2026-12-16T03:56:46.008305916Z 200 OK`, both within the owner's connection-testing window (two
authenticated requests, both accepted). **Authenticated pre-install baseline: PASS (owner decision).**
**Install facts (VERIFIED FACT, source):** scheme **App** *Run* uses the **Debug** configuration (normal build,
"no diagnostic marker" in CI); gate `cb7bef5` and candidate `54cb67e` both declare `MARKETING_VERSION 0.0.1`,
`CURRENT_PROJECT_VERSION 1`. KNOWN LIMITATION: locally built, the install is a **different source revision
with identical version numbers**, not a version-number upgrade (no application change authorised to alter
this).

**D-A1(a)-1 build and install over the paired gate build (owner-reported, 2026-12-16):** candidate `54cb67e`
(scheme **App**, Debug) built from `~/aura-m1a-dev`, installed over the gate build and launched on the physical
iPhone; not uninstalled, not unpaired, no enrollment. After install: M1A enrollment UI visible (not tapped;
KI-034 on the stable server); original stable origin and device name unchanged; pairing retained; "Connected ·
server 0.0.1 · 656 ms". **MEASURED (stable access log, owner-run):** post-install *Check connection* →
`2026-12-16T04:08:30.714017423Z 200 OK` on `GET /api/session` — the stable credential stored by the gate build
authenticated successfully from the M1A build. Post-build storage 14 GiB free, 97 % (advisory retained).
Not yet reported: Part A values (HEAD/status/free space before the build), Xcode dialogs (if any), and the
D-A1(a) expectation "text chat hidden (stable)". Expected at `54cb67e` with `text_conversation:false`: Talk
shows only the M0.1 voice diagnostic, no message field and no chat notice (`Conversation.tsx`: chat not
rendered when availability is `off`); History shows "No conversations yet." (`History.tsx`). D-A1(a) stays
open until that check is reported. Same version numbers as the gate build (limitation above).

**D-A1(a)-2 visual check (owner-reported, read-only): PASS.** Talk: voice orb and microphone, "Standby",
"Server connected", the voice-session test interface and the KI-022 Stop diagnostics panel; **no** message
field, **no** Send button, **no** enrollment notice. History: "No conversations yet." · "Not available yet · M1"
· "Conversation history is stored once text conversation exists." Part A (owner-reported): HEAD `54cb67e`;
only `apps/mobile/ios/App/App.xcodeproj/project.pbxproj` modified; 14 GiB free before and after the build;
generated `index.html` present. **Outstanding before formal D-A1(a) closure:** whether Xcode showed any dialog
during build/install (not yet reported). Retained: same-version-number limitation, KI-034, KI-040 IPv4-only
exception, storage advisory.

**D-A1(a) assessment (agent, 2026-12-16): PASS against its expected results** (`DEPLOYMENT-M1A-DEV.md` §4):
same origin and device name ✓; check succeeds ✓ (MEASURED `200 OK` on `GET /api/session`, 04:08:30Z, stable
access log); text chat hidden on the stable server ✓ (D-A1(a)-2). No criterion waived. **Evidence limitations:**
(1) Xcode dialog history during build/install **UNKNOWN** (owner does not recall; not recorded as "none");
(2) **same version numbers** (`0.0.1`/`1`) for gate and M1A builds — a different source revision installed
over the paired build, not a version-number upgrade. **Not closed by the agent:** the G-1 accepted condition
"different-version upgrade with a stored token" (`milestones/M1.md` §9.2, `REQUIREMENTS-TRACEABILITY.md`
AURA-GATE-G1). Whether a different-revision, same-version install satisfies it is an **owner decision**;
the G-1 row stays unchanged until then. D-A1(b) (enrollment + fingerprint match) remains a separate
mandatory half of D-A1 / M1-8.

**Stable recovery limitation (owner disposition, 2026-12-16):** whether the original stable token string is
securely retained is **UNKNOWN** — treated as potentially unavailable. After the local-only unpair, returning
the iPhone to the stable server may require **issuing a new stable token**, which needs a separate explicit
owner approval (owner accepted this: YES). The existing stable server-side token entry is preserved: not
revoked, not replaced, no stable credential issued. Reinstalling the gate build does not restore the
credential. Per S11-3 the phone stays on the development backend until M1A acceptance.

**Owner authorisation (2026-12-16, *D-A1(a) closure and D-A1(b)-1 continuation*):** (1) **D-A1(a) ACCEPTED
as PASS** against its three documented expected results, both evidence limitations retained (dialog history
UNKNOWN; different-code persistence under identical version and build numbers). (2) **G-1 different-version
upgrade condition stays OPEN** — not waived or reinterpreted; no reinstall now. Before final M1A acceptance the
agent proposes a controlled test satisfying the original G-1 requirement incl. stored-token persistence, and
verifies whether a higher build number alone is sufficient; procedure presented for separate approval before
execution. (3) **D-A1(b)-1 local-only unpair AUTHORISED** (guide, verify message and empty form, read-only
stable access-log check, record). (4) Not authorised: any stable credential revoke/replace/issue, dev token
issuance, dev pairing, enrollment, M1A acceptance, M1B, merge, release. Voice activation while locked stays
OFF; stable backend, Hermes, Tailscale handlers, stable checkout, local signing, `stash@{0}` preserved; KI-034,
KI-040, incomplete step 6 and storage advisory retained.

**D-A1(b)-1 local-only unpair (owner-reported, 2026-12-16 ≈04:22Z): PASS.** iPhone unlocked; message
"Unpaired on this iPhone. The token is still valid on the server until you revoke it there."; *Security &
pairing* shows "Not paired"; empty pairing form; *Voice activation while locked* OFF. Read-only stable access log
at ≈04:24Z (`--since 10m`, window ≈04:14–04:24Z, covering the unpair): **no** `GET /api/session` lines —
consistent with the source (`AuraPairingPlugin.unpair` → `PairingService.unpair()` deletes the Keychain credential
and `ProofSession.forgetKeys()`, no network call). No token issued, revoked, paired or enrolled; stable
server-side token entry preserved. Stable recovery limitation stands (original token potentially unavailable).
**Prepared facts for D-A1(b)-2 (VERIFIED FACT, source `54cb67e`):** `docker-compose.dev.yml` requires
`AURA_DEV_ORIGIN` for every compose command (`${AURA_DEV_ORIGIN:?…}`), so `exec` needs it set; tokens live in
`/data/tokens.json` on the dev volume (`AURA_TOKENS_FILE`, Dockerfile); `TokenStore` reloads on file mtime change
(no restart needed); `tokens issue <name>` prints the device id and the token once; `tokens list` never prints
tokens.

**Owner authorisation (2026-12-16): D-A1(b)-2 only** — issue exactly one development device token named
"iPhone M1A dev" from `~/aura-m1a-dev` at `54cb67e`, project `aura-m1a-dev`, origin on HTTPS 8444, after
verifying the dev token store is empty (stop otherwise). Token kept private (no screenshot, chat, clipboard or
documentation). No pairing, enrollment, revocation or service restart; stable backend/credentials, Tailscale,
Hermes, stable checkout, signing, `stash@{0}` preserved; KI-040, storage advisory, recovery limitation and open
G-1 retained. **D-A1(b)-2a (owner-reported, read-only): PASS** — HEAD `54cb67e`; `AURA_DEV_ORIGIN` set to the
existing tailnet hostname on 8444; `aura-m1a-dev-aura-1` "Up About an hour (healthy)"; `tokens list`: no device
lines, exit 0; no token issued. **D-A1(b)-2b (owner-reported): PASS** — `tokens issue "iPhone M1A dev"` run
once, exit 0, name `iPhone M1A dev`; `tokens list`: exactly one entry, not enrolled, exit 0; token kept only in
the open Terminal window (not recorded anywhere); no pairing, enrollment, revocation or restart.
**Prepared facts for D-A1(b)-3 (VERIFIED FACT, source `54cb67e`):** pairing requires an unlocked iPhone;
`ServerOrigin.parse` accepts `https://host:8444` (keeps non-443 ports; rejects non-HTTPS, credentials, path,
query, fragment); `PairingService.pair` makes one authenticated `GET /api/session` and saves the Keychain
credential **only after** it succeeds (failure stores nothing); the web layer clears the token field on submit,
success or not; paired status reads "Paired with <origin> as “<name>”", followed by "Not enrolled: …" and
*Enroll this iPhone*.

**Owner authorisation (2026-12-16): D-A1(b)-3 only** — pair the unlocked iPhone with the dev backend on HTTPS
8444 using the single "iPhone M1A dev" token; the network classification must not expose raw IP addresses; a
proxy address means the iPhone transport family is recorded as UNVERIFIED, never assumed IPv4. No enrollment,
revocation, restart or stable change; Voice activation while locked OFF; KI-034, KI-040, storage advisory,
recovery limitation, open G-1 retained. **Network-path interpretation, fixed before the run (VERIFIED FACT,
source):** the uvicorn access line is `%(levelprefix)s %(client_addr)s - "…" status` (uvicorn 0.56.0
`logging.py`); `client_addr` is the peer that connected to the **container** after Tailscale Serve
(`127.0.0.1:8001` on the host) and Docker port publishing. uvicorn trusts `X-Forwarded-For` only from
`FORWARDED_ALLOW_IPS` (default `127.0.0.1,::1`, `config.py`); whether Serve sends that header and which peer
address Docker Desktop presents are UNVERIFIED. Rules: loopback or private (Docker) label → proxy hop → iPhone
transport family **UNVERIFIED**; a tailnet label → proxy-reported client address family only (header-derived,
not an underlay measurement). The classifier prints only fixed labels and status codes (tested on synthetic
lines covering loopback, private, tailnet v4/v6, public and malformed addresses).

**D-A1(b)-3 dev pairing (owner-reported, 2026-12-16): PASS — with the network verification limitation.**
iPhone (unlocked): "Paired with https://<host>:8444 as “iPhone M1A dev”"; "Not enrolled" and *Enroll this
iPhone* visible (not tapped); "Connected · server 0.0.1 · 371 ms". Token Terminal and scrollback cleared after
pairing. **MEASURED (read-only logs since 04:45:00Z):** dev `GET /api/session` → `2026-12-16T04:49:40.161029219Z
200 OK` (single request; owner's ≈04:51Z was an estimate), no 401; classification `1 private-IPv4 (Docker/proxy
hop) 200` → per the pre-fixed rule the **iPhone transport family is UNVERIFIED** (KI-040: the path used is the
tailnet HTTPS origin on 8444; address family not measured); stable `aura-aura-1`: no `/api/session` lines — the
stable server was not contacted. No enrollment, revocation or restart.

**Prepared facts for D-A1(b)-4 (VERIFIED FACT, source `54cb67e`):** `tokens enroll <id>` issues a single-use
code (SHA-256 stored, 10 min, max 5 attempts; a new code replaces an earlier one; refused once enrolled —
`device_auth.py:40-41,188-224`). *Enroll this iPhone* shows a native alert "Enroll this iPhone" with a secure
(masked) code field, Cancel/Enroll (`AuraPairingPlugin.swift:35-74`). `ProofSession.enroll` requires an
unlocked iPhone, a stored pairing and the Secure Enclave; creates K_unlock and K_presence, `POST
/api/device/keys` signed by the new K_unlock, expects **201**, and stores the key blobs **only after** 201
(`AuraProofs.swift:448-476`); a failure before the POST does not reach the server. Fingerprint on both sides =
first 32 lower-case hex of SHA-256 over the public-key DER (`AuraProofs.swift:56`, `device_auth.py:69-71`):
app "Enrolled. Key fingerprint <keyId> — it should match …"; `tokens list` prints `key <unlock_key_id>
<enrolled_at>`. UNVERIFIED: whether key creation shows any system prompt on the device. The displayed
fingerprint is **K_unlock's** (`ProofSession.enrollment` → `stored.unlockKeyId`, `AuraProofs.swift:434-437`;
bridge `keyId`, `AuraPairingPlugin.swift:149-151`), compared with the server's `unlock_key_id`; K_presence has
no displayed fingerprint.

**Owner authorisation (2026-12-16): D-A1(b)-4** — Secure Enclave enrollment against `54cb67e`, dev backend and
physical iPhone only, one sub-step at a time, with safeguards: 4a verifies CLI success, exactly one device named
"iPhone M1A dev", unenrolled, before capturing the id privately; container health and `AURA_DEV_ORIGIN` on 8444
reconfirmed; fresh UTC timestamp immediately before code issuance; exactly one code (10 min, 5 attempts
unchanged), no retry/replacement without separate authorisation; on failure or an unexpected system
authentication prompt stop and verify **both** server and device state before proposing recovery (do not assume
the server did not enroll); report only match/no match for the full 32-character K_unlock fingerprint — a match
is **not** proof that both keys work (later physical security tests preserved); reportable outputs exclude
device ids, fingerprints, credentials, codes and private addresses; verify 201, enrolled status, match and
stable isolation in the fresh window. No code change, revocation, restart, stable change, extra enrollment
attempt or D-A2. 4a check logic tested on synthetic `tokens list` output in bash (valid, two devices, already
enrolled, CLI failure, wrong name); zsh not available on the Linux host, so the owner runs it in bash.

**D-A1(b)-4a (owner-reported, read-only): PASS** — checkout `54cb67e`; `origin: OK (https, .ts.net, :8444)`;
`container origin: matches` (container `AURA_PUBLIC_ORIGINS` = exported origin, not printed);
`aura-m1a-dev-aura-1 Up 8 hours (healthy)` (no restart since before 04:00Z); `exit 0 | lines 1 | name-match 1 |
unenrolled 1`; `id captured (8 chars)` — consistent with `secrets.token_hex(4)` (`auth.py`); `OUT` unset; id held
only in that bash session; no code issued.

**D-A1(b)-4b (owner-reported, 2026-12-16): enrollment performed; evidence partly MISSING.** `id present`; the
"Enroll this iPhone" alert appeared; the iPhone then showed "Enrolled. Key fingerprint …" (fingerprint not
reported); Terminal and scrollback cleared; the window was then closed by accident, losing `ID`, `T0` and
`AURA_DEV_ORIGIN`. **MISSING EVIDENCE (recorded, not reconstructed):** (1) **T0** — only the date
(2026-12-16 UTC) is known; no substitute T0 is invented; (2) the **`tokens enroll` exit code** — not recorded
and not recoverable (the CLI's output goes to the `exec` session, not the container log); (3) whether **any other
system prompt** appeared — not reported. Owner-reported only: exactly one code issued, one Enroll tap. Recovery
(owner instruction): read-only reconstruction; no new code, no re-enrollment, no revocation, restart or backend
change; stop before D-A2. **Recovery observation windows (justified, fixed before the run):** dev — the **whole
log of the current container** (`docker logs` without `--since`; container started before 04:00Z and has not
restarted per 4a, re-checked via `State.StartedAt`/`RestartCount`), a superset of any possible enrollment time;
enrollment could not precede the dev pairing at `04:49:40Z` (enroll requires a stored pairing). Stable — since
`2026-12-16T04:45:00Z`, the D-A1(b)-3b window start, covering pairing and enrollment. Server-side time anchor:
`enrolled_at` from `tokens list` (`device_auth.py:233`, UTC seconds) and the audit line "device … enrolled
(key …)" (`security_api.py:86`), counted only (it contains the id and fingerprint).

**D-A1(b)-4c-R read-only recovery (owner-reported, 2026-12-16):** HEAD `54cb67e`; origin OK; container origin
matches; dev container `StartedAt 2026-12-16T03:11:48.427502793Z`, `RestartCount 0`, healthy. `tokens list`:
`exit 0 | lines 1 | name-match 1 | key-32-hex yes | enrolled_at 2026-12-16T11:40:45Z`. **K_unlock fingerprint:
match** (owner typed the app value into a hidden prompt; compared in the shell; neither value displayed or
reported). Dev log, whole current container (`POST /api/device/keys`): `2026-12-16T03:18:39.346350886Z 401
Unauthorized` and **`2026-12-16T11:40:45.008222885Z 201 Created`** (same second as `enrolled_at`); audit
"enrolled" lines: **1**; enrollment refusal lines: **none**. Stable since 04:45:00Z: no `GET /api/session` or
`POST /api/device/keys` lines. **D-A1(b)-4: PASS against its acceptance conditions** (enrolled; K_unlock
fingerprint match; 201; stable isolation) **with evidence limitations**: original T0 MISSING (server
`enrolled_at` used as the time anchor, not as a substitute T0); `tokens enroll` exit code MISSING (success is
inferred from the 201, which requires a valid code — inference, not a recorded exit code); additional system
prompt during enrollment **unconfirmed**. Not shown by this check: K_unlock signing in use and K_presence
function — left to the later physical tests (D-A2…, M1-5/M1-10, M1-9). **D-A1 / M1-8:** (a) PASS and (b) PASS;
the G-1 different-version condition stays **OPEN**.

**03:18:39Z 401 — reconciliation OPEN (not yet attributed).** It precedes the iPhone pairing (04:49:40Z) and
enrollment by hours. Candidate explanation (ENGINEERING HYPOTHESIS): step 6 `check-dev-deployment.sh validate`
sends exactly one unauthenticated `POST /api/device/keys` per run among 8 probes — 7 routes without a token +
`GET /api/conversations` with a dummy token, all expected 401 (`check-dev-deployment.sh:285-294`); step 6's
exact run time is not in the repository. Read-only check proposed: all dev 401 lines before 04:49:00Z (timestamp,
method, fixed path, status only); attribution requires the full 8-probe set within seconds and no other 401.

**Prepared facts for D-A2 (VERIFIED FACT, source `54cb67e`):** dev `providers.toml` `default = "synthetic"`
(fake script `default`); reply deltas "This is a synthetic reply from the fake provider." plus a context note
with message counts (`fake.py:49-58,102-104`; counts only, never content). Routes: `POST /api/conversations`,
`POST /api/conversations/{id}/turns`, `GET /api/conversations` (sensitive, K_unlock-signed). Audit lines
"turn … started (conversation …, device …)" and "turn … ended: <status> <finish>" (`turns.py:262,385`) contain
ids, so only counts and the text after "ended:" are reported.

**Owner authorisation (2026-12-16): D-A2 CONDITIONAL** on a satisfactory R-401 reconciliation with no unexplained
unauthorised requests; one sub-step at a time. Safeguards: R-401 attribution recorded at the strength of the
evidence (a matching pattern alone is not definitive); the **running** backend's effective inference
configuration verified as synthetic (not only the repository TOML); fresh T0 reported immediately; exactly one
message "Synthetic check one"; verify fake reply, K_unlock-protected operations, persistence, History, one
completed turn, stable isolation; reply delivery is **not** incremental-streaming evidence (M1-1); stop without
retry on any unexpected prompt, auth failure, duplicate turn or error. Not authorised: real provider, personal
data, code change, revocation, deletion, restart, stable change, M1-1+, M1A acceptance, M1B.
**Effective-configuration method (fixed before the run; VERIFIED FACT, source `54cb67e`):** the registry is
loaded once at start-up (`app.py:85`), not reloaded; the in-process state is not directly readable. Evidence
chain: (1) `features.text_conversation` is true only if the default profile is `available`, and `available` is
true only for `kind == "fake"` (`app.py:138-145`, `providers.py:141-144`; the build has no other adapter,
`providers.py:180`) → live dev health `text_conversation:true` ⇒ the running default is a fake profile;
(2) which fake script: the mounted `/config/providers.toml` hashed in the container equals the committed
`54cb67e` blob and its mtime precedes `StartedAt` (03:11:48Z) ⇒ the file read at start-up is the committed one;
(3) the same loader run in the container on that file reports `default synthetic kind fake script default`
(one-liner tested locally; `providers.py`/`config.py`/TOML identical between `54cb67e` and HEAD); (4) after the
turn, the reply text (default script) is the measured confirmation. (2)–(3) are strong inference about start-up
state, not a direct read of process memory.

**R-401 (owner-reported, read-only, dev log `--until 04:49:00Z`): PASS — consistent with the step 6
unauthenticated validation probes; attribution not definitive** (pattern match; step 6 run time not recorded).
Exactly eight 401s, in the script's loop order (`check-dev-deployment.sh:286-294`), within ≈288.4 ms
(03:18:39.111862761Z → 03:18:39.400308511Z): `GET /api/session`, `GET /api/providers`, `GET /api/conversations`,
`POST /api/conversations`, `DELETE /api/conversations`, `GET /api/auth/challenge`, `POST /api/device/keys`,
`GET /api/conversations` (the dummy-token probe); no other 401 before the pairing. No unexplained unauthorised
request remains → the D-A2 condition is met.

**D-A2-a effective configuration (owner-reported, read-only): PASS.** `54cb67e`; origin OK. **MEASURED (live
process):** dev health `status ok`, `service aura-server`, `version 0.0.1`, `api_version 1`, features
`text_conversation true`, `voice false`, `duplex false`, `memory false`. **MEASURED (configuration integrity):**
repo `deploy/dev/providers.toml` unchanged from `54cb67e`; mounted `/config/providers.toml` SHA-256 identical to the
`54cb67e` blob; mounted mtime `2026-12-16T03:05:01Z` < container `StartedAt 2026-12-16T03:11:48.427502793Z`,
`RestartCount 0`, healthy; loader on the mounted file: `default synthetic kind fake script default available True
profiles 3`. **INFERRED (running-process configuration, not read from process memory):** live
`text_conversation:true` ⇒ the default loaded at start-up is a fake profile (source: only `kind == "fake"` is
`available`); unchanged file read once at start-up ⇒ that default is `synthetic` / script `default`. The D-A2-b
reply text is the measured confirmation. **D-A2-b1 (owner-reported): T0 `2026-12-16T12:14:59Z`** — the D-A2
observation window starts here (owner instruction); reported before any message was sent.

**D-A2-b2 (owner-reported, physical iPhone): PASS.** "Text conversation" card shown, no enrollment notice;
exactly one message "Synthetic check one" sent; reply **"This is a synthetic reply from the fake provider.
(context: 2 messages, 1 from the user)"** — matches the fake `default` script plus its count-only context note
(`fake.py:49-58,102-104`), the measured confirmation of the inferred running configuration; no status/error
text; no additional system prompt (no Face ID/passcode for K_unlock-signed requests). History: 1 conversation,
title "Synthetic check one", "12/16/2026, 4:16:54 AM" (PST = 12:16:54Z, inside the window) · **2 messages**
(owner first wrote 1, corrected from their own screenshot of the synthetic History screen; no discrepancy
remains); opening it shows the user message and the reply. **Delivery appeared all at once — incremental
streaming is NOT verified by D-A2** (the short default script; M1-1 with `synthetic-slow` measures it).

**D-A2-c — STOPPED at step 1 (owner, 2026-12-16; stop preserved).** The stated expectation was "no `401` or
`403`"; step 1 (dev access log since T0, health excluded) showed **six 403s**, each followed within 65–183 ms by a
2xx on the same route: `POST /api/conversations` 403 12:16:53.664 → 201 12:16:53.758; `POST
/api/conversations/{id}/turns` 200 12:16:54.010 (no 403); `GET /api/conversations` 403 12:17:23.598 → 200
12:17:23.781; `GET /api/conversations/{id}` 403 12:17:34.467 → 200 12:17:34.532; `GET /api/conversations` 403
12:19:04.749 → 200 12:19:04.841; `GET /api/conversations/{id}` 403 12:19:31.129 → 200 12:19:31.278; `GET
/api/conversations` 403 12:20:18.833 → 200 12:20:18.908. No user-visible error or prompt. Steps 2–4 not run.
**Why the expectation was incomplete (agent error):** it ignored the ADR-0014 rev. 2.1 stale-epoch recovery.
**Source findings (VERIFIED FACT, `54cb67e`):** epochs rotate every 5 s, valid ≤ 10 s (`proofs.py:61-62,172-197`);
every `/api` response, including a 403, carries a fresh `Aura-Proof-Epoch` (`auth.py:200,284-294`); the client
caches the latest (`AuraProofs.swift:295-312`); a proof with an unknown/expired epoch → 403 `proof_stale`
(`proofs.py:365-367`); the native client retries **once**, only for `proof_stale`, first attempt, no challenge
(`AuraProofs.swift:589-593`; stream path `758-775`, "proof_stale twice" → failure); privileged (challenge)
requests never retry; 401 → credential/key deletion, no retry; the web layer has no automatic retry
(`conversation.ts:126-139` only labels user *Try again*); the proof check returns from the auth middleware
**before** the route handler (`auth.py:255-270`), so a refused POST reaches no handler or database; every refusal
is logged as `denied <METHOD> <path> for device <id>: <reason>` with a fixed reason (12 possible strings), success
as `allowed … (<kind> key)` (`auth.py:267,272`). **Measured timing:** every refused request followed ≥ 10.7 s of
no response (10.7, 26.3, 29.6, 47.6, 90.2 s, > 1.5 min); the one request 0.25 s after a response was not refused.
**Inferred (ENGINEERING HYPOTHESIS until Diag-1):** each 403 is the designed expired-epoch refusal plus its one
bounded retry. **Owner decisions (2026-12-16):** Diag-1 approved (sanitised, read-only); Diag-2 (= D-A2-c steps
2–4) only if Diag-1 shows exactly six "unknown or expired epoch" refusals matching the 403s, no other denied
events, and unlock-key `allowed` records for the successes. **Corrected acceptance rule (owner-approved):** a 403
is acceptable only with evidence of an unknown/expired epoch on an eligible ordinary request, one bounded retry
with a fresh proof, successful authentication and no duplicate operation; timestamp failures, invalid proofs,
repeated or unmatched refusals, privileged-request retries, other 4xx/5xx and boundary violations remain stop
conditions; tests that deliberately exercise refusal keep their own expectations; no security requirement is
weakened. **Diag-1 filter:** allow-list awk program (prints only timestamp shape, method, route shape with
`<id>`/`<turn>`/`<call>`, one of the 12 fixed reasons, `unlock`/`presence`; anything else → `UNRECOGNISED-…`
or counted); tested with adversarial synthetic lines in mawk 1.3.4 (the host's `awk`) and busybox awk; gawk and
macOS awk not available: no ids printed; a field-index bug (device id printed as key kind) and a format mismatch (`(<kind> key)`) were found by
that test and fixed before release. Not run on macOS awk (allow-list on every printed field is the safeguard).

**Diag-1 (owner-run on macOS, bash 3.2.57, macOS awk; program 1923 chars; read-only, dev log since T0): PASS.**
Output (no ids, no `UNRECOGNISED-…`): six `DENIED … | unknown or expired epoch` — `POST /api/conversations`
12:16:53.664037625Z, `GET /api/conversations` 12:17:23.597895375Z, `GET /api/conversations/<id>` 12:17:34.466897005Z,
`GET /api/conversations` 12:19:04.749693547Z, `GET /api/conversations/<id>` 12:19:31.129448670Z, `GET
/api/conversations` 12:20:18.833211470Z — each followed on the same route by `ALLOWED … | unlock` (12:16:53.743827375Z,
12:17:23.779213208Z, 12:17:34.530783213Z, 12:19:04.840216047Z, 12:19:31.277187212Z, 12:20:18.907485928Z), plus
`ALLOWED POST /api/conversations/<id>/turns | unlock` 12:16:53.998664250Z; counts `denied(proof) 6 | other denied 0
| allowed 7 | other allowed 0`. Each audit line precedes its access-log line by < 20 ms. **MEASURED:** all six 403s
are `proof_stale` for an unknown/expired epoch (no timestamp/clock failure, no invalid proof), each on an
ordinary (non-challenge) request, each followed by exactly one successful K_unlock-signed retry; the turn request
was not refused. The filter also ran on macOS awk (closing the platform gap above). The D-A2-c stop and its
evidence stand; D-A2 remains pending Diag-2 (= D-A2-c steps 2–4).

**Diag-2 step 2 (owner-run, read-only, dev log since T0): PASS.** Allow-list filter (749 chars; logger names
`aura_server.turns`/`aura_server.leases` checked against `turns.py:58`/`leases.py:30` — an initial wrong name was
caught before release): `STARTED 2026-12-16T12:16:54.008031042Z`; `ENDED 2026-12-16T12:16:54.015266500Z complete
stop`; `counts: started 1 | ended 1 | other turn lines 0 | lease lines 0`. **MEASURED:** exactly one turn, completed
normally (finish `stop`) ≈7 ms after it started, 9 ms after its K_unlock-signed request was allowed; no duplicate
turn, no lease event.

**Diag-2 step 3 (owner-run, read-only, dev access log since T0): PASS under the owner-approved corrected rule.**
Exactly six `NON-2XX` lines, all `403`, at 12:16:53.664465458Z `POST /api/conversations`, 12:17:23.598078500Z `GET
/api/conversations`, 12:17:34.467086713Z `GET /api/conversations/<id>`, 12:19:04.749763297Z `GET
/api/conversations`, 12:19:31.129671253Z `GET /api/conversations/<id>`, 12:20:18.833469470Z `GET
/api/conversations` — identical to the stop evidence and each matched to a Diag-1 "unknown or expired epoch"
refusal and its `unlock` retry. `api requests (excl. health): 13 | 2xx 61 | 3xx 0 | 4xx 6 | 5xx 0`; `health
checks: 54 | non-200 health: 0 | non-api requests: 0`; `warning lines: 6` (the six refusal audit lines) `|
error/critical/traceback lines: 0`. 61 2xx = 7 API successes + 54 health checks. Observation: the owner's loaded
program measured 1594 chars vs 1590 for the tested text (likely paste whitespace; output matched expectations
line for line; not otherwise verified).

**Diag-2 step 4 (owner-run, read-only, stable `aura-aura-1` log since T0): PASS.** Filter counts every non-access
line without printing it (the gate build `cb7bef5` has no M1A logging setup): no `STABLE-API` lines; `stable since
T0: api requests (excl. health) 0 | health 59 | non-200 health 0 | non-api requests 0 | other log lines 0`. Program
measured 907 chars vs 899 tested (same paste-whitespace pattern; output as expected). Log-based isolation only —
it shows the stable server received no API request in the window; it does not inspect network traffic.

### D-A2 consolidated result (2026-12-16): PASS under the owner-approved corrected acceptance rule
| Item | Evidence | Class |
| --- | --- | --- |
| Original stop | D-A2-c step 1: six 403s against a "no 401/403" expectation; owner stop preserved above | MEASURED |
| Expectation error | ignored the ADR-0014 rev. 2.1 stale-epoch retry; corrected rule owner-approved | RECORDED |
| Mechanism | epoch 5 s rotation / ≤10 s validity; fresh epoch on every response; one retry only for `proof_stale`, no challenge; refusal before the handler | VERIFIED FACT (source `54cb67e`) |
| Effective provider | live `text_conversation:true` ⇒ fake default at start-up; mounted TOML = committed, mtime < start; loader `synthetic`/`default` | MEASURED + INFERRED |
| Reply | "This is a synthetic reply from the fake provider. (context: 2 messages, 1 from the user)" | MEASURED (owner) |
| Delivery | all at once — incremental streaming **not verified** (M1-1) | LIMITATION |
| Refusals | 6 × "unknown or expired epoch" on ordinary requests, each followed by one `unlock`-key success on the same route; no timestamp failure, invalid proof or other refusal | MEASURED (Diag-1) |
| Authorisations | 7 `allowed … unlock` (create, turn, 5 reads) | MEASURED (Diag-1) |
| Turn | 1 started, 1 `complete stop`, no lease event, no duplicate | MEASURED (Diag-2 step 2) |
| Persistence / History | 1 conversation "Synthetic check one", 2 messages, both shown when opened; 1 × `201` create | MEASURED (owner + log) |
| HTTP errors | 13 API requests = 7 × 2xx + 6 × 403; 0 × 3xx/5xx; 54 health 200; 6 warnings = refusals; 0 errors | MEASURED (Diag-2 step 3) |
| Stable isolation | 0 non-health API requests, 59 successful health checks (0 non-200), 0 non-API requests, 0 other log lines since T0 (not "zero API requests" altogether) | MEASURED (Diag-2 step 4) |
| Prompts | no Face ID/passcode or other system prompt during D-A2 | OWNER-REPORTED |
| Cost | +65–183 ms round trip per first request after ≳5–10 s idle → **KI-041** known limitation; no optimisation authorised | MEASURED + RECORDED |

**Open after D-A2:** G-1 different-version upgrade condition (test to be proposed before M1A acceptance); D-A1(a)
Xcode dialog history UNKNOWN; D-A1(b) T0 / `enroll` exit code MISSING and additional prompt unconfirmed; R-401
attribution consistent, not definitive; KI-040 (iPhone transport family UNVERIFIED; step 6 INCOMPLETE); KI-034;
stable recovery limitation (original stable token potentially unavailable); storage advisory; K_presence untested
(M1-5/M1-10, M1-9); incremental streaming untested (M1-1). Remaining device checks M1-1, M1-2, M1-3, M1-6, M1-4,
M1-5/M1-10, M1-9, M1-7 each need separate owner authorisation. M1A **not accepted**; M1B, merge, release, push not
authorised.

**Owner review of D-A2 (2026-12-16): ACCEPTED as PASS** under the approved corrected authentication acceptance
rule (§4.4 of `DEPLOYMENT-M1A-DEV.md`), with every evidence limitation above preserved. Owner finding: the original
stop, source investigation and measured diagnostics show appropriate security enforcement and bounded
authentication recovery; no authentication or application code change is required. G-1 stays **OPEN** with its
existing resolution requirements before M1A acceptance; KI-041 stays a documented performance limitation with the
epoch design unchanged. **Authorised next: M1-1 only** (incremental streaming on the physical iPhone, deployed
candidate `54cb67e`, isolated development backend, synthetic data). M1-2 onward, push, workflows, merge, release,
TestFlight and M1B are not authorised.

### M1-1 Step 1 — read-only prerequisites (owner-run, 2026-12-16): PASS
Reviewed by the owner (with ChatGPT) output by output. **T1 = `2026-12-16T13:21:05Z`** (start of the M1-1 window;
used for stable-isolation checks throughout M1-1).
- **Dev clone:** HEAD `54cb67ed360208571d20f8581e75087ecf7cf812`; only modification
  `apps/mobile/ios/App/App.xcodeproj/project.pbxproj` (local signing, preserved). Host
  `deploy/dev/providers.toml` line 7 and the mounted `/config/providers.toml` line 7: `default = "synthetic"`.
- **Dev container (baseline):** `aura-m1a-dev-aura-1`, id `84935b91eed6`, image `c1d957dd9cd3`, started
  `2026-12-16T03:11:48.427502793Z`, restart count 0, healthy, volume `aura-m1a-dev_aura-dev-data` → `/data`,
  `127.0.0.1:8001->8000/tcp`; health `text_conversation` true; voice, duplex, memory false.
- **Stable container (baseline):** `aura-aura-1`, id `1b8f10ed4526`, image `cd7c6f1cbc8d`, started
  `2026-12-15T01:39:47.991853841Z`, restart count 0, healthy, volume `aura_aura-data` → `/data`,
  `127.0.0.1:8000->8000/tcp`; health `text_conversation` false; voice, duplex, memory false.
- **Tailscale (owner-reported):** Serve 443 → `127.0.0.1:8000`, 8444 → `127.0.0.1:8001`, 8735 → `127.0.0.1:8735`,
  all tailnet-only; no Funnel exposure indicated. KI-040 stays open.
- **iPhone (owner-reported):** *Voice activation while locked* OFF; paired with the dev server (port 8444) as
  "iPhone M1A dev"; Enrolled; status Connected, server 0.0.1, 369 ms (display only; no new authenticated
  connection test requested).

**Step 2 (profile selection: one-line edit of the dev clone's `providers.toml` + dev-only restart): PROPOSED,
not approved.** Agent preparation (local, synthetic files, the candidate's own code): BSD/GNU-style `sed -i`
replaces the file (GNU sed 4.9: new inode — MEASURED on Linux; macOS not tested), while `cat new > file` keeps the
inode (MEASURED on Linux), so the proposal writes in place; a read-only container snapshot script (loader default,
profile list, data-file sizes/digest prefixes, counts only) ran against synthetic data with exit 0 and left every
data file byte-identical (MEASURED). `docker-compose.dev.yml` interpolates `${AURA_DEV_ORIGIN:?…}`, so `docker
compose … restart` needs that variable in the shell or `.env` (VERIFIED FACT, source).

**M1-1 Step 2 (owner-approved, staged; 2a split into 2a-1…2a-4 at the owner's request).** **2a-1 (owner-run in
Bash on the Mac, 2026-12-16): PASS.** Incident preserved: the first multi-line block was corrupted when pasted into
Terminal and was cancelled; every check was then run as an individual command. Results: dev clone `~/aura-m1a-dev`;
HEAD `54cb67ed360208571d20f8581e75087ecf7cf812` exact match; working tree only `project.pbxproj` (signing); initial
shell `AURA_DEV_ORIGIN` not set; `.env` absent; running dev container `origin lines: 1 | shape OK: 1`; owner-approved
session-only `export AURA_DEV_ORIGIN` copied from the running container → `set (session only)` (no `.env`, no profile
file); `compose config: OK`; compose origin `MATCH`. **Evidence limitation:** the final comparison used the session
variable captured from the running container, not a fresh container inspection, so it shows Compose resolves the
copied value; the container's origin itself was checked by shape only (one `https://*.ts.net:8444` entry). All
commands completed without reported errors. No configuration change or restart.

**2a-2 (owner-run, 2026-12-16): PASS.** Storage 16 GiB free (> 5 GiB threshold; storage advisory stays active);
Docker: 3 images (2 active), 2 running containers, 2 active volumes, build cache 1.108 GB; no cleanup. **Diagnostic
error preserved:** the agent's `docker inspect` template (untested against real Docker, labelled so) failed on the
bind mount, which has no `Name`; the owner's corrected template checks the mount type before reading `Name` and
succeeded. Both containers match the Step 1 baseline: id and image prefixes, start times, restart counts (0),
health (healthy), data volumes and port bindings; dev bind mount → `/config/providers.toml`. `providers.toml =
committed`; inode `84083939`, size 999 bytes (planned edit: 1004 bytes, same inode). Nothing changed.

**2a-3 (owner-run, 2026-12-16): PASS.** Private directory `aura-m1-1.wOSP6T` (mode 0700, `mktemp -d`); snapshot
script written by a one-line base64 decode (replacing 21 `printf` lines after the paste incident): 1316 bytes,
SHA-256 `7d270ce385ed09138b089503948d687931c380e8fe237b744e8f8054d0e5aed8` exact; decoded source reviewed by the owner
(SQLite `mode=ro`, SELECT-only; no credential output, writes or network). Owner note: it imports `hashlib` without
using it (leftover from the earlier prefix-printing version; harmless); credential-file hashes are taken separately
and privately in 2a-4 and compared in 2d. Not executed in this stage.

**2a-4 command 1 (owner-run, 2026-12-16): PASS.** `credential hash exit 0 | valid hash lines 2 | stderr bytes 0` —
full SHA-256 of the dev `tokens.json` and `device-auth.json` kept privately in the 0700 directory (files mode 0600,
not opened or displayed); compared after the restart in 2d (MATCH/MISMATCH only).

**2a-4 command 2 (owner-run, 2026-12-16): PASS.** Checksum re-verified immediately before execution (`checksum
MATCH`); `snapshot exit 0 | SNAPSHOT-OK lines 1 | stderr bytes 0`; output and stderr kept in private 0600 files.

**2a-4 command 3 (owner-run, 2026-12-16): PASS** — consolidated record (2026-12-17) of the duplicate entries made in
`fbe262f` (08:53, another writer) and `4cbdaf6` (11:26, this session); both commits stay in history. The output was
shown only because stderr was empty and exactly one `SNAPSHOT-OK` was present (counts and metadata only). Loader
(fresh process, MEASURED): `default synthetic | kind fake | script default | available True`; profiles
`synthetic,synthetic-slow,synthetic-lease-probe`; providers file 999 bytes, mtime `2026-12-16T03:05:01.931597Z`;
token entries 1; enrolled devices (both keys) 1; conversations 1, messages 2 (`user`/`complete` 1,
`assistant`/`complete` 1); conversations by profile `synthetic` 1; `SNAPSHOT-OK`. Owner assessment: matches the D-A2
baseline (MEASURED, owner-reported). **Correction:** `fbe262f` said the mtime being before the container start
(`03:11:48Z`) meant "the running process read this file"; that is **INFERRED**, not measured — the loader result,
mounted-file integrity, mtime and start time support it, and physical behaviour in M1-1 Step 3 must confirm the
running process's profile.

**Step 2a overall (2a-1…2a-4): PASS (owner, 2026-12-16).** Read-only for the application, deployment and database;
temporary diagnostic files only, in the private 0700 directory; nothing changed or restarted. Limitations preserved:
2a-1 first block lost to Terminal paste corruption (checks then run individually); origin comparison against the
session variable copied from the running container (container origin checked by shape only); 2a-2 agent template
error and owner correction; 2a-3 unused `hashlib` import; credential-file hashes compared only in 2d
(MATCH/MISMATCH).

**Step 2b — configuration change preview only (owner-authorised 2026-12-16).** No write and no restart at that
stage. Planned edit (then PROPOSED): line 7 `default = "synthetic"` → `default = "synthetic-slow"` (999 → 1004 bytes,
in place, same inode). Preserved throughout: credential-hash baseline, existing conversation, local signing change,
stable backend, Tailscale handlers, Hermes environment, stash.

**2b command 1 — preview (owner-run, 2026-12-16): PASS.** Full-file `diff` of the original against the private
preview: only `7c7` `default = "synthetic"` → `default = "synthetic-slow"`; `sed exit 0`, `diff exit 1`; 999 → 1004
bytes. Provider file not written.

**2b command 2 — in-place write (owner-run, 2026-12-16): PASS.** Guards passed (original = committed; preview =
exactly the approved line-7 change; inode `84083939`); `cat preview > providers.toml`: `write exit 0`, `inode 84083939
size 1004`, `file = preview: MATCH`, numstat `1 1`. Inode preserved; R1 not required. Dev clone only, not committed;
no restart yet.

**2b command 3 — mounted view before restart (owner-run, 2026-12-16): PASS.** `exec exit 0`; container
`/config/providers.toml` = host file byte for byte (`MATCH`), `7:default = "synthetic-slow"`, 1004 bytes — Docker
Desktop's bind mount reflected the in-place write without recreation (MEASURED). The running server read its
configuration at start-up and still uses `synthetic` until the restart (INFERRED). **Step 2b: PASS.**

**2c command 1 Part A — no active turn (owner-run, 2026-12-16): PASS.** Full dev log since container start saved
privately (0600, not displayed): `logs exit 0 | lines 1418 | turns started 1 | turns ended 1` — only the D-A2 turn;
no unfinished or additional turn. **Part B (owner, 2026-12-16): confirmed** — Aura not in use, no reply in progress, app not reopened; *Voice
activation while locked* unchanged from the verified OFF. **2c command 1: PASS.** No restart until command 2 is
reviewed.

**2c command 2 — final pre-restart checks (owner-run, 2026-12-16): PASS.** `AURA_DEV_ORIGIN: set | provider file:
inode 84083939, 1004 bytes, = approved preview`; Compose lists only `aura-m1a-dev-aura-1 aura running healthy`;
`compose ps exit 0`; original pre-restart **TR = `2026-12-16T19:39:26Z`** (preserved; command 3 records a refreshed TR
immediately before the restart).

**2c command 3 — dev-only restart (owner-run, 2026-12-16): command exit 0.** `TR0=2026-12-16T19:39:26Z | TR=
2026-12-16T19:40:46Z`; Compose output `[+] restart 0/1`, `Container aura-m1a-dev-aura-1 Restarting`; `restart exit 0 |
finished 2026-12-16T19:40:47Z`. Only the dev container was named; no recreate, remove or build. **Evidence
limitation:** Compose did not display "Started" (its progress display showed `0/1`); container state, health,
provider loading, credential integrity and conversation preservation are pending Step 2d. iPhone not touched.

**2d command 1 — dev container after restart (owner-run, 2026-12-16): PASS.** `id=84935b91eed6
image=sha256:c1d957dd9cd3 started=2026-12-16T19:40:46.997950674Z running=true restarts=0 health=healthy
mounts=volume:aura-m1a-dev_aura-dev-data->/data bind:bind->/config/providers.toml ports=8000/tcp=127.0.0.1:8001`,
`inspect exit 0` — same container and image, new start after TR, healthy, same volume, bind mount and loopback port;
the revised template (`.Name` only for volume mounts) worked on macOS. **Limitation:** container and image identity
compared by 12-hex prefixes only.

**2d command 2 — stable container (owner-run, 2026-12-16): PASS.** `aura-aura-1`: id `1b8f10ed4526`, image
`sha256:cd7c6f1cbc8d`, started `2026-12-15T01:39:47.991853841Z` (unchanged), running, restarts 0, healthy, mount
`volume:aura_aura-data->/data`, port `8000/tcp=127.0.0.1:8000`, `inspect exit 0` — identical to the baseline
(prefix-based identity).

**2d command 3 — health (owner-run, 2026-12-16): PASS.** Loopback, no token; the owner added `-sS --max-time 10`.
Dev 8001: curl exit 0, HTTP 200, `status ok`, `aura-server` 0.0.1, api_version 1, `text_conversation` true; voice,
duplex, memory false. Stable 8000: curl exit 0, HTTP 200, same service/version/api_version, all four flags false.
Matches the pre-restart baseline. Health does not name the active profile (loader check and M1-1 behaviour do).

**2d command 4 — mounted file after restart (owner-run, 2026-12-16): PASS.** `exec exit 0`; container
`/config/providers.toml` byte-identical to the approved preview (`MATCH`); `7:default = "synthetic-slow"`; 1004 bytes;
host inode `84083939`, size 1004 (preserved).

**2d command 5 — post-restart snapshot run (owner-run, 2026-12-16): PASS.** Checksum re-verified (`MATCH`);
`snapshot exit 0 | SNAPSHOT-OK lines 1 | stderr bytes 0`; output kept privately, not opened.

**2d command 6 — snapshot comparison (owner-run, 2026-12-16): PASS.** Loader (fresh process, MEASURED): `default
synthetic-slow | kind fake | script slow | available True`; providers file 1004 bytes, mtime
`2026-12-16T19:31:03.842529Z` (the 2b write; before the new start `19:40:46.997950674Z`); token entries 1; enrolled
devices 1; conversations 1, messages 2 (user/assistant complete); conversations by profile `synthetic` 1. Full diff
against the 2a-4 baseline: only lines 1 (loader) and 3 (file size/mtime) changed, `diff exit 1`. **Limitations:**
matching counts and statuses do not prove byte-for-byte preservation of the conversation; the loader result supports
but does not directly prove the running process's active profile (M1-1 Step 3 behaviour will).

**2d command 7 — credential integrity (owner-run, 2026-12-16): PASS.** `credential hash exit 0 | valid hash lines 2
| stderr bytes 0`; full SHA-256 of `tokens.json`: MATCH; `device-auth.json`: MATCH (compared privately against the
2a-4 baseline; no hash displayed). Credential files unchanged across the dev-only restart.

**2d command 8 — dev log since TR (owner-run, 2026-12-16): PASS.** Saved privately, counts only: `logs exit 0 |
lines 39 | startup complete 1 | health 200 31 | health non-200 0 | other API requests 0 | non-API requests 0 | warning
lines 0 | error/critical/traceback lines 0` (health = Docker health checks + the command 3 curl). **Limitation:** shows
no errors matching these filters, not the absence of every possible runtime error.

**2d command 9 — stable isolation since T1 (owner-run, 2026-12-16): PASS** on its criteria. Saved privately,
counts only: `logs exit 0 | lines 234 | api requests (excl. health) 0 | health 200 234 | health non-200 0 | non-API
requests 0 | other log lines 0` — every line a successful health check. **Limitation:** log-based isolation since
T1 (`2026-12-16T13:21:05Z`), not network-traffic verification. **Observation (open):** the stable image's health check
runs every 30 s (`HEALTHCHECK --interval=30s`, VERIFIED FACT at `80b5c2c`/`cb7bef5`), so ≈ 6.5 h since T1 would give
≈ 780 checks; 234 corresponds to ≈ 2 h. The dev count since TR (31 in ≈ 15 min) matches the interval. ENGINEERING
HYPOTHESIS: Docker Desktop's VM was paused (e.g. Mac sleep) for part of the window; not verified. It does not change
the zero API/non-API/other counts, but the window was not observed continuously.

**2d command 10 — Tailscale (owner-run, 2026-12-16): PASS.** Serve: HTTPS 443 → `127.0.0.1:8000`, 8444 →
`127.0.0.1:8001`, 8735 → `127.0.0.1:8735`, all tailnet-only; `serve exit 0`; `funnel exit 0`; `AllowFunnel entries:
0`; no unexpected handler or public exposure. **Step 2 closure held** by the owner pending review of the stable
health-count observation; optional per-hour diagnostic approved (read-only). Step 3 not authorised.

**Supplementary diagnostic — stable health checks per UTC hour (owner-approved, read-only; owner-run,
2026-12-17).** Revised for date rollover (full-timestamp epoch arithmetic, hourly buckets T1 → run time; tested here
same-day and midnight/year-crossing in mawk 1.3.4 and busybox awk; macOS awk not tested here). Window
`2026-12-16T13:21:05Z` → `2026-12-17T00:02:50Z` (38,505 s); 256 successful checks vs ≈ 1,283 if continuous at 30 s;
**18 gaps > 90 s**; docker exit 0, awk exit 0. Hourly (UTC): 13:00 34 · 14:00 52 · 15:00 2 · 16:00 44 · 17:00 0 ·
18:00 4 · 19:00 63 · 20:00 2 · 21:00 3 · 22:00 4 · 23:00 42 · 00:00 (17 Dec) 6. Longest: `16:52:32Z → 18:03:00Z`
(4,228 s) and `20:34:52Z → 21:46:05Z` (4,273 s). **Recorded as observation gaps, not confirmed server downtime;** no
cause attributed. Scheduled 2d checks 1–10 stay PASS; Step 2 closure held pending a read-only `pmset` sleep/wake
correlation (owner-approved). Step 3 not authorised.

**Supplementary diagnostic — macOS sleep/wake correlation (owner-approved, read-only; owner-run, 2026-12-17):
PASS.** Single-line `pmset -g log` filter: each event converted to UTC with its own logged offset (DST and date
rollover handled); prints only UTC timestamp, event type (`Sleep`/`Wake`/`DarkWake`) and a fixed-list cause; window
T1 − 1 h → run time (`2026-12-17T00:10:08Z`); tested here with synthetic logs (positive/negative offsets, local and UTC
midnight, private-looking assertion/kernel lines never printed) in mawk and busybox awk; `pmset` format and macOS awk
not verified beforehand (the run parsed 31,284 dated lines, so the format matched). Result: 59 events in the window,
418 outside; pmset exit 0, awk exit 0.

**Gap reconciliation (agent, from the owner-reported results).** Owner-reported matches of health-check gap starts to
macOS `Sleep` events (UTC): 13:42:06 ↔ 13:42:06 (0 s); 14:25:32 ↔ 14:25:28 (4 s); 16:27:07 ↔ 16:27:08 (1 s);
16:52:32 ↔ 16:52:32 (0 s); 19:56:13 ↔ 19:56:19 (6 s); 20:34:52 ↔ 20:34:50 (2 s); 23:22:17 ↔ 23:22:14 (3 s). For the
16:52:32Z → 18:03:00Z gap: Clamshell Sleep 16:52:32Z, intermediate maintenance activity, DarkWake 18:02:37Z, next
successful health check 23 s later.

| Gaps (of 18) | Status |
| --- | --- |
| 7 gap starts matched to a `Sleep` event within 0–6 s; 1 gap end (16:52 gap) matched to a `DarkWake` 23 s before the next check | **Strong temporal correlation** (MEASURED timestamps; causation INFERRED) |
| 11 gaps not individually listed in the owner report | **Not individually reconciled here** — kept open; not counted as matched |
| Gap ends other than 18:03:00Z (e.g. 21:46:05Z) | wake times not reported; end correlation not assessed |

*Superseded 2026-12-17 by the complete gap-by-gap reconciliation below (the owner supplied all 18 gap lines and
all 59 power events; no diagnostic was rerun).*

#### KI-042 complete gap reconciliation (agent analysis of owner-supplied output, 2026-12-17)
**Method, fixed before classification.** All times UTC, from the two owner-run outputs (health gaps: Docker
`-t` timestamps of the stable container's successful `/api/health` lines; power events: `pmset -g log`, each
converted with its own logged offset). For each gap, `G0` = last successful check, `G1` = resumed check.
- **Sleep match:** the `Sleep` event nearest `G0` within ±90 s (not restricted to events before `G0`). Signed
  `Δs = Sleep − G0` (positive: sleep after the last check). **Strong start:** −10 s ≤ Δs ≤ +30 s (one 30 s health
  interval after the last check, plus ±10 s for timestamping between the Docker VM and macOS).
- **Wake match:** the last `Wake`/`DarkWake` at or before `G1` (+10 s) with **no `Sleep` event between it and
  `G1`**; intermediate maintenance wakes inside the gap are counted, not selected. Signed `Δw = G1 − Wake` (positive:
  wake before the resumed check). **Strong end:** −10 s ≤ Δw ≤ +60 s (the next one or two health checks after
  resume).
- **Classes:** STRONG (start and end strong) · START ONLY · END ONLY · AMBIGUOUS (events within ±90 s but neither
  strong) · UNMATCHED (none). Thresholds were not changed after seeing the results; borderline values are shown.
- **Independent validation:** all 18 gap durations recomputed from their timestamps = stated values; 59 events (29
  Sleep, 26 DarkWake, 4 Wake); hourly counts sum to 256 = reported total; sum of gap durations 31,335 s of the
  38,505 s window (≈ 7,170 s outside gaps).

| # | Last check `G0` | Resumed `G1` | Gap (s) | Sleep event (Δs) | Wake event (Δw) | Intermediate events | Class |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 13:31:36 | 13:41:36 | 600 | Maintenance Sleep 13:31:50 (+14); also Clamshell Sleep 13:31:02 (−34) | DarkWake 13:41:21 (+15) | 0 | STRONG |
| 2 | 13:42:06 | 13:55:11 | 785 | Maintenance Sleep 13:42:06 (0) | **Wake** 13:54:42 (+29) | 0 | STRONG |
| 3 | 14:25:32 | 14:48:39 | 1387 | Clamshell Sleep 14:25:28 (−4) | DarkWake 14:48:12 (+27) | 2 | STRONG |
| 4 | 14:48:39 | 15:42:35 | 3236 | Maintenance Sleep 14:48:57 (+18) | DarkWake 15:42:25 (+10) | 0 | STRONG |
| 5 | 15:43:06 | 16:26:36 | 2610 | Maintenance Sleep 15:43:10 (+4) | DarkWake 16:26:23 (+13) | 4 | STRONG |
| 6 | 16:27:07 | 16:31:48 | 281 | Maintenance Sleep 16:27:08 (+1) | **Wake** 16:31:21 (+27) | 0 | STRONG |
| 7 | 16:52:32 | 18:03:00 | 4228 | Clamshell Sleep 16:52:32 (0) | DarkWake 18:02:37 (+23) | 2 | STRONG |
| 8 | 18:03:30 | 18:54:03 | 3033 | Maintenance Sleep 18:03:22 (−8) | DarkWake 18:53:27 (+36) | 0 | STRONG |
| 9 | 18:54:33 | 19:25:23 | 1850 | Maintenance Sleep 18:54:12 (**−21**) | **Wake** 19:24:38 (+45) | 2 | END ONLY |
| 10 | 19:56:13 | 20:34:22 | 2289 | Clamshell Sleep 19:56:19 (+6) | DarkWake 20:34:05 (+17) | 2 | STRONG |
| 11 | 20:34:52 | 21:46:05 | 4273 | Maintenance Sleep 20:34:50 (−2) | DarkWake 21:45:40 (+25) | 2 | STRONG |
| 12 | 21:46:36 | 21:57:54 | 678 | Maintenance Sleep 21:46:25 (**−11**) | DarkWake 21:57:15 (+39) | 0 | END ONLY |
| 13 | 21:57:54 | 22:30:21 | 1947 | Maintenance Sleep 21:58:00 (+6) | none: DarkWake 22:30:03 is followed by Sleep Service 22:30:05 before `G1` | 0 | START ONLY |
| 14 | 22:30:21 | 22:56:39 | 1578 | Sleep Service 22:30:05 (**−16**) | DarkWake 22:56:02 (+37) | 2 | END ONLY |
| 15 | 22:56:39 | 22:58:36 | 117 | Maintenance Sleep 22:56:47 (+8) | DarkWake 22:58:15 (+21) | 0 | STRONG |
| 16 | 22:59:06 | 23:04:03 | 297 | Maintenance Sleep 22:59:00 (−6) | DarkWake 23:03:29 (+34) | 0 | STRONG |
| 17 | 23:04:03 | 23:21:47 | 1064 | Maintenance Sleep 23:04:14 (+11) | DarkWake 23:21:29 (+18) | 0 | STRONG |
| 18 | 23:22:17 | 23:40:19 | 1082 | Maintenance Sleep 23:22:14 (−3) | DarkWake + **Wake** (DarkWake to FullWake) 23:39:51 (+28) | 2 | STRONG |

**Summary:** 14 STRONG, 3 END ONLY (9, 12, 14), 1 START ONLY (13); none AMBIGUOUS or UNMATCHED. Gap ends follow a full
`Wake` in 4 gaps (2, 6, 9, 18) and a `DarkWake` in the rest. Every intermediate event inside a gap is a DarkWake
followed by a Sleep within 2 s (or the gap's own boundary events); no intermediate awake interval ≥ 30 s passed
without a check. Five gaps abut at a single check (14:48:39, 21:57:54, 22:30:21, 22:56:39, 23:04:03): one check
during a short DarkWake between two sleeps.

**Remaining uncertainties.** (1) All four non-strong cases share one pattern: a successful check timestamped 11–21 s
**after** a macOS `Sleep` event (gaps 9, 12, 14 start; gap 13 end = the 22:30:21 check, 16 s after Sleep Service
22:30:05). Possible explanations — the logged Sleep time preceding actual system sleep, or a clock offset between
the Docker Desktop VM and macOS — are UNVERIFIED; not investigated (no further diagnostic authorised). (2) A
`DarkWake` or `Wake` shows only that macOS was awake; it does not prove that Docker or Aura ran throughout that
interval. (3) The gaps are absences of logged health checks: **backend downtime was not measured**. (4) **Causation
is inferred:** host sleep is the strongly supported explanation (MEASURED temporal correlation for 14 of 18 gaps at
both ends, 18 of 18 at one end), not proof. (5) Stable isolation remains **log-based within the available
observations** (≈ 7,170 s outside gaps, plus the boundaries); it is neither continuous nor established for every
awake interval.

**Conclusion (ENGINEERING HYPOTHESIS, strongly supported):** the intermittent stable health-check observations are
explained by host sleep (the Docker Desktop VM does not run health checks while the Mac sleeps). This is correlation,
not proof of exact server downtime; it does **not** establish continuous stable-backend isolation: the log-based
isolation results (0 non-health API, 0 non-API, 0 other lines) hold only for the periods the stable server was
running and logging. Recorded as **KI-042** (temporary-host availability limitation, relevant to the permanent-host
plan). Scheduled 2d checks 1–10 stay PASS.

### M1-1 Step 2 consolidated closure report (2026-12-17) — submitted for owner review; **closure CONFIRMED by the owner 2026-12-17** (see *M1-1 owner acceptance and Step 2 closure*)
| Stage | Result | Key evidence |
| --- | --- | --- |
| 2a-1 checkout, environment, origin | PASS | HEAD `54cb67e…`; only `project.pbxproj`; `AURA_DEV_ORIGIN` exported session-only from the running container; Compose `MATCH` |
| 2a-2 storage, baselines, file integrity | PASS | 16 GiB free; both containers = Step 1 baseline; `providers.toml` = committed, inode `84083939`, 999 B |
| 2a-3 private dir, script | PASS | `mktemp -d` 0700; script SHA-256 `7d270ce3…aed8`; source reviewed |
| 2a-4 credential baseline, snapshot | PASS | 2 full hashes private; loader `synthetic/default`; 1 token, 1 enrolled; 1 conversation, 2 complete messages |
| 2b preview, write, mounted view | PASS | diff only line 7; in-place write, inode kept, 1004 B; container view = host before restart |
| 2c no active turn, pre-checks, restart | PASS (restart exit 0) | turns 1/1; iPhone idle; dev-only `restart aura`; TR0 19:39:26Z, TR 19:40:46Z |
| 2d-1/2 containers | PASS | dev same id/image/mounts/ports, new start 19:40:46.997950674Z, healthy; stable identical |
| 2d-3 health | PASS | dev `text_conversation` true; stable false |
| 2d-4 mounted file | PASS | = approved preview |
| 2d-5/6 snapshot | PASS | loader `synthetic-slow/fake/slow/True`; only loader and file lines changed |
| 2d-7 credentials | PASS | both full SHA-256 MATCH |
| 2d-8 dev log since TR | PASS | startup 1; health 31; 0 API, 0 non-API, 0 warnings, 0 errors |
| 2d-9 stable isolation since T1 | PASS (log-based) | 234 lines = 234 health; 0 API/non-API/other |
| 2d-10 Tailscale | PASS | 443/8444/8735 unchanged; Funnel off; 0 `AllowFunnel` |
| Supplementary | PASS | 18 observation gaps; strong correlation with host sleep (KI-042) |

**Limitations carried:** paste incident (first 2a-1 block cancelled); origin comparison against the copied session
variable; inspect template corrected by the owner; identity by 12-hex prefixes; snapshot counts do not prove
byte-level conversation preservation; loader result supports but does not prove the running process's profile (Step
3 behaviour will); log filters show no matching errors, not the absence of all errors; stable isolation is log-based
and not continuous (KI-042); Compose did not print "Started". Carried unchanged: G-1 OPEN, KI-034, KI-040, KI-041,
storage advisory, stable recovery limitation, D-A1(a)/(b) evidence gaps.

**Current state:** dev clone `providers.toml` = `default = "synthetic-slow"` (uncommitted, dev clone only; restoration
= R2, separate approval); dev container restarted once; session variable `AURA_DEV_ORIGIN` set in the owner's Bash
window; private diagnostic directory `aura-m1-1.wOSP6T` kept (deletion needs approval). Step 3 not authorised.

**Repository observation (2026-12-17):** local commit `fbe262f` (08:53) was not made by this agent session; it
duplicated the 2a-4 command 3 and Step 2a records later written in `4cbdaf6`. On the owner's instruction the two
were consolidated into one record above (new documentation-only commit; both originals kept in history; no revert,
rebase, reset or amend), and its unsupported "running process read this file" statement was corrected to INFERRED.
This agent session is the sole authorised writer; any further foreign commit stops repository writes. Note (2026-12-17): identical author identities do not establish single-writer provenance (`fbe262f` carries the same identity).

**M1-1 Step 3 — PROPOSED, not authorised.** Read-only pre-check and window start T2 on the Mac; on the iPhone,
screen recording, a **new** conversation, "Synthetic check two", stay on the chat until the reply ends, History; then
read-only Mac evidence one command at a time: turn start/end and duration since T2, access-log status counts,
authentication audit (only §4.4 stale-epoch refusals, each with one `unlock` retry), snapshot (2 conversations, 4
messages, profiles `synthetic` 1 + `synthetic-slow` 1), credential hashes (MATCH expected: conversation requests do
not write `tokens.json`/`device-auth.json` — `tokens.py:45,55`, `security_api.py:80`, `auth.py:136` are the only
writers, VERIFIED FACT at `54cb67e`), stable isolation, and `pmset` (no host sleep during the test, KI-042). PASS
needs both client evidence (progressive rendering) and server evidence (≈ 20.5 s turn, one `complete stop`).

### M1-1 Step 3 (owner-authorised conditionally, 2026-12-17)
**3-0 preflight (owner-run, read-only): PASS on its displayed criteria.** **T2 = `2026-12-17T00:20:48Z`.** Dev health
HTTP 200, `text_conversation` true, voice/duplex/memory false; container `started=2026-12-16T19:40:46.997950674Z`
(unchanged since 2d) `running=true health=healthy`, `inspect exit 0`; mounted `7:default = "synthetic-slow"`; dev API
requests since TR (excl. health): 0. **Limitations:** the log-count pipeline did not report Docker's own exit code,
so the zero count is not relied on until log retrieval is confirmed (3-0b); the mounted configuration is confirmed,
the running provider's behaviour is not yet demonstrated (3-1).

**3-0b log retrieval (owner-run, read-only): PASS.** `health 200: 131 | API requests (excl. health): 0`; `docker exit 0 |
awk exit 0` — the dev log since TR was retrieved and contains no non-health API request. This shows successful log
retrieval, not continuous backend availability (KI-042). **Step 3 preflight closed**; T2 `00:20:48Z`, freshness
deadline `00:35:48Z` (rerun 3-0 if Send would be later).

**3-1 physical streaming test (owner-run, one attempt, iPhone, dev backend, `synthetic-slow`, new conversation,
"Synthetic check two"): phone-side incremental-streaming criterion PASS.** Owner-reported timings (recording-relative,
not frame-accurate): Send 00:24.96, first reply text 00:26.06, last text 00:46.37 → first-text latency 1.10 s,
first-to-last 20.31 s, total 21.41 s. Sampled frames reviewed by the owner with ChatGPT (third-party review of the
uploaded recording; the recording itself is not in the repository): reply grew through ≈ sentences 5 → 11 → 17 →
23 → 29 → 35 → 40 (≥ 6 distinct growing partial states); no all-at-once delivery; Stop visible during generation,
Send restored after; sentence 40 and `(context: 2 messages, 1 from the user)` visible; no failure or incomplete label
in the sampled final frames. An earlier owner note of zero partial states was an observation-recording error,
corrected by the frame review. Owner-reported: History shows two conversations; "Synthetic check two" holds both
messages; no unexpected system prompt or error; no disruptive recording interruption; a brief notification banner
during streaming with no apparent interruption (content not recorded; the recording was therefore not synthetic-only — correction 2026-12-17); Mac awake; *Voice activation while locked*
OFF; no retry, no additional conversation. **Limitations:** sampled frames, not a character-by-character audit of
the reply; timings owner-reported; the UTC time of Send is not recorded on the phone side (server turn start in 3-2
fixes it and checks the T2 freshness deadline). **Overall M1-1 pending** server-side checks 3-2…3-8; T2 stays
`2026-12-17T00:20:48Z`.

**3-2 turn lifecycle since T2 (owner-run, read-only): PASS.** `STARTED 2026-12-17T00:29:07.065687126Z`; `ENDED
2026-12-17T00:29:27.742930011Z | complete stop`; duration **20.677 s** (fixed range 19.5–23 s); `started 1 | ended 1 |
other turn lines 0 | lease lines 0`; docker exit 0, awk exit 0. Turn start within the T2 freshness window (T2
00:20:48Z, deadline 00:35:48Z). The duration matches the `slow` script (41 deltas × 0.5 s) and is strong server-side
support that the running process used `synthetic-slow` (persisted profile still to be verified in the snapshot);
it corroborates the phone-side observation. Exact turn timestamps kept for the remaining checks.

**3-3 HTTP access since T2 (owner-run, read-only): non-authentication criteria PASS; CONDITIONAL pending 3-4.**
`POST /api/conversations 201 ×1`; `POST /api/conversations/<id>/turns 200 ×1`; `POST
/api/conversations/<id>/turns/<id>/<id> 200 ×3`; `GET /api/conversations 200 ×3`, `403 ×3`; `GET
/api/conversations/<id> 200 ×3`, `403 ×2`; `GET /api/session 200 ×1`; totals: 17 API requests (12 × 2xx, 5 × 4xx, 0
× 3xx, 0 × 5xx); health 75, non-200 health 0; non-API requests 0; docker exit 0, awk exit 0. Five 403s, all after the
turn ended (00:29:27.743Z): `GET /api/conversations` 00:29:48.313965882Z, 00:40:03.268957805Z, 00:41:18.049046256Z;
`GET /api/conversations/<id>` 00:39:49.826155924Z, 00:40:28.052325970Z — **not** accepted as §4.4 refusals until 3-4
identifies each in the audit. The longer route: the 3-3 filter's route-word list lacked `lease` and `tool-results`,
so that segment was shown as `<id>`; at `54cb67e` the only POST routes of that shape are `…/turns/{turn_id}/lease`,
`…/cancel` and `…/tool-results/{call_id}` (`conversation_api.py`), and `RENEW_INTERVAL = 5.0` s (`leases.py:35`)
makes 3–4 renewals plausible for a ≈ 20.7 s turn — identification left to 3-4 (not assumed).

**3-4 authentication audit and HTTP timeline since T2 (owner-run, read-only): PASS on its observed criteria; 3-3
closed PASS.** Allow-list filter (12 fixed refusal reasons from `proofs.py`; key kind `unlock`/`presence`; route
shapes with `lease`/`cancel`/`tool-results` named; phase `pre`/`STREAM`/`post` against the 3-2 turn timestamps; no
ids, raw paths or unknown text printed; tested here in mawk and busybox awk). Summary: `denied unknown/expired epoch:
5 | other denied: 0 | allowed unlock: 11 | allowed presence: 0 | other kinds: 0 | recovered by next same-route allow:
5 | unmatched: 0 | double denials: 0 | other auth lines: 0 | non-API requests: 0`; docker exit 0, awk exit 0.

| # | Route | 403 (HTTP) | 200 after the `unlock` retry (HTTP) | Recovery (agent-recomputed) |
| --- | --- | --- | --- | --- |
| 1 | `GET /api/conversations` | 00:29:48.313965882Z | 00:29:48.412061632Z | 98.096 ms |
| 2 | `GET /api/conversations/<id>` | 00:39:49.826155924Z | 00:39:49.998397049Z | 172.241 ms |
| 3 | `GET /api/conversations` | 00:40:03.268957805Z | 00:40:03.439337250Z | 170.379 ms |
| 4 | `GET /api/conversations/<id>` | 00:40:28.052325970Z | 00:40:28.144901845Z | 92.576 ms |
| 5 | `GET /api/conversations` | 00:41:18.049046256Z | 00:41:18.148709632Z | 99.663 ms |

Each: `DENIED … | unknown or expired epoch` → HTTP 403 → `ALLOWED … | unlock key <- retry of denial` → HTTP 200; all
`post` (after the turn ended), on ordinary non-challenge reads (History browsing) — the permitted §4.4 case,
positively identified. Mean recovery 126.591 ms (range 92.6–172.2 ms; D-A2 measured 65–183 ms; KI-041). **Lease
renewals identified:** the three longer POSTs are `…/turns/<id>/lease`, phase `STREAM`, `unlock` key, HTTP 200 at
00:29:12.525650212Z, 00:29:17.770820923Z, 00:29:23.161627217Z (5.460 s, 10.705 s, 16.096 s after turn start;
`RENEW_INTERVAL` 5 s). Create (`201`) and turn (`200`) were `unlock`-authenticated with no preceding refusal.
**Consistency (agent):** 11 `unlock` allows = create 1 + turn 1 + lease 3 + 6 successful GETs (5 of them retries);
12 × 2xx = 11 + `GET /api/session`, a `GENERAL` route that needs only the bearer token and so has no proof audit line
(`app.py:174`, `auth.py` `REQUIRES_PROOF` branch, VERIFIED FACT at `54cb67e`). **Limitations:** retries are paired
by chronological same-route order, not by a unique request id; three successful renewals do not demonstrate lease
expiry, lock enforcement, revocation or any other security property (M1-6, M1-7, M1-9 remain); no presence-key
operation was exercised.

**3-5a persistence snapshot (owner-run, read-only): PASS.** Checksum re-verified (`MATCH`); `snapshot exit 0 |
SNAPSHOT-OK lines 1 | stderr bytes 0`; output kept privately (`snap-step3.*`). Counts, profiles and message
integrity pending 3-5b/3-5c.

**3-5b persistence counts (owner-run, read-only): PASS.** Loader `synthetic-slow | fake | slow | True`; providers file
1004 bytes, mtime `2026-12-16T19:31:03.842529Z` (unchanged); token entries 1; enrolled devices 1; conversations 2,
messages 4 (`assistant`/`complete` 2, `user`/`complete` 2); conversations by profile `synthetic` 1, `synthetic-slow` 1.
Full diff against the 2d snapshot: only lines 6–8 changed, `diff exit 1`. The persisted `synthetic-slow` profile
corroborates the phone observation and the 20.677 s server duration. **Limitation:** aggregate counts and statuses do
not establish exact message content, per-conversation association or credential-file integrity (3-5c, 3-6).

**3-5c exact content and association (owner-run, read-only): PASS — Step 3-5 PASS.** Single-line `python -I -c` in
the dev container, database opened `mode=ro`; expected replies built from the candidate's own `named_script("default")`
/ `named_script("slow")` joined as stored (`turns.py:348`) plus `(context: 2 messages, 1 from the user)`; output only
fixed labels with MATCH/MISMATCH; stderr kept privately (tested here against a synthetic database: correct → all
MATCH; tampered → exactly the affected checks MISMATCH; no text or ids printed). Result: **19/19 MATCH**, 0 MISMATCH,
`CONTENT-CHECK-DONE`, `exec exit 0 | stderr bytes 0`: conversations exactly `synthetic` + `synthetic-slow`; for each,
exactly 2 messages, user then assistant, same turn, both `complete`, exact user text (`Synthetic check one` / `…two`),
exact reply, finish `stop` with no error code, message profiles = conversation profile, both from the one enrolled
device. The D-A2 conversation is unchanged in content. **Limitations:** exact stored content is not a
character-by-character audit of the reply as rendered on the iPhone; it does not establish credential-file integrity
(3-6).

**3-6 credential integrity (owner-run, read-only): PASS.** `credential hash exit 0 | valid hash lines 2 | stderr bytes
0`; full SHA-256 of `tokens.json`: MATCH; `device-auth.json`: MATCH, against the 2a-4 baseline (compared privately;
no hash displayed). **Limitation:** matching hashes show integrity at the measured points (2a-4, 2d-7, 3-6), not that
no temporary change occurred between them.

**3-7 stable backend isolation (owner-run, read-only): PASS.** Stable `aura-aura-1` log since T1, two windows: T1 → T2:
`lines 292 | api requests (excl. health) 0 | health 200 292 | health non-200 0 | non-API requests 0 | other log lines
0`; since T2 (`2026-12-17T00:20:48Z`): `lines 103 | 0 | 103 | 0 | 0 | 0`; docker exit 0, awk exit 0. Around the test
turn: last stable health check at or before turn start `00:28:51.625344092Z`, **1** during the turn (its timestamp was
not printed), first at or after turn end `00:29:52.464420384Z`. **Limitations:** log-based isolation limited to the
available observations (KI-042); not continuous uptime and not network-level isolation.

**3-8 host sleep verification (owner-run, read-only `pmset -g log` filter): PASS.** `last power event before T2:
2026-12-16T23:39:51Z Wake DarkWake to FullWake`; test window `2026-12-17T00:20:48Z` (T2) → `2026-12-17T00:29:28Z`
(turn end, 3-2): `events during 0 | Sleep events during 0`; `events after (to 2026-12-17T01:15:35Z) 0`; `dated pmset
lines 31599`; power log starts `2026-12-10T01:48:49Z` (covers the whole window); pmset exit 0, awk exit 0. No power
event was recorded from the full wake at 23:39:51Z (before T2) through 01:15:35Z, which includes the post-turn History
activity (the five §4.4 recoveries at 00:29:48Z–00:41:18Z, 3-4). **Limitations:** the absence of recorded sleep events
supports an uninterrupted host environment during the test; it does not independently establish continuous backend
availability (that rests on 3-0b, 3-2, 3-3/3-4 and 3-7 log evidence). KI-042 remains a temporary-host limitation; this
result is not generalised to permanent-host readiness. **All scheduled M1-1 Step 3 stages (3-0…3-8) PASS;** M1-1
technical verification complete, formal M1-1 acceptance pending owner review.

### M1-1 owner acceptance and Step 2 closure (2026-12-17)
**Owner decision (2026-12-17, after reviewing the consolidated M1-1 closure report with ChatGPT):** M1-1 incremental
streaming **ACCEPTED**; M1-1 **Step 2 closure CONFIRMED**; both subject to every evidence limitation recorded above.
**Scope:** M1-1 only. This is **not** M1A acceptance, not security-gate completion, not production readiness and
not authorisation to begin M1B. The M1A physical acceptance matrix (`DEPLOYMENT-M1A-DEV.md` §4) is **not** PASS as a
whole: D-A1(a), D-A1(b), D-A2 and M1-1 are recorded; M1-2, M1-3, M1-6, M1-4, M1-5/M1-10, M1-9, M1-7 and the G-1
version-upgrade test remain.

| M1-1 result | Value | Provenance |
| --- | --- | --- |
| Phone-side incremental rendering | ≥ 6 growing partial states; first text 1.10 s after Send; first→last text 20.31 s | OWNER-REPORTED (recording-relative timings, sampled frames reviewed with ChatGPT; recording not in the repository) |
| Server turn | 1 turn, `complete stop`, 20.677 s (00:29:07.066Z → 00:29:27.743Z) | MEASURED (owner-run read-only log filter, 3-2) |
| HTTP / authentication | 17 API requests: 12 × 2xx, 5 × 403 = §4.4 stale-epoch refusals, each recovered by one `unlock` retry (92.6–172.2 ms); 3 lease renewals (200); 0 × 3xx/5xx | MEASURED (3-3, 3-4) |
| Persistence | 2 conversations, 4 complete messages; 19/19 exact content and association checks MATCH; D-A2 conversation unchanged | MEASURED (3-5a…c, read-only `mode=ro`) |
| Credentials | `tokens.json`, `device-auth.json` full SHA-256 MATCH the 2a-4 baseline | MEASURED (3-6, compared privately) |
| Stable isolation | 0 non-health API, 0 non-API, 0 other lines T1→T2 and since T2 | MEASURED, log-based (3-7) |
| Host sleep | 0 power events 23:39:51Z → 01:15:35Z | MEASURED (3-8, `pmset -g log`) |

**Corrections to the M1-1 record (owner, 2026-12-17):**
- **Recording content.** The 3-1 screen recording contained a brief **notification banner**, so it is **not**
  characterised as containing synthetic content only. The banner's content is not reproduced or retained in the
  repository; only its presence and that it did not visibly interrupt the stream are recorded.
- **Two checkouts.** This repository's documentation checkout (branch `milestone/m01-conversation`, documentation-only
  commits on top of `54cb67e`, clean working tree) is **not** the Mac deployment checkout. The Mac development clone
  `~/aura-m1a-dev` is at `54cb67e` and keeps two uncommitted local changes: the local signing change in
  `apps/mobile/ios/App/App.xcodeproj/project.pbxproj` and the owner-approved provider override
  (`deploy/dev/providers.toml` line 7 `default = "synthetic-slow"`). The stable checkout keeps its own signing change
  and `stash@{0}`. Nothing in either Mac checkout is reflected in, or changed by, documentation commits here.
- **Provenance.** Identical commit author identities do **not** establish single-writer provenance: all commits here
  carry the same author identity, including `fbe262f`, which this session did not make. The sole-authorised-writer
  rule stands (this agent session); if another unexpected commit appears, repository writes stop and the owner is
  told before anything else.
- **Host sleep vs availability.** 3-8's absence of recorded sleep events is kept distinct from proof of continuous
  backend availability (KI-042); availability evidence is the log evidence of 3-0b, 3-2, 3-3/3-4 and 3-7 only.
- **Leases.** The three successful lease renewals show renewal only. They do not demonstrate lease expiry, lock
  enforcement, presence authentication (no K_presence operation was exercised) or revocation (M1-6, M1-9, M1-5/M1-10,
  M1-7 remain).

**Carried open (unchanged):** G-1 version-upgrade condition OPEN; KI-034; KI-040 (tailnet IPv4-only exception; step
6 INCOMPLETE); KI-041; KI-042; storage advisory; stable recovery limitation (original stable token potentially
unavailable); D-A1(a) Xcode dialog history UNKNOWN; D-A1(b) T0 / `enroll` exit code MISSING and additional prompt
unconfirmed.

**Provider and deployment decisions (owner, 2026-12-17):**
1. R2 (restore `default = "synthetic"` + dev-only restart) is **deferred** until after the remaining slow-profile
   tests, at the point the authoritative sequence (`DEPLOYMENT-M1A-DEV.md` §4.1/§4.2) calls for it.
2. `synthetic-slow` stays active for M1-2.
3. The private diagnostic directory `aura-m1-1.wOSP6T` and all existing evidence are preserved.
4. Unchanged: both backends, the iPhone enrollment, credentials, the development database, Tailscale configuration,
   local signing changes, the original `stash@{0}` and the Hermes environment.
5. When R2 runs, its expected database counts, statuses and content checks come from a **fresh pre-R2 baseline**,
   not from the M1-1 state (2 conversations, 4 messages), which later tests will change.
6. R2 execution, provider switches, restarts and deletion of the diagnostic directory each need separate
   authorisation.

### GitHub Actions reconciliation of the deployed candidate (agent, read-only, 2026-12-17)
Method: `gh run view` (run metadata, job and step conclusions), full job logs, and the iOS `ios-test-results`
artifact's `logs/e2e.log` (downloaded to a scratch directory, inspected, deleted). Nothing re-run or dispatched.

| Workflow | Run | Commit (`headSha`) | Event / attempt | Conclusion | Required jobs |
| --- | --- | --- | --- | --- | --- |
| CI | [49699946715](https://github.com/dlroqa/Aura/actions/runs/49699946715) | `54cb67ed360208571d20f8581e75087ecf7cf812` | push, attempt 1 | success | 5/5 ✓: Web (Vitest 53 passed, 5 files); Backend (pytest **330 passed**, incl. `test_ordering.py` 15/15, `test_migration_v2.py` 7/7, `test_conversations.py` 32/32); Browser e2e (Playwright 138 passed, 2 skipped); Android (build, unit, lint; G-6 "no cleartext or mixed-content allowance" on debug + release APKs); Backend container (phase 1, phase 2 passed) |
| Security | [49699946657](https://github.com/dlroqa/Aura/actions/runs/49699946657) | same | push, attempt 1 | success | 3/3 ✓: gitleaks full history "89 commits scanned, no leaks found"; actionlint + shellcheck; npm "found 0 vulnerabilities", pip-audit "No known vulnerabilities found" |
| iOS | [49699946751](https://github.com/dlroqa/Aura/actions/runs/49699946751) | same | push, attempt 1 | success | iOS job ✓ (every step; *Simulator diagnostics on test failure* skipped = no failure); XCTest **109/109**, XCUITest **4/4**, 0 failures; `AURA_TLS_REJECTION code=-1202`; A-6 `testSyntheticConversationStreamsEndToEnd` passed (89.3 s) with `server turn outcomes: complete=2 other=0` and stored `user:complete,assistant:complete,user:complete,assistant:complete`; all **11 KI-038 regression tests passed**; redaction self-test passed; `ARCHIVE SUCCEEDED`, *Verify archive contents* ✓; diagnostic build (M1-9 positive control) ✓. TestFlight job **skipped** (not authorised) |

**KI-038 / KI-039 reconciliation.** The statements "final-candidate CI/Security/iOS pending" (`PROJECT-STATE.md`,
`KNOWN-ISSUES.md` KI-038, `REQUIREMENTS-TRACEABILITY.md` A-6) predate these runs and are superseded: `54cb67e` is the
final (deployed) candidate and all three workflows passed on it. KI-038's recorded close criterion (CI/Security/iOS
✓ on the final candidate) is met; formal closure is left to the owner, and the native cancel path has not yet been
exercised on the iPhone (M1-2 will). KI-039 future-run fix verified on `54cb67e`: the health JSON line is
newline-terminated; `::add-mask::` appears in the console only inside echoed script source (no unprocessed mask
command); the uploaded `logs/e2e.log` shows `<redacted>` for the pairing-token and enrollment-code fields.
**Limitation:** the artifact check covered the typed-credential fields of `logs/e2e.log`, not a byte scan of every
artifact file; the historical exposure in the eight runs listed under KI-039 remains (owner decision).

**Deployed candidate vs documentation head.** The CI status above belongs to the deployed application candidate
`54cb67e` (= `origin/milestone/m01-conversation`). The local documentation head is ahead by documentation-only
commits (`git diff 54cb67e..HEAD` touches only `docs/` and `CHANGELOG.md`), is **not pushed**, and has **no**
GitHub Actions runs; its documentation preflight is local only. A push would trigger CI/Security/iOS on the
documentation head (application code identical to `54cb67e`); those runs would be documentation-head evidence, not
new evidence about the deployed build.

### M1-2 — cancel mid-reply: PROPOSED procedure (2026-12-17; NOT authorised)
**Requirement** (`milestones/M1.md` §9.2, `DEPLOYMENT-M1A-DEV.md` §4): *Stop* during a slow reply → the reply stops
and is marked "Stopped". Device check only; the automated evidence already exists (`54cb67e`: pytest
`test_cancel_route_stops_the_reply_and_persists_cancelled`, `test_client_disconnect_cancels_the_turn`,
`test_cancel_mid_reply_persists_cancelled_and_closes_upstream`; Vitest "cancel by the server or the native layer is
marked stopped"; XCTest `testANewTurnCanFollowAServerConfirmedCancel`, `testAfterAnUnconfirmedCancelANewTurnRuns`,
`testStopAfterTheReplyCompletedChangesNothing`). Never yet exercised on a device.

**Implementation facts the expectations are derived from (VERIFIED FACT, source at `54cb67e`):**
- *Stop* (`Chat.tsx`, shown while a reply is in progress) → native `cancel` (`AuraConversationPlugin.swift`
  `cancel(_:)`): one K_unlock-signed `POST /api/conversations/{id}/turns/{turn_id}/cancel`. On any result other than
  `202` the native layer instead closes the stream (`stopStream`, notice `cancelled`).
- Server cancel route (`conversation_api.py`): `202 {"cancelled": true}`, cancels the turn task with code `cancelled`.
  A closed stream without a terminal event also cancels with `cancelled` (`_stream` `finally`). The turn log line is
  the same for both (`turn <id> ended: cancelled cancelled`); only the access log's `POST …/cancel 202` shows that the
  route was used.
- Persistence (`turns.py` `_run`): before the terminal event, one assistant row: `status` `cancelled`, `content` =
  every delta emitted before cancellation (possibly empty), `finish_reason` NULL, `error_code` `cancelled`, same
  `turn_id` as the user row, profile = conversation profile, device = the enrolled device. The user row is stored
  `complete` at turn start.
- `slow` script (`fake.py`): delta *k* = `Synthetic sentence k. ` after a 0.5 s sleep, *k* = 1…40, then the
  context suffix. A reply cancelled at sentence *N* (1 ≤ *N* ≤ 39) is stored as exactly sentences 1…*N*, without the
  suffix.
- Client (`conversation.ts`): `turn.failed` with `cancelled` → the partial text stays, labelled **"Stopped"**; alert
  **"Reply stopped."**; no *Try again* (`cancelled` is not retryable); *Send* replaces *Stop*. History loads the
  server row: same partial text, "Stopped".
- Leases (`leases.py`): no log line on a normal end or cancel; a renewal arriving after the turn ended gets `404`.

**Stages** (one single-line command at a time during execution; commands supplied stage by stage, with filters
tested here first, as in M1-1; `docker exec`/`docker logs` by container name, so `AURA_DEV_ORIGIN` is not needed):

| Stage | What | Expected |
| --- | --- | --- |
| 4-0a | Preflight: T3; dev health; dev and stable container identity/start/restarts/health; mounted line 7 | dev `started=2026-12-16T19:40:46.997950674Z`, restarts 0, healthy, `synthetic-slow`; stable unchanged since Step 1; else STOP |
| 4-0b | Dev log since the last M1-1 request (00:41:18Z) to T3: counts with docker exit code | 0 non-health API requests (phone not used since M1-1); otherwise STOP and explain before continuing |
| 4-0c | Private directory present; snapshot script checksum | `MATCH` (if missing or different, STOP: no re-creation without approval) |
| 4-0d | Fresh pre-test snapshot → baseline **B3** (counts as measured, not assumed) | `SNAPSHOT-OK`; loader `synthetic-slow` |
| 4-0e | Credential hashes vs the 2a-4 baseline | both `MATCH` (fixes attribution of any later change) |
| 4-0f | Tailscale Serve/Funnel status | 443/8444/8735 unchanged, no Funnel |
| 4-1 | iPhone, one attempt (below) | owner report |
| 4-2 | Turn lifecycle since T3 | 1 started, 1 ended `cancelled cancelled`; turn start ≤ T3 + 15 min; 0 lease lines |
| 4-3 | HTTP + authentication audit since T3 (3-4 allow-list filter; `cancel` named) | `POST /api/conversations` 201 ×1; `POST …/turns` 200 ×1; `POST …/cancel` **202 ×1**, phase STREAM, `unlock`; turn end ≤ 1 s after the 202; lease renewals 200 before the cancel, none after; 403 only as §4.4 pairs; 0 3xx/5xx; 0 non-API |
| 4-4 | Snapshot counts vs B3 | conversations +1; messages +2 (`user`/`complete` +1, `assistant`/`cancelled` +1); `synthetic-slow` +1 |
| 4-5 | Exact content and association (`mode=ro`, labels + MATCH/MISMATCH + *N* only) | previous conversations unchanged (their checks against B3); new: 2 rows, user then assistant, same turn, user `Synthetic check three` `complete`; assistant `cancelled`, `error_code` `cancelled`, `finish_reason` NULL, content = sentences 1…*N*, 1 ≤ *N* ≤ 39, no suffix; profile `synthetic-slow`; enrolled device |
| 4-6 | Credential hashes vs 2a-4 | both `MATCH` |
| 4-7 | Stable isolation since T3 (+ identity) | 0 non-health API, 0 non-API, 0 other lines |
| 4-8 | `pmset` T3 → after 4-1 | 0 Sleep events in the window (absence of sleep ≠ proof of availability) |

**4-1 iPhone (owner; one attempt):** Mac awake and on power, lid open. iPhone unlocked, Aura in the foreground,
*Voice activation while locked* OFF; a Focus mode that silences notifications is recommended so no banner enters the
recording (if one appears, record only that it appeared). Start screen recording. *New* → `Synthetic check three` →
*Send*. **Tap *Stop* once when "Synthetic sentence 15." appears** (≈ 8–9 s after the first text; window: sentences
12–25), which is after the first lease renewal (≈ 5.5 s) and well before completion (≈ 20.5 s). Do not tap again.
Then, without leaving the chat: the text stops growing within ≈ 1 s; note the last visible sentence number
*N*<sub>phone</sub>; "Stopped" under the partial text; "Reply stopped." shown; no *Try again*; *Send* back. Wait 10 s
(no further growth). Open History: three conversations; open `Synthetic check three`: your message and the same
partial reply ending at sentence *N*<sub>phone</sub>, labelled "Stopped". Stop the recording. Report recording-relative
times (Send, Stop tap, last growth), *N*<sub>phone</sub>, labels, any prompt or error, and whether a banner appeared
(no content). No second attempt without approval.

**PASS (all required):** phone: growth stopped after *Stop*, partial text kept with "Stopped", "Reply stopped.", no
*Try again*, *Send* restored, History shows the same partial reply with "Stopped"; server: one turn `cancelled
cancelled`, one `POST …/cancel` `202` in phase STREAM with the end ≤ 1 s later; exact stored content 1…*N* with
*N*<sub>db</sub> = *N*<sub>phone</sub>; associations, statuses and codes as in 4-5; previous conversations unchanged;
authentication only §4.4; credentials MATCH; stable isolation; no host sleep in the window.

**FAIL — stop, fail closed, report (no retry):** the reply keeps growing for > 2 s after an accepted *Stop*, or
completes after a `202` cancel; stored status other than `cancelled`, wrong `error_code`, a `finish_reason`, content
that is not exactly sentences 1…*N*, or a row on another turn or conversation; the phone or History shows the full
reply or no "Stopped" label for a cancelled row; more than one turn, a duplicate create or a duplicate cancel effect;
any change to a previous conversation; a credential MISMATCH; any authentication refusal outside §4.4, any other
4xx/5xx; a stable API request; an unexpected container restart.

**INCONCLUSIVE — never reported as PASS; a second attempt needs approval and a fresh baseline:** *Stop* tapped
outside the window or the reply completed first (the turn ends `complete stop`); no `202` but the turn ended
`cancelled cancelled` (fallback stream close used, not the cancel route); a lease renewal `404` just after the turn
end (race allowed by the source, but not distinguishable from a defect in the logs); *N*<sub>phone</sub> ≠
*N*<sub>db</sub>; a host sleep event, call or other system interruption in the window; any log retrieval failure.

**Stop conditions before 4-1:** any preflight mismatch (container restarted, profile not `synthetic-slow`,
private directory or checksum missing, credential MISMATCH, unexplained development API traffic since M1-1, Serve
change); anything that would need a configuration, infrastructure or application change.

**Consequences recorded in advance:** M1-2 adds a third conversation (2 messages, one `cancelled`), so later
expectations (M1-3 onward, R2) start from fresh baselines. `synthetic-slow` stays active afterwards (owner decision
2 above).

## KI-038 correction, failing-first evidence and KI-039 (2026-12-16)
**Owner authorisations (2026-12-16):** *Coordinated KI-037 and KI-038 correction*; *KI-038 production correction
and KI-023b diagnostics*; *CI credential hygiene and corrective validation*; *Historical CI artifact remediation*;
*KI-039 credential exposure resolution* (preserve historical job logs); *Restore Agent 3*.

**KI-037 baseline (logs inspected):** `3986e88` — CI [49691202761](https://github.com/dlroqa/Aura/actions/runs/49691202761) ✓, Security
[49691202853](https://github.com/dlroqa/Aura/actions/runs/49691202853) ✓, iOS [49691202783](https://github.com/dlroqa/Aura/actions/runs/49691202783) ✓: 102/102 (98 XCTest + 4 XCUITest), 0
failed, 0 skipped; KI-037 test passed; `AURA_TLS_REJECTION code=-1202`; A-6 passed (63.9 s); `ARCHIVE SUCCEEDED`
build 65.1; Release `AURA_APP` only; normal Debug "no diagnostic marker"; Diagnostic positive control present.

**Failing-first candidate `9b1902a`** (diagnostic evidence only — never an acceptance or deployment candidate;
pushed alone so the original implementation ran the new tests): CI [49695393489](https://github.com/dlroqa/Aura/actions/runs/49695393489) ✓, Security
[49695393075](https://github.com/dlroqa/Aura/actions/runs/49695393075) ✓, iOS [49695393120](https://github.com/dlroqa/Aura/actions/runs/49695393120) ✗ as designed — **MEASURED** 113 tests
(109 XCTest + 4 XCUITest), 103 passed, 10 failed, 0 skipped:

| Test | Original implementation (MEASURED) | Role |
| --- | --- | --- |
| `ProofKeyTests.testARenewalReturningAfterTheKeeperStoppedIsIgnored` | ✗ "a stale renewal stopped the turn" (1 ≠ 0) | P1 failing first |
| `testALateRenewalNeitherLocksTheCompletedReplyNorStopsTheNextTurn` | ✗ timed out waiting for first reply completed | P1/P4 failing first |
| `testASecondMessageCanBeSentAsSoonAsTheFirstReplyCompletes` | ✗ native layer still busy after turn.completed | P2 failing first |
| `testANewMessageCanFollowAFailedReplyAtOnce` | ✗ native layer still busy after turn.failed | P2 failing first |
| `testANewTurnCanFollowAServerConfirmedCancel` | ✗ native layer still busy after the cancelled turn ended | P2 failing first |
| `testASecondMessageWhileAReplyIsStreamingIsRefused` | ✗ `invalid_response` ≠ `turn_in_progress` | P2 error code |
| `testStopAfterTheReplyCompletedChangesNothing` | ✗ `/cancel` was posted | P3 failing first |
| `testOnlyTheFirstTerminalEventIsHandled` | ✗ 5 events instead of 3 | duplicate terminal |
| `testAfterALockANewTurnRunsAndTheOldStreamCannotEndIt` | ✗ timed out waiting for stream cleanup | fails through P2 (cleanup waits for close); **not** a reproduced obsolete reader |
| `testARefusedRenewalStillStopsTheTurn` | ✓ | guard (genuine refusal) |
| `testAfterAnUnconfirmedCancelANewTurnRuns` | ✓ | guard (cancel then new turn) |

Predictions vs measurement: all 11 matched Agent 1's source review (Agent 4 had predicted the lock test would
pass; the coordinator's `3317b86` message also said pass, corrected in `9b1902a`). **Unexpected failure:**
`AuraUITests.testMicrophoneButtonDrivesNativeSession` (`AuraUITests.swift:54`, `Standby` not found,
`kAXErrorServerNotFound`) → **KI-023c**, KI-023 family, not caused by the test-only commits. A-6 passed (63.0 s);
archive ✓ build 66.1; Diagnostic isolation ✓. Obsolete-reader isolation (P4) is not demonstrable failing first
without changing Apple's transport behaviour: guard + code review only.

**Corrective commits (local until the final push):** `2397b75` KI-038 fix; `a398640`, `6d3ef1c` A-6 two
consecutive turns + server evidence (exactly two `ended: complete stop` audit lines + stored rows
`user:complete,assistant:complete` ×2; the A-6 server now starts like `python -m aura_server`, which also
showed the old completion check had always passed through its bare-POST fallback); `95ad703`, `f007441`,
`939e090` KI-023b diagnostics + fail-closed sanitization (`scripts/ci_redact_credentials.py`, 9 canary tests);
`7fa006e`, `bf9fdc7` KI-039 masks on their own line + regression test.

**Independent reviews:** Agent 1 — no compile issue found in `2397b75` (Swift 5 mode), lifecycle ownership
sound; residual: AsyncBytes not explicitly cancelled after `break` (benign), tool/confirmation work for a
non-current stream still runs before its post is dropped (pre-existing, UX). Agent 2 — diagnostics hide no
failure; macOS `pgrep`/`top` flags and a 5-minute bound fixed in `939e090`; baseline showed a 27 s pre-launch
terminate in a passing UI test (KI-023 spread). Agent 3 → **3R** (original session ended on a sign-in error;
replaced, not resumed) — no security defect in the KI-038 fix or A-6 changes; Diagnostic/Debug/Release steps
byte-identical to `3986e88`; KI-039 masking and fail-closed sanitization verified; post-deletion verification
passed. Agent 4 — no assertion weakened; added coverage gaps G1/G2 (now tests) and the A-6 notice labels.

**KI-039 / historical artifacts:** 7 `ios-test-results` artifacts deleted after sanitized evidence and
independent review (`docs/evidence/ci-artifact-remediation-2026-12-16.md`); job logs preserved by owner
decision (full throwaway token remains in 8 runs' consoles — residual, not reusable). The failing-first run's
`ios-test-results` artifact 16955195051 was deleted at 02:15Z after Agent 3R confirmed the same exposure
(separate owner authorisation); its run, log and other artifacts remain.

**Next:** push `2397b75`…docs as the final candidate; CI, Security and iOS on that exact SHA; verify KI-038 tests,
A-6 two turns + server evidence, console masking (no visible `::add-mask::`, no 43-character value), sanitized
artifacts, archive/ATS, isolation. Then step 11 (read-only Mac preflight), one step at a time.

## KI-037 correction and root cause investigation (2026-12-16)
**Owner authorisation:** *Owner authorization — Option A, KI-037 corrective test change* and the
*Supplemental directive — multi-agent root cause investigation*. Test-only correction authorised;
production Swift, workflow, architecture, dependency and entitlement changes **not** authorised.
**Starting state (VERIFIED FACT):** `879f69e`, working tree clean, `stash@{0}` untouched (it lives in
the Mac checkout).

**Runs on `879f69e` (logs inspected):**
- CI [49682291339](https://github.com/dlroqa/Aura/actions/runs/49682291339) ✓ 5/5: Vitest 5 + 53;
  Playwright 138 passed / 2 skipped; pytest **318 passed**; container streaming phases 1–2 ✓, storage
  check `schema_version 2` after restart (**KI-035 and KI-036 validated**); Android G-6 both APKs.
- Security [49682291402](https://github.com/dlroqa/Aura/actions/runs/49682291402) ✓ 3/3.
- iOS [49682291573](https://github.com/dlroqa/Aura/actions/runs/49682291573) ✗ — **two independent
  failures** (both preserved): (1) **KI-037** in *Unit and UI tests*: 101/102 (98 XCTest − 1, 4/4
  XCUITest), `ConversationStreamTests/testStreamedEventsReachTheWebViewAsDisplayDataOnly()` "XCTAssertFalse
  failed"; (2) **KI-023b** in *End-to-end conversation UI test (A-6)*: `app.launch()` "Failed to
  terminate io.github.dlroqa.aura:28395" after 60 s. Archive ✓ (build 64.1), *Verify archive contents*
  ✓, Diagnostic build positive control ✓. iOS code identical to green `95bd9f3` (49676384607).

**Investigation (four native subagents, read-only, same baseline `879f69e` + the uncommitted test
diff; reports reasoned from source and Actions logs, no Swift toolchain on the Linux host):**
Agent 1 Swift lifecycle; Agent 2 GitHub Actions/simulator infrastructure (downloaded artifacts of
49682291573, 49676384607, 49667759136, 49643216436 to the session scratchpad); Agent 3 architecture
and security; Agent 4 test regression. The coordinator verified the key source claims itself.

| Issue | Classification | Evidence | Correction | Owner approval |
| --- | --- | --- | --- | --- |
| KI-037 | **Test defect** (synchronisation) — all four agree | `handle()` emits `turn.completed` inside the reader loop; `finish()` clears `active` after end of stream | `0f8e85c` (test-only, bound unchanged, all assertions kept) | Covered by Option A |
| KI-038 P1 | **Production defect, latent** | `LeaseKeeper` loop lacks a cancellation re-check after `renew()`; `stop(nil)` keeps `onStop` → spurious `locked`, or the next turn cancelled | Re-check + clear `onStop`; per-stream guard | **Required** |
| KI-038 P2/P3 | **Production defect, latent (UX)** | `send()` refuses until stream close while the UI is idle; error → generic text; Stop in the window → "Stopped" | End native turn state at the terminal event; map to `turn_in_progress` | **Required** |
| KI-038 P4 | Hardening / unresolved | entries keyed by conversation, not stream | Per-stream identity | **Required** |
| KI-023b (A-6) | **Infrastructure, unresolved** (KI-023 family) | leftover screenshot instance present in all green runs too; same image/toolchain | Diagnostics first (upload `ios-e2e.xcresult`, failure-only simulator logs) | **Required** (workflow) |
| KI-030 / KI-031 | Timing-sensitive paths on a runner with 4× suite-time spread on identical code (ENGINEERING HYPOTHESIS) | XCTest suite 7.6–33.5 s; `testInterruptionEndsTheSession` 17.9 s in green 49676384607 | Host-load logging; TLS liveness probe before the test | **Required** (workflow) |

**Disagreement resolved:** Agent 3 rated the terminal→close window "UX only"; Agents 1 and 4 showed
from source that an in-flight renewal can also cancel the next turn (P1). Resolved by source reading
(`AuraProofs.swift` renewal loop, coordinator-verified) in favour of the stronger classification —
availability/integrity of the user's turn, still no confidentiality or authentication impact (Agent 3's
security conclusions stand). Also corrected: the coordinator's first note said the user would see
"A reply is still in progress."; the error actually maps to `invalid_response` (generic text).
Agent 2: KI-030/KI-031/KI-037 exposure and KI-023/KI-023b are two different families; no common cause
verified. A-6 never sends a second message, and its server-log check accepts a bare `POST …/turns` line
(Agent 4) — recorded as coverage gaps, not changed.

**Not done (not authorised):** KI-038 production fix and its regression tests, any workflow change,
any change to the A-6 test. No re-run of 49682291573.

## KI-035 schema migration 2 and step 11 preparation (2026-12-15)
**Owner authorisation:** *Owner authorization — KI-035 schema migration 2* (persisted ordering approved;
an independent ChatGPT review of `0ac6f35` storage code is recorded by the owner in that message).
**Starting state (VERIFIED FACT, `git status`, `git log`, `gh run list`):** local `bf8b88a` (the
owner-approved M3 directive commit) 1 ahead of remote `0ac6f35`; uncommitted step 11 documentation
(`DEPLOYMENT-M1A-DEV.md`, KI-028 row) from the previous cycle — kept and completed, nothing discarded. No
workflow running. `stash@{0}` and the signing diff live in the Mac checkout and were not touched.

**Runs on `0ac6f35`** (pushed together with `d9129d5`, `a8fab23`; only the head ran):
- CI [49667759542](https://github.com/dlroqa/Aura/actions/runs/49667759542) ✗ — Backend job only:
  pytest **1 failed, 295 passed**: `test_turns.py::test_repository_round_trip_delete_one_and_delete_all`
  line 131, `assert [c.id for c in listed] == [b.id, a.id]` got the reverse order → **KI-035** (original
  failure preserved; test unchanged). Web, e2e, Android, container ✓.
- Security [49667759144](https://github.com/dlroqa/Aura/actions/runs/49667759144) ✓.
- iOS [49667759136](https://github.com/dlroqa/Aura/actions/runs/49667759136) ✓ (log inspected): 98
  XCTest + 4 XCUITest, 0 failures; A-6 `testSyntheticConversationStreamsEndToEnd` passed (70.7 s);
  `AURA_TLS_REJECTION code=-1202`; `ARCHIVE SUCCEEDED`, build 62.1, `archs: arm64`; Release
  `SWIFT_ACTIVE_COMPILATION_CONDITIONS = AURA_APP` (no diagnostic condition), diagnostic strings absent
  from the archive; Diagnostic build positive control "contains the M1-9 diagnostic code", normal Debug
  build "no diagnostic marker". TestFlight skipped.

**KI-035 cause (VERIFIED FACT, source):** schema 1 ordered conversations by `updated_at` and messages by
`created_at` (millisecond strings) with random-UUID/role tie-breakers. **Correction (separate commit):**
migration 2 — `messages.seq`, `conversations.activity_seq`, one allocator in the write's transaction,
`STRICT` + `CHECK (> 0)` + `NOT NULL` + unique indexes; reads order by them; table rebuild with child
dropped before parent and FK reference rewritten; deterministic backfill; `foreign_key_check` before
every migration commit; KI-033 rollback handling in the migration path; `VACUUM` after a migration run
that left free pages (non-fatal on `SQLITE_FULL`). Design and limits: ADR-0013 *Schema revision addendum*.

**Local preflight (not evidence; Python 3.14.6, SQLite 3.53.1):** `ruff check` ✓, `ruff format --check`
✓, `mypy` ✓ (54 files), `pytest -W error` **318 passed** (296 + 15 `test_ordering.py` + 7
`test_migration_v2.py`); `tests/container/storage_check.py` run locally with the host SQLite ✓ (the
container's SQLite 3.40.1 run is CI's). **Defect detection (MEASURED):** `test_ordering.py` copied
unchanged into a scratch worktree at `0ac6f35`: **15 of 15 failed**, three repetitions, every failure an
ordering assertion (ascending test ids make the old tie-breakers deterministically wrong). The original
test passes unchanged on the fix.

**Step 11 documentation completed:** `DEPLOYMENT-M1A-DEV.md` (status APPROVED with S11-1…S11-4 and the
O-13 deferral; §5 schema 2; §6 one-step protocol and read-only Mac preflight P-a…P-h); KI-028 row (the
`:443` finding and the supplementary-script mitigation; **KI-028 stays open**). Preserved unchanged:
validation script, lease-probe profile, diagnostic build isolation, M1-9 measurement method (§4.3).

**First candidate `95bd9f3` (pushed with `bf8b88a`, `fc08280`; one push, nothing cancelled):**
CI [49676384576](https://github.com/dlroqa/Aura/actions/runs/49676384576) ✗ only *Backend container*:
the storage check **passed on the image's SQLite 3.40.1** (`migration: v1 -> v2 backfill, FK rewrite,
snapshot identical to v1, integrity ok`; `ordering: identical timestamps ordered by persisted sequence`;
`schema_version 2`), then the post-restart `status | grep -q` line ended in SIGPIPE (exit 141) → **KI-036**,
fixed by writing the output to a file (assertion unchanged). Backend job: ruff/mypy ✓, **pytest 318
passed** (KI-035 corrected in CI, original assertion included); Playwright 138 passed; Web, Android ✓.
Security [49676384775](https://github.com/dlroqa/Aura/actions/runs/49676384775) ✓ 3/3. iOS
[49676384607](https://github.com/dlroqa/Aura/actions/runs/49676384607) ✓: 98 XCTest + 4 XCUITest, 0
failures, A-6 passed (75.3 s), `code=-1202`, archive build 63.1 arm64, Release conditions `AURA_APP` only,
diagnostic code absent from archive and Debug build, positive control ✓; TestFlight skipped.

**HaruKit directive:** `bf8b88a` kept as is (verbatim file, SHA-256
`0ba2e86a4e82ada730af54fbaacd08a15830cb17b4b463d5896c3bf16ed2d3fa`, 4255 bytes) and included in the
same fast-forward push. No M3 work.

## M3 HaruKit directive committed (2026-12-15)
Owner message *KI-035 correction and M3 directive verification* §2: the owner had the original
`Aura-M3-HaruKit-Directive.md` checksummed independently (4255 bytes, SHA-256
`0ba2e86a4e82ada730af54fbaacd08a15830cb17b4b463d5896c3bf16ed2d3fa`). The local
`docs/proposals/m3-harukit-architecture.md` matched in full (`sha256sum`, `stat -c %s`; MEASURED RESULT)
and is committed **verbatim**. Status: approved planning direction; implementation deferred; technical
acceptance pending. All requirements stand (native MLX Swift/Metal evaluation, 8/6/5/4-bit benchmarks,
Adaptive Vocabulary Optimization, English-first + optional multilingual profiles, 3–4 GB installed
target, protected model installation, physical iPhone acceptance). Not authorised: M3 implementation,
HaruKit dependencies, entitlement changes. References: `ROADMAP.md` (M3 row), `PROJECT-STATE.md`.

## M1A implementation log (owner authorisation 2026-12-15)
**Owner decisions recorded** (owner message *Owner authorization — Begin M1A Implementation*, which
also states that an independent review verified `d423774` as docs-only with all required CI, Security
and iOS jobs green): ADR-0011…0017 rev. 2 accepted; `milestones/M1.md` approved; O-10, D-3b (with
conditions), KI-031-F, O-11 requirement approved; full safeguard list `milestones/M1.md` §12.1. Starting
point: `d423774`, clean tree, local = remote; CI [49520909148](https://github.com/dlroqa/Aura/actions/runs/49520909148) ✓,
Security [49520909201](https://github.com/dlroqa/Aura/actions/runs/49520909201) ✓, iOS
[49520909239](https://github.com/dlroqa/Aura/actions/runs/49520909239) ✓ (`gh run list`).
Local toolchain (preflight only, not evidence): uv 0.11.28 (CI pins 0.13.13), Python 3.14.6 with SQLite
3.53.1, Node 22 (CI: 24), no Docker and no Xcode on the Linux agent host — container and Swift results
come from GitHub Actions only.

| Step | Commit | Workflows | Result |
| --- | --- | --- | --- |
| Decisions recorded (docs) + KI-031-F | `156663c`, `6efc711` | CI [49531748584](https://github.com/dlroqa/Aura/actions/runs/49531748584) ✓ · Security [49531749028](https://github.com/dlroqa/Aura/actions/runs/49531749028) ✓ · iOS [49531748450](https://github.com/dlroqa/Aura/actions/runs/49531748450) ✓ | 67 XCTest + 4 XCUITest; `testSessionsAreTimeBounded` 0.006 s; real-clock test 0.534 s (stalls persist, KI-031 open) |
| 1 Storage foundation | `6401154` | CI [49536121928](https://github.com/dlroqa/Aura/actions/runs/49536121928) ✓ · Security [49536121813](https://github.com/dlroqa/Aura/actions/runs/49536121813) ✓ · iOS [49536121731](https://github.com/dlroqa/Aura/actions/runs/49536121731) ✓ | pytest 90; container: SQLite 3.40.1, pragmas read back, canary absent after delete/VACUUM, backup `integrity_check`, newer schema refused, mode 0600, restart without migration |
| 2 Inference contract, fake, configuration | `193ab0d` | CI [49540667044](https://github.com/dlroqa/Aura/actions/runs/49540667044) ✓ · Security [49540666927](https://github.com/dlroqa/Aura/actions/runs/49540666927) ✓ · iOS [49540666845](https://github.com/dlroqa/Aura/actions/runs/49540666845) ✓ | pytest 140 |
| 3 Memory, tiers, tools | `0e98547` | CI [49545497036](https://github.com/dlroqa/Aura/actions/runs/49545497036) ✓ · Security [49545497071](https://github.com/dlroqa/Aura/actions/runs/49545497071) ✓ · iOS [49545496996](https://github.com/dlroqa/Aura/actions/runs/49545496996) ✓ | pytest 172 |
| 4 Context and orchestration | `f8168da` | CI [49550548469](https://github.com/dlroqa/Aura/actions/runs/49550548469) ✓ · Security [49550548499](https://github.com/dlroqa/Aura/actions/runs/49550548499) ✓ · iOS [49550548434](https://github.com/dlroqa/Aura/actions/runs/49550548434) ✓ | pytest 198 |
| 5 Authentication (+ `cryptography==51.0.1`) | `8c47307` | CI [49555889815](https://github.com/dlroqa/Aura/actions/runs/49555889815) ✓ · Security [49555889784](https://github.com/dlroqa/Aura/actions/runs/49555889784) ✓ · iOS [49555889878](https://github.com/dlroqa/Aura/actions/runs/49555889878) ✓ | pytest 240; container: unproven → 403, CLI enrollment 201, proof accepted once, replay refused, revocation deletes keys, no test code in the image; hash-locked pip-audit: no known vulnerabilities |
| 6 Routes and SSE | `64c8dc6` | CI [49562313940](https://github.com/dlroqa/Aura/actions/runs/49562313940) ✗ attempt 1 → ✓ attempt 2 · Security [49562313930](https://github.com/dlroqa/Aura/actions/runs/49562313930) ✓ · iOS [49562313941](https://github.com/dlroqa/Aura/actions/runs/49562313941) ✓ | Attempt 1: `playwright install --with-deps` failed — `packages.microsoft.com` apt source HTTP 403 (external), e2e not run; all other jobs ✓. Attempt 2 (re-run of the failed job): Playwright 113 passed / 2 skipped (baselines unchanged). pytest 271; container conversation phases 1–2 ✓ |
| 7 iOS security bridge | `c7761be` | CI [49568544925](https://github.com/dlroqa/Aura/actions/runs/49568544925) ✓ · Security [49568544762](https://github.com/dlroqa/Aura/actions/runs/49568544762) ✗ · iOS [49568544933](https://github.com/dlroqa/Aura/actions/runs/49568544933) ✗ | Swift compiled, archive ✓. iOS: 6 `ProofKeyTests` failed (`invalidResponse`): my synthetic epoch fixtures had 23 characters, a server epoch has 22 (product check correct). Security: gitleaks `generic-api-key` false positive on a Swift type name (`ProofKeyTests.swift:12`) |
| 7 fix | `c550a93` | CI [49574417643](https://github.com/dlroqa/Aura/actions/runs/49574417643) ✓ · Security [49574417759](https://github.com/dlroqa/Aura/actions/runs/49574417759) ✓ · iOS [49574417635](https://github.com/dlroqa/Aura/actions/runs/49574417635) ✗ attempt 1 → ✓ attempt 2 | Fixtures corrected; property renamed; published finding recorded by fingerprint in `.gitleaksignore`. iOS attempt 1: 88/89, `testLaunchRendersSharedUIAndNavigates` “does not have a process ID” (KI-023, unchanged test); attempt 2: 89/89, archive ✓. Swift-signed vectors taken from attempt 1 logs and verified by Python |
| 8 iOS streaming bridge | `224bbd9` | CI [49585078677](https://github.com/dlroqa/Aura/actions/runs/49585078677) ✓ · Security [49585078673](https://github.com/dlroqa/Aura/actions/runs/49585078673) ✓ · iOS [49585078699](https://github.com/dlroqa/Aura/actions/runs/49585078699) ✗ | Compile error `AuraConversationPlugin.swift:342`: stored task typed `Task<()?, Never>` |
| 8 fix | `a39cd72` | CI [49588569912](https://github.com/dlroqa/Aura/actions/runs/49588569912) ✓ · Security [49588569687](https://github.com/dlroqa/Aura/actions/runs/49588569687) ✓ · iOS [49588569606](https://github.com/dlroqa/Aura/actions/runs/49588569606) ✗ | Compiled; 97/102: the 5 `ConversationStreamTests` whose stub streams had no `Content-Type` timed out (hypothesis: MIME sniffing holds back the first bytes); the stub with `text/event-stream` passed |
| 8 fix 2 | `05c9710` | CI [49596112110](https://github.com/dlroqa/Aura/actions/runs/49596112110) ✓ · Security [49596112304](https://github.com/dlroqa/Aura/actions/runs/49596112304) ✓ · iOS [49596112326](https://github.com/dlroqa/Aura/actions/runs/49596112326) ✗ | Stub streams carry `text/event-stream`; 99/102: 3 `ConversationStreamTests` timed out ("waiting for interruption", "three tool results", "two answers") — the service was released while its stream was still running |
| 8 fix 3 | `d14fa26` | CI [49604488136](https://github.com/dlroqa/Aura/actions/runs/49604488136) ✓ · Security [49604487927](https://github.com/dlroqa/Aura/actions/runs/49604487927) ✓ · iOS [49604487863](https://github.com/dlroqa/Aura/actions/runs/49604487863) ✓ | Tests retain the service for the stream's lifetime (no assertion changed); iOS 102/102, 0 skipped |
| 9 Shared UI | `01299e4` | CI [49610345330](https://github.com/dlroqa/Aura/actions/runs/49610345330) ✗ · Security [49610345493](https://github.com/dlroqa/Aura/actions/runs/49610345493) ✓ · iOS [49610345392](https://github.com/dlroqa/Aura/actions/runs/49610345392) ✓ | Web job: type-aware ESLint errors in the new tests (`no-unnecessary-type-assertion`, `no-non-null-assertion`, `prefer-promise-reject-errors`, `no-misused-spread`); other jobs ✓ |
| 9 fix | `9b840c9` | CI [49616901518](https://github.com/dlroqa/Aura/actions/runs/49616901518) ✓ · Security [49616901608](https://github.com/dlroqa/Aura/actions/runs/49616901608) ✓ · iOS [49616901665](https://github.com/dlroqa/Aura/actions/runs/49616901665) ✓ | Lint fixed without changing assertions. pytest 272; Vitest 53 (5 files); Playwright 123 passed / 2 skipped; iOS 102/102 (98 XCTest + **4** XCUITest — the A-6 conversation XCUITest did not exist yet); archive ✓ |
| A-6 end-to-end XCUITest | `dd3fe31` | CI [49626870972](https://github.com/dlroqa/Aura/actions/runs/49626870972) ✓ · Security [49626870942](https://github.com/dlroqa/Aura/actions/runs/49626870942) ✓ · iOS [49626871012](https://github.com/dlroqa/Aura/actions/runs/49626871012) ✗ | Written by the previous session, pushed by this one after preflight. `testSyntheticConversationStreamsEndToEnd` **passed** (53.4 s; server log free of token, code, content) and main tests 102/102, archive ✓; but the e2e step and *Verify archive contents* failed on `strings: failed to flush output` (`strings \| grep -q` under pipefail, exit 141, reproduced locally). pytest 273; Playwright 123/2 skipped |
| 10 fix (audit) | `16c761f` | no runs of its own (pushed together with `7f2a1f4`; validated at that head) | `storage_full` produced; SQLITE_FULL connection defect (KI-033); `provider_misconfigured` over HTTP; Playwright error rows and web storage with a test-only native-bridge stand-in; Swift-signed vectors |
| A-6 workflow fix | `7f2a1f4` | CI [49631446861](https://github.com/dlroqa/Aura/actions/runs/49631446861) · Security [49631446894](https://github.com/dlroqa/Aura/actions/runs/49631446894) · iOS [49631446862](https://github.com/dlroqa/Aura/actions/runs/49631446862) | CI ✓ 5/5 (pytest 277; Vitest 53; Playwright 138 passed / 2 skipped — the 15 new runs incl. WebKit and Firefox; Android; container proof, conversation phase 1/2, storage checks ✓) · Security ✓ 3/3 · iOS **attempt 1 ✗**: 98/98 XCTest, 2 of 4 earlier UI tests failed in `app.launch()` with "does not have a process ID" (KI-023, no iOS code change since `dd3fe31`), while the A-6 XCUITest passed (63.5 s) and *Verify archive contents* ✓ (`SimulatorSoftwareKeyFactory` absent, Swift type names visible); **attempt 2 (re-run of the failed job) ✓**: 102/102 (98 XCTest + 4 XCUITest), 0 skipped, A-6 XCUITest passed (63.0 s), `AURA_TLS_REJECTION code=-1202`, archive ✓ and verified; TestFlight skipped |


## Step 10 — acceptance audit and evidence (2026-12-15, continuation session)
**Starting state (VERIFIED FACT):** local `HEAD` `dd3fe31` was **1 commit ahead** of remote `9b840c9`
(the A-6 XCUITest, never pushed); uncommitted docs/vectors and three untracked files from the previous
session. That session's process was still open but could not act ("this session can't continue on your
current sign-in"); no other agent had this working copy as its directory. Nothing was reset, discarded
or rewritten; the previous session's work was reviewed, kept and completed.

**Audit (A-1…A-15 against source and CI logs; matrix: `REQUIREMENTS-TRACEABILITY.md` → *M1A
acceptance audit*).** Findings at `9b840c9`:
- **A-6 missing:** only the four earlier XCUITests existed (confirmed in iOS run 49616901665's log).
  Closed by `dd3fe31` + `7f2a1f4` (XCUITest pairs over HTTPS with a CI-only CA, enrolls with a CLI code
  in the native prompt, streams the fake reply, finds it in History; software keys behind
  `#if targetEnvironment(simulator)`, proven absent from the device archive).
- **A-3 partial:** `storage_full` was defined but never produced; Playwright rendered no error row
  (browser has no history, D-8). Closed by `16c761f`.
- **Defect KI-033** (step 1 storage): after SQLITE_FULL the single connection could no longer commit
  until a restart and the original error was hidden. Fixed in `16c761f`.
- **A-4 partial:** web-storage checks ran only in jsdom (no IndexedDB/Cache Storage, no real engine).
  Closed by the Playwright native-bridge stand-in (`tests/e2e/fakeNative.ts`, test-only, injected by
  Playwright; not in any build).
- All other criteria met by existing tests; device criteria remain (§9.2).

**Production artifacts and test-only code (VERIFIED, source + CI):** no server switch accepts unproven
requests (pytest source check; container `proof_check.py`); the production tool registries (server and
`NativeToolRegistry.production`) are empty and fake tools exist only in test targets; simulator software
keys are compiled only for the simulator and checked absent from the archived device binary.

**ADR-0014 rev. 2.1 (owner review requested, not self-approved):** implementation matches the addendum
(`proofs.py` epochs: 16 random bytes, 5 s rotation, ≤ 10 s validity, in memory, monotonic clock;
`leases.py`: expiry `min(now + 20 s, epoch_issued + 20 s)`, never shortened, 1 s watcher tick,
revocation checked every tick; native renewal every 5 s from the server's `renew_interval`). Both
clocks are `time.monotonic`. Bound for a non-cooperating client after locking: class-key grace
(≈ 10 s, UNVERIFIED) + 20 s + 1 s; a `sensitive` read after locking: grace + 10 s. Swift↔Python vectors
cross-checked in both directions. Physical Secure Enclave, lock and Face ID behaviour: **not claimed**.

**M3 directive:** an untracked `docs/proposals/m3-harukit-architecture.md` is byte-identical to a file
named `Aura-M3-HaruKit-Directive.md` that appeared in this working copy at 04:36 (outside the agent
session), was swept into the unpublished commit `274997f` and removed from it before publishing. It
has **not** been incorporated (no commit, no ROADMAP/ADR change); kept unchanged pending the owner's
confirmation that it is the verbatim directive. No M3 work.

**Step 11:** `DEPLOYMENT-M1A-DEV.md` (PROPOSED, not executed) + `docker-compose.dev.yml` +
`deploy/dev/providers.toml`. Nothing deployed, installed, re-paired or issued.

## Unified M1A/M1B reconciliation and GitHub Actions recovery (2026-12-15, docs only)
**Repository state before this work (VERIFIED FACT, `git fetch` + `gh`):** local `HEAD` = remote
`milestone/m01-conversation` = `68616dd` (0 ahead / 0 behind), clean tree, no local-only commits, no
stash in this (Linux) working copy; the owner's signing diff and `stash@{0}` live in the macOS working
copy and were not touched. Six commits since `d32a6dd` (`388ab06`, `79977da`, `b062215`, `a7e386e`,
`9aa31af`, `68616dd`), all docs + report-only workflow steps (`git diff --name-only d32a6dd..68616dd`
outside `docs/`, `.github/`, README, CHANGELOG: empty) — matches the owner's independent check. The
parallel session's work (`b062215`, `a7e386e`, `9aa31af`) is kept; nothing reverted, reset or
force-pushed. No other Claude session was running on this machine at the start (`ListAgents`).

**GitHub Actions on those commits:** `388ab06` CI/Security/iOS ✓; `79977da` CI ✓, Security ✓, iOS ✗
attempt 1 (KI-030) → ✓ attempt 2; `b062215` all three cancelled by the `a7e386e` push
(cancel-in-progress); `a7e386e` CI ✓, Security ✓, iOS [49484208759](https://github.com/dlroqa/Aura/actions/runs/49484208759)
✗ attempt 1 (KI-031); `68616dd` CI [49488873308](https://github.com/dlroqa/Aura/actions/runs/49488873308) ✓,
Security [49488872598](https://github.com/dlroqa/Aura/actions/runs/49488872598) ✓, iOS
[49488873180](https://github.com/dlroqa/Aura/actions/runs/49488873180) ✓.

**KI-031 investigation (`testSessionsAreTimeBounded`, run 49484208759 attempt 1, preserved):**
- Failure: `XCTAssertEqual failed: ("nil") is not equal to ("Optional(App.EndReason.timeLimit)")`,
  test case 6.424 s (normally ≈ 0.11 s) against a 2 s `waitUntil` budget; 69/70 passed.
- Mechanism (source): the limit is an unstructured `Task` that sleeps 100 ms and then calls
  `stopIfCurrent` on the main actor; the test's wait loop also runs on the main actor and measures
  wall-clock time. If the main thread is blocked for longer than the budget, the loop exits before
  the limit task gets to run — without the product bound being wrong.
- Evidence of main-thread stalls in the **hosted test app** (unit tests run inside `App` with its
  WebView): during the failing test ≈ 5 s of continuous `[UIKBRenderingLog]` keyboard-rendering lines
  from the app's main thread (07:19:16.18 → 07:19:21.13). The **same signature in passing runs**:
  `68616dd` (iOS 49488873180, same workflow) — `testConcurrentStartsCreateOneSession` 8.436 s (normally
  ≈ 0.18 s) with ≈ 6.5 s of the same lines; `cb7bef5` (iOS 49448392259, **before any M1 workflow
  change**) — `testRepeatedStartWhileActiveReusesTheActivity` 5.644 s and
  `testProbeUsesTheSameLifecycleAndRefusesDuplicates` 4.716 s. Those tests have no wall-clock assertion,
  so they pass slowly.
- **Classification:** pre-existing timing-sensitive test design exposed by host-app main-thread stalls
  (ENGINEERING HYPOTHESIS strongly supported by three runs; the cause of the keyboard-rendering bursts in
  the test host is UNVERIFIED). **Not workflow-induced:** the new report-only spike step ran its
  simulator probe at 07:04:26, ≈ 14 min before the tests, and exited; the same workflow passed on
  `68616dd`; the stalls predate the M1 workflow changes (`cb7bef5`). **No evidence of an application
  defect:** session code and tests are unchanged since `87b39c1`; the limit fired in every other run.
- Test, assertion and timeout **unchanged**. Proposed (owner decision KI-031-F, not implemented):
  inject the sleep/clock into `AuraSessionController` so the test advances time deterministically;
  same `.timeLimit` assertion, no wider timeout.
- Controlled re-run (owner-authorised, one): attempt 2 (10:12–10:38Z) ✓ — 70/70 (66 XCTest + 4 XCUITest), `testSessionsAreTimeBounded` 0.122 s, `AURA_TLS_REJECTION code=-1202`, archive ✓, TestFlight skipped. The same stall signature appeared again on **other** tests without a wall-clock budget (`testProbeUsesTheSameLifecycleAndRefusesDuplicates` 7.051 s, `testPendingRecordIsPersistedBeforeTheStop` 5.056 s, both ✓). A passing re-run is **not** a resolution: KI-031 stays OPEN; attempt 1 stays the recorded failure.

**Documentation consolidated:** `milestones/M1.md` is the single authoritative specification (status
vocabulary; M1A/M1B scope tables; placement; security and storage summaries; acceptance A-1…A-15,
D-A1/D-A2, M1-1…M1-10, B-A1…B-A8, D-B1…D-B7; consolidated owner decisions §12; implementation plan
§13; decision trail §15). ADR-0011…0017 revision 2 (revision history in each; earlier text in git).
ADR-0014 rev. 2 closes the reviewed gaps: enrollment race (CLI code, no auto-enrollment of gate
tokens), canonical signing and replay (versioned string incl. origin and body hash; pre-restart
refusal), locked-key protection stays UNVERIFIED until M1-9, fresh presence (server challenge + new
`LAContext`), lease timer independent of events and revocation deleting keys, native confirmations
bound to the server's argument hash, no production bypass (dependency injection + container check).
`proposals/m1-harness-architecture.md` is now the supporting design record.

**Not done (by instruction):** no application code, no dependency change, no live inference or
internet provider, no TestFlight, no infrastructure, tailnet, Hermes or deployment change; the
temporary MacBook Air backend is untouched and keeps running.

## M1A–M1B reconciliation (2026-12-15, docs + report-only CI; stopped at the approval gate)
- Three owner directives received: unified M1A–M1B harness specification, mandatory audit, master
  M0–M8 roadmap. The later two forbid relocating server-side components to the iPhone without an
  evidence-based decision, so the reconciliation keeps the modular monolith and places components
  individually: `proposals/m1-harness-architecture.md` (audited baseline, M0–M8 status, conflicts
  C-1…C-9, placement, M1A/M1B scope and acceptance, owner decisions O-1…O-11). ADR-0015…0017
  drafted (PROPOSED); revision notes on ADR-0011…0014; `M1.md`, `ROADMAP.md`, `ARCHITECTURE.md`,
  README, traceability (AURA-HARN-001…005) updated as PROPOSED only. A first draft placed the harness
  natively on the iPhone; it was withdrawn before commit after the audit directive and is recorded only
  as a non-proposed alternative (§8).
- iOS run 49476327108 on `79977da` waited for (all workflows use `cancel-in-progress`; nothing was
  pushed while it ran): ✗ only `testInvalidCertificateIsRejected` (`-1001` timeout, KI-030; code
  identical to green `388ab06`); spike declarations `bytes(for:delegate:)` and Secure Enclave
  `accessControl:` initialisers now VERIFIED (`REFERENCE-VERIFICATION.md`).
- Re-run attempt 2 (06:31Z, account `dlroqa`; the parallel session's commit `a7e386e` says it re-ran
  the job; this session held its push so the re-run was not cancelled): ✓
  66/66 XCTest incl. `testInvalidCertificateIsRejected` (`code=-1202`), 4/4 XCUITest, archive build
  39.2. KI-030 stays OPEN (a passing re-run is not a resolution).
- Added a report-only iOS step for the simulator SQLite runtime and storage declarations.
- Owner response 2026-12-15: modular monolith agreed in principle; **tool calling approved as an M1B
  feature requirement** (scope only); complete storage design requested → proposal §9 (Option C:
  server-authoritative warm tier, read-only class-A iPhone cache, phone-bridged CloudKit cold tier,
  deletion propagation, backup/migration/rollback). CloudKit zone-deletion and error declarations added
  to the report-only spike.
- Parallel session: `a7e386e` ("M1 entry security gate acceptance" session) was pushed 8 s after
  `b062215` with overlapping KI-030 and spike records; duplicates consolidated in the next commit.
  Its finding is kept: the Secure Enclave initialiser's default accessibility is `AfterFirstUnlock`, so
  ADR-0014 requires an explicit `WhenUnlockedThisDeviceOnly` access control.
- `a7e386e` runs: CI ✓, Security ✓, iOS ✗ only `testSessionsAreTimeBounded` (KI-031, intermittent,
  no code change). Harness spike: simulator SQLite **3.54.0**, default `secure_delete` = FAST (must be
  set ON explicitly), FTS5 enabled; CloudKit zone deletion and quota/zone errors declared;
  `encryptedValues` not captured (pattern split).
- Next: owner decisions; until then no code governed by ADR-0011…0017.

## Gate merge and M1 planning start (2026-12-15)
- Acceptance recorded in `6e0ca71`. PR [#2](https://github.com/dlroqa/Aura/pull/2) checks on the
  merge candidate: CI [49466368032](https://github.com/dlroqa/Aura/actions/runs/49466368032) ✓
  (Vitest 31, Playwright 113 passed / 2 skipped, pytest 73, Android G-6 both APKs, container),
  Security [49466368028](https://github.com/dlroqa/Aura/actions/runs/49466368028) ✓ 3/3, iOS
  [49466368033](https://github.com/dlroqa/Aura/actions/runs/49466368033) ✓ (66 XCTest + 4 XCUITest,
  0 failures, `AURA_TLS_REJECTION code=-1202`, archive + ATS check ✓; TestFlight skipped). Logs
  inspected.
- Merged with a merge commit: **`d32a6dd7cda175f82a980b0fced77834a6c2725f`** (tree identical to
  `6e0ca71`). `v0.0.1` unchanged (object `e596a72` → `827677b`); `827677b` and the gate history are
  ancestors of `main`; nothing rewritten; gate branch not deleted.
- Post-merge on `main` (`d32a6dd`): CI [49469358641](https://github.com/dlroqa/Aura/actions/runs/49469358641),
  Security [49469358842](https://github.com/dlroqa/Aura/actions/runs/49469358842), iOS
  [49469358638](https://github.com/dlroqa/Aura/actions/runs/49469358638) all ✓, same counts.
- `milestone/m01-conversation` created from `d32a6dd`. ADR-0011…0014 drafted (PROPOSED). Spike: docs
  and installed-source findings in `REFERENCE-VERIFICATION.md`; report-only CI steps added (iOS SDK
  declarations, container SQLite/TLS, candidate `cryptography` audit). No application code changed.
- Spike CI on `388ab06` (CI 49473104227, Security 49473104079, iOS 49473104020; all ✓, logs
  inspected). **Finding:** the container links **SQLite 3.40.1**, older than the 3.51.3 WAL-reset
  fix, so ADR-0013 now uses the rollback journal instead of WAL. `cryptography==51.0.1`: no known
  vulnerabilities. Container CA bundle present (OpenSSL 3.0.22). iOS SDK declarations for
  `AsyncBytes`, Secure Enclave, access-control flags and protected-data notifications verified.
  `bytes(for:delegate:)` and the Secure Enclave `accessControl:` initialiser were missed by the
  report's pattern (fixed); they stay UNVERIFIED until the next iOS run is inspected. Details:
  `REFERENCE-VERIFICATION.md` → *M1 verification spike*.
- `79977da`: both missing declarations captured (iOS 49476327108). Secure Enclave keys default to
  `AfterFirstUnlock` accessibility, so ADR-0014 now requires an explicit `WhenUnlockedThisDeviceOnly`.
  Attempt 1 of that iOS run failed only `testInvalidCertificateIsRejected` with a `-1001` timeout
  (no trust bypass); the agent re-ran the failed job and attempt 2 passed 70/70 with `code=-1202`.
  Recorded as KI-030.

## Owner acceptance of the M1 entry security gate (2026-12-14)
The owner **formally accepted G-1…G-9** on the basis of the automated validation, P-1…P-7 and
E-1…E-3, with these conditions: G-5 for the temporary diagnostic deployment only; different-version
Keychain upgrade persistence verified on the first M1 install over the paired gate build (M1-8);
KI-028 fixed before the deployment script is relied on for permanent hosting; all known issues,
evidence limitations and deferrals preserved. The owner reported an independent verification
(ChatGPT) of `9533674`, its three workflows and the docs-only changes after `cb7bef5`; the agent
re-checked the last point (`git diff 359f55b 9533674` outside `docs/` and `*.md`: empty). Full
record: `milestones/M0.1.md` → *Owner acceptance of the M1 entry security gate*. README Settings
screenshots replaced from CI run 49448392388 (`screenshots-cb7bef5…`, WebKit mobile; only the two
Settings images differed, by the intentional *Security & pairing* card; the other four were
byte-identical and are kept).

Authorised next, in order: PR `milestone/m01-security-gate` → `main`, merged (merge commit, no
rewrite) only after CI, Security and iOS pass on the PR merge ref; post-merge runs on `main`
verified; `milestone/m01-conversation` from the merged `main`; verification spike; ADR-0011…0014
drafts for owner approval. Still not authorised: code governed by unapproved ADRs, real
conversational data, TestFlight, new servers, tailnet changes, teardown of the temporary host.

## Evidence reconciliation E-1…E-3 and final gate status (2026-12-14, docs only)
The three evidence gaps of the final report below are **closed by owner-reported evidence**. No
physical test was repeated by the agent, and no application code, dependency, signing configuration,
Hermes infrastructure or Tailscale service was changed. The temporary backend stays deployed. Full
record: `DEVICE-TESTING-IOS.md` → *2026-12-14 — supplementary evidence E-1…E-3*.

| Gap | Owner result | Recorded as |
| --- | --- | --- |
| **E-1** (G-1 "survives relaunch/update") | **PASSED.** Preflight: Mac on local commit `cb7bef5`, only `project.pbxproj` locally modified (signing), original `stash@{0}` preserved, Aura container running and healthy, backend bound to `127.0.0.1:8000`; iPhone with Tailscale connected, pairing form showing, voice activation while locked OFF. A fresh diagnostic token was issued, Aura was paired, and the **same validated build** was re-installed from Xcode without deleting the app. Aura **remained paired** afterwards | **Owner-confirmed same-build install-over credential persistence.** It is **not** a different-version upgrade test. No *Check connection* result or other connection check was reported after the re-install, so none is claimed |
| **E-2** (G-9 certificate evidence) | **RESOLVED** with previously established evidence: issuer **Let's Encrypt YE1**; expiry **2027-03-03 04:17:37 GMT**; normal HTTPS certificate validation succeeded; HTTPS `/api/health` 200; native authenticated pairing succeeded (P-1) | Owner-reported. The hostname is deliberately not recorded, so the agent did not re-check the certificate. Renewal before the expiry date was not observed (relevant only if the temporary host is kept until then) |
| **E-3** (G-5, KI-027 admin console) | **PASSED.** No outstanding user invitations; no users other than the owner, including users without devices; one human owner; device approval required; no pending device approvals; the Mac is not shared with external users | Owner-reported admin-console check. **KI-027 is preserved:** the temporary tailnet configuration still has **no device-specific network isolation**. E-3 removes only the "admin-console confirmation pending" part |

**Final status (agent reconciliation of all recorded evidence; owner acceptance outstanding).**

| Gate | Evidence | Status |
| --- | --- | --- |
| G-1 Keychain token storage | `KeychainCredentialStoreTests` 3/3 (CI); P-1, P-2 relaunch, P-3 lock; E-1 same-build install-over | **Met.** Limitation: persistence across a different-version upgrade with a stored credential not yet observed |
| G-2 No WebView credential storage | Playwright ×5 browsers, Vitest, XCTest (CI) | **Met** |
| G-3 Pairing + revocation | XCTest, Playwright (CI); P-1, P-4 | **Met** |
| G-4 HTTPS-only, certificate validation, no ATS exception | XCTest incl. self-signed rejection (ran, `code=-1202`), source + archive ATS checks (CI); P-5 | **Met** |
| G-5 No unauthorised public exposure | `check-deployment.sh` exit 0 + manual LAN isolation (KI-028) + P-7; E-3 | **Met for the temporary diagnostic host**, with KI-027 (no device-specific isolation) and KI-028 |
| G-6 Android cleartext restriction | APK check on debug + release (CI) | **Met** |
| G-7 Lock-screen policy | ADR-0010 approved 2026-12-14; pytest + XCTest (CI); P-6 | **Met** |
| G-8 Missing/invalid/revoked tokens rejected | pytest, routes enumerated, WebSocket refusal (CI); P-4 | **Met** |
| G-9 Deployed secure connection verified | P-1 (backend 0.0.1, 567 ms); script HTTPS with normal verification; E-2 certificate issuer + expiry | **Met** |

P-1 PASS · P-2 PASS · P-3 PASS · P-4 PASS · P-5 PASS · P-6 PASS · P-7 PASS (owner-reported,
`cb7bef5`, iPhone 15 Pro Max, iOS 26.6.2). Automated evidence on the device-tested code: CI
[49448392388](https://github.com/dlroqa/Aura/actions/runs/49448392388), Security
[49448392359](https://github.com/dlroqa/Aura/actions/runs/49448392359), iOS
[49448392259](https://github.com/dlroqa/Aura/actions/runs/49448392259), all ✓. Runs on this
documentation-only commit are reported to the owner with stable links; no follow-up documentation
commit is made just to record them (`AGENTS.md`).

Carried forward unchanged: KI-027, KI-028, KI-026, KI-023, KI-025, KI-029, KI-003, KI-020 and Android
device testing (deferred), KI-022 / KI-024 (M2), TestFlight (deferred, not authorised), Android
Keystore (not in scope). Owner observations still recorded without exact on-screen texts (P-4, P-5,
P-6 OFF). The local signing diff and `stash@{0}` on the Mac stay uncommitted and untouched.

**Final recommendation (agent).** The evidence supports **formal owner acceptance of the M1 entry
security gate G-1…G-9**, on code `359f55b` (= `cb7bef5`), with these recorded conditions:
1. G-5 is accepted **for the temporary MacBook Air host only, as a diagnostic host**. Because of
   KI-027, real conversational data should not be sent to it; real data needs either a permanent
   host with device-specific access control (`proposals/backend-hosting.md`, PROPOSED) or an
   explicit owner decision that accepts KI-027 for that data.
2. G-1's different-version upgrade persistence is observed at the next build installed while paired
   (for example the first M1 build). It is a carried limitation, not a gate failure.
3. KI-028 is fixed before `check-deployment.sh` is used for a permanent host.

Gate acceptance would **not** authorise merging the gate branch, starting M1, sending real
conversational data, TestFlight, or tearing down the temporary backend. Each needs its own explicit
owner decision. Proposals prepared for that decision (not started): `milestones/M1.md` (PROPOSED M1
implementation specification) and `proposals/backend-hosting.md` (PROPOSED hosting and transition
away from the MacBook Air).

## Final security gate acceptance report (2026-12-14, docs only)
Gate: **M1 entry security gate G-1…G-9** (defined in `milestones/M0.1.md`). Status: **automated
validation complete, owner device checks P-1…P-7 PASS (owner-reported). Not accepted.** Only the
owner can accept the gate; merging, M1 work, real conversational data and TestFlight each need
separate explicit authorisation.

**Commits (VERIFIED FACT).** Tested head `cb7bef5057eee7bd19c0678e2f1a1223153211b6` (local =
`origin/milestone/m01-security-gate`, clean tree). No file outside `docs/` and `*.md` differs between
`359f55b` (first fully green gate run), `80b5c2c` (deployed server) and `cb7bef5` (installed app), so
the automated evidence, the deployed server and the device build are the same code.

**GitHub Actions on `cb7bef5`** (MEASURED RESULT; `gh run view`, logs inspected by the agent):
- CI [49448392388](https://github.com/dlroqa/Aura/actions/runs/49448392388) ✓ 5/5 jobs: Vitest 31 passed; Playwright 113 passed / 2 skipped
  (skips are pre-existing and not counted as passes); pytest 73 passed; Android debug + release
  "no cleartext or mixed-content allowance" (G-6); container ✓.
- Security [49448392359](https://github.com/dlroqa/Aura/actions/runs/49448392359) ✓ 3/3 jobs (dependency audit, actionlint + shellcheck, gitleaks full
  history).
- iOS [49448392259](https://github.com/dlroqa/Aura/actions/runs/49448392259) ✓: 66 XCTest + 4 XCUITest, 0 failures;
  `testInvalidCertificateIsRejected` ran (`AURA_TLS_REJECTION code=-1202`); `ARCHIVE SUCCEEDED`
  (CFBundleVersion 32.1); *Verify archive contents* ✓ incl. the archive ATS check; TestFlight job
  skipped (not authorised).

**Owner device evidence** (owner-reported, iPhone 15 Pro Max, iOS 26.6.2, signed Xcode build of
`cb7bef5`): P-1…P-7 PASS. Full record, including what was *not* reported:
`DEVICE-TESTING-IOS.md` → *2026-12-14 — M1 entry security gate P-1…P-7*.

| Gate | Requirement (evidence required by `M0.1.md`) | Automated (Actions) | Device / owner | Verdict |
| --- | --- | --- | --- | --- |
| G-1 | Keychain token storage; unit tests; device: survives relaunch/update | `KeychainCredentialStoreTests` 3/3 (this-device-only, not synchronisable) ✓ | P-1, P-2 (relaunch), P-3 (lock) PASS | **Met**, with gap E-1 (update) |
| G-2 | No credential in WebView storage | Playwright pairing ×5 browsers, Vitest, XCTest bridge/cookie ✓ | — (not required) | **Met** |
| G-3 | Pairing + revocation; flow on the iPhone | XCTest pairing/origin/revocation; Playwright revoke/unpair ✓ | P-1, P-4 PASS | **Met** |
| G-4 | HTTPS-only, cert validation, no ATS exception; `Info.plist` check in CI | origin/redirect tests, self-signed rejection (ran), source + archive ATS ✓ | P-5 PASS | **Met** |
| G-5 | No unauthorised public exposure; config review + external reachability | not runnable in CI | `check-deployment.sh` exit 0 + manual LAN checks (KI-028) + P-7 PASS | **Met for the temporary host**, with KI-027 and gap E-3 |
| G-6 | Android cleartext restriction; config + CI check | APK check on debug + release ✓ | — | **Met** |
| G-7 | Lock-screen policy approved; tests | pytest access policy + XCTest policy ✓ | ADR-0010 approved 2026-12-14; P-6 PASS | **Met** |
| G-8 | Missing/invalid/revoked tokens rejected in CI | pytest, all routes enumerated, WebSocket refusal ✓ | P-4 (revoked on device) PASS | **Met** |
| G-9 | iPhone → deployed HTTPS, with certificate and endpoint evidence (no secrets) | n/a | P-1 PASS (backend 0.0.1, 567 ms); script: HTTPS with normal verification | **Met**, with gap E-2 (certificate details) |

Evidence gaps (none is a failed check; the owner decides whether each is acceptable). **Closed
2026-12-14 by owner-reported evidence: see *Evidence reconciliation E-1…E-3* above.** Kept as written:
- **E-1 (G-1).** The criterion says "survives relaunch/update". Relaunch (P-2) and lock (P-3) were
  observed; an app **update while paired** was not (the gate build was installed over `87b39c1`,
  which stored no credential). Option: re-install the same build from Xcode while paired and check
  *Check connection* (about 2 minutes), or accept and defer to the next build installed while paired.
- **E-2 (G-9).** Certificate validity is shown only indirectly: the app uses system trust (an
  invalid certificate is rejected, CI-instrumented) and pairing succeeded; the script verified HTTPS
  normally. Issuer and validity dates were not recorded. Option: record them from the Mac without
  the hostname (for example `openssl x509 -noout -issuer -dates`).
- **E-3 (G-5, KI-027).** Admin-console confirmation is still pending: users without devices,
  pending invites, and whether the Mac is shared outside the tailnet. It becomes moot once the
  temporary deployment is torn down; it is mandatory for any permanent host.
- Owner observations recorded without exact on-screen texts (P-4, P-5, P-6 OFF). Nothing was added.

Limitations and deferred issues carried forward unchanged: KI-027 (temporary host, no
device-specific restriction; the MacBook Air is **not** an approved production server), KI-028
(check script silent LAN skip; fix before any reuse), KI-026 (reserved `Authorization` header —
P-1 is its device evidence; client-asserted access context; browser pairing in memory), KI-023 (CI
UI-launch flake, open), KI-025 (diagnostics to remove/restrict before external distribution), KI-029
(Xcode warnings, reviewed, no code change), KI-003 (dev-only advisories; reviewed exceptions kept;
`@capacitor/cli` upgrade tracked separately), KI-020 and Android device testing (deferred), KI-022 /
KI-024 (M2), TestFlight (deferred, not authorised). Android Keystore storage (G-1 "when Android is in
scope") is not in scope.

Xcode warnings (KI-029, reviewed against source): the two `defaultMaxDuration` warnings concern an
immutable Sendable constant read from a default argument, so they carry no data-race risk; the plugin
warning concerns a block already delivered on the main queue; `registrationList` is Capacitor's own
code; "recommended settings" would rewrite `project.pbxproj`. All are Swift 6 language-mode
migration items, not gate defects. No application code was changed, so the validated evidence stands.

**Recommendation (agent).** The gate evidence supports owner acceptance of G-1…G-9 **for the
diagnostic-only temporary deployment**, provided the owner either closes E-1/E-2 or accepts them as
recorded gaps. E-3 does not block acceptance if the temporary deployment is torn down (or kept
diagnostic-only) before any real conversational data; a permanent host needs its own access-control
design and a fixed check script (KI-027, KI-028). Acceptance of the gate would **not** authorise
merging, M1 conversation work, real conversational data or TestFlight. Teardown of the temporary
deployment is proposed to the owner separately and has **not** been performed.


## Latest: deployment network verification (2026-12-14, docs only)
Owner-reported on the MacBook Air (temporary host) + iPhone 15 Pro Max, deployment of `80b5c2c`:
`check-deployment.sh` exit 0 (loopback-only listener, Serve 443, port 8735 preserved, no Funnel,
verified HTTPS, `/api/session` 401). The script's LAN check skipped silently (KI-028); the owner's
manual checks replace it: loopback 200, LAN IPv4 and IPv6 link-local refused (curl exit 7), iPhone
Wi-Fi LAN test without Tailscale could not connect. Cellular: Tailscale off → not found (**P-7
expected result**); Tailscale on → `/api/health` JSON as expected. Full record:
`DEVICE-TESTING-IOS.md` → *2026-12-14 — deployment network verification*. **Not** native-app
evidence: P-1…P-6 not run. Next: owner restores only the Xcode signing Team on the Mac's checkout
(without applying `stash@{0}`), installs the gate build, then P-1…P-6.

## Latest: temporary test deployment decision (2026-12-14, docs only)
Owner decision: for gate testing, keep the existing tailnet policy (no new grants or tags, machine
name and existing Serve handlers such as port 8735 unchanged). The MacBook Air is a **temporary
development and device-acceptance host, not the permanent production server**. Conditions: diagnostic
data only; all gate requirements kept; no change to the milestone acceptance criteria or ADRs.

G-5 requirement check (VERIFIED FACT, `milestones/M0.1.md`, approved text): "No unauthorised public
exposure of the inference server"; evidence: "Deployment config review; external reachability
check". ADR-0007 recommends Serve "to the owner's own devices" and sets no per-device rule. The
"owner-only grant" wording in `SECURITY.md` and this file was agent-written and went beyond that text.
It is corrected, not relaxed: G-5 is still loopback bind + Serve, no Funnel, no LAN reachability and
P-7. The missing device-specific restriction is recorded as KI-027.

Membership and sharing check (read-only, netmap seen from another node in the same tailnet,
`tailscale status --json`; VERIFIED FACT): 1 human user; all 11 untagged peers belong to that user,
including the MacBook Air (untagged); 1 tagged device (unrelated infrastructure); 0 shared-in nodes.
Two device names under the account contain other people's first names. If others use those
devices, they can reach the endpoint (they still need a device token for every route except
`/api/health`). **Not provable from a netmap (owner check in the admin console pending):** users
without devices, pending invites, and whether the MacBook Air is shared to anyone outside the tailnet.

Docs corrected: `SECURITY.md`, `DEPLOYMENT.md` (temporary-deployment note, §4 teardown that removes
only Aura's Serve handler and keeps volumes), `KNOWN-ISSUES.md` (KI-027), this file. Not touched, by
owner scope: milestone criteria, ADRs, CHANGELOG, PROJECT-STATE, traceability.

## iOS workflow recovery (2026-12-14)
Recovery check (VERIFIED FACT): local `milestone/m01-security-gate` = `origin` = `450391b`, clean
tree, no other worktrees; `main` = `827677b`, tag `v0.0.1` unchanged. Nothing was found that the
repository did not already record.

**Correction:** the 2026-12-10 readiness report said "AUTOMATED VALIDATION complete on `30c0e4c`".
That was wrong. **No iOS run on the gate branch has passed, and the archive ATS check (G-4) has never
run there.** The status is now *automated validation incomplete*.

iOS failures on the gate branch, classified from logs and the `ios-test-results-450391b…` artifact:
- iOS [48554146871](https://github.com/dlroqa/Aura/actions/runs/48554146871) (`450391b`, docs only, code = `30c0e4c`): MEASURED RESULT
  unit tests 66/66 ✓ (incl. `testInvalidCertificateIsRejected`, `AURA_TLS_REJECTION` logged). UI
  tests 3/4 ✓; `testLaunchRendersSharedUIAndNavigates` failed at `AuraUITests.swift:28`, inside
  `app.launch()`: no automation session for 247 s, then "Application 'io.github.dlroqa.aura' does not
  have a process ID". This is the KI-023 signature (same message as runs 48328334550 and
  48398465370). It is not an assertion failure: the test never reached its first check. The same test
  passed on identical code in run 48550094100.
- iOS 48550094100 (`30c0e4c`): tests 70/70 ✓. The *Launch screenshots* step wrote the light
  screenshot, then `simctl ui appearance dark` failed with `SimError 405` "Unable to lookup in
  current state: Shutdown". That step is unchanged from `main` and passed in all 11 other runs that
  reached it (`gh run list --workflow iOS`, 26 runs checked).
- Structural cause (VERIFIED FACT, `ios.yml` before the fix): the unsigned archive and *Verify archive
  contents* (incl. the archive ATS check) had the default `success()` condition. Any simulator
  failure therefore skipped them, although the generic-iOS Release archive does not use the
  simulator.

Correction (iOS workflow recovery commit, `ios.yml` only, no app or test code changed):
- The archive step runs if `!cancelled()` and Capacitor sync succeeded. Archive verification runs if
  the archive succeeded. Screenshots run if the app was installed. Simulator packaging (and its
  artifact upload) runs if the simulator build succeeded. **A failed step still fails the job**, so
  test failures stay visible and the job stays red.
- The screenshot step now checks the simulator's state before each mode. If it is not `Booted`, the
  step emits a `::warning::` and boots it with `simctl bootstatus -b`. Both screenshots are still
  required.
- No retries were added, no tests were skipped and no assertions were changed. KI-023 stays **open**.
- Preflight: actionlint 1.7.12 (checksum-verified, same pin as the Security workflow) ✓ on all
  workflows. shellcheck runs in the Security workflow.

Result on `359f55b` (MEASURED RESULT, logs and artifacts inspected):
- iOS [49292282558](https://github.com/dlroqa/Aura/actions/runs/49292282558) ✓, every step. Tests **70/70, 0 failed, 0 skipped** (xcresult
  summary): 66 XCTest incl. `testInvalidCertificateIsRejected` (`AURA_TLS_REJECTION code=-1202`),
  4 XCUITest. App Intents metadata ✓. Launch screenshots light + dark ✓. `ARCHIVE SUCCEEDED`
  (Release, generic iOS, arm64, CFBundleVersion 27.1). *Verify archive contents* ✓, incl. **no
  `NSAppTransportSecurity`** in the archived app or Live Activity `Info.plist`. The agent also
  checked the two plists in the `ios-test-results-359f55b…` artifact (`archive-info/`): 0 matches,
  no `NSAllowsArbitraryLoads` / `NSExceptionDomains`. Simulator app packaged. TestFlight skipped.
- CI [49292282605](https://github.com/dlroqa/Aura/actions/runs/49292282605) ✓ 5/5 (Vitest 31; Playwright 113 passed / 2 skipped; pytest 73; Android G-6 on debug +
  release APKs; container). Security [49292282356](https://github.com/dlroqa/Aura/actions/runs/49292282356) ✓ 3/3.
- KNOWN LIMITATION: KI-023 did not occur in this run, and the simulator stayed booted (no
  `::warning::`). So the new run-after-failure conditions and the re-boot branch are verified only by
  actionlint and review, not yet by a run that took them. The pre-existing build warning
  "Metadata extraction skipped, no AppIntents.framework dependency found" also appears in the
  450391b build; the app's own metadata check passed.
- The pre-existing `.github/workflows/ios.yml` IDE warning on `environment: testflight` reflects
  that the environment was never created (TestFlight deferred). It is not an error in Actions.

**G-4 automated evidence is now complete.** P-5 (device) remains.


## Latest: foundation release and M1 entry security gate (2026-12-10)

### Foundation release (done, owner-authorised)
- PR [#1](https://github.com/dlroqa/Aura/pull/1) `milestone/m00-foundation` → `main`: 18 checks ✓,
  2 skipping (TestFlight jobs, not authorised). iOS push 48542679479 and PR 48542687391 ✓ (41 XCTest
  + 3 XCUITest, 0 failures, log-inspected). Merged with a merge commit:
  `827677ba2ef85517bc969c432c73a94773497063` (parents `6265e69`, `630a697`; tree = `630a697`).
  `git diff 87b39c1 827677b` outside `docs/`, `README.md`, `AGENTS.md`, `CLAUDE.md`, `CHANGELOG.md`
  is **empty**: the merged application code equals the accepted release candidate.
- Annotated tag `v0.0.1`: object `e596a7278eafe95660c527039bd1f089606dcc24` → `827677b`, pushed.
  Diagnostic foundation only; no App Store, TestFlight or public distribution.
- `main` has no branch protection or rulesets (`protected: false`), so GitHub enforces no required
  checks; all PR workflows were treated as required and were green before merging.
- **Repository description and topics: BLOCKED for the agent** (`gh repo edit` → HTTP 403
  "Resource not accessible by integration"). Owner, manually: github.com/dlroqa/Aura → gear icon next
  to *About* → Description: "A lightweight, voice-first personal AI companion with natural
  conversation, persistent memory, configurable inference, and private connectivity. iOS-first." →
  Topics: `conversational-ai voice-assistant personal-ai ios swift react fastapi local-ai ai-memory
  full-duplex privacy-first capacitor` → *Save changes*. Visibility and licence were not changed.
  Note: `full-duplex` describes the goal (Haru, M3+); the current pipeline is not full-duplex.

### G-1…G-9 acceptance readiness report (gate branch `milestone/m01-security-gate`)
Status (corrected 2026-12-14): automated validation was **not** complete on `30c0e4c`. It **is complete on `359f55b`** (*iOS workflow recovery* above). **Superseded 2026-12-14 by *Final security gate acceptance report* (P-1…P-7 PASS on `cb7bef5`). Not accepted.** The table below is kept as written before the device checks.
Evidence types: **A** = automated in GitHub Actions (simulator/browser/server, mocked network where
stated); **I** = instrumented (CI test against a real local TLS server, APK binary inspection);
**O** = owner-confirmed on the Mac/iPhone (not yet run).

| Gate | Control (implementation) | A / I evidence (runs below) | O: owner | Ready? |
| --- | --- | --- | --- | --- |
| G-1 | Keychain, `AfterFirstUnlockThisDeviceOnly`, not synchronisable (`KeychainCredentialStore`) | A: `KeychainCredentialStoreTests` round trip + accessibility attribute + non-sync (real Security framework, simulator) | P-1, P-2, P-3 | pending P-1…P-3 |
| G-2 | Token never in WebView storage; native-only after pairing; browser memory-only | A: Playwright `pairing.spec.ts` ×5 browsers (localStorage, sessionStorage, IndexedDB, Cache Storage, cookies, console, DOM; real FastAPI + real tokens); Vitest `pairing.test.ts` (7); XCTest bridge-JSON-has-no-token, no cookies | — | automated ✓ |
| G-3 | Pair verifies `/api/session`; origin binding; re-pair; 401 → credential deleted; local unpair ≠ revoke | A: XCTest (stub `URLProtocol`) pairing/origin/revocation/503-not-revoked/unpair; Playwright revoke + unpair against the real server | P-1, P-4 | pending P-1, P-4 |
| G-4 | HTTPS-only origin; no ATS exception; system trust; redirects refused | A: XCTest origin/path/redirect (no request reaches the redirect target); source + archive ATS checks. I: `testInvalidCertificateIsRejected` against a self-signed TLS server in the iOS job (ran, not skipped: `AURA_TLS_REJECTION code=-1202`); archive ATS check ✓ on `359f55b` (iOS 49292282558) | P-5 | pending P-5 |
| G-5 | No unauthorised public exposure: loopback bind; Tailscale Serve (not Funnel). Temporary test deployment keeps the existing tailnet policy, so access inside the tailnet is **not** device-restricted (KI-027) | Docs + `scripts/check-deployment.sh` (not runnable in CI) | Mac script output + P-7: **recorded 2026-12-14** (owner-reported; manual LAN checks replace the silently skipped script check, KI-028) | owner evidence ✓; acceptance pending |
| G-6 | No cleartext / mixed content on Android, any build type | I: `check-apk-cleartext.sh` on debug **and** release APKs: "no cleartext or mixed-content allowance" (CI 48550094094); negative test on the M0 APK detected both allowances | — | automated ✓ |
| G-7 | ADR-0010; access classes; locked activation off by default; stop always allowed; unknown → locked | A: pytest `test_access_policy.py` (sensitive/admin 403 for missing/locked/unknown/malformed contexts); XCTest policy table (locked start denied unless enabled; stop always allowed), activation defaults off, sensitive request while locked never sent. The lock-screen intent calls this policy first (code; the intent itself is exercised only by P-6) | P-6; **ADR-0010 approval** | pending P-6 + approval |
| G-8 | Explicit public allow-list (`/api/health`); start-up fails on unclassified routes; WebSocket on `/api` refused (1008) | A: pytest routes enumerated from the app: missing/malformed/invalid/revoked → 401; unclassified HTTP and WebSocket routes fail start-up; CORS preflight | — | automated ✓ |
| G-9 | Real iPhone ↔ deployed HTTPS endpoint | none possible in CI | P-1 (+ P-4, P-7) | **owner only** |

Runs on `30c0e4c`: CI [48550094094](https://github.com/dlroqa/Aura/actions/runs/48550094094) ✓ 5/5
(Vitest 31, Playwright 113 passed / 2 skipped, pytest 73, Android incl. G-6, container); Security
[48550094166](https://github.com/dlroqa/Aura/actions/runs/48550094166) ✓ 3/3; iOS
[48550094100](https://github.com/dlroqa/Aura/actions/runs/48550094100) ✗ **overall** — Swift build ✓; tests ✓ **70/70, 0 failures**: 66 XCTest (incl. 21 `SecurityGateTests`, 3 `KeychainCredentialStoreTests`, `testInvalidCertificateIsRejected` **ran and passed** against the CI self-signed TLS server: `AURA_TLS_REJECTION code=-1202`) + 4 XCUITest (incl. `testPairingCardRejectsInsecureServerAddress`). Then the *Launch screenshots* step failed: the simulator was `Shutdown` before the dark-mode switch (`SimError 405`, exit 149) after the light screenshot was written; so the unsigned archive and **archive ATS check did not run**. Classified as a simulator/runner failure (ENGINEERING HYPOTHESIS: all tests had passed; an app process cannot shut the simulator down). Not re-runnable by the agent token; the archive check must pass on the next iOS run (docs commit on identical code) before G-4 is complete

Earlier failures on `2a69cb8`, classified from logs: iOS 48548577309 Swift compile error in the new
`AuraSecurity.swift` (fixed `30c0e4c`); CI 48548577373 e2e: 6 Settings visual diffs from the
intentional new card, inspected; baselines replaced from that run's CI images (`de04850`). No
assertion was weakened and no test was skipped.

Rendered pairing UI (CI, no credentials visible): browser `pairing-paired.png`,
`pairing-rejected-dark.png` in artifact `screenshots-30c0e4c…` (5 browser projects; the paired view
shows only a throwaway CI device id); iOS simulator `ios-pairing`, `ios-pairing-insecure-rejected` in
`ios-screenshots-30c0e4c…`. Accessibility: axe on the pairing card (Playwright, 5 projects) ✓; labelled
inputs, status/message regions with test ids; XCUITest finds the card, toggle and error text through
the accessibility tree.

Review notes (requested): **CORS** allows only `Authorization` and `Aura-Access-Context` headers and
configured origins; the native client does not depend on CORS. **WebSocket**: no WebSocket routes;
any `/api` WebSocket is refused before routing; a future one must be classified and authenticated
from the `Authorization` handshake header (no query tokens; `SECURITY.md` → *Future transports*).
**Streaming HTTP**: the native client buffers today; streaming (M1) must reuse `SecureServerClient`
(same origin binding, redirect refusal, header injection) via a native streaming bridge, not the
WebView. **Origin validation**: native requests go only to the bound origin and fixed `/api/` paths.
**Inference credentials**: server-side only, never sent to clients (M1 provider adapters).
**Diagnostics (KI-025)**: unchanged; still to be removed or restricted to development builds before
any external distribution (owner decision). Known limitations: KI-026 (`Authorization` is an
Apple-reserved header; P-1 is the evidence that it is sent), simulator ≠ iPhone, Funnel default
state documented inconsistently by Tailscale (the check script verifies it is off).

**Stop.** The agent does not mark the gate accepted, does not merge the gate branch, does not begin
M1 conversation work and sends no real conversational data. Owner next steps: `PROJECT-STATE.md` →
*Immediate next action*.

## Latest: owner acceptance of M0 + M0.1 (2026-12-10, docs only)
- The owner formally accepted M0 + M0.1 as the completed **diagnostic foundation**: release
  candidate `87b39c1`, independently verified docs head `eb40948`. Not production readiness,
  conversation or completed security. Full record and the owner-reported independent CI
  verification (iOS 48475384316, CI 48475384339, Security 48475384407, all ✓ on `eb40948`):
  `milestones/M0.1.md` → *Owner acceptance*. Per owner instruction, no extra commit records the CI
  of this acceptance commit; its PR checks are recorded on the gate branch.
- All deferrals and open known issues are preserved unchanged.
- Authorised next, in order: PR → `main` (merge commit after review + green checks; verify merged
  application code = `87b39c1`) → annotated tag `v0.0.1` → `milestone/m01-security-gate` from the
  updated `main` → ADR-0010 → G-1…G-9. Stop at the readiness report; no merge of the gate branch,
  no M1 conversation work and no real conversational data before owner acceptance of the gate.
- Repository facts checked: `main` is unprotected and has no rulesets (API: `protected: false`,
  `rules/branches/main` = `[]`), so GitHub enforces no required checks. The agent treats all PR
  workflows (CI, Security, iOS) as required anyway. Merge commits are allowed.

## Latest: U-series owner validation on `87b39c1` (2026-12-10, docs only)
The owner authorised recording these results and committing and pushing the documentation. The
owner did **not** authorise M0.1 acceptance, a merge to `main`, the `v0.0.1` tag or starting M1.
- iPhone 15 Pro Max, iOS 26.6.2, `87b39c1`, Xcode physical-device build. U-1, U-2, U-3a, U-3b
  PASSED: owner-confirmed observations, no screenshots. U-3b covers the real update
  `705d875` → `87b39c1`. U-4 PASSED, instrumented: both probe reports are verbatim in
  DEVICE-TESTING-IOS. RMS went from −69.0 to −21.4 dBFS (+47.6 dB) and peak from −56.2 to −1.0 dBFS
  (+55.2 dB) when speaking. Both probes used `.voiceChat` on `MicrophoneBuiltIn` and ended
  `probe-complete`.
- Code fact recorded: the probe's `echoCancellation` is the `voiceProcessing` flag
  (`SessionJSON.swift`). It shows voice processing was enabled; it does not measure AEC quality. The
  −1.0 dBFS speaking peak is near full scale and is noted for M2 input tuning. It is not a failure.
- `git diff 87b39c1 HEAD` outside `docs/` and `CHANGELOG.md` is empty, so the release-candidate
  code is unchanged.
- Exit criteria (M0.1.md): 1 met (CI). 2 **met** (this record). 3 and 4 met **by owner scope
  decision**, not by completed work. **5 open**: owner acceptance.

### Reconciliation against all evidence (agent)
- Required by the exit criteria and complete: U-1…U-4, CI green on the release candidate, and the
  KI-022 disposition.
- Recorded, but not blocking under criterion 2 ("any status, honestly"):
  - D-4a FAILED (kept, KI-022 recurrence monitoring).
  - S-10 Siri / L-6c FAILED and deferred to M2 (KI-022).
  - D-6 / S-3 AMBIGUOUS (Siri disambiguation "Aura or Phone?").
  - S-9 deferred to M2 (KI-024).
  - S-2, S-4, S-6, S-7, S-8, S-11, L-1, L-4, L-7, L-8 NOT RUN.
  - Owner statuses not given: S-5 (D-5b instrumented evidence exists) and L-5 content.
- No outstanding requirement needs a device test. No device test is requested.
- Explicitly deferred (owner decisions 2026-12-10):
  - Siri-voice termination → M2. Aura-owned voice termination is mandatory in M2 (ADR-0009).
  - KI-024 → M2.
  - TestFlight → when needed.
  - Android device testing and KI-020 signing → before Android distribution.
  - KI-025 diagnostics → removed or restricted before external distribution.
  - R9 security → M1 entry gate G-1…G-9.
- Still open: KI-023 (CI simulator flake), KI-019 (decided in G-7), KI-014/KI-017.

### Proposed M1 entry-gate plan (PROPOSED DESIGN — not authorised, nothing started)
The gate items are G-1…G-9 in M0.1.md. No conversation code or real conversational data until all
are verified. Facts checked for this plan:
- VERIFIED: `Info.plist` has no `NSAppTransportSecurity` key.
- VERIFIED: Android `network_security_config.xml` has `base-config cleartextTrafficPermitted="true"`
  for every build.
- VERIFIED: the server has `/api/health` (public) and `/api/session` (protected).
- VERIFIED: the backend URL and the theme use `localStorage`. No token is stored anywhere yet.

0. **Owner decisions first:**
   - (a) authorise the gate work, and choose the branch: a new `milestone/m01-security-gate` from
     `main` after the M0.1 merge, or from this branch;
   - (b) confirm Tailscale Serve: a Tailscale account, and the app on the Mac/server and the iPhone
     (ADR-0007 marks iOS app availability UNVERIFIED);
   - (c) pairing UX — recommended: paste the token issued with `python -m aura_server.tokens issue`
     once; no QR code yet;
   - (d) G-7 policy content.
1. **G-7 policy ADR (ADR-0010) before any code.**
   - What may start, be spoken or shown while locked.
   - Re-decide KI-019 (`StartLockScreenCheckIntent` is `.alwaysAllowed`).
   - Live Activity content limits; no history or responses on the Lock Screen unless approved.
   - Needs owner approval. Tests follow the chosen policy.
2. **G-1 + G-2 + G-3 (one change).**
   - A native `AuraCredentialPlugin` (Swift, Security framework Keychain item, this-device-only
     accessibility; exact attribute to be verified against Apple docs) with save/load/delete.
   - The web layer holds the token **in memory only**, and `authHeaders` keeps the existing
     HTTPS-only guard.
   - A Settings pairing screen: enter the URL and token → `GET /api/session` → store on success;
     "Unpair" deletes the item. A 401 shows "not paired / revoked".
   - Tests: XCTests for the plugin (Keychain behaviour in the CI simulator is UNVERIFIED and must be
     checked); Vitest that no credential reaches `localStorage`; Playwright that inspects
     `localStorage`, IndexedDB and cookies after pairing (G-2).
   - New Swift files change `project.pbxproj`. The owner may have to re-select the signing Team after
     pulling. KNOWN LIMITATION, stated up front.
   - Android Keystore stays out while Android is out of scope.
3. **G-4 / G-6 / G-8 CI checks.**
   - G-4: a CI assertion that `Info.plist` has no ATS key and that the code has no
     certificate-challenge override; tests that refuse `http://` credentials; a test against a local
     self-signed HTTPS server expecting failure (approach to be verified).
   - G-6: move the cleartext permission to `src/debug/res/xml`, plus an aapt2 check that the release
     APK has none.
   - G-8: a pytest that lists every `/api` route from the app and asserts 401 for missing, invalid
     and revoked tokens. New endpoints are then covered automatically.
4. **G-5 + G-9 deployment (owner + agent).**
   - Compose bound to `127.0.0.1`; `tailscale serve --bg 8000` (Serve, not Funnel); a
     non-identifying machine name (CT-log caveat).
   - Reachability check from outside the tailnet (expect a failure).
   - The iPhone pairs to `https://<machine>.<tailnet>.ts.net`.
   - Record the certificate issuer and expiry and the endpoint, with no secrets.
5. **Device acceptance for the gate (owner):** P-1 pair · P-2 token survives relaunch · P-3 token
   survives an update · P-4 a revoked token is shown as revoked · P-5 an `http://` URL gets no token
   · P-6 the external reachability check.

Estimated as one implementation cycle for steps 1–3 plus an owner session for steps 4–5 (estimate,
not measured).

## Previous: retest evidence + owner disposition (2026-12-10, docs only)
Owner authorised committing and pushing these documentation changes only. It did **not** authorise
M0.1 acceptance, a merge, the `v0.0.1` tag or M1. The owner's disposition was cross-checked
independently on GitHub: `87b39c1..371bafa` contains docs only, and iOS 48457057213 / CI
48457057225 / Security 48457057323 are ✓. Security has **3** jobs; the earlier "4/4" was wrong and is
corrected.
- Full six-row retest evidence (extracted from the owner's diagnostic JSON, not verbatim raw files)
  is now in DEVICE-TESTING-IOS: D-4a FAILED (no invocation recorded, HFP route), D-4b PASS (no false
  success), D-5a/D-5b PASS, L-2/L-3 PASS (locked start, instrumented, warm process), D-6 AMBIGUOUS
  (Siri "Aura or Phone?"). Supplemental C route events were added.
- Corrections: an empty `stopIntents` means no invocation was **recorded** (not absolute proof).
  Successful runs do not rule out intermittent defects. Bluetooth is not necessary for the Siri
  failure, and its role in D-4a is unresolved. D-4a is not reclassified. The draft's "S-11 PASS" was
  wrong: S-11 is Action-button activation, so it is NOT RUN. The draft's "classify D-4a from the
  on-device log" was dropped: logs were cleared between tests, and D-4a's evidence is now supplied.
- New finding: D-4a started with a **BluetoothHFP input**, which contradicts the draft's "HFP mic
  never observed / `.defaultToSpeaker` explains B". KI-024 is reworded as inconsistent routing.
- Owner decisions recorded in M0.1.md (*Owner scope decisions*), validation note §10, KNOWN-ISSUES,
  ADR-0009 (voice termination mandatory in M2), ROADMAP. The M1 entry security gate G-1…G-9 is
  defined in M0.1.md (preferred: Tailscale Serve, deployment-agnostic). It is PLANNED, not done.
- U-1…U-4 owner checklist and full row reconciliation are in DEVICE-TESTING-IOS. U-3b (update
  persistence) cannot be established retrospectively: verify it with an Xcode reinstall, or defer it.
- No code changed. Nothing merged or tagged; M1 not started.

## KI-022 diagnostic build `87b39c1` (2026-12-09/10)
Owner authorised: diagnostic-only stop-intent change, commit, CI, push of `a62d412`, Node ≥ 24 engine.
- Pushed `07ddcf1`, `2145267`, `a62d412` (docs) and `87b39c1` (code).
- `StopConversationIntent` → `StopIntentRunner`: same `stop(reason: .stopIntent)` call; records the
  invocation before and after (fields: validation note §8) to `AuraDiagnosticsLog` (Application
  Support, `completeFileProtectionUntilFirstUserAuthentication`, last 20); sessions log pid +
  controller instance. Success dialog only for `stopped`; other outcomes thrown as errors with a
  diagnostic id. Talk screen panel "Stop diagnostics (KI-022)" with native Copy. No new Swift files →
  `project.pbxproj` unchanged (owner's local Team survives `git pull`).
- `engines.node` `>=24.0.0` (evidence: `@capacitor/cli` engines in the lockfile).
- Evidence: CI 48398465449 ✓, Security 48398465289 ✓, iOS 48398465370 ✗ 43/44 — all 41 XCTest
  (10 new) and the new UI test pass; the unchanged launch UI test failed because XCTest never attached
  to an idle app (spindump; KI-023). Re-run and dispatch are refused to the agent token (HTTP 403), so
  the next push gives the next iOS attempt. Second attempt (48436695638, `2826dba`, code identical):
  41/41 XCTest, launch + diagnostics UI tests ✓, mic UI test ✗ (empty WebView accessibility tree).
  **Pre-existing:** run 48328334550 on `84b83f7` (code = `705d875`, before this change) failed with the
  same "does not have a process ID" launch error (both UI tests); 48293909939 on the same code passed.
  KI-023 = intermittent CI simulator UI-launch failure, not a regression of the diagnostic change.
- Third attempt **iOS 48441090018 (`0b287f0`, code = `87b39c1`) ✓ 44/44**, 0 skipped. CI 48441089968
  on that docs commit: Android ✗ from Maven Central HTTP 429 (external rate limit); all else ✓. Commit message of `87b39c1` says "9 XCTests"; the actual
  count is 10.
- Not changed: audio engine, category/`.voiceChat`/AEC, start intents, Live Activity lifecycle, End
  button, time limit. KI-022 unresolved; M1 not started; nothing merged.

## D-1…D-6 results and revised KI-022 assessment (2026-12-09, docs only)
Owner results (iOS 26.6.2, no JSON for any row) recorded verbatim in DEVICE-TESTING-IOS.md. D-1 PASS
("Hey Siri" during a session), D-2/D-3 BLOCKED (side button → Siri with keyboard), D-4 NOT RUN,
D-5a/b FAILED (Action button → Stop Aura), D-6 PASS (locked activation, "Siri handoff", unverified).
Assessment (note §7): both failing paths share `StopConversationIntent`; the passing paths do not.
Code fact: the intent returns success silently when `stop()` finds no session. Deferral conditions
are not met. Recommended (owner approval pending): diagnostic-only stop-intent instrumentation, then
re-run D-4/D-5 with JSON; fix in M0.1; defer only a Siri-specific remainder; voice termination in
M2 (ADR-0009). No code changed; M1 not started.

## KI-022 investigation + ADR-0009 proposal (2026-12-09, docs only)
Owner authorised committing the diagnostic docs (`07ddcf1`; owner-reported vs instrumented evidence
now an explicit column) and recording a direction for future milestones. Added
`docs/validation/m0.1-ki022-termination.md` (established behaviour, D-test interpretation table,
supported termination paths, blocker-vs-limitation **proposal — owner decides**) and ADR-0009
(PROPOSED: Siri = activation; Aura owns the in-session lifecycle; on-device termination that needs
neither Siri nor the remote provider; existing stop paths kept; no speculative change to
category/`.voiceChat`/AEC). Candidates read from Apple docs (REFERENCE-VERIFICATION): SpeechAnalyzer
transcribers (iOS 26, no voice audio to Apple servers, downloadable assets) vs SFSpeechRecognizer
(network service, one-minute limit); conversational intent can't satisfy the offline rule alone.
None selected or implemented. KI-022 stays unresolved; waiting for the owner's D-1…D-5 reports.
Docs-only; no CI run is needed for code (markdown checked with Prettier locally).

## KI-022 diagnostic report (2026-12-09)
Owner (Xcode install, `705d875`): Live Activity dismissal, End button, time limit, app button PASS;
Siri termination locked + unlocked left PENDING by the owner — **Siri does not respond at all while an
Aura session is active**; Aura keeps listening. The attached JSON is the app-button session (no
interruption events). Leading hypothesis (b): voice trigger suppressed during Aura's `.voiceChat`
voice-processing session (forum reports only, no Apple doc → UNVERIFIED). Owner asked to run
D-1…D-5 (`DEVICE-TESTING-IOS.md`); no code changed. Candidate directions once evidenced (PROPOSED,
not started): Action button / Shortcuts "Stop Aura" as the documented physical path; a mode/voice-
processing change only if D-tests show it restores Siri.

## First physical-device results (2026-12-09)
Owner, iPhone 15 Pro Max, `705d875`: 9 categories PASS, **hands-free termination FAIL** (verbatim in
DEVICE-TESTING-IOS.md). Awaiting: iOS version, build number, which rows each category covered, the
failing termination path(s) and session report JSON. KI-022 lists untested hypotheses. No fix made
yet: the root cause is unknown, and guessing would violate ENGINEERING-RULES.

## What this session did (owner authorisation items 1–7)
1. **Security workflow** committed (`9b714ca`) after verifying every action SHA against its tag and the
   gitleaks/actionlint binaries against their release checksum files. Added actionlint; made the full
   npm audit a gate on *reviewed* advisories (`scripts/check-npm-audit.mjs`,
   `security/npm-audit-accepted.json`; negative test: removing one id → exit 1). Findings: no leaks;
   26 dev-only GHSAs (tar via @capacitor/cli; glob/minimatch via workbox-build) with exposure analysis
   in SECURITY.md — no upstream fix exists, downgrades/overrides rejected.
2. **Lock-screen experiment** (ADR-0008, `01fc7ea`): Apple docs read (AudioRecordingIntent requires a
   Live Activity for the whole recording; LiveActivityIntent permits a background start; Live Activity
   buttons need unlock). Implemented a separate `StartLockScreenCheckIntent`, `AuraLiveActivity`
   widget extension, and `LiveActivitySessionCoordinator` coupling one Live Activity to the existing
   `AuraSessionController` session in both directions (no second audio engine). Device rows L-1…L-8.
3. **TestFlight review**: extension needs its own App ID; build number changed to
   `<run_number>.<run_attempt>` (re-runs previously reused a build number → upload rejection);
   API-key role evidence recorded (Admin = forum-reported, UNVERIFIED); `testflight` environment does
   not exist yet. Owner steps rewritten in IOS-DISTRIBUTION.md.
4. **ADR-0007 part** (`705d875`): server bearer-token auth + token CLI + client HTTPS-only credential
   guard; Tailscale Serve recommended for HTTPS (official docs verified). Device storage/pairing/HTTPS
   deployment remain (KI-021).
5. Foundation status: M0.1.md R1–R13 updated; Android persistent dev signing NOT DONE (KI-020).

## Defects found and fixed (capture → root cause → fix → regression evidence)
1. Token in a query string would be written to uvicorn's access log (found by a new test). Fix:
   `RedactQueryFilter` on `uvicorn.access`; regression test runs the real server process and fails
   when the filter is removed (checked locally); CI container check passes (run 48289831782).
2. Starlette middleware order: my first draft would have put auth outside CORS (401 without CORS
   headers). Fixed before commit; test `test_cors_headers_on_401_for_allowed_origin_only`.
3. TestFlight re-run would reuse `CFBundleVersion` → build number now includes `run_attempt`.
4. iOS run 48286548821: `testIntentPoliciesMatchTheDesign` asserted 2 App Shortcuts; the design
   deliberately has 3 now. Assertion updated and strengthened (policies/modes of all intents).

## CI evidence (tested commit `705d875`)
CI 48289831782 ✓, Security 48289831852 ✓, iOS 48289832184 ✓ (33/33). Details in PROJECT-STATE.

## Not done / needs the owner
- Device acceptance (U, S, L rows) — nothing run on hardware.
- TestFlight setup + upload authorisation. GitHub built-in secret scanning (optional, owner setting).
- HTTPS deployment choice; ADR-0007 device side (KI-021). Android dev keystore (KI-020).
- KI-019: re-decide `.alwaysAllowed` lock-screen start before any audio/conversation data flows.

## Next steps
1. Owner installs `705d875`, runs DEVICE-TESTING-IOS.md, reports results.
2. Depending on L-rows: keep, simplify (KI-017) or remove the experiment.
3. With owner authorisation: ADR-0007 device side; then acceptance → PR to `main`, tag `v0.0.1`.

## Previous session (M0.1 iOS shell) — summary
### What it did
Owner directives: iOS primary; Siri/App Intents activation; TestFlight; consolidated M0.1 readiness
requirements (`docs/milestones/M0.1.md`). Stayed inside M0/M0.1.

1. Research (VERIFIED, recorded in `docs/validation/m0.1-ios-siri-activation.md` and
   `REFERENCE-VERIFICATION.md`): Apple documentation JSON for App Intents, App Shortcuts, auth policies,
   intent modes (iOS 26+), AudioRecordingIntent (Live Activity required), AVAudioSession/AVAudioApplication,
   background modes, App Review 2.5.4/2.5.14; Capacitor 9.1.1 iOS source; runner-images README (`xcode-27`).
2. `npx cap add ios` (SPM template) → `apps/mobile/ios`; project edited once with the `xcodeproj` gem
   (sources, `AppTests`, `AppUITests`, shared scheme, iOS 26.0, version 0.0.1).
3. Swift: `Aura/Session` (controller, types), `Aura/Audio` (driver, levels, tone), `Aura/Intents`,
   `Aura/Bridge` (plugin, JSON, bridge VC). Web: `lib/nativeSession.ts`, `screens/NativeConversation.tsx`
   (iOS shell only), iOS probe routed through the native session.
4. `.github/workflows/ios.yml` (simulator build/test, metadata, screenshots, unsigned archive, gated TestFlight job).
5. Docs: ADR-0005/0006/0007, M0.1, feasibility study, `DEVICE-TESTING-IOS.md`, `IOS-DISTRIBUTION.md`;
   ROADMAP/ARCHITECTURE/PRODUCT-REQUIREMENTS/SECURITY/TEST-STRATEGY/KNOWN-ISSUES/AGENTS updated
   (Android-first statements removed).

### Defects (capture → root cause → fix → regression evidence)
1. Test targets without `PRODUCT_NAME` ('.xctest' / '-Runner.app' "Multiple commands produce") — xcodeproj
   gem default. Fixed `7e183ed`.
2. **Duplicate-session race:** `start()` checked only the phase, which turns `.starting` when the start task
   runs, not when it is created → two concurrent activations started the audio driver twice. Caught by
   `testConcurrentStartsCreateOneSession` (run 48272171908); fixed `cb9d36b` (join the in-flight task); test
   passes in runs 48275803552 and 48279674552. `stop()` had the same window; fixed identically.
3. WebKit exposed the `aria-pressed` mic button as a Switch, so XCUITest found no button (hierarchy
   attachment, run 48275803552). Fixed `fa8871c` (no `aria-pressed`; label names the action).
4. Native shells with an empty server address fetched the bundled UI origin and showed WebKit's
   "The string did not match the expected pattern" (simulator screenshot). Fixed `fa8871c`: "No server
   address set"; unit test added; browser behaviour unchanged (CI e2e visual baselines pass).
5. `cap sync` writes `.iOS(.v26)`, which needs Swift tools 6.2 → `experimental.ios.spm.swiftToolsVersion` (KI-016).

### CI evidence
See `PROJECT-STATE.md` table. Green: iOS 48279674552 and CI 48279674489 on `fa8871c`.

### Open items then
- **Secret scanning / full dependency audit:** `.github/workflows/security.yml` is drafted but **not
  committed**. It runs the MIT gitleaks CLI 8.30.1 (checksum-pinned) over full history, `npm audit`
  (prod gate + full report) and `pypa/gh-action-pip-audit` v1.1.0 on the hashed `uv export`. Running gitleaks
  and actionlint locally in this Codespace was refused by the session's permission policy, so the
  file is unvalidated. `gitleaks-action` was rejected because of its commercial EULA. Owner: approve
  committing it (CI then validates it), or choose an alternative (GitHub's built-in secret scanning and
  push protection are repository settings the owner can enable).
- TestFlight: owner steps in `IOS-DISTRIBUTION.md`; the agent must not trigger it without authorisation.
- ADR-0007 (HTTPS + device token) — M1 gate, PROPOSED.
- Device matrix: all rows NOT RUN.

### Next steps then
1. Owner reports iPhone model/iOS version; installs; runs `DEVICE-TESTING-IOS.md`.
2. Record results; decide on `UIBackgroundModes audio` (KI-014) and L3 (KI-012) from S-3/S-5.
3. Implement ADR-0007 if authorised within M0.1; then owner acceptance → PR to `main`, tag `v0.0.1`.

## Earlier (M0) context
Codespace: 4 CPU, no GPU, Node 24.22.2, Python 3.14.2, Android SDK installed locally (cmdline-tools
17093898, platform 37). ADR-0001…0004. M0 defects 1–6 and CI runs 48226845590 / 48227310307 are recorded
in git history (`f4c98d2`) and `PROJECT-STATE.md`.
