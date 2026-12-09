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

GitHub Actions: pending first run.

## Device acceptance
PENDING — owner to run `docs/DEVICE-TESTING.md` on a physical Android phone.

## Blockers
- Haru / Memorilla execution: no GPU (KI-007). Not needed for M0.

## Immediate next action
Push branch, run CI, inspect results and artifacts, commit approved visual baselines.
