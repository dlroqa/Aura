# Project state

| Field | Value |
| --- | --- |
| Current milestone | M0 — Installable foundation |
| Version | 0.0.1 |
| Branch | `milestone/m00-foundation` |
| Acceptance state | AUTOMATED VALIDATION (CI first run pending) |
| Last accepted release | none |

## Implementation status
See `docs/milestones/M0.md`. Conversation, voice, memory, wake word: **not implemented**.

## Verified build & test status
Local preflight (Codespace, 2026-12-09) — not authoritative:
- Backend: ruff, ruff format, mypy --strict, pytest -W error → 9 passed.
- Web: prettier, eslint, tsc, vitest → 10 passed; vite build OK.
- Playwright (real server + production build): 68 passed, 2 skipped (SW test on WebKit/Firefox), fake-mic 1 passed.
- Android (JDK 21, SDK 37): assembleDebug, testDebugUnitTest (3 tests), lintDebug (0 errors, 20 warnings) → OK.
- Docker build + compose smoke test → OK.

GitHub Actions run 1 — [48226845590](https://github.com/dlroqa/Aura/actions/runs/48226845590) on `fa38601cb873`:
web ✓, backend ✓, android ✓ (APK artifact, sha256 verified locally after download), docker ✓,
e2e ✗ **by design**: 93 passed, 2 skipped, then the bootstrap gate failed because no visual baselines existed.
The 24 candidates (Chromium on ubuntu-24.04) were reviewed image by image and committed as approved baselines.
GitHub Actions run 2 (baseline commit): see HANDOFF.md.

## Device acceptance
PENDING — owner to run `docs/DEVICE-TESTING.md` on a physical Android phone.

## Blockers
- Haru / Memorilla execution: no GPU (KI-007). Not needed for M0.

## Immediate next action
Push branch, run CI, inspect results and artifacts, commit approved visual baselines.
