# CI artifact remediation — throwaway A-6 credential prefixes (2026-12-16)

**Authorisation:** owner, *Historical CI artifact remediation* (2026-12-16): targeted deletion of the
affected `ios-test-results-*` artifacts after this sanitized record is preserved and independently
reviewed. Workflow runs, commits, other artifacts and failure records are kept.

## What was exposed (VERIFIED FACT)
- File: `logs/e2e.log` inside each `ios-test-results-<sha>` artifact listed below; nothing else in those
  artifacts (byte search of every file for each 12-character prefix).
- Content: two XCTest activity lines per run that print typed text truncated to an **18-character
  prefix**: one of the CI pairing token (43 characters in total) and one of the enrollment code (39
  characters). No complete value was found.
- Origin: both values are issued in the iOS workflow's *Local Aura backend (A-6)* step by
  `python -m aura_server.tokens` against a loopback server (127.0.0.1:9443, data under
  `$RUNNER_TEMP`) that ends with the GitHub-hosted runner; the enrollment code is single-use and was
  consumed by the test. Not reusable; no production credential, signing material, Secure Enclave key or
  proof header is involved (Agent 3 assessment).
- Cause: A-6 typed the values with XCTest; the log was uploaded unredacted (since `dd3fe31`).
- Fix for future runs: `95ad703`, `f007441`, `939e090` (redaction script with synthetic-canary
  self-test, fail-closed withholding, prefix masking in the job console) and `7fa006e` (masks on their
  own line, see below). See `KNOWN-ISSUES.md` KI-039.

## Public job console logs: full token (VERIFIED FACT; not removed by artifact deletion)
Agent 3 found, and the coordinator confirmed without printing values, that the **complete** throwaway
pairing token appears once in the public job log of every iOS run since `dd3fe31`: in the A-6 backend
step, `cat health.json` printed JSON without a trailing newline, so the following `::add-mask::`
command landed mid-line and was never processed (GitHub honours workflow commands only at the start
of a line). The enrollment code's mask was on its own line and worked; no code or code prefix appears
in the console. Affected job logs: 49626871012, 49631446862 (attempts 1 and 2), 49643216436,
49667759136, 49676384607, 49682291573, 49691202783, and the failing-first run 49695393120 (old
workflow). The token is not reusable (loopback server on the ephemeral runner, single-use code, no current
deployment accepts it; no production credential, signing material or proof involved). **Owner decision
(2026-12-16): the historical job logs are preserved deliberately**; this is recorded as the KI-039
residual exposure and is **not** erased or fully remediated. Fixed for future runs in `7fa006e`.

