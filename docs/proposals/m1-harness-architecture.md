# M1A–M1B lightweight harness: roadmap reconciliation and component placement (design record)

> **Superseded as the specification (2026-12-15, unified reconciliation).** The authoritative M1
> specification, scope lists, acceptance criteria, consolidated owner decisions and implementation
> plan are now in **`milestones/M1.md`**; the decisions are in ADR-0011…0017 **revision 2**. This file
> stays as the supporting design record (audit baseline §1, conflict resolutions §3, placement
> rationale §4, storage alternatives and detail §9) and as the decision trail of the first
> reconciliation. Where it differs from `M1.md` or an ADR revision 2, those win; in particular §5
> (scope and acceptance) and §7 (owner decisions) are replaced by `M1.md` §4–§5, §9 and §12.

> **Status: PROPOSED DESIGN, awaiting owner approval (2026-12-15).** Nothing here is implemented and
> nothing here approves ADR-0011…0017. It reconciles three owner directives of 2026-12-15 — the
> *Unified M1A–M1B Lightweight AI Harness* specification, the *Mandatory pre-implementation audit*
> and the *Master milestone roadmap* — with the repository on `milestone/m01-conversation`.
> Where the directives differ, the **later** one is followed and the difference is listed in §3
> (no silent choice). No application code, dependency, hosting, signing, Hermes or Tailscale change
> follows from this document. Labels per `ENGINEERING-RULES.md`.

