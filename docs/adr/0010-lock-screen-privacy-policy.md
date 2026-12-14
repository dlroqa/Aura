# ADR-0010: Lock-screen privacy and authorisation policy (gate item G-7)

Status: **ACCEPTED (owner, 2026-12-14)** — approved as written; direction set by the owner 2026-12-10.
Approval of this ADR is not acceptance of gate G-7 or of the M1 entry security gate (see *Owner approval*).
Written before any security-gate code, as the owner
required (2026-12-10). The design direction below was set by the owner; this ADR makes it precise
and enforceable. Supersedes the open question in KI-019.

## Context
- Aura can start a microphone session on a locked iPhone through `StartLockScreenCheckIntent`
  (`AudioRecordingIntent` + `LiveActivityIntent`, `.alwaysAllowed`, ADR-0008). Verified on a device,
  warm process only (L-2/L-3, KI-012). Today the session is an on-device level check: nothing is
  recorded or sent.
- From M1 on, Aura talks to a paired server holding conversation history and (M4+) personal
  memory. An authenticated server connection says only that **this device** was paired. It says
  nothing about **who is holding the phone**.
- Siri activation is not proof of owner identity: anyone with physical access to a locked iPhone
  can invoke intents that allow it (Apple: `.alwaysAllowed` runs without unlocking).
- VERIFIED FACT (Apple, `UIApplication.isProtectedDataAvailable`): "false if data protection is
  enabled and the device is currently locked"; true if unlocked or content protection is off.
- VERIFIED FACT (Apple): `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly` items are readable
  after the first unlock following a restart until the next restart, and never migrate to another
  device. `…WhenUnlockedThisDeviceOnly` items are readable only while unlocked.

## Decision

### 1. What is allowed while the device is locked
| Capability | Locked | Notes |
| --- | --- | --- |
| Start a voice session by explicit activation (Siri phrase, Shortcut, Action button) | Allowed **only if the owner enabled "Voice activation while locked"** (default **off**) | No continuous standby microphone. Bounded session duration unchanged |
| Stop / terminate a session (Stop intent, Live Activity dismissal, time limit) | **Always allowed, no authentication** | Existing independent paths preserved |
| General, non-sensitive AI conversation and spoken replies | Allowed (from the milestone that implements it; not M1) | No personal memory or history in the request context |
| Sensitive personal memories, private conversation history, sensitive data retrieval | **Denied** | Requires an unlocked, authenticated device |
| Consequential external actions (messages, purchases, calendar/home changes, …) | **Denied** | Requires authentication |
| Security settings, credential management, pairing / unpairing / server change, the lock-screen toggle itself | **Denied** | Only from the in-app UI, which requires an unlocked device |
| Disclosure of credentials or secrets | **Never** (locked or unlocked) | |
| Lock Screen / Live Activity content | Minimal session status only (state, elapsed time) | No transcript, no responses, no memory |

### 2. Authorisation state and default deny
The native layer computes an `AccessContext` for every request:
- `unlocked` — `isProtectedDataAvailable == true` **and** the app is active in the foreground.
- `locked` — `isProtectedDataAvailable == false`.
- `unknown` — anything else (background with protected data available, state not yet known,
  extension contexts). **Treated as locked for every decision.**

### 3. Classifying operations (how enforcement distinguishes general use from sensitive access)
Every server route declares an **access class** when it is registered; nothing is inferred from
request content:
- `public` — explicit allow-list (today: `/api/health`, which returns only service name, version,
  API version and feature flags). No credential.
- `general` — authenticated device; allowed in any `AccessContext` (e.g. `/api/session`, future
  general conversation turns that carry no history or memory).
- `sensitive` — authenticated device **and** `AccessContext == unlocked` (future: history listing,
  memory retrieval, conversation context that includes memory).
- `admin` — authenticated device **and** `unlocked` (future: device management, security settings).

Enforcement is layered:
1. **Native client (primary).** The native request layer refuses to send a request for a
   `sensitive`/`admin` route unless the current `AccessContext` is `unlocked`, and attaches
   `Aura-Access-Context: unlocked|locked|unknown` to every authenticated request.