## Affected artifacts and preserved evidence
Counts are from each artifact's `logs/test-summary.json` (unit + UI test step: 98 XCTest + 4
XCUITest); the A-6 result is from its `logs/e2e.log`. Sanitized with `scripts/ci_redact_credentials.py`
(each artifact's own typed prefixes as the secrets) and then checked independently for residue (none).

| Run (attempt) | Commit | Artifact id | XCTest+XCUITest result | Failures | A-6 (`testSyntheticConversationStreamsEndToEnd`) |
| --- | --- | --- | --- | --- | --- |
| [49626871012](https://github.com/dlroqa/Aura/actions/runs/49626871012) (1) | `dd3fe31` | 16923495460 | Passed: 102/102 passed, 0 failed, 0 skipped | none | passed (53.4 s) |
| [49631446862](https://github.com/dlroqa/Aura/actions/runs/49631446862) (1) | `7f2a1f4` | 16926890484 | Failed: 100/102 passed, 2 failed, 0 skipped | `AuraUITests/testLaunchRendersSharedUIAndNavigates()`; `AuraUITests/testMicrophoneButtonDrivesNativeSession()` | passed (63.5 s) |
| [49631446862](https://github.com/dlroqa/Aura/actions/runs/49631446862) (2) | `7f2a1f4` | 16927103630 | Passed: 102/102 passed, 0 failed, 0 skipped | none | passed (63.0 s) |
| [49643216436](https://github.com/dlroqa/Aura/actions/runs/49643216436) (1) | `dba7778` | 16930071044 | Passed: 102/102 passed, 0 failed, 0 skipped | none | passed (50.8 s) |
| [49667759136](https://github.com/dlroqa/Aura/actions/runs/49667759136) (1) | `0ac6f35` | 16941961065 | Passed: 102/102 passed, 0 failed, 0 skipped | none | passed (70.7 s) |
| [49676384607](https://github.com/dlroqa/Aura/actions/runs/49676384607) (1) | `95bd9f3` | 16946781028 | Passed: 102/102 passed, 0 failed, 0 skipped | none | passed (75.3 s) |
| [49691202783](https://github.com/dlroqa/Aura/actions/runs/49691202783) (1) | `3986e88` | 16951258881 | Passed: 102/102 passed, 0 failed, 0 skipped | none | passed (63.9 s) |

Failure lines, 49631446862 attempt 1 (sanitized excerpt):

```text
test.log: /Users/runner/work/Aura/Aura/apps/mobile/ios/App/AppUITests/AuraUITests.swift:28: error: -[AppUITests.AuraUITests testLaunchRendersSharedUIAndNavigates] : Application 'io.github.dlroqa.aura' does not have a process ID
test.log: Test Case '-[AppUITests.AuraUITests testLaunchRendersSharedUIAndNavigates]' failed (203.440 seconds).
test.log: /Users/runner/work/Aura/Aura/apps/mobile/ios/App/AppUITests/AuraUITests.swift:52: error: -[AppUITests.AuraUITests testMicrophoneButtonDrivesNativeSession] : Application 'io.github.dlroqa.aura' does not have a process ID
test.log: Test Case '-[AppUITests.AuraUITests testMicrophoneButtonDrivesNativeSession]' failed (127.874 seconds).
```

Note: `dd3fe31` — the A-6 test passed, but its workflow step then failed on a SIGPIPE in a binary check
(fixed in `7f2a1f4`); see `HANDOFF.md`.

## Deletion (owner-authorised, 2026-12-16)
Each artifact's name and run were checked against this list immediately before deletion
(`DELETE /repos/dlroqa/Aura/actions/artifacts/<id>`). Afterwards each id returns 404; each run record
and its other artifacts (screenshots, simulator app; scanned clean by Agent 3) remain.

| Artifact id | Run (attempt) | Deleted (UTC) |
| --- | --- | --- |
| 16923495460 | 49626871012 (1) | 2026-12-16T01:52:19Z |
| 16926890484 | 49631446862 (1) | 2026-12-16T01:52:21Z |
| 16927103630 | 49631446862 (2) | 2026-12-16T01:52:22Z |
| 16930071044 | 49643216436 (1) | 2026-12-16T01:52:23Z |
| 16941961065 | 49667759136 (1) | 2026-12-16T01:52:24Z |
| 16946781028 | 49676384607 (1) | 2026-12-16T01:52:25Z |
| 16951258881 | 49691202783 (1) | 2026-12-16T01:52:27Z |

Failing-first run (separately authorised by the owner, *KI-039 credential exposure resolution*): Agent 3R
confirmed the same exposure (two 18-character prefixes, `logs/e2e.log` only) and that the run's
screenshots and simulator-app artifacts are clean where byte scans apply; its measured test results are
preserved in `HANDOFF.md` before deletion.

| Artifact id | Run (attempt) | Deleted (UTC) |
| --- | --- | --- |
| 16955195051 | 49695393120 (1) | 2026-12-16T02:15:19Z |

Afterwards 16955195051 returns 404; run 49695393120, its job log and its other artifacts (16954336360,
16953054096) remain.

Retained and clean: `ios-test-results` artifact 16948207869 of run 49682291573 (`879f69e`): A-6
failed before any credential was typed; Agent 3R scanned all 1623 files with zero hits (its only typed
values are the synthetic all-"A" test token and a non-credential server address).

Independent post-deletion verification (Agent 3R, replacement for Agent 3): all 7 ids return 404 and
are absent from their runs' artifact lists; every run record, its other artifacts and its job logs
remain.