## 1. Audited baseline (VERIFIED FACT: source, git, GitHub Actions)
| Area | What exists (path) | Evidence |
| --- | --- | --- |
| Backend | FastAPI app factory, `/api/health` with `features` flags (all false) and `api_version` (`server/aura_server/app.py`); env config (`config.py`); bearer middleware, hashed token store and CLI (`auth.py`, `tokens.py`); route access classes, start-up refusal of unclassified routes (`access.py`) | pytest 73 (`tests/unit/test_config.py`, `tests/integration/test_api.py`, `test_auth.py`, `test_access_policy.py`); CI [49473104227](https://github.com/dlroqa/Aura/actions/runs/49473104227) |
| iOS security | `ServerOrigin`, `KeychainCredentialStore`, `AccessContext`, `RouteAccess`, `LockScreenPolicy`, `LockActivationSetting`, `RedirectRefusingDelegate`, `SecureServerClient` (GET only), `PairingService` (`Aura/Security/AuraSecurity.swift`); `AuraPairingPlugin` | XCTest 21 `SecurityGateTests`, 3 Keychain tests; P-1…P-7 owner device checks |
| iOS session/audio | `AuraSessionController`, `SessionTypes` (`Aura/Session`), `NativeAudioSessionDriver`, `AudioLevels`, `ActivationTone` (`Aura/Audio`), Siri/App Shortcuts/lock-screen intents (`Aura/Intents`), Live Activity (`Aura/LiveActivity`, `AuraLiveActivity/`), `AuraSessionPlugin` | XCTest incl. session, Live Activity, stop-intent diagnostics; owner device acceptance 2026-12-10 (levels only, nothing recorded or sent) |
| Web UI | Hash routes Conversation/History/Memory/Settings (`apps/web/src/screens`), `NotYet` placeholders, `Pairing`, `NativeConversation`; `lib/backend.ts`, `pairing.ts`, `nativeSession.ts`, `micProbe.ts`, `theme.ts` | Vitest 31; Playwright 113 passed / 2 skipped, 5 browsers, axe, visual baselines |
| Android | Capacitor shell, `MainActivity.kt`, `AuraAudioProbePlugin.kt`, `AudioLevels.kt`; HTTPS-only (G-6) | CI debug + release build, unit, lint, APK cleartext check; device testing deferred (KI-020) |
| CI | `ci.yml` (web, backend, e2e, Android, container), `security.yml` (gitleaks, actionlint + shellcheck, npm/pip audit), `ios.yml` (build, XCTest/XCUITest, metadata, archive + ATS check, TestFlight job not authorised); all with `cancel-in-progress: true` | Run links in `PROJECT-STATE.md` |
| **Not implemented anywhere** | inference adapters, conversation turns, streaming, persistence/SQLite, personalization, memory, storage tiers, tools, internet access, STT/TTS | `git ls-files`: no such modules; `features` all false |

Planning records (PROPOSED, no code): ADR-0011…0014, `milestones/M1.md`, `proposals/backend-hosting.md`.
No earlier written "AI Harness Personalization plan" or "M1A/M1B" record exists in the repository;
their content here comes from the 2026-12-15 directives only (**disclosed assumption**).

## 2. M0–M8 status (master roadmap, reconciled)
| Milestone | Status | Basis |
| --- | --- | --- |
| M0 Foundation (v0.0.1) | **IMPLEMENTED AND ACCEPTED** (2026-12-10) | PR #1, tag `v0.0.1` → `827677b`; `milestones/M0.md` |
| M0.1 iOS readiness | **IMPLEMENTED AND ACCEPTED** as diagnostic foundation, with deferrals (KI-022 D-4a, KI-024 → M2, TestFlight, Android device tests) | `milestones/M0.1.md` *Owner acceptance* |
| M1 entry security gate G-1…G-9 | **IMPLEMENTED AND ACCEPTED** (2026-12-14) with conditions (G-5 temporary host only / KI-027; G-1 different-version upgrade pending → D-A1; KI-028) | PR #2 → `d32a6dd`; CI/Security/iOS on merge candidate and `main` ✓ |
| M1A Conversation infrastructure + harness foundation | **CURRENTLY IN DEVELOPMENT — planning and verification only; no code** | this document; ADR approval pending |
| M1B Personalized harness, storage tiers, internet, tools, first provider | **PLANNED** (after M1A acceptance) | §5 |
| M2 Streaming voice | PLANNED (voice termination mandatory, ADR-0009; KI-022/KI-024 carried) | `ROADMAP.md` |
| M3 Haru full-duplex | **BLOCKED** (no GPU host, KI-007) | — |
| M4 Advanced Lite Memory | PLANNED (reuses M1 memory interface and storage manager) | — |
| M5 Hands-free activation | PLANNED; **foundations partially implemented and accepted** (Siri App Intent, App Shortcuts, `AudioRecordingIntent` + Live Activity experiment, ADR-0008/0010) | M0.1 records |
| M6 Locked/screen-off operation | PLANNED; partial device evidence (KI-011, KI-012) | — |
| M7 Memorilla | **OPTIONAL**, BLOCKED (80 GB GPU, KI-007) | — |
| M8 Daily-use RC | PLANNED; TestFlight job exists but is not authorised | ADR-0006 |
| `M1.md` "tool use/agents (non-goal)", M1 row of `ROADMAP.md` | **SUPERSEDED — OWNER APPROVAL REQUIRED** (master roadmap puts tools in M1B) | §3 |

## 3. Conflicts between records and directives (owner decision needed for each)
| # | Conflict | Proposed resolution |
| --- | --- | --- |
| C-1 | `M1.md` §1: tool use is a non-goal; `ROADMAP.md`: M1 is one milestone | M1 subdivided into M1A/M1B (same v0.1.0); tools as a bounded single-loop router in M1B; `PRODUCT-REQUIREMENTS.md` non-goals (multi-agent, agent trees, workflow builders) unchanged |
| C-2 | Unified spec: harness "primarily within the native iOS environment", Swift routing, Tier 2 on the phone. Audit + master: "do not silently relocate server-side components", preserve the modular monolith | **Follow the later directives:** placement decided per component (§4); the harness stays in the FastAPI monolith; the iPhone gets only device-bound duties. A native-first placement is recorded in §8 as an alternative needing an ADR and approval |
| C-3 | Unified spec: all managers in M1A (with fakes). Master: M1A = infrastructure and interfaces; personalization, tiers, internet, tools and the first real provider in M1B | **Follow the master roadmap** (§5) |
| C-4 | `ROADMAP.md` M4 owns memory; ADR-0013 "history is not memory" | M1A defines the `MemoryProvider` interface + a null/fake provider; M1B adds basic explicit preferences and simple retrieval; M4 keeps FTS5, semantic retrieval, summarisation, dedup, evaluation. "History is not memory" stays a classification rule |
| C-5 | Cold tier "optional iCloud" vs server-side warm tier: a backend cannot write to the user's iCloud private database by itself (CloudKit server-to-server access to a user's private database: UNVERIFIED) | Cold tier is an `ArchiveStore` interface. iCloud implementation is **phone-bridged CloudKit records**, never a synced SQLite file (master §M1B); it needs an iCloud entitlement (signing change by the owner) and a feasibility spike, so it is M1B-conditional and may move to M4 (owner decision O-5). Fallback: encrypted server-side archive |
| C-6 | Master: "maintain offline access to appropriate local information" vs `M1.md` §6: no persistent client copy of history | Bounded, read-only, non-authoritative iPhone cache (class A, excluded from backup) in M1B, owner decision O-6; §9 |
| C-7 | Master §4: stable build and development backend separated; today one temporary backend serves the accepted gate build | Development deployments must not replace the accepted backend: separate compose project/port or host, `api_version` negotiation via the existing `/api/health`; feature flags via the existing `features` map. No infrastructure change without approval (O-11) |
| C-8 | `ARCHITECTURE.md` transport: "WebSocket … initial candidate" | ADR-0012 (SSE for M1) already proposes the revision |
| C-9 | `project.pbxproj` uses explicit file references; the owner keeps an uncommitted signing diff in it | New iOS files are few under §4 (native tool executor, confirmation UI, streaming bridge); group them to limit project-file edits. KNOWN RISK: merge conflict with the owner's local diff |

