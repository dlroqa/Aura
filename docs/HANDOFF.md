# Handoff

_Last updated: 2026-12-10, retest evidence + owner disposition (docs commit); before that the KI-022 diagnostic build; before that 2026-12-09, M0.1 owner-authorisation session (security, lock-screen experiment,
TestFlight review, ADR-0007 server auth)._ Stayed inside M0/M0.1. Nothing merged, tagged or uploaded.

## Latest: retest evidence + owner disposition (2026-12-10, docs only)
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
