# Security and privacy

## Current controls (M0, VERIFIED by tests or CI config)
- No provider credentials exist in M0/M0.1 (device tokens: see below). `.gitignore` excludes `.env*`, keystores, `local.properties`.
- CORS allow-list (default: `https://localhost`, `capacitor://localhost`, Vite dev/preview
  origins); GET only; no credentials; unknown origins get no ACAO header and failed preflights.
- OpenAPI/docs endpoints disabled.
- Server binds `127.0.0.1` by default; Docker compose publishes on `127.0.0.1` unless `AURA_BIND` is set.
- Container runs as non-root (uid 10001), read-only root FS, `no-new-privileges`.
- Backend URL input accepts only `http(s)` without credentials, query or fragment.
- Android: `allowBackup="false"` (future transcripts/memories must not go to cloud backup implicitly).
- Mic probe: bounded (≤ 5 s), in-memory level stats only, nothing stored or sent.
- CI: actions pinned by SHA, `permissions: contents: read`. The only secrets in the project are the
  App Store Connect API key and team id, held as **environment secrets** of the protected
  `testflight` environment and used only by the manually dispatched `testflight` job; the key file is
  written with umask 077 to the runner temp dir and deleted in an `always()` step.
- `.gitignore` also excludes `*.p8`, `*.p12`, `*.mobileprovision`, `*.cer`.

## iOS (M0.1, VERIFIED by build/CI config; device behaviour pending)
- No App Transport Security exceptions: the iOS app does not allow plain-HTTP remote servers.
- Microphone: purpose string in `Info.plist`; permission requested only when a session starts;
  iOS microphone indicator + in-app "Microphone on" + activation tone; sessions bounded to 120 s;
  explicit end (button, "stop talking to Aura" intent); level statistics only — no audio buffer is
  retained, written or transmitted. Session reports record route **port types**, never device names.
- `StartConversationIntent` requires device authentication (`.requiresAuthentication`). The stop
  intent and the **experimental** `StartLockScreenCheckIntent` (ADR-0008) are allowed while locked.
  The experiment starts only the bounded, non-recording level check with a visible Live Activity and
  the system recording indicator; its policy must be re-decided before M1 (KI-019). No intent
  returns personal data. The Live Activity shows status and timing only, never conversation content.

## Backend authentication (ADR-0007, IMPLEMENTED server-side; VERIFIED by tests)
- Per-device bearer tokens (256-bit), stored as SHA-256 digests in a 0600 file on a volume; every
  `/api/*` route except `/api/health` requires one; fails closed; revocation is immediate.
- No token in logs, responses or URLs: query-string credentials rejected, uvicorn access log query
  strings redacted (tested against a real server process and in the CI container).
- Client sends a token only over HTTPS or to loopback (`credentialsAllowed`).
- Route access classes (ADR-0010, `access.py`): every `/api` route declares `public` (explicit
  allow-list: `/api/health` only), `general`, `sensitive` or `admin`; an unclassified route stops
  the app from starting. `sensitive`/`admin` answer 403 unless `Aura-Access-Context: unlocked`.

## M1 entry security gate controls (IMPLEMENTED on `milestone/m01-security-gate`; acceptance pending)
| Gate | Control | Automated evidence |
| --- | --- | --- |
| G-1 | iOS Keychain item (`AuraSecurity.swift`): generic password, `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`, not synchronisable; holds origin + token + device id/name | XCTest `KeychainCredentialStoreTests` (real Security framework, simulator) |
| G-2 | Token never persisted by the WebView: native pairing returns only state/origin/device; browser keeps it in memory only; `redirect: 'error'`, `credentials: 'omit'`, `cache: 'no-store'`; input cleared after submit; native client has no cookie store or URL cache | Playwright `pairing.spec.ts` (localStorage, sessionStorage, IndexedDB, Cache Storage, cookies, console, DOM — real server); Vitest `pairing.test.ts`; XCTest `testBridgeResultsNeverContainTheToken`, `testClientNeitherStoresNorSendsCookies` |
| G-3 | Pairing verifies `GET /api/session` before storing; credential bound to one `https://host[:port]` origin; requests only to the bound origin and fixed `/api/` paths; re-pairing replaces the binding; 401 deletes the credential (revoked); local unpair ≠ server revocation (`tokens revoke`) | XCTest pairing/origin/revocation/unpair tests; Playwright revocation + unpair tests; pytest revocation |
| G-4 | iOS: HTTPS-only origins, no ATS exception, no trust override (system certificate validation), redirects refused so `Authorization` is never forwarded | XCTest origin + redirect tests; `testInvalidCertificateIsRejected` against a self-signed TLS server in CI (must run, not skip); `scripts/check-transport-security.sh`; archive Info.plist check |
| G-5 | No unauthorised public exposure (approved gate text, `milestones/M0.1.md`): server bound to loopback; Tailscale Serve (not Funnel); not reachable on the LAN or outside the tailnet. **Temporary test deployment:** the existing tailnet policy is kept, so there is **no device-specific access restriction** (KI-027) | `docs/DEPLOYMENT.md`; `scripts/check-deployment.sh` on the Mac (owner); P-7 |
| G-6 | Android: no cleartext, no mixed content in any build type (ADR-0003 allowance removed; Android API 28+ default) | `scripts/check-apk-cleartext.sh` on debug **and** release APKs in CI; source check |
| G-7 | Lock-screen policy (ADR-0010): locked activation off by default; stop always allowed; sensitive/admin/settings need unlocked; unknown → locked | pytest `test_access_policy.py`; XCTest policy tests |
| G-8 | Every non-public route rejects missing, malformed, invalid and revoked tokens (routes enumerated from the app) | pytest `test_access_policy.py` |
| G-9 | iPhone ↔ deployed HTTPS endpoint | Owner device check P-1…P-7 (`DEVICE-TESTING-IOS.md`) |