## 4. Component placement (PROPOSED DESIGN; existing modular monolith preserved)
| Component | Placement | Reuses | Reason |
| --- | --- | --- | --- |
| Conversation and Context Manager | Backend `server/aura_server/harness/` | ADR-0012/0013 designs | One harness for iOS, PWA, Android; history and provider keys already server-side |
| Inference interface + adapters | Backend `inference/` (ADR-0011) | — | Credentials stay server-side; Haru (M3) is a backend adapter |
| Memory interface (`MemoryProvider`) | Backend `memory/` | `ARCHITECTURE.md` memory adapter box | Lite Memory (M4) and Memorilla (M7, backend service) plug in here |
| Personalization Manager | Backend, preferences in the warm store; edited through `sensitive` routes | access classes | Model-independent instruction block per turn |
| Storage Manager: hot | Backend bounded in-process cache (TTL, size cap); iPhone in-memory open conversation | — | No extra service; full design §9 |
| Storage Manager: warm | Backend SQLite (ADR-0013) authoritative, schema versions and migrations; plus a bounded **read-only iPhone cache** (class A) for offline reading (O-6) | spike findings (SQLite 3.40.1) | One authority; §9 |
| Storage Manager: cold | `ArchiveStore` interface; null + fake in M1A; phone-bridged CloudKit records per O-5 | — | Optional; core never depends on it; §9 |
| Tool registry, validation, router | Backend `tools/` (single authority, server-side enforcement) | access classes, rate limits | Master: remote policies enforced server-side |
| Native tools (EventKit, device date/time, local confirmation) | iPhone executor in the app target; independently re-validates and re-authorises its own tools | `AccessContext`, `LockScreenPolicy` | Device-only capabilities; defence in depth |
| Consequential-action confirmation | **Native** iOS UI (not WebView), optional `LocalAuthentication` | — | WebView code cannot approve on its own |
| Internet gateway | Backend `internet/` (ADR-0017) | `httpx2` rules of ADR-0011 | Scraping and extraction off the phone |
| Security and permissions | Extend `access.py`, `auth.py` and `AuraSecurity.swift`; ADR-0014 | gate controls | No parallel security system |
| Client streaming | `SecureServerClient` streaming + `AuraConversation` plugin; browser `fetch` | ADR-0012 | Token never in WebView |

Turn flow: client sends a message → backend assembles context (history window under a character
budget, personalization block, retrieved memories) → adapter streams → on a tool call the backend
validates and authorises; remote tools run on the backend; native tools are sent to the iPhone as a
`tool.request` event, executed after native validation (and confirmation if consequential), and the
result is posted back → bounded loop (≤ 3 rounds, ≤ 4 calls each, deadlines, duplicate suppression)
→ reply streamed → retention policy (history row; memory only with user confirmation; internet
results temporary). External content is untrusted data; a taint flag forces confirmation for
`sendsData`/`changesState` tools and blocks memory writes after untrusted content enters a turn.

## 5. M1A / M1B scope (master roadmap) and acceptance (PROPOSED)
**M1A** (fake inference, synthetic data, no live provider): conversational UI wired; conversation and
session lifecycle; message handling and SSE streaming; harness orchestration; context-assembly
interface; `InferenceAdapter` + fake; `MemoryProvider` + null/fake; secure provider configuration
(profiles, key files, canary redaction); SQLite foundation with schema versions and migrations;
storage-manager and `ArchiveStore` interfaces; tool registry and execution interfaces with
deterministic test tools; cancellation, timeouts, errors, recovery; resource limits; ADR-0014
controls for history routes. Haru/Memorilla: interface points only, no runtime dependencies.
Automated acceptance: `M1.md` A-1…A-8 (fake adapter) plus: migration up/down-safety tests; storage
bounds and TTL; tool validation, unknown/unauthorised/malformed rejection, loop bounds, timeouts,
cancellation; native tool request round trip (XCTest, fake); feature flags hide unfinished
capabilities. Device (owner, synthetic): D-A1 install over the paired gate build (closes G-1
different-version limitation, M1-8); D-A2 synthetic conversation through the fake adapter end to end;
M1-4/M1-5/M1-6/M1-7 with the fake adapter.

