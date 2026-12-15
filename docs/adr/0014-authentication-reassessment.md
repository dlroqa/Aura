# ADR-0014: Authentication reassessment before private history (M1)

Status: **PROPOSED (2026-12-14) — awaiting owner approval.** Required by ADR-0010 future requirements
1 and 2 before any private-history route is implemented. **No history route, turn route or proof
code is written until this ADR is approved.** Decisions marked **OWNER** below need an explicit
choice.

> **Note (2026-12-15).** Unchanged by ADR-0015 (history stays on the server, so the proofs remain
> needed). Additions: native tool results and confirmations are posted with a K_unlock proof;
> consequential native confirmations use K_presence or `LocalAuthentication`.

## Context: what the gate gives today (VERIFIED FACT, `auth.py`, `access.py`, ADR-0007, ADR-0010)
- One 256-bit bearer token per device, issued once from the server CLI; the server stores only its
  SHA-256. On iOS it sits in the Keychain (`AfterFirstUnlockThisDeviceOnly`, readable while locked).
- `BearerAuthMiddleware` checks the token **once, at request start**. Revocation (`tokens revoke`)
  edits the file; the next request sees it. **A response that is already streaming is not
  re-checked.**
- `sensitive`/`admin` routes require `Aura-Access-Context: unlocked`. That header is **asserted by
  the client**: anyone holding the token can send it.

So today **the token is the whole credential**. Whoever has it can read everything `sensitive` the
server will ever hold. M1 is the first milestone that puts private data behind it.

## Threats considered
| # | Threat | Today | Needed for M1 |
| --- | --- | --- | --- |
| T1 | Someone holds the owner's **locked** iPhone | Native refuses, server checks header (honest client) | Server-verifiable: no sensitive data can be fetched while locked |
| T2 | **Stolen token** without the phone (terminal scrollback at issue time, the WebView typing step (KI-026), a compromised Mac or host backup) | Full access, including `sensitive` | Token alone must **not** open history or privileged operations |
| T3 | **Compromised client** (malicious code in the app process or the WebView, jailbroken phone) | Full access | Bounded: cannot read history while locked; privileged ops need visible user presence. Software cannot fully protect an **unlocked**, compromised device (KNOWN LIMITATION) |
| T4 | Unlocked phone taken from the owner | Full access | Delete-all and future admin ops need user presence (Face ID or passcode) |
| T5 | Device lost or token revoked **during a stream** | Stream continues | Stream ends within a bounded time |
| T6 | Phone locks **during a reply** (ADR-0010 req. 2) | Client hides (honest client only) | Server stops sending within a bounded time even if the client does not cooperate |
| T7 | Server or host compromise | Out of scope | Out of scope: history lives there. Mitigation is hosting (KI-027, `backend-hosting.md`) |

## Verified platform facts used
- Apple Platform Security, *Data Protection classes*: Class A — "Shortly after the user locks a device
  (10 seconds, if the Require Password setting is Immediately), the decrypted class key is
  discarded".
- Apple Platform Security, *Keychain data protection*: `kSecAttrAccessibleWhenUnlocked` → Complete
  protection (Class A); `…ThisDeviceOnly` items are not restored to another device; access-control
  lists can require Face ID, Touch ID or the passcode, and "ACLs are evaluated inside the Secure
  Enclave".
- VERIFIED FACT (iOS 27.2 SDK, CI spike run 49473104020): CryptoKit `SecureEnclave` (iOS 13.0+)
  with `isAvailable` and P-256 `derRepresentation` (iOS 14.0+); `SecAccessControlCreateFlags`
  `kSecAccessControlUserPresence`, `…BiometryCurrentSet`, `…DevicePasscode`, `…PrivateKeyUsage`
  (iOS 9.0+); header: `BiometryCurrentSet` items are "invalidated" when "Face ID is re-enrolled";
  `kSecAttrAccessibleWhenUnlockedThisDeviceOnly`; `UIApplicationProtectedDataWillBecomeUnavailable`
  and `isProtectedDataAvailable` (iOS 4.0+); `DCAppAttestService.isSupported` exists.
- VERIFIED FACT (iOS 27.2 SDK, CI run 49476327108): `SecureEnclave.P256.Signing.PrivateKey.init(
  compactRepresentable: Bool = true, accessControl: SecAccessControl = SecAccessControlCreateWithFlags(
  nil, kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly, [], nil)!, authenticationContext: LAContext? =
  nil) throws` (iOS 13.0+). **The default accessibility is `AfterFirstUnlock`**, which would sign
  while locked, so Aura must always pass an explicit `WhenUnlockedThisDeviceOnly` access control
  (unit test asserts the attributes used).
- UNVERIFIED: that a Secure Enclave key created with `WhenUnlockedThisDeviceOnly` **cannot sign
  while the device is locked**.
  That last point is the foundation of this design; device check M1-9 tests it before acceptance.

## Decision (PROPOSED)

### 1. Device-bound proof keys (against T1, T2, T3-while-locked)
At pairing the native layer creates two non-exportable Secure Enclave P-256 keys:
- **K_unlock**: accessible `WhenUnlockedThisDeviceOnly`, `.privateKeyUsage`. Signs only while the
  device is unlocked; no prompt.
- **K_presence**: same, plus `.userPresence`. Each use shows Face ID / passcode.

Their public keys are registered with `POST /api/device/keys` (token-authenticated, **accepted once
per token**). Re-registering requires a new token from the server CLI, which means re-pairing. A
stolen token therefore cannot install the attacker's keys after the owner has paired. The private
keys never leave the Secure Enclave, so they are never in the WebView, in a backup or in a log.

