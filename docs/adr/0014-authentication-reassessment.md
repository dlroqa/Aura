# ADR-0014: Authentication reassessment before private history (M1A)

Status: **ACCEPTED — revision 2 (owner approval 2026-12-15, *Owner authorization — Begin M1A
Implementation*), as the architectural baseline for M1A and M1B, subject to the implementation
safeguards recorded in `milestones/M1.md` §12.1.** (Before approval: PROPOSED; direction approved for
reconciliation 2026-12-15.) Required by ADR-0010 future requirements 1 and
2 before any private-history route is implemented. D-3b (§9) **approved 2026-12-15 with
conditions**. Owner safeguards for implementation (enrollment atomicity, concurrent replay, Swift/Python
cross-validation, operation-bound presence, exact-action confirmations, independent lease expiry,
revocation, renewal-proof freshness vs. lease bound, no production bypass, gate-token upgrade, no browser
history): `milestones/M1.md` §12.1. Authoritative M1 specification: `milestones/M1.md`.

Revision history: rev. 1 (2026-12-14, `388ab06`; spike updates `79977da`, `a7e386e`; note `b062215`).
Rev. 2 (this text) closes the review items of the owner's 2026-12-15 directive: enrollment race and
existing-device migration (§2), canonical signing and replay (§3), locked-key protection (§1, §11),
fresh presence (§5), mid-stream revocation and lease (§4), native confirmations (§6), test-only bypass
(§8), browser direction (§7).

## Context: what the gate gives today (VERIFIED FACT, `auth.py`, `access.py`, ADR-0007, ADR-0010)
- One 256-bit bearer token per device, issued once from the server CLI; the server stores only its
  SHA-256. On iOS it sits in the Keychain (`AfterFirstUnlockThisDeviceOnly`, readable while locked).
- `BearerAuthMiddleware` checks the token **once, at request start**. Revocation (`tokens revoke`)
  edits the file; the next request sees it. **A response that is already streaming is not
  re-checked.**
- `sensitive`/`admin` routes require `Aura-Access-Context: unlocked`. That header is **asserted by
  the client**: anyone holding the token can send it.

So today **the token is the whole credential**. M1 is the first milestone that puts private data
behind it.

## Threats considered
| # | Threat | Today | Needed for M1 |
| --- | --- | --- | --- |
| T1 | Someone holds the owner's **locked** iPhone | Native refuses, server checks header (honest client) | Server-verifiable: no sensitive data while locked |
| T2 | **Stolen token** without the phone (terminal scrollback, the WebView typing step (KI-026), a compromised Mac or host backup) | Full access | Token alone opens neither history nor privileged operations, **and cannot enroll keys** |
| T3 | **Compromised client** (malicious code in the app or WebView, jailbroken phone) | Full access | Cannot read history while locked; privileged ops need visible user presence; WebView cannot confirm actions. An **unlocked**, compromised device cannot be fully protected (KNOWN LIMITATION) |
| T4 | Unlocked phone taken from the owner | Full access | Delete-all and other privileged ops need fresh user presence |
| T5 | Device lost or token revoked **during a stream** | Stream continues | Stream ends within a bounded time, even if no event is being produced |
| T6 | Phone locks **during a reply** (ADR-0010 req. 2) | Client hides (honest client) | Server stops within a bounded time without client cooperation |
| T7 | Replay of a captured proof (logs, proxy, compromised network path inside TLS termination) | n/a | Each proof valid once, for one request, on one origin, for ≤ 30 s |
| T8 | Server or host compromise | Out of scope | Out of scope (history lives there); hosting mitigations (KI-027, `backend-hosting.md`) |

## Verified platform facts used
- Apple Platform Security, *Data Protection classes*: Class A — "Shortly after the user locks a device
  (10 seconds, if the Require Password setting is Immediately), the decrypted class key is discarded".
- Apple Platform Security, *Keychain data protection*: `kSecAttrAccessibleWhenUnlocked` → Complete
  protection; `…ThisDeviceOnly` items are not restored to another device; ACLs "are evaluated inside
  the Secure Enclave".
- VERIFIED FACT (iOS 27.2 SDK, CI spike run 49473104020): CryptoKit `SecureEnclave` (iOS 13.0+) with
  `isAvailable` and P-256 `derRepresentation`; `SecAccessControlCreateFlags` `UserPresence`,
  `BiometryCurrentSet`, `DevicePasscode`, `PrivateKeyUsage`; `kSecAttrAccessibleWhenUnlockedThisDeviceOnly`;
  `UIApplicationProtectedDataWillBecomeUnavailable`, `isProtectedDataAvailable`;
  `DCAppAttestService.isSupported`; `LAPolicyDeviceOwnerAuthentication` (run 49484208759).
