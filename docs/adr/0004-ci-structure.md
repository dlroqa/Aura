# ADR-0004: Single CI workflow with five jobs

Status: Accepted, 2026-12-09

- **Decision:** `.github/workflows/ci.yml` with jobs `web`, `backend`, `e2e`, `android`, `docker`
  (smallest structure meeting M0 needs). Separate workflows (`security.yml`, `release.yml`,
  `android-emulator-test.yml`, `benchmark.yml`) are added when their milestone needs them.
- Actions pinned to release commit SHAs resolved via the GitHub API on 2026-12-09:
  checkout v7.0.1, setup-node v7.2.0, setup-java v6.3.0, upload-artifact v7.0.2, setup-uv v10.4.2,
  gradle/actions v6.4.1 (`cache-provider: basic` — the open-source cache, not the default commercial one).
- Inputs verified against each action's `action.yml` at the pinned SHA; workflow checked with actionlint (exit 0).
- `permissions: contents: read`; no secrets.