KNOWN LIMITATIONS: the token is typed into the shared WebView once (it is passed straight to native
code and cleared from UI state); `Authorization` is an Apple "reserved" header that the system
"may ignore" — the device check P-1 (a 200 from `/api/session`) is the evidence that it is sent;
the access-context header is client-asserted (ADR-0010 §3). The browser/PWA path keeps no pairing
across reloads by design.

## M1A controls (ADR-0011…0016 rev. 2, ADR-0014 rev. 2.1; IMPLEMENTED on `milestone/m01-conversation`, device acceptance pending)
Labels: server and native behaviour VERIFIED by pytest/XCTest in CI (software keys in the simulator);
everything that depends on the Secure Enclave, the lock state or Face ID is **UNVERIFIED until M1-9 and
M1-10** on the owner's iPhone.
- **Proofs instead of the client-asserted header** for `sensitive`/`admin` routes: ECDSA P-256 over a
  canonical string (origin, method, path, body hash, token id, server epoch, timestamp, nonce,
  challenge). Server epochs (5 s rotation, ≤ 10 s validity) mean a proof cannot be signed in advance;
  nonces are registered after verification under a lock (no concurrent replay); proofs from before a
  restart are refused. `AURA_PUBLIC_ORIGINS` unset ⇒ no proof verifies (fail closed).
- **Keys:** K_unlock and K_presence in the Secure Enclave with explicit `WhenUnlockedThisDeviceOnly`;
  only Enclave key blobs are stored (Keychain, this device only). Simulator builds use software keys;
  the iOS workflow proves that code is absent from the device archive.
- **Enrollment:** a token alone cannot enroll keys. Single-use, 10-minute, 128-bit codes from the
  server CLI, typed into a native secure prompt; consumed atomically under a file lock; at most 5
  attempts; proof of possession of the new K_unlock. Gate tokens keep working for `general` routes and
  are not auto-enrolled. Revocation deletes the token and its keys.
- **Privileged operations** (delete all): K_presence proof over a single-use, operation-bound
  challenge, signed through a new `LAContext` with no reuse window.
- **Streams:** a per-turn lease timer independent of events; lease expiry anchored to the epoch of the
  renewing proof, so an earlier signature cannot extend a stream past *last signature + 20 s*; the
  token is re-checked every second and before every event and heartbeat. Bound for a
  non-cooperating client after locking: class-key grace (≈ 10 s, UNVERIFIED) + 20 s + 1 s.
- **Browser/PWA:** `general` routes only (no conversation history in the browser in M1).
- **No test bypass in production:** the package has no switch that accepts unproven requests; tests
  inject what they need through the app factory; CI checks the image sources and that the container
  refuses unproven access.
- **Provider keys** (none configured in M1A): key files mode 0600 only, never served, redacted from
  log handlers.
- **Tools:** the production registry is empty in M1A; confirmations are native and bound to the
  SHA-256 of the canonical arguments; the device recomputes that hash and declines what it cannot
  reproduce.

### What deleting a conversation means (ADR-0013 §5, KNOWN LIMITATION)
Deleting removes the conversation from Aura's database file (`secure_delete=ON` overwrites freed
pages; delete-all also runs `VACUUM`) and it can no longer be retrieved through Aura. It is **not a
forensic guarantee**: the rollback journal's blocks may remain on disk after it is unlinked; host and
volume backups (for example Time Machine on the temporary MacBook Air) and snapshots made earlier keep
their copies; SSDs and copy-on-write file systems (APFS) may retain old blocks; a third-party provider
(none in M1A) keeps prompts under its own policy. There is no application-level encryption at rest on
the server; host disk encryption is a deployment requirement.

## Temporary test deployment vs permanent production host (owner decision 2026-12-14)
- The owner's MacBook Air is a **temporary development and device-acceptance host**, not Aura's
  permanent production server. For gate testing the owner chose to keep the existing tailnet
  policy unchanged (no new grants, no tags, machine name kept).
- **This deployment is not device-isolated.** Under the existing policy, every device that can
  reach the Mac in the tailnet can reach Aura's HTTPS endpoint, not only the owner's iPhone. That
  includes every device signed in to the owner's account and any tagged device the policy allows.
  What still protects Aura there: every `/api/*` route except `/api/health` needs a paired device
  token (G-3, G-8); without one the answer is 401. Recorded as KI-027.