- VERIFIED FACT (iOS 27.2 SDK, CI run 49476327108): `SecureEnclave.P256.Signing.PrivateKey.init(
  compactRepresentable:accessControl:authenticationContext:)` whose **default access control is
  `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`**, which would sign while locked. Aura always
  passes an explicit access control (unit test asserts the attributes).
- **UNVERIFIED until measured on the owner's iPhone:** that a Secure Enclave key created with
  `WhenUnlockedThisDeviceOnly` cannot sign while the device is locked (expected error, timing after
  lock). M1-9 is the first physical evidence; nothing in this ADR claims it before then.

## Decision (PROPOSED)

### 1. Device-bound proof keys (T1, T2, T3-while-locked)
The native layer creates two non-exportable Secure Enclave P-256 keys:
- **K_unlock**: `kSecAttrAccessibleWhenUnlockedThisDeviceOnly` + `.privateKeyUsage`. No prompt.
- **K_presence**: same + `.userPresence`. Each use shows Face ID / passcode (§5).
Private keys never leave the Secure Enclave: never in the WebView, a backup, a log or a bridge payload.
Keys are created only while protected data is available, and their attributes are asserted in tests.
If `SecureEnclave.isAvailable` is false, the device cannot enroll (no software fallback on devices).

### 2. Enrollment and migration of existing paired devices (closes the enrollment race)
Rev. 1 accepted the first key registration made with a valid token. That lets **whoever holds a stolen
token enroll first**, including for existing gate tokens. Rev. 2:
- Enrollment needs the bearer token **and** an **enrollment code** issued by the server CLI
  (`aura-server tokens enroll <device>`): 128 random bits, shown once on the host, stored hashed,
  bound to that token id, **single use, valid 10 minutes**, at most 5 attempts.
- The app asks for the code in a **native** prompt (not the WebView, unlike pairing in KI-026),
  then posts both public keys with `POST /api/device/keys`. The server returns the key fingerprints;
  the app shows the K_unlock fingerprint in Settings, and `tokens list` shows fingerprint and
  enrollment time, so the owner can spot an enrollment they did not make.
- A token without enrolled keys is limited to `general` routes. **Existing gate tokens are not
  auto-enrolled on first M1 launch**; they keep working for `general` routes, and the app shows
  "enrollment required" until the owner issues a code. D-A1 / M1-8 checks the upgrade path.
- Re-enrollment (new phone, key loss) = revoke the token, pair again, enroll again. A second
  `POST /api/device/keys` for an enrolled token → 409.
- Revocation deletes the token **and** its enrolled keys.
Residual risk: an attacker who has the token and also reads the code from the host terminal within
its 10 minutes has host access, which is T8 (out of scope).

### 3. Request proofs (replace the client-asserted header for `sensitive` and `admin`)
Every `sensitive` request carries `Aura-Proof: v1;<key-id>;<timestamp>;<nonce>;<signature>`.
- **Canonical string**, signed with K_unlock (or K_presence, §5), fields joined by `\n`:
  `aura-proof-v1`, origin (`https://host[:port]`, lower-case, as bound at pairing), HTTP method
  (upper-case), path (raw, percent-encoding preserved) and raw query (empty for Aura's routes; query
  parameters are not used for sensitive data), lower-case hex SHA-256 of the exact body bytes (of the
  empty string for no body), token id (the server's id, not the token), timestamp (integer Unix
  seconds), nonce (16 random bytes, base64url without padding), and for privileged operations the
  challenge id (§5). Signature: ECDSA P-256 SHA-256, DER, base64url. Swift and Python implement the
  same string from one shared test vector file; CI cross-checks both.
- **Server checks**, in order: key enrolled for this token; signature valid; timestamp within ±30 s of
  server time; timestamp **not earlier than server process start** (so proofs captured before a
  restart cannot be replayed after it, although the nonce cache is in memory); nonce not seen for
  this token within 60 s (bounded cache, LRU per device; overflow refuses new proofs rather than
  forgetting nonces). Clock disagreement → `proof_stale` with server time; the client retries once.
- What a proof shows: **this phone's hardware signed while unlocked within the last ~40 s** (≈10 s
  class-key grace + 30 s window) — subject to the UNVERIFIED locked-signing fact above.
- `Aura-Access-Context` stays for `general` routes and as the native client's own pre-check only.

### 4. Server-enforced lease for streamed turns (T5, T6)
- A turn starts with a proof and holds a **20 s lease**. While unlocked and in the foreground, the
  native client renews it every 8 s (`POST …/turns/{turn_id}/lease`, new proof).
