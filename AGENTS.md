# Aura — instructions for coding agents

Aura is a lightweight, voice-first personal conversational companion (React/Vite UI in Capacitor
shells — **iOS primary**, Android secondary, PWA — + FastAPI backend). Platform priorities and the
current readiness requirements: `docs/milestones/M0.1.md`. This file is the entry point for any agent or new session.
**The repository is the source of truth; do not rely on conversation memory.**

## Read first, in this order
1. `docs/PROJECT-STATE.md` — current milestone, status, blockers, next action.
2. `docs/HANDOFF.md` — latest engineering context and evidence.
3. `docs/ENGINEERING-RULES.md` — the binding rules summarised below.
4. `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/REFERENCE-VERIFICATION.md` as needed.

## Non-negotiable rules (full text: docs/ENGINEERING-RULES.md)
- **Project isolation.** Only this repo, the owner's explicit instructions, verified upstream
  source and official docs are authoritative. Import nothing from unrelated projects.
- **Evidence-driven.** Never guess APIs, versions, schemas, model capabilities, audio formats,
  OS behaviour, hardware needs, performance or test results. Verify (source, docs, experiment),
  then record. Label claims: VERIFIED FACT / PROPOSED DESIGN / ENGINEERING HYPOTHESIS /
  MEASURED RESULT / UNVERIFIED / BLOCKED / KNOWN LIMITATION.
- **GitHub Actions is the authoritative validation environment.** Local runs are preflight only.
  A workflow file is not evidence; a run link with inspected logs is.
- **Testing integrity.** Never weaken assertions, disable failing tests, fabricate fixtures,
  regenerate visual baselines to hide regressions, or count skipped tests as passed. State what
  is mocked, synthetic, emulated or real.
- **Acceptance gates.** PLANNED → IMPLEMENTING → AUTOMATED VALIDATION → ARTIFACT VERIFIED →
  DEVICE ACCEPTANCE PENDING → DEVICE ACCEPTED → RELEASED. Only the project owner can confirm
  device acceptance. Do not start the next milestone without owner acceptance/authorisation.
- **Architecture.** Modular monolith. Provider-specific logic stays in adapters; memory is
  independent of inference; frontend never depends on provider internals. No multi-agent
  orchestration, no unnecessary services. Deviations need an ADR in `docs/adr/`.
- **Privacy.** No credentials in source, logs, screenshots or artifacts. Never stream standby
  microphone audio off-device. Raw audio storage is off by default.
- **Honesty about platforms.** Do not claim background/locked-screen mic or wake-word ability
  that the OS does not grant. Siri only activates Aura. A single-request intent is not a
  conversation; a cascaded STT→LLM→TTS pipeline is not "full-duplex". Simulator ≠ iPhone.
- **Apple accounts.** Never trigger TestFlight uploads, create App Store Connect/Developer resources
  or request credentials in chat without explicit owner authorisation (`docs/IOS-DISTRIBUTION.md`).
- **Git.** Work on `milestone/mNN-*` branches; never force-push, rewrite history, delete
  branches, merge to `main`, tag or publish releases without owner authorisation.

## Everyday commands
```bash
npm ci && uv sync --frozen               # install (Node 24, Python 3.14, uv 0.13.13)
npm run format:check && npm run lint && npm run typecheck && npm test && npm run build
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -W error
npx playwright install --with-deps && npm run e2e    # needs `npm run build` first
npm run cap:sync && (cd apps/mobile/android && ./gradlew assembleDebug testDebugUnitTest lintDebug)  # JDK 21 + Android SDK 37
npm run cap:sync:ios     # then on macOS with Xcode 27.2: open apps/mobile/ios/App/App.xcodeproj (CI: .github/workflows/ios.yml)
docker compose up --build                # backend + web on http://127.0.0.1:8000
```

## Documentation maintenance (binding; part of every milestone's completion criteria)
At every milestone: (1) update `README.md` to the actual project status; (2) update its milestone
progress table; (3) update implemented vs planned capabilities; (4) update installation
instructions when they change; (5) update representative UI screenshots (from CI rendering
artifacts, never mockups) when the interface changes; (6) update validation evidence from actual
GitHub Actions results; (7) update `CHANGELOG.md`; (8) update `docs/PROJECT-STATE.md` and
`docs/REQUIREMENTS-TRACEABILITY.md`; (9) update known limitations and ADRs as necessary; (10) verify
documentation links and formatting (`npx prettier --check`). The README stays a concise landing
page and does not duplicate internal records. Do not create documentation commits solely to record
the CI results of the preceding documentation commit; cite stable workflow run links instead.

## When you finish a work cycle
Update `docs/PROJECT-STATE.md`, `docs/HANDOFF.md`, `docs/REQUIREMENTS-TRACEABILITY.md`,
`CHANGELOG.md` (and `README.md` at milestones, per *Documentation maintenance*) with **actual** results (commands, exit codes, commit SHA, CI run links), then give
the engineering report described in `docs/ENGINEERING-RULES.md` §Reporting.
