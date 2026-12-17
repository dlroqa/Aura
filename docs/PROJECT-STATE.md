# Project state

| Field | Value |
| --- | --- |
| Current milestone | **M1A — Lightweight conversational harness foundation: AUTOMATED VALIDATION complete (steps 1–10), DEVICE ACCEPTANCE PENDING — step 11 procedure APPROVED (owner, 2026-12-15); KI-035/KI-036 validated; KI-037 ✓ on `3986e88`; KI-038 lifecycle correction (owner-approved) with measured failing-first evidence; A-6 two consecutive turns; KI-023b diagnostics; KI-039 credential hygiene (historical console exposure retained by owner decision) — final candidate `54cb67e` CI/Security/iOS ✓ (read-only reconciliation 2026-12-17: CI [49699946715](https://github.com/dlroqa/Aura/actions/runs/49699946715) · Security [49699946657](https://github.com/dlroqa/Aura/actions/runs/49699946657) · iOS [49699946751](https://github.com/dlroqa/Aura/actions/runs/49699946751), all attempt 1); step 11 in progress: D-A2 and **M1-1 ACCEPTED by the owner (2026-12-17; M1-1 only, not M1A)**; M1-2 procedure PROPOSED, not authorised** (`milestone/m01-conversation`, target `v0.1.0` together with M1B). **Owner authorisation 2026-12-15** (*Begin M1A Implementation*): ADR-0011…0017 rev. 2 **ACCEPTED**, `milestones/M1.md` **APPROVED**, O-10, D-3b (with conditions), KI-031-F and the O-11 requirement **APPROVED**; safeguards in `milestones/M1.md` §12.1. Sequence: M1A steps 1–10 → **stop before development deployment and iPhone installation** (step 11 procedure needs approval) → M1A acceptance → M1B. M1 entry security gate **ACCEPTED** 2026-12-14 and **merged** to `main` (`d32a6dd`) |
| Platforms | **iOS primary**, Android secondary, PWA |
| M3 directive | **Approved planning direction (owner, 2026-12-15); implementation deferred; technical acceptance pending.** Verbatim at `docs/proposals/m3-harukit-architecture.md` (4255 bytes, SHA-256 `0ba2e86a4e82ada730af54fbaacd08a15830cb17b4b463d5896c3bf16ed2d3fa`, matched the owner-verified original). No M3 implementation, HaruKit dependency or entitlement change is authorised; reconciliation into ROADMAP/ADR/M3 spec happens at a later authorised checkpoint |
| Version | 0.0.1 (accepted diagnostic foundation; annotated tag `v0.0.1` = tag object `e596a72` → merge commit `827677b` on `main`) |
| Branch | `milestone/m01-conversation` from `main` @ `d32a6dd` (merge commit of PR [#2](https://github.com/dlroqa/Aura/pull/2), 2026-12-15T05:14:15Z UTC; tree identical to tested head `6e0ca71`). `milestone/m01-security-gate` kept (not deleted) |
| Acceptance state | **DEVICE ACCEPTED — M0 + M0.1 accepted by the owner 2026-12-10** as the completed diagnostic foundation (not production readiness, not conversation, not completed security). Accepted release candidate `87b39c1`; verified docs head `eb40948`. All deferrals and open known issues preserved (KI-019, KI-020, KI-022 incl. D-4a FAILED, KI-023, KI-024, KI-025; TestFlight; Android device testing; R9 → M1 gate). Full record: `milestones/M0.1.md` → *Owner acceptance*. Earlier evidence: U-1…U-4 PASSED on `87b39c1`; retest 7 PASS / 2 FAIL / 1 AMBIGUOUS (`DEVICE-TESTING-IOS.md`) |
| Last accepted release | **v0.0.1** diagnostic foundation: PR [#1](https://github.com/dlroqa/Aura/pull/1) merged 2026-12-10 as merge commit `827677ba2ef85517bc969c432c73a94773497063` (application code identical to `87b39c1`); annotated tag `v0.0.1` (object `e596a7278eafe95660c527039bd1f089606dcc24`). No App Store, TestFlight or public distribution |
| Release candidate | **`87b39c1`** (KI-022 diagnostic build; docs-only commits after it). Automated validation: CI ✓ (48398465449), Security ✓, iOS ✓ 44/44 on code-identical `0b287f0` (48441090018); earlier iOS attempts hit KI-023. Previous: `705d875` (installed on the owner's iPhone) |
| M1 | Planning + verification authorised (owner, 2026-12-14); unified M1A/M1B reconciliation (owner, 2026-12-15); **M1A implementation authorised (owner, 2026-12-15)**. **Not authorised:** M1B before M1A acceptance, development deployment / iPhone installation before the O-11 procedure is approved, real conversational data (D-7), live inference or internet providers, TestFlight, new infrastructure, tailnet policy changes, teardown of the temporary backend (keep running). **One consolidated owner-decision table:** `milestones/M1.md` §12 (replaces the separate D-/O- lists). **Decided 2026-12-15:** M1A/M1B sequence, placement direction, tool calling in M1B (scope), browser without sensitive history in M1, storage Option C with the iPhone cache in M1B scope |
| M1 spike CI on `79977da` | CI [49476327014](https://github.com/dlroqa/Aura/actions/runs/49476327014) ✓ · Security [49476326966](https://github.com/dlroqa/Aura/actions/runs/49476326966) ✓ · iOS [49476327108](https://github.com/dlroqa/Aura/actions/runs/49476327108) ✗ **1 of 66 XCTest**: `testInvalidCertificateIsRejected` timed out (`-1001`) instead of a TLS rejection — KI-030, code identical to green `388ab06`; 4/4 XCUITest, archive + ATS check ✓; spike declarations captured. **Re-run attempt 2 ✓** (triggered by account `dlroqa`; commit `a7e386e` from a parallel agent session reports that session re-ran the failed job): 66/66 XCTest (`code=-1202`), 4/4 XCUITest, archive ✓ build 39.2, TestFlight skipped; KI-030 stays open (re-run pass ≠ resolution) |
| Reconciliation CI | `b062215`: CI/Security/iOS **cancelled** by the next push (`a7e386e`, a parallel session, 8 s later; cancel-in-progress). `a7e386e` (contains `b062215`): CI [49484208822](https://github.com/dlroqa/Aura/actions/runs/49484208822) ✓ 5/5 (pytest 73; Android APK check both APKs) · Security [49484208834](https://github.com/dlroqa/Aura/actions/runs/49484208834) ✓ 3/3 (actionlint accepts the new step) · iOS [49484208759](https://github.com/dlroqa/Aura/actions/runs/49484208759) ✗ **1 of 66 XCTest**: `testSessionsAreTimeBounded` (KI-031, no session code change); certificate test ✓ `code=-1202`; 4/4 XCUITest; SQLite probe: simulator SQLite 3.54.0, default `secure_delete` FAST. **Owner-authorised re-run attempt 2 ✓** 70/70 (KI-031 stays open; investigation: pre-existing host-app main-thread stalls, not workflow-induced). `68616dd`: CI [49488873308](https://github.com/dlroqa/Aura/actions/runs/49488873308) ✓ · Security [49488872598](https://github.com/dlroqa/Aura/actions/runs/49488872598) ✓ · iOS [49488873180](https://github.com/dlroqa/Aura/actions/runs/49488873180) ✓ |

## M1 entry security gate — verified status (GitHub Actions; latest head `cb7bef5`)
| Run | Commit | Result |
| --- | --- | --- |
| CI [48548577373](https://github.com/dlroqa/Aura/actions/runs/48548577373) | `2a69cb8` | ✗ e2e only: 6 Settings visual diffs caused by the intentional new *Security & pairing* card (inspected); all 107 other browser tests ✓ incl. 20 pairing tests. Baselines replaced from that run's CI actual images after inspection (`de04850`) |
| iOS [48548577309](https://github.com/dlroqa/Aura/actions/runs/48548577309) | `2a69cb8` | ✗ Swift compile error in `AuraSecurity.swift` (`extension Error` pattern match); fixed `30c0e4c` |
| **CI [48550094094](https://github.com/dlroqa/Aura/actions/runs/48550094094)** | **`30c0e4c`** | **✓ 5/5 jobs: transport-security source check ✓; Vitest 31; Playwright 113 passed / 2 skipped (visual baselines pass); pytest 73; Android debug + release build, unit, lint ✓ and G-6 APK check "no cleartext or mixed-content allowance" on both APKs; container ✓** |
| **Security [48550094166](https://github.com/dlroqa/Aura/actions/runs/48550094166)** | **`30c0e4c`** | **✓ 3/3 jobs (gitleaks full history, actionlint + shellcheck, npm/pip audit)** |
| **iOS [48550094100](https://github.com/dlroqa/Aura/actions/runs/48550094100)** | **`30c0e4c`** | ✗ **overall** — Swift build ✓; tests ✓ **70/70, 0 failures**: 66 XCTest (incl. 21 `SecurityGateTests`, 3 `KeychainCredentialStoreTests`, `testInvalidCertificateIsRejected` **ran and passed** against the CI self-signed TLS server: `AURA_TLS_REJECTION code=-1202`) + 4 XCUITest (incl. `testPairingCardRejectsInsecureServerAddress`). Then the *Launch screenshots* step failed: the simulator was `Shutdown` before the dark-mode switch (`SimError 405`, exit 149) after the light screenshot was written; so the unsigned archive and **archive ATS check did not run**. Classified as a simulator/runner failure (ENGINEERING HYPOTHESIS: all tests had passed; an app process cannot shut the simulator down). Not re-runnable by the agent token; the archive check must pass on the next iOS run (docs commit on identical code) before G-4 is complete |
| iOS [48554146871](https://github.com/dlroqa/Aura/actions/runs/48554146871) | `450391b` (docs only; code = `30c0e4c`) | ✗ KI-023: unit tests ✓ 66/66 (incl. `testInvalidCertificateIsRejected`); UI ✗ 1 of 4: `testLaunchRendersSharedUIAndNavigates` hung 247 s inside `app.launch()` (`AuraUITests.swift:28`, "does not have a process ID"); the other 3 UI tests ✓. Screenshots, archive and archive ATS check **skipped**. Workflow fix in the iOS workflow recovery commit (archive no longer depends on the simulator steps) |
| **CI [49292282605](https://github.com/dlroqa/Aura/actions/runs/49292282605)** | **`359f55b`** | **✓ 5/5 jobs: Vitest 31; Playwright 113 passed / 2 skipped; pytest 73; Android debug + release, G-6 "no cleartext or mixed-content allowance" on both APKs; transport-security source check; container ✓** |
| **Security [49292282356](https://github.com/dlroqa/Aura/actions/runs/49292282356)** | **`359f55b`** | **✓ 3/3 jobs (gitleaks full history, actionlint + shellcheck, npm/pip audit)** |
| **iOS [49292282558](https://github.com/dlroqa/Aura/actions/runs/49292282558)** | **`359f55b`** | **✓ every step. Tests 70/70, 0 failed, 0 skipped (66 XCTest incl. 21 `SecurityGateTests`, `testInvalidCertificateIsRejected` with `AURA_TLS_REJECTION code=-1202`; 4 XCUITest); App Intents metadata ✓; light + dark launch screenshots ✓; `ARCHIVE SUCCEEDED` (Release, arm64, CFBundleVersion 27.1); *Verify archive contents* ✓ incl. **no `NSAppTransportSecurity` in the archived app or widget `Info.plist`** (also checked by the agent in the `archive-info/` artifact); simulator app packaged. TestFlight job skipped (not authorised)** |
| **CI [49448392388](https://github.com/dlroqa/Aura/actions/runs/49448392388)** · **Security [49448392359](https://github.com/dlroqa/Aura/actions/runs/49448392359)** · **iOS [49448392259](https://github.com/dlroqa/Aura/actions/runs/49448392259)** | **`cb7bef5`** (docs only; code = `359f55b`) — **device-tested build** | **All ✓**: CI 5/5 (Vitest 31; Playwright 113 passed / 2 skipped; pytest 73; Android G-6 both APKs; container); Security 3/3; iOS 66 XCTest + 4 XCUITest, 0 failures, `AURA_TLS_REJECTION code=-1202`, archive ✓ (build 32.1) with archive ATS check ✓; TestFlight skipped (not authorised). Logs inspected |


Final per-item status (G-1…G-9 met; P-1…P-7 PASS; E-1 PASSED, E-2 RESOLVED, E-3 PASSED): `HANDOFF.md` → *Evidence reconciliation E-1…E-3*.
Earlier readiness per item: `HANDOFF.md` → *G-1…G-9 acceptance readiness
report*. Traceability: `REQUIREMENTS-TRACEABILITY.md` rows AURA-GATE-G1…G9.

## Implementation status
M0: see `docs/milestones/M0.md`. M0.1 requirement table R1–R13: `docs/milestones/M0.1.md`.
**M1A (2026-12-15): steps 1–10 IMPLEMENTED, AUTOMATED VALIDATION complete on `7f2a1f4`; DEVICE
ACCEPTANCE PENDING (step 11 not authorised yet).** Text conversation with the **fake provider only**
(synthetic data), on iOS only (the browser has no history, D-8): streaming, history, delete one/all,
cancellation, leases, Secure Enclave proof keys with CLI enrollment (simulator: software keys), tool
interfaces with empty production registries. Not implemented: real provider, internet, enabled tools,
personalization, memory retrieval, iPhone cache, CloudKit (M1B); voice replies (M2); wake word (M5).
Acceptance matrix: `REQUIREMENTS-TRACEABILITY.md` → *M1A acceptance audit*.

| Step | Final commit(s) | Status |
| --- | --- | --- |
| KI-031-F | `6efc711` | ✓ CI/Security/iOS |
| 1 Storage | `6401154` (defect KI-033 fixed in `16c761f`) | ✓ |
| 2 Inference contract, fake, configuration | `193ab0d` | ✓ |
| 3 Memory, tiers, tool interfaces | `0e98547` | ✓ |
| 4 Context, orchestration | `f8168da` | ✓ |
| 5 Authentication (ADR-0014 rev. 2.1; `cryptography==51.0.1`) | `8c47307` | ✓ (rev. 2.1 owner review requested) |
| 6 Routes + SSE | `64c8dc6` | ✓ (attempt 2; attempt 1 external apt 403) |
| 7 iOS security bridge | `c7761be`, `c550a93` | ✓ (after fixture/gitleaks fix) |
| 8 iOS streaming bridge | `224bbd9`, `a39cd72`, `05c9710`, `d14fa26` | ✓ (after 3 fixes) |
| 9 Shared UI | `01299e4`, `9b840c9` | ✓ (after lint fix) |
| 10 Evidence, audit corrections | `dd3fe31`, `16c761f`, `7f2a1f4` + docs | ✓ on `7f2a1f4` |
| 11 prep | `d9129d5`, `a8fab23`, `0ac6f35` | Security ✓, iOS ✓ (diagnostic isolation verified); CI ✗ KI-035 (run 49667759542) |
| KI-035 schema migration 2 | `fc08280`, `879f69e` (KI-036) | CI ✓ [49682291339](https://github.com/dlroqa/Aura/actions/runs/49682291339) (pytest 318), Security ✓; iOS ✗ [49682291573](https://github.com/dlroqa/Aura/actions/runs/49682291573) (KI-037 test defect + KI-023b A-6 launch) |
| KI-037 test correction | `0f8e85c` | ✓ CI/Security/iOS on `3986e88` ([iOS 49691202783](https://github.com/dlroqa/Aura/actions/runs/49691202783): 102/102) |
| KI-038 failing-first tests | `3317b86`, `9b1902a` | iOS [49695393120](https://github.com/dlroqa/Aura/actions/runs/49695393120): 9 KI-038 tests failed as designed, 2 guards passed; unexpected KI-023c UI failure |
| KI-038 fix, A-6 two turns, KI-023b diagnostics, KI-039 masking | `2397b75`…`bf9fdc7` + docs; final candidate `54cb67e` | ✓ CI [49699946715](https://github.com/dlroqa/Aura/actions/runs/49699946715) · Security [49699946657](https://github.com/dlroqa/Aura/actions/runs/49699946657) · iOS [49699946751](https://github.com/dlroqa/Aura/actions/runs/49699946751) (109 XCTest + 4 XCUITest, all 11 KI-038 tests, A-6 `complete=2`; pytest 330; Playwright 138/2 skipped; gitleaks no leaks) |
| R-2 corrections (KI-043…KI-051, A-6) | `193c543`…`1fb0911` + docs (local until the authorised push) | Implemented and independently reviewed; local pytest 556/0, Vitest 53; GitHub Actions verification: `HANDOFF.md` → *Stage R-2*. Deployed candidate stays `54cb67e` (not redeployed); M1-2 on hold |
| 11 Dev backend + device acceptance | `54cb67e` (deployed candidate; docs local) | **IN PROGRESS** (owner-guided): Mac preflight ✓; dev deployment steps 1–5 ✓, step 6 INCOMPLETE (KI-040, IPv4-only exception); D-A1(a) ✓, D-A1(b) ✓, D-A2 ✓ (corrected stale-epoch rule, KI-041; **owner-accepted 2026-12-16**) — all with recorded limitations; G-1 version-upgrade condition OPEN; **M1-1 authorised**: Step 1 prerequisites ✓, Step 2 profile selection (`synthetic-slow`, in-place edit, dev-only restart) ✓, **closure confirmed (owner, 2026-12-17)**; Step 3 streaming test 3-0…3-8 ✓; **M1-1 ACCEPTED (owner, 2026-12-17)** with recorded limitations; KI-042 host-sleep limitation; R2 deferred (`synthetic-slow` stays active); M1-2 procedure PROPOSED, not authorised; remaining matrix rows open (`HANDOFF.md`) |

## Verified build & test status (GitHub Actions — authoritative)
| Run | Commit | Result |
| --- | --- | --- |
| CI [48227310307](https://github.com/dlroqa/Aura/actions/runs/48227310307) | `330b2dc` | M0: 5/5 jobs ✓ (Playwright 93 passed / 2 skipped) |
| iOS [48270742074](https://github.com/dlroqa/Aura/actions/runs/48270742074) | `32cd10f` | ✗ build: test targets had no product name (fixed `7e183ed`) |
| iOS [48272171908](https://github.com/dlroqa/Aura/actions/runs/48272171908) | `7e183ed` | ✗ Swift compiled; 2 test failures: **duplicate-session race** found by `testConcurrentStartsCreateOneSession` (fixed `cb9d36b`) + UI button query |
| iOS [48275803552](https://github.com/dlroqa/Aura/actions/runs/48275803552) | `cb9d36b` | ✗ 19/20: mic button exposed as Switch (`aria-pressed`) (fixed `fa8871c`) |
| **iOS [48279674552](https://github.com/dlroqa/Aura/actions/runs/48279674552)** | **`fa8871c`** | **✓ 20/20 tests (18 XCTest + 2 XCUITest), 0 skipped; App Intents metadata ✓; unsigned archive ✓** |
| **CI [48279674489](https://github.com/dlroqa/Aura/actions/runs/48279674489)** | **`fa8871c`** | **✓ web, backend, e2e (browser visual baselines unchanged), Android, docker** |

| **Security [48285307156](https://github.com/dlroqa/Aura/actions/runs/48285307156)** | `9b714ca` | ✓ first run: gitleaks 10/10 commits no leaks; actionlint clean; npm prod 0; full npm 5 pkgs (dev-only) reported; pip-audit 0 |
| iOS [48286548821](https://github.com/dlroqa/Aura/actions/runs/48286548821) | `01fc7ea` | ✗ Live Activity experiment compiled, extension embedded, 32/33: `testIntentPoliciesMatchTheDesign` pinned 2 shortcuts (design deliberately → 3; test updated + strengthened `705d875`) |
| **CI [48289831782](https://github.com/dlroqa/Aura/actions/runs/48289831782)** | **`705d875`** | **✓ 5/5 jobs: pytest 37, Vitest 20, Playwright 93 passed / 2 skipped (baselines unchanged), Android, container incl. auth smoke test** |
| **Security [48289831852](https://github.com/dlroqa/Aura/actions/runs/48289831852)** | **`705d875`** | **✓ gitleaks 15/15 commits, no leaks; actionlint clean; npm prod 0; full npm: 26 reviewed GHSAs, 0 new; pip-audit 0** |
| **iOS [48289832184](https://github.com/dlroqa/Aura/actions/runs/48289832184)** | **`705d875`** | **✓ 33/33 tests (0 skipped) incl. 12 Live Activity coordinator tests and a real-ActivityKit simulator test; metadata incl. lock-screen intent; archive: app + `AuraLiveActivity.appex` (0.0.1, build 8.1)** |
| CI [48398465449](https://github.com/dlroqa/Aura/actions/runs/48398465449) | `87b39c1` | ✓ 5/5 jobs (Node v24.22.3): Vitest 24 (20 + 4 new), Playwright 93 passed / 2 skipped (baselines unchanged), pytest 37, Android, container |
| Security [48398465289](https://github.com/dlroqa/Aura/actions/runs/48398465289) | `87b39c1` | ✓ |
| iOS [48398465370](https://github.com/dlroqa/Aura/actions/runs/48398465370) | `87b39c1` | ✗ **43/44**: Swift compiled; 41/41 XCTest incl. 10 new `StopIntentDiagnosticsTests`; UI 2/3 — new diagnostics UI test ✓ (screenshots inspected), unchanged `testLaunchRendersSharedUIAndNavigates` ✗ at `app.launch()`: XCTest never attached, app idle per spindump (KI-023). Re-run/dispatch refused to the agent token (HTTP 403) |
| **iOS [48441090018](https://github.com/dlroqa/Aura/actions/runs/48441090018)** | **`0b287f0` (docs; code = `87b39c1`)** | **✓ 44/44, 0 skipped: 41 XCTest incl. 10 `StopIntentDiagnosticsTests`; 3 XCUITest incl. diagnostics panel + copy; metadata ✓; unsigned archive build 14.1; simulator app `aura-14.1-simulator-0b287f08a853.app.zip` sha256 `a11ca61e…5afca9c` (simulator only)** |
| **iOS [48457057213](https://github.com/dlroqa/Aura/actions/runs/48457057213)** · **CI [48457057225](https://github.com/dlroqa/Aura/actions/runs/48457057225)** · **Security [48457057323](https://github.com/dlroqa/Aura/actions/runs/48457057323)** | **`371bafa` (docs; code = `87b39c1`, `git diff` outside docs empty)** | **All ✓: iOS 44/44 (41 XCTest + 3 XCUITest, log-inspected), TestFlight job skipped (not authorised); CI 5/5 incl. Android (Maven 429 cleared); Security **3/3** jobs (dependency audit, workflow lint, secret scan; an earlier draft said 4 — corrected after `gh run view`)** |
| **iOS [48475384316](https://github.com/dlroqa/Aura/actions/runs/48475384316)** · **CI [48475384339](https://github.com/dlroqa/Aura/actions/runs/48475384339)** · **Security [48475384407](https://github.com/dlroqa/Aura/actions/runs/48475384407)** | **`eb40948` (docs; code = `87b39c1`)** | **All ✓ (owner-reported independent verification): iOS job 148909546819 41 unit + 3 UI tests, 0 failures, archive ✓, TestFlight skipped; CI 5/5 incl. Android; Security 3/3** |
| **iOS [48472993081](https://github.com/dlroqa/Aura/actions/runs/48472993081)** · CI [48472993125](https://github.com/dlroqa/Aura/actions/runs/48472993125) · **Security [48472993060](https://github.com/dlroqa/Aura/actions/runs/48472993060)** | `79943af` (docs: U-series; code = `87b39c1`) | iOS ✓ 44/44 (41 XCTest + 3 XCUITest, 0 failures, log-inspected), archive ✓, TestFlight skipped (not authorised); Security ✓ 3/3; CI ✗ **Android only**: Maven Central HTTP 429 during dependency resolution (external, as on `0b287f0`); web, backend, e2e, container ✓. Re-run refused to the agent token ("Resource not accessible by integration") |
| CI [48441089968](https://github.com/dlroqa/Aura/actions/runs/48441089968) | `0b287f0` (docs) | ✗ Android only: Maven Central HTTP 429 (Too Many Requests) during dependency resolution — external; web/e2e/backend/container ✓; Android ✓ on `87b39c1` and `2826dba`. Security 48441089987 ✓ |
| iOS [48436695638](https://github.com/dlroqa/Aura/actions/runs/48436695638) | `2826dba` (docs; code = `87b39c1`) | ✗ 43/44: 41/41 XCTest ✓; launch UI test ✓, diagnostics UI test ✓; mic UI test ✗ — WebView accessibility tree empty after relaunch (KI-023). CI 48436695717 ✓, Security 48436695673 ✓ |
| iOS [48328334550](https://github.com/dlroqa/Aura/actions/runs/48328334550) | `84b83f7` (docs; code = `705d875`) | ✗ (previously unrecorded) 31/31 XCTest ✓, both UI tests ✗ at launch — **same failure before the KI-022 change** → KI-023 is pre-existing |

iOS run 48289832184 (`705d875`): SDK interface lines printed for `AudioRecordingIntent` (iOS 18.0),
`LiveActivityIntent`, `supportedModes` (26.0), `Activity.request(attributes:content:pushType:)`,
`end(_:dismissalPolicy:)`. Archive: `io.github.dlroqa.aura` + `io.github.dlroqa.aura.LiveActivity`,
both 0.0.1 / 8.1, MinimumOSVersion 26.0, `NSSupportsLiveActivities` true, extension point
`com.apple.widgetkit-extension`, arm64. Simulator app `aura-8.1-simulator-705d8758965d.app.zip`
sha256 `cc7c6dca…c74d334c` (**simulator only**). Launch screenshots render the same UI as `fa8871c`.

iOS run 48279674552 details (from logs): Xcode 27.2 (27B52), Swift 6.4.2, macOS 27.0.1, iPhone 17
simulator iOS 27.2. `Metadata.appintents` contains `StartConversationIntent`, `StopConversationIntent`
and both "Talk to" / "Start a conversation with" phrases. Unsigned Release archive: bundle id
`io.github.dlroqa.aura`, version 0.0.1, build 4, MinimumOSVersion 26.0, display name Aura,
`UIBackgroundModes` audio, microphone purpose string present, arm64. This Xcode's `xcodebuild -help`
lists `-authenticationKeyPath/-ID/-IssuerID`, `-allowProvisioningUpdates` and `app-store-connect`.
Simulator UI test: mic button → native session **started** on simulated input and ended by the user
(screenshots `ios-session-active`, `ios-session-ended`); the level meter stayed empty. This is **not**
microphone, Siri or lock evidence.

Artifacts (run 48279674552): `ios-screenshots-<sha>` (UI-test screenshots of all screens and the
session, launch light/dark), `ios-test-results-<sha>` (xcresult, logs, `Metadata.appintents`,
archive Info.plist), `aura-ios-simulator-app-<sha>` (`aura-4-simulator-fa8871cc3048.app.zip`, sha256
`86eccdea…76915`; **simulator only, not installable on an iPhone**).

Not run anywhere: Siri, real microphone, locked device, lock-screen microphone start, Live Activity on
an iPhone, Bluetooth, TestFlight upload, signed build, HTTPS deployment, Android emulator, benchmarks.

## Device acceptance
M1 entry security gate: **P-1…P-7 PASS** (owner-reported 2026-12-14 on `cb7bef5`; `DEVICE-TESTING-IOS.md`).
**ACCEPTED by the owner 2026-12-14** with recorded conditions (`milestones/M0.1.md`). Evidence gaps closed 2026-12-14 (owner-reported): E-1 PASSED (same-build
install-over credential persistence; not a different-version upgrade), E-2 RESOLVED (Let's Encrypt
YE1, expires 2027-03-03), E-3 PASSED (admin console; KI-027 stands). M0 + M0.1:
**ACCEPTED (owner, 2026-12-10)** for the diagnostic foundation on `87b39c1`. Row-level evidence and
statuses stay as recorded in `DEVICE-TESTING-IOS.md` (FAILED / AMBIGUOUS / NOT RUN rows are not
changed by acceptance). Android device testing remains deferred.

## Blockers
- TestFlight: **deferred until needed** (owner decision 2026-12-10; Xcode install is the fallback). Setup when needed: App IDs (`io.github.dlroqa.aura`, `…aura.LiveActivity`), App Store Connect
  record, API key (Admin role per forum reports, UNVERIFIED), `testflight` environment (does not exist
  yet) — and per-run upload authorisation.
- M1 entry security gate (KI-021): **accepted by the owner 2026-12-14** (conditions: G-5 temporary
  diagnostic host only, KI-027; M1-8 different-version upgrade check; KI-028 before permanent hosting). The
  temporary backend stays deployed (owner instruction 2026-12-14: do not tear down yet). ADR-0010 **approved by the owner 2026-12-14** (as written, plus recorded future requirements; not gate acceptance).
- Repository description/topics: the agent token gets HTTP 403 ("Resource not accessible by
  integration"); owner sets them manually (`HANDOFF.md`).
- Android persistent development signing not done (KI-020) — **explicitly deferred** with Android device testing; required before Android distribution.
- Haru / Memorilla execution needs a GPU host (KI-007). Not needed for M0/M0.1.

## Remaining M0.1 exit items (2026-12-10, after owner scope decisions)
Exit criteria: `docs/milestones/M0.1.md` (updated 2026-12-10).
- Criterion 1 (iOS CI green on the RC): **met** (iOS 48457057213, code = `87b39c1`).
- Criterion 3 (R9): **met by scope decision**: moved to the M1 entry security gate; holds only while
  M0.1 stays diagnostic-only. Not completed security work.
- Criterion 4 (KI-022 disposition): **met by scope decision** (Siri-voice stop → M2; D-4a kept FAILED).
- Criterion 2: **met** (2026-12-10). U-1, U-2, U-3a, U-3b PASSED (owner-confirmed observations, no
  screenshots; U-3b on the real update `705d875` → `87b39c1`). U-4 PASSED (instrumented: two probe
  reports, RMS +47.6 dB, peak +55.2 dB when speaking). Optional, not required by any criterion: S-5
  owner status (D-5b evidence exists), L-5 Live Activity content confirmation.
- Criterion 5: **open**. Owner acceptance recorded here. Merge, tag and M1 then each need separate
  authorisation.

Deferred by owner decision 2026-12-10: Siri-voice termination → M2 (mandatory Aura-owned voice
termination); KI-024 → M2; TestFlight → when needed; Android device testing + KI-020 → before Android
distribution; KI-025 diagnostics → removed or restricted before external distribution. Still open:
KI-023 (CI flake), KI-019 (decided inside gate item G-7), KI-014/KI-017 (M5/M6 hardening).

## Immediate next action
Agent (2026-12-17, Stage R-1B verified): checkpoint `089e8bf` pushed (owner-authorised fast-forward). CI
[50052221903](https://github.com/dlroqa/Aura/actions/runs/50052221903) ✗ exactly the 37 intended pytest failures
(382 tests, 0 errors); Security [50052222009](https://github.com/dlroqa/Aura/actions/runs/50052222009) ✓; iOS
[50052222029](https://github.com/dlroqa/Aura/actions/runs/50052222029) ✗ exactly the 3 intended XCTest failures
(122/119/3; A-6 ✓). **Waiting for the owner:** R-2 authorisation and the decisions in `HANDOFF.md` → *Stage R-1B
verification*. No production correction, deployment, Mac/iPhone change, M1-2 or M1B is authorised.

Previous next action (superseded 2026-12-17 by Stage R-1B verification):
Agent (2026-12-17, Stage R-1B prepared): KI-045 and KI-046 failing-first tests committed locally (`00e926d`,
`976aa10`, review nits `fe7cf80`, `fdd75b3`; tests only); local full suite 37 failed / 345 passed (7 R-1 + 12
KI-045 + 18 KI-046), 7 / 375 with the scratch validation fixes. Proposed push = `8c319f2` + these four commits +
the R-1B documentation commit. **Waiting for the owner:** R-1B push authorisation. No production correction,
workflow change, deployment, Mac/iPhone change, M1-2 or M1B is authorised (`HANDOFF.md` → *Stage R-1B preparation*).

Previous next action (superseded 2026-12-17 by Stage R-1B preparation):
Agent (2026-12-17, Stage R-1 verified): failing-first checkpoint `81dbb30` pushed (owner-authorised fast-forward);
CI [49981614861](https://github.com/dlroqa/Aura/actions/runs/49981614861) ✗ exactly the 7 intended pytest
failures (333 passed); Security [49981614833](https://github.com/dlroqa/Aura/actions/runs/49981614833) ✓; iOS
[49981614918](https://github.com/dlroqa/Aura/actions/runs/49981614918) ✗ exactly the 3 intended XCTest failures
(Swift compiled; 122/119/3; A-6 ✓). Contract APPROVED, not implemented. New findings KI-045 (expired-lease
renewal) and KI-046 (orphaned turn on unexpected exception) recorded. Local docs commit after `81dbb30` is not
pushed. **Waiting for the owner:** Stage R-2 authorisation and the decisions listed in `HANDOFF.md` → *Stage R-1
verification*. No production correction, deployment, Mac/iPhone change, M1-2 or M1B is authorised.

Previous next action (superseded 2026-12-17 by Stage R-1 verification):
Agent (2026-12-17, Path B resolution, owner authorisation *Path B Resolution Authorization*): `ee54363` is on
`origin` (its push ran CI [49962866991](https://github.com/dlroqa/Aura/actions/runs/49962866991) ✓, Security
[49962867030](https://github.com/dlroqa/Aura/actions/runs/49962867030) ✓, iOS
[49962866970](https://github.com/dlroqa/Aura/actions/runs/49962866970) ✗ attempt 1, preserved, not re-run).
KI-043 (lease/terminal race, confirmed from source) and KI-044 (second-turn transport failure, stale keep-alive
reuse supported, not established) recorded in `KNOWN-ISSUES.md`. **Stopped at the Stage R-1 checkpoint proposal**
(`HANDOFF.md` → *Path B resolution — Stage R-0/R-1*): the renewal `404` is ambiguous, so an unambiguous
`409 turn_ended` contract is PROPOSED; failing-first tests prepared in the working tree (not committed, not
pushed). **Waiting for the owner:** contract approval and push authorisation of the test-only checkpoint. Not
authorised: production fixes before failing-first evidence, re-running run 49962866970, deployment, Mac/iPhone
changes, M1-2, M1B. M1-1 stays accepted; M1A stays unaccepted.

Previous next action (superseded 2026-12-17 by Path B resolution):
Agent (2026-12-17, docs only): **owner accepted M1-1 and confirmed Step 2 closure** (M1-1 only; not M1A acceptance,
security-gate completion, production readiness or M1B). Record, corrections and provider decisions (R2 deferred;
`synthetic-slow` kept for M1-2; fresh pre-R2 baseline when R2 runs): `HANDOFF.md` → *M1-1 owner acceptance*. GitHub
Actions on the deployed candidate `54cb67e` reconciled read-only (all ✓); the documentation head is local only (not
pushed, no runs). **Waiting for the owner:** (1) approval of a documentation checkpoint push; (2) authorisation of
M1-2 (procedure PROPOSED in `HANDOFF.md`). Not authorised: M1-2 execution, conversations, provider restore,
restarts, evidence deletion, application or infrastructure changes, push, merge, release, M1B. M1A stays unaccepted.

Previous next action (superseded 2026-12-17 by M1-1 acceptance):
Agent (2026-12-16, step 11 in progress): D-A1(a), D-A1(b) and D-A2 PASS on the physical iPhone against the
development backend (`54cb67e`, fake provider, synthetic data), with the limitations recorded in `HANDOFF.md`
(D-A2 consolidated result). **Owner accepted D-A2 (2026-12-16) and authorised M1-1 only** (`synthetic-slow`
profile; incremental streaming); Step 1 ✓; Step 2 (dev clone `providers.toml` → `synthetic-slow`, in place;
dev-only restart) all checks ✓, closure report awaiting owner review; Step 3 (physical streaming test) needs
separate authorisation; KI-042 records host-sleep observation gaps. Then, each only with separate authorisation: M1-2, M1-3, M1-6, M1-4, M1-5/M1-10, M1-9, M1-7 per
`DEPLOYMENT-M1A-DEV.md` §4.1 and §4.4; a G-1 different-version upgrade test proposal before M1A acceptance. Not
authorised: push, merge, release, application or authentication changes, M1B. M1A stays unaccepted.

Previous next action (superseded 2026-12-16 by step 11 execution):
Agent (2026-12-15, KI-035 + step 11 preparation): schema migration 2 committed separately; step 11
documentation completed; all pushed in one fast-forward with the HaruKit directive commit `bf8b88a`. Next:
CI, Security and iOS green on the exact head, then the owner-guided step 11 starting with the read-only Mac
preflight (`DEPLOYMENT-M1A-DEV.md` §6.1). Not authorised: real data, live inference, TestFlight, M1B, M3,
merge, release. M1A stays unaccepted until the owner approves the device acceptance report.

Previous next action (superseded 2026-12-15 by the step 11 approval and KI-035):
Agent (2026-12-15, M1A step 10 complete): **stopped before step 11.** Owner: (1) review ADR-0014
rev. 2.1 (§12); (2) decide the step 11 procedure (`DEPLOYMENT-M1A-DEV.md` §4.2: S11-1…S11-4, O-13);
(3) ~~confirm the M3 directive~~ done 2026-12-15 (checksum matched, committed verbatim). Original item: confirm whether `docs/proposals/m3-harukit-architecture.md` (untracked) is the verbatim M3
directive. Not started: deployment, iPhone installation, re-pairing, new credentials, M1B.

Previous next action (superseded 2026-12-15 by step 10):
Agent (2026-12-15, M1A implementation authorised): owner decisions recorded (`milestones/M1.md` §12,
§12.1; ADR statuses). Next: KI-031-F corrective commit, validated in GitHub Actions; then M1A steps 1–10
in order (`milestones/M1.md` §13), each green on its exact commit before the next. Stop before step 11
(development deployment, iPhone installation) with the candidate, evidence and exact procedure.

Previous next action (superseded 2026-12-15 by the owner's M1A authorisation):
Agent (2026-12-15, unified reconciliation): repository reconciled (local = remote `68616dd` before
this work; 6 docs/workflow-only commits since `d32a6dd`, no application source change, nothing
reverted); one authoritative M1 specification (`milestones/M1.md`); ADR-0011…0017 revision 2; KI-031
investigated (`HANDOFF.md` → *Unified M1A/M1B reconciliation*). **Stopped** before any code governed
by the ADRs. Owner: the decisions in `milestones/M1.md` §12 — first ADR-FINAL and O-10 (gate to M1A
step 1), D-3b before step 5, O-11 before device acceptance.

Previous next action (superseded 2026-12-15 by the unified reconciliation):
Agent (2026-12-15): gate merged (PR #2 → `d32a6dd`); post-merge CI, Security and iOS ✓ on `main`;
`milestone/m01-conversation` created; ADR-0011…0014 drafted (PROPOSED); spike report steps added to
the three workflows. **Stopped** before any code governed by those ADRs. Owner: approve, change or
reject ADR-0011…0014; decide D-3b and D-8; D-1 (provider/model) stays open and is not needed for
fake-provider work.

Previous next action (completed 2026-12-15: acceptance recorded, merged, M1 branch created):
Owner (2026-12-14): **accepted the M1 entry security gate** with recorded conditions; authorised the
merge PR (all checks green on the exact merge candidate), then M1 planning and architectural
verification on `milestone/m01-conversation` (ADR-0011…0014 drafts, verification spike). Agent:
record acceptance → PR → merge after green checks → verify post-merge runs → branch M1 → spike →
ADR drafts → **stop for ADR approval** before any code they govern.

Previous next action (completed 2026-12-14: gate accepted):
Agent (2026-12-14): E-1…E-3 reconciled (docs only); final recommendation in `HANDOFF.md` →
*Evidence reconciliation E-1…E-3*: accept G-1…G-9, with G-5 limited to the temporary diagnostic host
(KI-027). Workflow runs on this documentation commit are reported to the owner with stable links and
are not recorded by a follow-up documentation-only commit (`AGENTS.md`).
Owner: (1) accept or reject the M1 entry security gate; (2) review the PROPOSED M1 specification
(`milestones/M1.md`, open decisions D-1…D-7); (3) choose a permanent hosting option
(`proposals/backend-hosting.md`); (4) separately authorise merging, M1 start, real conversational
data, TestFlight and teardown of the temporary backend. Agent: wait. Nothing of (4) is started.

Previous next action (completed 2026-12-14: E-1…E-3 closed by the owner):
Agent (2026-12-14): final gate acceptance report written (`HANDOFF.md`). Owner: (1) decide on gaps
E-1…E-3 (close or accept); (2) accept or reject the M1 entry security gate; (3) approve or change the
proposed teardown of the temporary MacBook Air deployment (presented separately, not performed).

Previous next action (completed 2026-12-14: P-1…P-7 PASS):
Agent (2026-12-14): iOS workflow recovery done. Automated validation is complete on `359f55b` (all
three workflows ✓, archive ATS check ✓). The owner actions below are unchanged; the build to install
is the head of `milestone/m01-security-gate` (application code = `359f55b`).

Owner: (1) ~~review ADR-0010~~ **done: approved as written 2026-12-14**; (2) ~~set up the
deployment on the Mac (`DEPLOYMENT.md`) and run `scripts/check-deployment.sh`~~ **done 2026-12-14**
(exit 0, manual LAN isolation, P-7 observed; `DEVICE-TESTING-IOS.md`; KI-028); (3) update the Xcode
install to `milestone/m01-security-gate` (`IOS-DISTRIBUTION.md` → *Updating an existing Xcode
installation*) and run P-1…P-7 (`DEVICE-TESTING-IOS.md`); (4) accept or reject the gate. Agent:
wait. No merge of the gate branch, no M1 conversation work, no real conversational data until the
owner accepts the gate.

Previous next action (completed 2026-12-10): PR #1 merged (`827677b`), tag `v0.0.1` (`e596a72`),
gate branch created and G-1…G-9 implemented (ADR-0010 first).
Previous next action (completed 2026-12-10): owner decision on M0.1 acceptance (accepted).
Owner: decide on M0.1 acceptance (criterion 5). Merge to `main`, tag `v0.0.1` and starting M1 each
need separate explicit authorisation. No further device tests are requested. Agent: wait. The
proposed M1 entry security gate plan is in `HANDOFF.md` → *Proposed M1 entry-gate plan*; it is a
proposal only, nothing is started.
Previous next action (completed 2026-12-10): owner U-series checklist on `87b39c1`.
Previous next action (superseded):
KI-022 diagnostic build `87b39c1` (owner-authorised; diagnostic only, no fix): owner updates the
Xcode install (`IOS-DISTRIBUTION.md` → *Updating an existing Xcode installation*; Node ≥ 24) and runs
`DEVICE-TESTING-IOS.md` → *KI-022 diagnostic retest* (D-4a/b, D-5a/b, L-2/L-3, D-6), pasting the
copied diagnostic report after each row. Agent then interprets with validation note §8.1 and proposes
the smallest evidenced fix. KI-023 (pre-existing intermittent UI-launch failure, also on `705d875` code): the owner may re-run failed iOS jobs from the Actions UI; the agent token cannot.
Previous state (before the diagnostic build):
KI-022 (unresolved), D-1…D-6 results 2026-12-09 (iOS 26.6.2, owner-reported, no JSON): "Hey Siri"
responds during a session (D-1), Action button → Stop Aura FAILED (D-5), D-4 not run, D-2/D-3 blocked
(Type to Siri). Evidence now points to the `StopConversationIntent` path, not wake-word availability
(hypothesis). Proposed next step, **awaiting owner approval**: a diagnostic-only change to the stop
intent (record whether a session was found + intent mode; visible "no session" result), then
D-4/D-5 with JSON. Locked activation (D-6 PASS) is owner-reported only and needs an L-2/L-3
session report. Previous plan: owner runs D-1…D-5 (`DEVICE-TESTING-IOS.md`) with session reports and reports
the iOS version. These separate "voice trigger blocked while Aura's voice-processing session is
active" (hypothesis, forum-reported, not Apple-documented) from an intent defect. No code or
audio-configuration change until a root cause is evidenced. Agent then completes
`docs/validation/m0.1-ki022-termination.md` and the **owner decides** blocker vs documented
limitation (agent proposal: deferral only under the §5 conditions). ADR-0009 (Aura-owned session
lifecycle, on-device voice termination) is PROPOSED for future milestones, not scheduled.
Owner: (1) confirm iPhone model and iOS version (≥ 26.0); (2) install `705d875` (Xcode, or TestFlight
after setup + authorising an upload run) and run U, S and L rows; (3) choose the HTTPS deployment
(ADR-0007); (4) optionally enable GitHub secret scanning/push protection; (5) decide KI-020.
Agent: wait; do not start M1.