- The server runs a **lease timer per turn**, independent of the event stream, so a stalled upstream
  that produces no events is still cancelled on time. On expiry: cancel the turn task (upstream
  included), persist `cancelled`, send `turn.failed {lease_expired}` if the connection is still open.
- **Mid-stream revocation:** before every event and heartbeat (15 s) the stream re-reads the token store
  (one `stat`, the existing mtime-based reload); revocation therefore ends the stream within one
  heartbeat or at the next delta, whichever is first, with `unauthorized`. The lease renewal also fails
  after revocation (keys deleted), so the worst case is bounded by the lease too.
- Honest-client path, additionally: on lock or resign-active the native layer cancels the turn and the
  WebView hides pending text at once. **Bounds:** cooperating client — immediate; non-cooperating
  client — lease (≤ 20 s) + class-key grace (≈ 10 s) — **claimed only after M1-9 measures it**. Text
  already delivered is not recalled (KNOWN LIMITATION).

- **Rev. 2.2 note — renewal answers after a turn ends (APPROVED by the owner 2026-12-17; IMPLEMENTED in Stage R-2, local commits; GitHub Actions verification: see `HANDOFF.md`; KI-043).**
  The server releases a turn before its terminal event is delivered, so a renewal can arrive for a turn that
  has already ended; today it is answered with the same `404 not_found` as an unknown or foreign turn. Approved
  contract: the server keeps an in-memory record of recently ended turns — monotonic clock, 60 s TTL, explicit
  capacity (128 per device, 1024 in total; corrected 2026-12-17 from 64/device. Worst case ≈140 per device can
  end inside one TTL window (20 turn starts per sliding 60 s window, turn lifetime 300–360 s; each further 60 s of
  storage stall adds ≈20), so oldest-first eviction **can occur before the 60 s TTL**; an evicted record answers
  `404 not_found`, which the client treats as refused (fail closed)), bound to (device, conversation, turn), holding ids and the end category only (no content, tokens,
  proofs) and cleared on revocation and other credential-invalidating operations. Renewal answers: own active
  turn → 200 (unchanged); own **legitimately ended** turn → `409 turn_ended`; own **lease-expired** turn →
  `409 lease_expired`; unknown, other-conversation, other-device or no-longer-recorded turn → `404 not_found`
  (unchanged). *Legitimately ended* is an allow-list: `complete` (any finish reason); `cancelled` with code
  `cancelled` (cancel route or client disconnect); `failed`/`partial` with `turn_deadline`, `provider_*`,
  `stream_interrupted` (upstream provider stream) or `storage_*`. Security stops are never `turn_ended`: `lease_expired` answers as above; `unauthorized`
  (revocation) is never recorded (and the middleware answers 401 first); any other or future end cause is
  not recorded (fail closed → 404). A `turn_ended` answer never calls the lease timer, so it cannot renew or
  resurrect a lease; eviction or expiry of a record yields 404, which the client treats as refused. The client
  stops renewing on `409 turn_ended` only, keeps the lock and resign-active observers until the terminal event
  or end of stream, and the wait stays bounded by the server's terminal/stream close and the streaming
  session's request timeout. An expired lease is also refused before the lease timer runs: a renewal at or after
  the monotonic deadline stops the turn with `lease_expired` itself (KI-045, implemented in R-2). Records of a
  revoked device are purged when the server observes the revocation and are never answered meanwhile (the
  middleware answers 401 and the lookup re-checks the token).
