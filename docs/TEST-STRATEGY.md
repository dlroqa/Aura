# Test strategy

| Layer | Tool | Location | Runs in CI job | What is real vs simulated |
| --- | --- | --- | --- | --- |
| Backend unit/integration | pytest (`-W error`) + Starlette TestClient (httpx2) | `tests/unit`, `tests/integration` | `backend` | Real app in-process; no network |
| Web unit | Vitest + jsdom | `apps/web/src/**/*.test.ts` | `web` | `fetch` is mocked in health-client tests |
| Browser e2e + a11y | Playwright 1.65 + axe-core (WCAG 2.0/2.1 A/AA) | `tests/e2e` | `e2e` | **Real** FastAPI server serving the **production** build; Chromium, Firefox, WebKit engines; viewport emulation only |
| Synthetic mic | Playwright `chromium-fake-mic` project | `tests/e2e/*.fake.spec.ts` | `e2e` | Chromium's fake capture device (synthetic tone), **not** a microphone |
| Visual regression | Playwright `toHaveScreenshot` | `tests/visual` + `__screenshots__/` | `e2e` | Chromium, 3 viewports × 2 themes × 4 screens |
| Android unit | JUnit (JVM) | `apps/mobile/android/app/src/test` | `android` | Pure level math, no device |
| Android lint | AGP Lint | — | `android` | Static |
| APK verification | `aapt2 dump badging`, `unzip -l` | `ci.yml` | `android` | Package id, versionName, RECORD_AUDIO permission, bundled web assets |
| Container | docker build + run + curl | `ci.yml` | `docker` | Real image, read-only FS, non-root |
| iOS unit | XCTest (hosted in the app) | `apps/mobile/ios/App/AppTests` | `ios` (ios.yml) | Session lifecycle with a **fake** audio driver; level math; JSON bridge; intent policies. iOS 27.2 **simulator** |
| iOS UI | XCUITest | `apps/mobile/ios/App/AppUITests` | `ios` | Real app + real WebView in the **simulator**; mic button → native controller (simulator audio input, not a microphone) |
| iOS App Intents metadata | grep of `Metadata.appintents` | `ios.yml` | `ios` | Compiler-extracted intents and phrases (Siri itself not exercised) |
| iOS packaging | `xcodebuild archive` unsigned + `plutil` checks | `ios.yml` | `ios` | Bundle id, versions, min OS, mic purpose, background mode, assets, arm64 |
| iOS screenshots | `simctl io screenshot` + XCUITest attachments | `ios.yml` | `ios` | Simulator rendering, light/dark |
| Physical iPhone (primary gate) | Manual matrix | `docs/DEVICE-TESTING-IOS.md` | — | Owner's iPhone; Siri, mic, lock, Bluetooth; results only from the owner |
| Physical Android | Manual checklist | `docs/DEVICE-TESTING.md` | — | Owner's hardware; results only from the owner |

Playwright projects: `chromium-mobile-small` (360×640), `chromium-mobile-large` (Pixel 7),
`chromium-desktop` (1280×800), `webkit-mobile` (iPhone 15 emulation), `firefox-desktop`,
`chromium-fake-mic`. Every e2e test fails on any console error, page error, failed request or
HTTP ≥ 400 (`tests/e2e/fixtures.ts`). Rendering tests also fail on horizontal overflow or axe violations.

Known skip: the service-worker registration test runs on Chromium only (2 skips: WebKit, Firefox).

## Visual baselines
- Generated **only** on the GitHub Actions `ubuntu-24.04` runner (font rendering differs elsewhere).
- Bootstrap: if `tests/visual/__screenshots__/` is absent, CI generates candidates, uploads the
  `visual-baseline-candidates-<sha>` artifact and **fails**. A human reviews every image, then commits them.
- Updating: only for an intentional UI change. Download the failing run's actual images, review the
  diff, commit with a message explaining the change. Never update to make a regression pass.
- Masked regions: server status line (latency varies) and build commit hash.

## Screenshots
Each run uploads `screenshots-<sha>`: per project, `<screen>-<theme>.png` (viewport) and
`<screen>-<theme>-full.png` (full page; the fixed tab bar is rendered in flow for the capture only).

## Not yet covered (planned)
Android emulator/instrumentation (M6), provider contract tests (M1), performance benchmarks (M1+),
secret scanning workflow (drafted, pending owner decision), recorded-audio fixtures (M2), memory
recall evaluation (M4). Siri, locking and Bluetooth cannot be automated in CI — device matrix only.