### 2. Request proofs replace the client-asserted header for `sensitive` and `admin`
Every `sensitive` request carries `Aura-Proof`: an ECDSA signature by K_unlock over a canonical string
(method, path, SHA-256 of the body, token id, timestamp, random nonce). `admin` requests are signed by
K_presence. The server accepts a proof only if the signature verifies against the device's registered
key, the timestamp is within ±30 s of server time, and the nonce has not been seen within that window.
- A proof shows that **this phone's hardware signed while unlocked within the last ~40 s** (10 s
  class-key grace + 30 s window). That bounds T1 and T3-while-locked on the server, without trusting
  the client.
- `Aura-Access-Context` stays for `general` routes and as the native client's own pre-check. It is
  no longer sufficient for any `sensitive` or `admin` route.
- If clocks disagree, the server answers `proof_stale` with its time, and the client retries once.

### 3. Server-enforced lease for streamed turns (T5, T6)
A streamed turn starts with a proof and holds a **lease of 20 s**. While the app is unlocked and in
the foreground, the native client renews it every 8 s with
`POST /api/conversations/{id}/turns/{turn_id}/lease` (new proof). The server cancels the turn,
upstream call included, and stores it as `cancelled` when:
- the lease expires (the phone locked, so K_unlock cannot sign; or the app was suspended),
- the token is revoked or the device removed: the stream re-checks the token store (one `stat`, the
  existing mtime-based reload) **before every event and every heartbeat**, so revocation takes effect
  within one heartbeat interval (15 s) or at the next delta, whichever comes first,
- the client disconnects or cancels (ADR-0012).

Honest-client path, in addition: on lock or resign-active notifications the native layer cancels the
turn and the WebView hides pending text immediately. **Bounds, stated plainly:** with a cooperating
client, stop is immediate. With a non-cooperating client, the server stops within lease (≤ 20 s) +
class-key grace (≈ 10 s, Require Password = Immediately). Text already delivered to the device before
the lock is not recalled from it. KNOWN LIMITATION.

### 4. Privileged operations (T4)
| Operation | Class | Proof |
| --- | --- | --- |
| List, read conversations; send a turn (history in context) | `sensitive` | K_unlock |
| Delete one conversation | `sensitive` | K_unlock |
| **Delete all history** | `admin` | **K_presence** (Face ID / passcode prompt) |
| Register proof keys | `general` + once per token | — |
| Revoke devices, edit profiles | not in M1 (server CLI only) | — |

### 5. Browser / PWA clients (**OWNER** decision D-8)
A browser has no Secure Enclave and cannot prove its lock state. Proposed: tokens are issued with a
`--class` of `ios` (default; proofs required) or `browser`. A `browser` device may use `general`
routes only, so **no history in the browser in M1**. CI uses a separate test-only server
configuration, `AURA_TEST_ALLOW_UNPROVEN=1`, which accepts `browser` tokens on `sensitive` routes.
It is refused at start-up unless the provider is the fake adapter and the database is in a temporary
directory. Alternative: allow history in the browser with client-asserted state (weaker; not
recommended).

### 6. Other controls
- Per-device rate limits on turns and on proof failures. Repeated invalid proofs are logged (device
  id, route, reason; never the proof or the token).
- Audit log line for every `sensitive`/`admin` decision (no content).
- **App Attest** (attesting a genuine app binary) is deferred: it needs Apple's attestation service
  and certificate/CBOR verification on the server. Revisit before external distribution.

### 7. Server dependency for signature verification (**OWNER** decision D-3b)
The Python standard library cannot verify ECDSA. Proposed: `cryptography==51.0.1` (Apache-2.0 OR
BSD-3-Clause; adds `cryptography`, `cffi`, `pycparser`), using only `ec.EllipticCurvePublicKey.verify`.
pip-audit 2.10.1 of the pin (Security spike run
[49473104079](https://github.com/dlroqa/Aura/actions/runs/49473104079)): "No known vulnerabilities
found". Alternative without a
dependency: an HMAC key in the Keychain (`WhenUnlockedThisDeviceOnly`, stdlib `hmac` on the server).
It is weaker: once a compromised app has read the key while unlocked, it can keep signing while
locked, so it does not meet the owner's requirement for T3. **Not recommended.**

## Consequences
- Pairing gains a key-registration step. Existing paired installs (the gate build) re-register on
  first M1 launch, which is allowed once per token; M1-8 checks this together with Keychain
  persistence.
- Every `sensitive`/`admin` request costs one Secure Enclave signature (latency MEASURED at M1-1).
- Lock behaviour becomes server-verifiable instead of client-asserted, which closes ADR-0010 §3.3's
  limitation for `sensitive` routes.

## Verification
- pytest: token alone (any `Aura-Access-Context`) → 403 on every `sensitive`/`admin` route; bad,
  stale, replayed or wrong-key proofs → 403; `admin` with a K_unlock proof → 403; second key
  registration → 409; lease expiry cancels the turn and its upstream; revocation mid-stream ends the
  stream with `unauthorized` within one heartbeat; the test-only flag refused outside test
  configuration.
- XCTest (simulator, software P-256 stand-in where the Secure Enclave is unavailable, labelled as
  such): canonical string, signature format accepted by the server verifier (cross-checked in CI),
  proofs never in bridge payloads, lease renewal stops on lock and resign notifications.
- Device (owner): **M1-9** lock during a reply with the app's own cancellation disabled (diagnostic
  build switch); the server must end the turn within the stated bound. **M1-10** delete-all shows
  Face ID / passcode; cancelling the prompt deletes nothing. M1-6 / M1-7 as in `milestones/M1.md`.