2. **Server (defence in depth).** The auth middleware looks up the route's class. `sensitive` and
   `admin` routes answer **403** unless the header is exactly `unlocked`; a missing or unknown value
   is denied. A route with no declared class makes the application **fail to start** (CI test), so a
   new route cannot silently escape both authentication and the lock policy.
3. KNOWN LIMITATION: the header is asserted by the paired client, not proven to the server. It
   protects against a person holding a locked phone (the threat here), not against a compromised
   device or a stolen token. The token is already the device's full credential (ADR-0007).
4. Future conversation features (M2+) that run while locked must build their request context
   without `sensitive` data; the server must not attach history or memory to a turn whose context
   is not `unlocked`. This is a requirement on those milestones, recorded here.

### 4. KI-019 re-decision
`StartLockScreenCheckIntent` stays `.alwaysAllowed` (a locked start is impossible otherwise) but is
gated by the owner-controlled native setting **"Voice activation while locked"**, default **off**.
With the setting off, the intent starts nothing and returns an error that tells the user to enable
it in Aura's Settings. The setting is changed only from the in-app Settings screen. The intent
itself does not transmit anything in the gate; M1 adds no locked-screen conversation.
`StartConversationIntent` keeps `.requiresAuthentication`; the Stop intent keeps `.alwaysAllowed`.

### 5. Keychain accessibility choice
The paired-server credential uses `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`:
- a locked-screen activation (allowed by §1) can still make `general` requests while the device is
  locked after its first unlock; `WhenUnlocked…` would make every locked request fail;
- `ThisDeviceOnly`: never migrates to another device or another device's backup.
Trade-off (KNOWN LIMITATION): the credential is readable by Aura while locked. The policy in §1–§3,
not the Keychain class, is what keeps sensitive data from being returned while locked.

## Consequences
- The owner must enable "Voice activation while locked" once before L-2/L-3-style locked starts work
  again (this changes the accepted M0.1 default, deliberately).
- Each future route chooses an access class; tests enumerate the routes.
- Live Activity content stays minimal; any richer lock-screen content needs a new ADR.

## Verification (gate G-7)
- pytest: every `/api` route has a class; `sensitive`/`admin` answer 403 for `locked`, `unknown`
  and missing context, 200 for `unlocked`; `general` works in every context.
- XCTest: `LockScreenPolicy` decisions (setting off → locked start refused; stop always allowed;
  unknown → treated as locked; sensitive denied unless unlocked), `AccessContext` mapping.
- Device (owner): locked start refused with the setting off, accepted with it on; stop while locked.

## Owner approval (2026-12-14)
The owner approved this ADR **as written** on 2026-12-14, stating that they understand and accept the
lock-screen privacy policy (§1), the default-deny authorisation model (§2–§3), the Keychain
accessibility trade-off (§5) and the current threat-model limitations (§3.3: the access-context
header is asserted by the paired client; the token is the device's full credential).

This approval does **not** authorise: transmitting conversational data, merging the security-gate
branch, beginning M1, or distributing Aura (TestFlight or otherwise). Gate G-7 still requires the
device check P-6, and the gate as a whole requires separate owner acceptance.

## Future security requirements (owner, 2026-12-14; not in the current milestone's scope)
Recorded as binding requirements on later milestones. None of them expands the gate's implementation.
1. **Reassess authentication before sensitive capabilities.** Before implementing sensitive personal
   memory, private history retrieval or consequential external actions, reassess the authentication
   architecture, including stolen pairing tokens, compromised clients, credential revocation and
   stronger authentication for privileged operations. Record the outcome in a new ADR.
2. **Unlocked → locked transitions.** Future conversational milestones must test transitions from
   unlocked to locked during an active session, and show that sensitive context, pending responses
   and privileged operations cannot continue to expose private information after the device locks.
3. **Locked-screen voice activation stays explicitly opt-in** (default off; changed only from the
   in-app Settings of an unlocked device).
4. **Stopping Aura never requires unlocking** the device.
5. Approval of this ADR is not authorisation to transmit conversational data, merge the security
   gate, begin M1 or distribute Aura.