**M1B** (after M1A acceptance and authorisation): personalization (preferences, instructions,
correction, deletion, retention); hot/warm policies and promotion/demotion; cold tier per O-5;
internet gateway with fake providers first, live providers after O-8; tool calling with approved
native and remote tools (O-7); first OpenAI-compatible provider (D-1) last, its streaming and
tool-call formats verified first (streamed `tool_calls` deltas: UNVERIFIED). Acceptance: the M1A
suites plus SSRF matrix, prompt-injection fixtures, canary credentials, offline/failure tests;
device M1-1…M1-10 and measurements (time to first text, tool latency, CPU, memory, data growth,
network bytes, energy/thermal) reported as MEASURED RESULTS. M1 completion = installable text
conversation app, v0.1.0.

## 6. Dependencies
M1A: `httpx2==2.18.1` promoted to runtime (D-3; locked and audited) only when the relay needs it
(fake adapter does not). ADR-0014 as written needs `cryptography==51.0.1` (D-3b). iOS: none (system
frameworks). M1B: no SDKs; providers through HTTPS adapters.

## 7. Owner decisions
O-1 approve the M1A/M1B subdivision (tool calling in M1B: **scope approved by the owner 2026-12-15**, §10) · O-2 approve
per-component placement of §4 (or request the §8 alternative) · ADR-0011…0014 (+ D-3, D-3b, D-8) ·
ADR-0015…0017 · O-5 iCloud cold tier: phone-bridged CloudKit in M1B (needs entitlement and spike) or
defer to M4 / server-side encrypted archive · O-6 read-only iPhone cache (§9, proposed: on in M1B) ·
O-12 accept storage Option C (§9) ·
O-7 M1B tool set · O-8 internet providers and query-confirmation default · O-10 M1A device checks ·
O-11 development vs stable backend separation · D-1, D-7, H-1…H-4 remain open.

## 8. Alternative recorded, not proposed: native-first harness
The unified specification's wording (harness core in Swift, warm SQLite on the iPhone with
`NSFileProtectionComplete`, stateless backend) would give physical lock enforcement for stored data
and keep history off the host, at the cost of relocating server-side responsibilities, an iOS-only
harness (PWA/Android without history), a second implementation for any future port, and conflict
with the master roadmap's backend-centred Memorilla/Haru integration. It needs a superseding ADR and
explicit owner approval; it is **not** pursued.

## 9. Three-tier storage: complete design for owner acceptance (PROPOSED DESIGN, 2026-12-15)
Requested by the owner before final architectural acceptance. Backend SQLite alone does **not**
meet the local-first and optional-iCloud objectives; this section says what does, and what does not.

### 9.1 Alternatives evaluated
| Option | Local-first / offline | iCloud fit | Single authority | Placement change | Verdict |
| --- | --- | --- | --- | --- | --- |
| A. Server SQLite only, nothing on the iPhone | ✗ nothing offline | Phone bridge needed anyway | ✓ | none | Insufficient for the objectives |
| B. iPhone SQLite authoritative (native-first, §8) | ✓ | ✓ natural | ✓ | relocates server components | Not proposed (directives; needs a superseding ADR) |
| C. **Server authoritative + bounded read-only iPhone cache + phone-bridged CloudKit archive** | ✓ read-only offline for cached items | ✓ CloudKit records, never a database file | ✓ one authority per record at any time | none (adds a client cache) | **Proposed** |
| D. Split authority by category (preferences on the iPhone, history on the server) | partial | partial | ✗ two authorities to reconcile | partial | Rejected: two-way sync with no clear owner |
| E. iCloud Drive copy of the SQLite file | — | — | ✗ | — | **Forbidden** (owner): actively written database files are never synced |
| F. Server writes to the user's iCloud (CloudKit web services) | — | possible | ✓ | — | Rejected: an iCloud credential on the server; server-side access to a private database UNVERIFIED |

