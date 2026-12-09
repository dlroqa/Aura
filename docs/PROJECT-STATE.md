# Project state

| Field | Value |
| --- | --- |
| Current milestone | M0 — Installable foundation |
| Version | 0.0.1 (release candidate) |
| Branch | `milestone/m00-foundation` (not merged; no PR opened yet) |
| Acceptance state | **DEVICE ACCEPTANCE PENDING** |
| Last accepted release | none |

## Implementation status
See `docs/milestones/M0.md`. Conversation, voice, memory and wake word are **not implemented**.

## Verified build & test status (GitHub Actions — authoritative)
| Run | Commit | Result |
| --- | --- | --- |
| [48226845590](https://github.com/dlroqa/Aura/actions/runs/48226845590) | `fa38601` | web ✓ backend ✓ android ✓ docker ✓; e2e ✗ **intended** bootstrap gate (93 passed, 2 skipped; no baselines yet) |
| [48227310307](https://github.com/dlroqa/Aura/actions/runs/48227310307) | `330b2dc` | **all 5 jobs ✓**: Playwright 93 passed / 2 skipped (service-worker test, WebKit + Firefox), incl. 24 visual comparisons against approved baselines |
| (next) | CI artifact-condition tweak + docs | see HANDOFF.md |

Release candidate APK (run 48227310307): `aura-0.0.1-debug-330b2dc6419e.apk`,
sha256 `45783b2447fe460e685a2aef5cf89a5092a7a4d093c0fd444687d136a8148708` (verified after download);
`aapt2` badging: package `io.github.dlroqa.aura`, versionCode 1, versionName 0.0.1, minSdk 26, targetSdk 37,
permissions INTERNET + RECORD_AUDIO.

Not run anywhere: Android emulator/instrumentation, real microphone, PWA install on a device,
performance benchmarks, secret scanning.

## Device acceptance
PENDING — owner runs `docs/DEVICE-TESTING.md` on a physical Android phone and reports results.

## Blockers
- Haru / Memorilla execution needs a GPU host (KI-007). Not needed for M0.

## Immediate next action
Owner: device checklist for M0. Agent: wait for acceptance or explicit authorisation before M1.