- Data rule for the temporary deployment: **diagnostic data only.** No real conversations, personal
  information or AI memory reach this host.
- **Permanent production host (requirement, not designed yet):** it must have a dedicated
  access-control architecture, for example a dedicated host whose tailnet access rules admit only
  the owner's approved client devices, verified by policy tests. Designing it needs owner approval
  and, if it changes the deployment decision in ADR-0007, an ADR.

## Future transports and inference traffic (requirements, not implemented)
- **Streaming HTTP (M1) / WebSocket (M2+):** made by the native client on the bound origin only,
  with the same redirect refusal and default certificate validation. `URLSessionWebSocketTask`
  accepts a `URLRequest` whose custom headers "remain unchanged for the handshake" (Apple), so the
  bearer token goes in the handshake header, never in the URL or a query string (the server already
  rejects `?token=`). Today the middleware **refuses every WebSocket connection under `/api`**
  (close code 1008, tested), and an unclassified WebSocket route stops start-up. Adding a WebSocket
  API requires authenticating the handshake in the same middleware, with tests, and an access class
  per message type.
- **CORS:** stays an allow-list of the bundled app origins; native requests carry no `Origin`. New
  methods (POST) and headers must be added to the allow-list explicitly, with tests.
- **Origin validation:** if the server is ever reachable under several host names, add an
  allowed-host check (`TrustedHostMiddleware`) for the deployed name.
- **Inference providers:** keys stay on the server; provider endpoints are never exposed to clients;
  SSRF protection for user-supplied endpoints; no conversation data before owner gate acceptance.

## Former M0 risk — plain HTTP to a LAN server (ADR-0003) — REMOVED by gate G-6
M0 set Capacitor `android.allowMixedContent: true` and `server.cleartext: true`, which made
`cap sync` write a main-source-set `network_security_config.xml` with
`cleartextTrafficPermitted="true"` for **every** build type (VERIFIED in `@capacitor/cli` 9 source).
Both options are removed; `cap sync` deleted the generated file and manifest reference. No debug
exception was kept: Android development also uses an HTTPS server (for example the Tailscale Serve
deployment), so no credential can travel over cleartext in any build.

## Secret scanning and dependency audits (`.github/workflows/security.yml`, IMPLEMENTED)
Runs on every push/PR to milestone branches and `main`, weekly, and on demand; `contents: read` only.
- **gitleaks 8.30.1** CLI (MIT; checksum-verified against the release checksum file) over the **full
  git history** with `--redact`; on findings a redacted SARIF is uploaded. First run 48285307156:
  10/10 commits scanned, no leaks.
- **actionlint 1.7.12** (MIT; checksum-verified) with shellcheck over all workflows: no findings.
- **npm audit**: shipped dependencies gated at `low` (0 findings). All dependencies incl. build tools:
  gated by `scripts/check-npm-audit.mjs` — fails on any advisory not reviewed in
  `security/npm-audit-accepted.json` or any critical one.
- **pip-audit** (pypa/gh-action-pip-audit v1.1.0) on the hashed `uv export` of all groups: 0 findings.
- Owner option: GitHub's built-in secret scanning and push protection (repository settings; the
  repository is public). Not enabled by the agent.

### Reviewed advisories (2026-12-09; all development/build-time only; nothing shipped)
| Package (path) | Severity | Advisories | Exposure | Remediation |
| --- | --- | --- | --- | --- |
| `tar` 7.5.24 (`@capacitor/cli` 9.1.1) | high (22 GHSAs: symlink escapes, PAX parsing, DoS) | listed in the accepted file | Used only by `cap add`/`cap sync`/`migrate` to extract Capacitor's **own** template archives shipped inside the integrity-locked npm package; no untrusted archive is processed. | No fix: latest `@capacitor/cli` (9.1.1) requires `tar ^7`, fixes are in 8.x. Forcing 8.x via `overrides` is a semver-major change inside the CLI — rejected. Re-check on each Capacitor release. |
| `glob` 11.1.0, `minimatch` 10.2.6/5.1.9 (`vite-plugin-pwa` 2.0.0 → `workbox-build` 7.4.1) | moderate (4 GHSAs: DoS, ignore-pattern bypass, escape mismatch) | listed | Build time, on repository-controlled patterns and files. | No fix: latest `workbox-build` requires `glob ^11`; npm's suggested "fix" is a downgrade to `vite-plugin-pwa` 1.1.0 — rejected. |

## Planned / gates
- **M1 entry gate:** implemented above; owner device checks and acceptance pending.
- **Permanent production host** with dedicated access control (see *Temporary test deployment vs
  permanent production host*).
- Android Keystore credential storage when Android is back in scope (pairing is iOS-native today;
  the Android shell uses the in-memory browser path).
- SSRF protection for user-supplied provider endpoints (M1); Android release signing with an
  owner-held keystore (before Android distribution); persistent Android development signing (KI-020).