### 9.2 Tiers, locations and lifecycles (Option C)
| Tier | Where | Holds | Lifecycle and bounds (proposed values; tuned after measurement) |
| --- | --- | --- | --- |
| **Hot — backend** | Aura server process memory only | Working context of in-flight turns, tool execution state, recent retrieval results, temporary internet results | Never written to disk. Size cap (proposed 32 MiB total, per-entry cap); TTL: turn state until the terminal event, retrieval 5 min, internet results 15 min; LRU eviction; purged on restart, device revocation and any delete of the related records |
| **Hot — iPhone** | App process memory (native), WebView display state | Open conversation, streaming buffer, native tool results, pending confirmations | Cleared on lock (`protectedDataWillBecomeUnavailable`), on memory warning, unpair and revocation |
| **Warm — authoritative** | Backend SQLite `aura.db` in the `aura-data` volume (ADR-0013 pragmas: rollback journal, `secure_delete`, `foreign_keys`) | Conversations, messages, preferences, personal memories (M1B basic), kept tool results, archive index, tombstones, change log | Single writer (server). Every record has `id`, `version`, `updated_at`. Retention: history until deleted (D-4); memories by user setting; nothing external is stored unless the user keeps it. Soft size budget → user prompt, never silent deletion |
| **Warm — iPhone cache (not authoritative)** | Separate small SQLite file in Application Support, `NSFileProtectionComplete`, excluded from device backup; `secure_delete=ON` set explicitly (simulator default is FAST; MEASURED, simulator SQLite 3.54.0 ≠ container 3.40.1) | Preferences snapshot and the most recently viewed conversations (proposed cap 20 conversations / 20 MiB); **no** memories in M1B | Read-only offline copy; filled read-through; refreshed with `GET /api/sync?since=<seq>` (`sensitive`); deleted on unpair, revocation, delete-all and schema mismatch (rebuilt from the server). Owner decision O-6 (proposed: on) |
| **Cold — optional** | User's iCloud **private database, CloudKit records** in a custom zone `AuraArchive`, written and read **only by the iPhone** | Archived conversations (one record per conversation bundle) | Off by default; enabled per user; core never depends on it. Requires an iCloud entitlement (a signing/provisioning change by the owner) and the CloudKit spike results (`encryptedValues`, zone deletion, quota and zone errors: report-only iOS step) |

### 9.3 Authority and record states
One authoritative location per record at any time; the server always keeps at least an index row.
`active` (warm) → `archiving` (server lease held by one iPhone) → `archived` (cold; server keeps a stub:
id, title, dates, CloudKit record name, checksum, size) → `restoring` → `active`; any state →
`deleted` (tombstone). The iPhone cache is never a source of truth and never writes back.

### 9.4 Promotion and demotion (policy table, data not code)
| Movement | Trigger | Notes |
| --- | --- | --- |
| hot → warm | Turn completion (messages); user "keep" on a tool/internet result; user-confirmed memory | Internet results never automatically; nothing promoted to memory without the user |
| warm → hot | Use (context assembly, retrieval) | TTL as above |
| warm → iPhone cache | Viewing a conversation; preferences on every sync | LRU within the cap |
| warm → cold (demote) | Conversation inactive longer than a user-set age (proposed default: off), cold enabled, not pinned; or user "archive now" | Two-phase: iPhone fetches bundle → writes CloudKit record → confirms record name + checksum → server replaces content with the stub (`secure_delete`). A failure at any step leaves the warm copy intact |
| cold → warm (promote) | User restore, or sending a new message in an archived conversation | iPhone fetches the record → server rehydrates and confirms → iPhone deletes the CloudKit record |
| Preferences, memories | Never archived in M1B | M4 decides memory tiering |

### 9.5 Synchronisation and conflicts
- Writes happen only on the server; the iPhone cache is read-only, so offline edits do not exist in M1
  (no offline write queue, no merge).
- Cache sync: monotonically increasing change-log sequence; deletions (tombstones) are applied before
  upserts; a gap or version mismatch drops and rebuilds the cache.
- Cold tier: the server's archive lease allows one iPhone to archive or restore a record at a time.
  If a CloudKit record exists for an `active` record (for example a crash after a restore), the server
  version wins and the iPhone deletes the stale record during reconciliation. If the server database
  was restored from an older backup, the iPhone can re-create missing stubs from the zone listing.

