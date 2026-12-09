# ADR-0004: CI workflow structure

Status: Accepted, 2026-12-09

- **Decision:** `.github/workflows/ci.yml` with jobs `web`, `backend`, `e2e`, `android`, `docker`
  (smallest structure meeting M0 needs). Separate workflows (`security.yml`, `release.yml`,
  `android-emulator-test.yml`, `benchmark.yml`) are added when their milestone needs them.
- Actions pinned to release commit SHAs resolved via the GitHub API on 2026-12-09:
  checkout v7.0.1, setup-node v7.2.0, setup-java v6.3.0, upload-artifact v7.0.2, setup-uv v10.4.2,
  gradle/actions v6.4.1 (`cache-provider: basic` — the open-source cache, not the default commercial one).
- Inputs verified against each action's `action.yml` at the pinned SHA; workflow checked with actionlint (exit 0).
- `permissions: contents: read`; no secrets.
- **Update 2026-12-09 (M0.1):** `.github/workflows/ios.yml` added (macOS runner `xcode-27`, Xcode 27.2
  pinned by path): simulator build + XCTest/XCUITest, App Intents metadata check, launch screenshots,
  unsigned Release archive verification; plus a `testflight` job that only runs on manual dispatch in
  the protected `testflight` environment. Kept separate from `ci.yml` because it needs a different
  runner, different triggers and the only secrets in the project. Checked with actionlint 1.7.12
  (`xcode-27` declared in `.github/actionlint.yaml` because that actionlint predates the label).
