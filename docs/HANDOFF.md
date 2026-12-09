# Handoff

_Last updated: 2026-12-09, M0 implementation session._

## Environment found (Step 1 inspection)
- Repo `dlroqa/Aura` (public), only `README.md` + one commit `6265e69` on `main`; clean tree.
- Codespace: 4 CPU, 15 GiB RAM, no GPU. Node 24.22.2, npm 11.19.1, Python 3.14.2, Java 25 (default) + 21,
  Gradle 9.8.2, Docker 29.9.2, gh 2.103.3 (Codespace token; Actions-permissions API returns 403).
- No Android SDK preinstalled → installed cmdline-tools 17093898 (SHA-1 verified against Google's
  repository2-3.xml), `platforms;android-37.0`, `build-tools;37.0.0`, `platform-tools` into `~/android-sdk`.
- No inference infrastructure (no provider credentials, no GPU).

## Decisions this session
ADR-0001…0004. TypeScript 6.0.3 (typescript-eslint peer limit). httpx2 for TestClient. App id
`io.github.dlroqa.aura`. SW not registered in native shell. Document scrolling + fixed tab bar.

## Defects found and fixed during M0
1. Playwright manifest test built `//manifest.webmanifest` (protocol-relative) → resolve with `new URL(href, page.url())`.
2. Inner scroll container hid content from full-page screenshots → document scrolling, fixed tab bar,
   capture-time CSS puts the bar in flow for full-page images only.
3. Fake-mic spec leaked into WebKit/Firefox projects (per-project `testIgnore` overrides global) → explicit ignores; 95 tests listed.
4. Kotlin: `EdgeToEdge.enable` is `enableEdgeToEdge()` in Kotlin.
5. Lint SARIF reporter crash → SARIF output disabled (KI-004).

6. CI run 1: the run summary listed no screenshot/report artifacts — they had uploaded, the summary was read
   before the job finished (verified in the job log). The baseline-candidate artifact was also uploaded on normal
   runs → now only on bootstrap runs.

## CI evidence
- Run 1 [48226845590](https://github.com/dlroqa/Aura/actions/runs/48226845590) (`fa38601`): 4/5 jobs ✓; e2e failed at the baseline bootstrap gate as designed.
- Baselines: 24 candidates downloaded, reviewed on a contact sheet (all screens, both themes, 3 viewports; masked
  latency and commit shown in magenta), committed in `330b2dc`.
- Run 2 [48227310307](https://github.com/dlroqa/Aura/actions/runs/48227310307) (`330b2dc`): 5/5 jobs ✓, Playwright 93 passed / 2 skipped.
- APK sha256 `45783b24…8708` verified locally after download.

## Remaining validation
Physical device checklist (owner). Emulator tests, secret scanning and benchmarks are planned for later milestones.

## Next steps
1. Owner runs DEVICE-TESTING.md and reports results → record in DEVICE-TESTING.md results log.
2. With owner approval: open a PR `milestone/m00-foundation` → `main`, merge, tag `v0.0.1`.
3. M1 starts only after acceptance or explicit authorisation; first M1 task is ADR for transport + closing ADR-0003.