### 9.6 Offline and failure behaviour
| Situation | Available | Not available |
| --- | --- | --- |
| iPhone offline | Cached preferences and cached recent conversations (read-only) | Sending turns (inference is remote), uncached history, archived items, internet tools |
| Server unreachable, iPhone online | Cached items; archived items directly from iCloud (read-only) | Sending turns, uncached warm history |
| iCloud unavailable / quota exceeded | Everything except cold-tier archive/restore | Archive and restore (shown as unavailable; warm copy kept) |
| Device locked | Nothing conversational (ADR-0010; cache unreadable under class A) | — |

### 9.7 Encryption
In transit: HTTPS with normal validation (G-4). Warm: host full-disk encryption (permanent-host
requirement; application-level database encryption not in M1 — KNOWN LIMITATION; SQLCipher would be
a new dependency and is not proposed). iPhone cache: Data Protection class A, excluded from backup.
Cold: CloudKit `encryptedValues` for content fields (behaviour UNVERIFIED until the spike) and the
user's own Advanced Data Protection choice; the Aura server never receives iCloud credentials.

### 9.8 Retention and deletion propagation
- **Delete one:** server deletes the rows (`secure_delete`), writes a tombstone, purges hot entries;
  the initiating iPhone drops it from its cache at once, other devices at their next sync; if the
  record is archived, the tombstone stays `cold_delete_pending` until an iPhone confirms the CloudKit
  deletion (UI shows "pending iCloud deletion").
- **Delete all:** as above for every record, then `VACUUM`; the iPhone cache file is deleted; the
  whole `AuraArchive` zone is deleted (one operation, subject to the spike). Turning the cold tier off
  offers "delete archived iCloud items" first.
- **Not deletable by Aura (KNOWN LIMITATIONS):** host backups until rotated (H-3), provider-side
  copies (D-1), a cache on a device that never reconnects (protected by class A and the passcode; the
  token can be revoked, the file cannot be wiped remotely).

### 9.9 Backup, recovery, migration and rollback
- Warm backups: consistent snapshots with SQLite's online backup API (stdlib
  `sqlite3.Connection.backup`, present in the installed Python 3.14 — local source check; container
  confirmed by CI tests later), never a raw copy of the live file; encrypted, to the target chosen in
  H-3; restore → `PRAGMA integrity_check` tested in CI with synthetic data.
- Migrations: `schema_version` table, forward-only migrations each in one transaction, an automatic
  pre-migration snapshot, start-up refusal if the database is newer than the code (prevents a rollback
  from corrupting data). CI migrates synthetic fixtures of every earlier schema version.
- Rollback: redeploy the previous image + restore the pre-migration snapshot; data written after the
  migration is lost and this is stated before any release that migrates.
- iPhone cache: disposable, has its own version, rebuilt from the server.
- Compatibility: additive API changes within an `api_version`; clients check `/api/health`;
  capabilities shown only when their `features` flag is on.
- Stable use: until real data is authorised (D-7) every development database holds synthetic data
  only; the accepted stable build has no conversation storage to migrate.

### 9.10 Milestone placement
M1A: warm SQLite foundation (schema versions, migrations, backup/restore tests), storage-manager and
`ArchiveStore` interfaces, hot-tier caps, null archive. M1B: storage policies, deletion propagation,
iPhone cache (if O-6), CloudKit cold tier (if O-5 chooses M1B and the entitlement is approved;
otherwise M4). M4: memory tiering, summarisation and compression. M8: retention and recovery
validation on the device.

## 10. Owner decisions recorded (2026-12-15)
- **Approved (feature scope):** simple, permission-controlled tool calling becomes an **M1B feature
  requirement**: model-independent registry, structured definitions and argument validation,
  lightweight native device tools, remote internet and API tools, native confirmation screens for
  consequential actions, permission enforcement, execution limits, cancellation and timeouts, secure
  credential management, protection against untrusted results and retrieved instructions. **Not
  authorised:** unrestricted autonomous execution, arbitrary commands, heavyweight agent frameworks.
  This is scope approval only: ADR-0016/0017 remain PROPOSED and the M1A acceptance boundary stands.
- **Agreed in principle:** keep the modular-monolith backend; place components individually; keep
  interchangeable inference and memory-provider interfaces. ADR-0015 itself remains PROPOSED.
- **Clarification requested and answered in §9:** complete three-tier storage design.
- Milestone sequence confirmed unchanged: M1A infrastructure and interfaces with mock inference; M1B
  initial functional text conversation, personalization, storage, internet, tools; M2 voice; M3 Haru;
  M4 Lite Memory; M5 hands-free; M6 locked/screen-off; M7 optional Memorilla; M8 release candidate.
  Aura stays functional without Haru, Memorilla or the cold tier.