- **Rev. 2.3 note — committed terminal and Stop after it (APPROVED by the owner 2026-12-17, R-2 §4 and §5 D;
  IMPLEMENTED in Stage R-2; KI-043).** Once a turn's stream loop has ended (the adapter is closed through
  `aclosing`, so no further output can be produced) its terminal outcome is fixed synchronously
  (`ActiveTurn.committed_terminal`) **before** the outcome is persisted. From then on an ordinary cancellation
  is not applied and cannot replace the selected reason, and the lease cannot be renewed. The flag does not mean
  "stored": if persisting fails, the terminal event reports `storage_full`/`storage_unavailable`, never a false
  completion. Security stops stay authoritative: a lease deadline reached after the commit is recorded as
  `lease_expired` (without replacing the stored outcome) and renewals then answer `409 lease_expired` before and
  after the end; revocation is never recorded as an end (middleware 401 first). Renewal of an owned active turn
  that is refused: revoked → 404; deadline or `lease_expired` → 409 `lease_expired`; committed allow-listed
  outcome → 409 `turn_ended`; otherwise (a cancellation still before the irreversible point) → 404. Cancel route:
  a genuinely active turn → 202 (unchanged); the device's own committed or recorded allow-listed turn → `409
  turn_ended` (the client keeps reading the authoritative terminal event); every other case, including security
  stops → 404. The client treats only 409 **and** `turn_ended` as "already ended"; any 404 stays a refusal.

### 5. Privileged operations and fresh user presence (T4)
- A privileged operation first fetches a **single-use challenge** (`GET /api/auth/challenge?op=…`,
  K_unlock proof): 128 random bits, bound to the token and the operation name, valid 60 s.
- The client creates a **new `LAContext` for each privileged operation** with no authentication reuse
  window (`touchIDAuthenticationAllowableReuseDuration = 0`), signs the canonical string including the
  challenge id with **K_presence**, and sends it. The server consumes the challenge. A presence proof
  therefore authorises exactly one operation and cannot be produced ahead of time.
| Operation | Class | Proof |
| --- | --- | --- |
| List, read conversations; send a turn; lease; cancel | `sensitive` | K_unlock |
| Delete one conversation | `sensitive` | K_unlock |
| **Delete all history** | `admin` | **K_presence over a challenge** |
| Consequential tool confirmation (§6) | `sensitive` | K_unlock or K_presence per tool |
| Enroll proof keys | `general` + enrollment code | — |
| Revoke devices, edit profiles | not in M1 (server CLI only) | — |

### 6. Native confirmations and server authorisation (ADR-0016)
- The **server decides** whether a tool call is allowed and whether it needs confirmation. The
  **native UI** shows the server-supplied description and arguments and asks the user. Neither alone is
  enough: the confirmation is posted as a proof over `(turn_id, call_id, SHA-256 of the canonical
  arguments)`, signed with K_unlock, or with K_presence over a challenge for tools the owner marks as
  highest-risk. The server executes only the call whose argument hash matches the confirmed one.
- The WebView can render the request but cannot sign, so WebView code cannot approve.
- Native tools: the iPhone executor re-validates and re-authorises its own tools before executing, and
  the result is posted with a K_unlock proof.

### 7. Browser / PWA clients (owner direction 2026-12-15)
A browser has no Secure Enclave and cannot prove its lock state, so it has no equivalent control.
Tokens carry a class: `ios` (default; enrollment and proofs required for `sensitive`) or `browser`. A
`browser` token may use **`general` routes only: no sensitive private history in the browser in
M1.** Revisit only with an ADR that provides equivalent controls (for example WebAuthn platform keys).

### 8. No test-only authentication bypass in production
- Rev. 1's `AURA_TEST_ALLOW_UNPROVEN=1` switch is **removed**. Production code has **no** switch that
  accepts unproven `sensitive` requests.
- Tests that need unproven access pass a test verifier to the app factory from `tests/` (dependency
  injection); the verifier class lives under `tests/`, is not part of the installed package and is not
  copied into the image. Browser e2e tests use a software proof key registered through the normal
  enrollment path on a test server.
- CI checks: (a) the container smoke test sends an unproven request to a `sensitive` route and requires
  403; (b) a source check fails if the server package references a test verifier or an
  `ALLOW_UNPROVEN`-style variable; (c) `/api/health` reports no test mode.

### 9. Server dependency for signature verification (OWNER decision D-3b: **APPROVED 2026-12-15**, conditions in `milestones/M1.md` §12.1)
The Python standard library cannot verify ECDSA. **Recommended: `cryptography==51.0.1`**
(Apache-2.0 OR BSD-3-Clause; adds `cryptography`, `cffi`, `pycparser`), used only through
`ec.EllipticCurvePublicKey.verify` and public-key loading. pip-audit 2.10.1 (Security run
[49473104079](https://github.com/dlroqa/Aura/actions/runs/49473104079)): "No known vulnerabilities
found". Final dependency review before adding it to `pyproject.toml`: re-run pip-audit on the pin at
that time, confirm wheels for the container's Python 3.14/glibc platform, hash-lock in `uv.lock`.
Alternative: an HMAC key in the Keychain (stdlib `hmac`). Weaker: a compromised app that read the key
while unlocked can keep signing while locked, so it does not meet T3. **Not recommended.**

### 10. Other controls
- Per-device rate limits on turns, enrollment attempts and proof failures; repeated invalid proofs
  logged (device id, route, reason; never the proof or token).
- Audit log line for every `sensitive`/`admin` decision (no content).
- App Attest deferred (needs Apple's attestation service and server CBOR/certificate verification);
  revisit before external distribution.

### 11. Device evidence required before claims
| Claim | Evidence | Until then |
| --- | --- | --- |
| K_unlock cannot sign while locked | M1-9 (server ends the turn within the bound with the app's cancellation disabled) | UNVERIFIED |
| Presence prompt on each privileged op; cancel deletes nothing | M1-10 | UNVERIFIED |
| Enrollment and gate-token upgrade work | D-A1 / M1-8 | UNVERIFIED |
| Proof latency | M1-1 timing | not stated |

### 12. Rev. 2.1 implementation addendum (2026-12-15): proof freshness reconciled with lease timing
**Status: IMPLEMENTED in M1A step 5 — owner review requested** (the owner directive of 2026-12-15
required reconciling proof freshness and lease timing before implementing leases; this addendum is that
reconciliation. It only tightens rev. 2; nothing that rev. 2 refuses is accepted).

*Defect found in rev. 2 as written (ENGINEERING ANALYSIS):* the **signer chooses the timestamp**. A
compromised but unlocked client (T3) could pre-sign proofs with future timestamps and use them after the
phone locks: renewals (extending a locked-device stream past the §4 bound) and, more generally, any
`sensitive` request with a predictable body (for example `GET /api/conversations`), defeating T3 and
T7's "≤ 30 s". The nonce cache does not help (each pre-signed proof has its own nonce).

*Decision:* every proof also signs a **server epoch** — 16 random bytes issued every 5 s, accepted for at
most 10 s after issue, kept in memory only (a restart invalidates all earlier proofs), returned to
clients in the `Aura-Proof-Epoch` response header on every `/api` response. Future epochs are
unpredictable, so **a proof is always used within 10 s of being signed**. Lease expiry is anchored to the
epoch's issue time: `expiry = min(now + 20 s, epoch_issued + 20 s)`; renewals never shorten a lease. A
renewal signed earlier therefore cannot extend a stream beyond *last signature + 20 s*. The lease watcher
ticks every second and also stops the turn as soon as the token is revoked.
- Header: `Aura-Proof: v1;<key-id>;<epoch>;<timestamp>;<nonce>;<challenge-id or empty>;<signature>`.
- Canonical string: `aura-proof-v1`, origin, METHOD, path[?query], body SHA-256, token id, **epoch**,
  timestamp, nonce, challenge id (empty line when none). Shared vectors: `tests/vectors/proof-v1.json`.
- `stale` covers both the ±30 s timestamp and an unknown/expired epoch; the client retries once with the
  epoch from the 403 response's header.
- Native renewal cadence: every 5 s (≥ 5 s of margin with a 10 s-old epoch).
- Origins come from `AURA_PUBLIC_ORIGINS` (https only); unset ⇒ no proof verifies (fail closed).

*Resulting bounds (to be measured at M1-9):* non-cooperating client after locking ≤ class-key grace
(≈ 10 s, UNVERIFIED on the owner's iPhone) + 20 s lease + 1 s tick; a `sensitive` read after locking
≤ grace + 10 s. *Other implementation details:* enrollment carries a proof signed by the submitted
K_unlock (proof of possession); enrollment state lives in `device-auth.json` next to `tokens.json`, so
the gate's token file format is unchanged (existing pairings survive the upgrade; a rolled-back gate image
still reads its tokens); both files are written under one `flock`.

## Consequences
- Pairing gains a native enrollment step with a host-issued code.
- Every `sensitive`/`admin` request costs one Secure Enclave signature (MEASURED at M1-1).
- Lock behaviour becomes server-verifiable for `sensitive` routes, closing ADR-0010 §3.3's limitation
  there (after M1-9).

## Verification
- pytest: token alone (any `Aura-Access-Context`) → 403 on every `sensitive`/`admin` route; bad,
  stale, replayed, pre-start and wrong-key proofs → 403; changed body, path, method or origin → 403;
  `admin` without a presence proof over an unconsumed challenge → 403; challenge reuse → 403;
  enrollment without code, with an expired, reused or wrong code → 403; second enrollment → 409;
  revocation deletes keys; lease expiry cancels a stalled turn with no events; revocation mid-stream
  ends it within one heartbeat; confirmation proof with a different argument hash → refused.
- CI: shared canonical-string test vectors pass in both Swift and Python; container smoke test refuses
  unproven access; source check for bypass variables.
- XCTest (simulator, **software P-256 stand-in**, labelled): key attributes requested, canonical
  string, proofs and keys absent from bridge payloads, new `LAContext` per privileged op, lease
  renewal stops on lock/resign notifications.
- Device (owner): D-A1/M1-8, M1-6, M1-7, **M1-9**, **M1-10** (`milestones/M1.md` §9.2).
