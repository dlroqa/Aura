# ADR-0006: iOS signing and distribution — TestFlight preferred, Xcode direct install as fallback

Status: Accepted as design for M0.1. **Not executed:** no Apple account credentials have been
configured; no signed build or upload has happened.

## Requirements (owner directive, consolidated)
Consistent signing and data-preserving updates · simple milestone installation · no credentials in
chat, source, logs or artifacts · GitHub Actions-first · no paid resources, account changes or
uploads without owner authorisation.

## Decision
| Topic | Decision |
| --- | --- |
| Bundle identifier | `io.github.dlroqa.aura` — **permanent** (same as the Android application id). A different id is a different app: no in-place update, data not preserved. |
| Display name | `Aura` (also the Siri `${applicationName}` token). |
| Version | `CFBundleShortVersionString` = root `package.json` version (0.0.1 for M0/M0.1). |
| Build number | `CFBundleVersion` = `github.run_number` of the `iOS` workflow: monotonic, unique per run, so every TestFlight upload increases. Local Xcode builds stay at `1` and are never uploaded. |
| Signing | Automatic signing with an **App Store Connect API key** in CI (`xcodebuild -allowProvisioningUpdates -authenticationKeyPath/-ID/-IssuerID`), team id from a secret. No certificates or profiles committed. |
| Upload | `xcodebuild -exportArchive` with `apps/mobile/ios/ExportOptions-TestFlight.plist` (`method app-store-connect`, `destination upload`). |
| Where it runs | `.github/workflows/ios.yml`, job `testflight`: only on `workflow_dispatch` with `testflight: true`, only in the GitHub **environment `testflight`** (owner adds required reviewers), only after the `ios` validation job passes. Secrets exist only in that environment. |
| Default CI | Every push: simulator build + tests + **unsigned** Release archive for `generic/platform=iOS` (proves device compilation and packaging; not installable). |
| Fallback | Direct install from Xcode on the owner's Mac with the owner's team (Personal or paid), see `docs/DEVICE-TESTING-IOS.md`. |
| Testers | TestFlight **internal** testing (owner's App Store Connect team); internal builds do not need Beta App Review. External testing is out of scope for M0.1. |

## Data-preserving updates (how they are guaranteed)
- Same bundle id + same team + increasing build number → iOS installs the new build over the old
  one and keeps the app container (WKWebView `localStorage` for theme and server URL).
- Switching between an Xcode-installed development build and a TestFlight build of the same
  bundle id replaces the app; container retention across that switch is UNVERIFIED and is checked
  in device step U-3 of `docs/DEVICE-TESTING-IOS.md`.

## Verification status
- VERIFIED (CI, see PROJECT-STATE): bundle id, version, build number, minimum OS, microphone
  purpose string, background mode and App Intents metadata inside the unsigned archive.
- UNVERIFIED until the owner authorises a run: API-key permissions needed for cloud-managed
  signing (Apple documents roles in App Store Connect → Users and Access → Integrations; the
  owner should create the key with the least role that permits signing and upload and record it),
  successful upload, App Store Connect processing, TestFlight install.
- Export compliance (`ITSAppUsesNonExemptEncryption`) is a legal declaration by the owner; it is
  deliberately not set in `Info.plist`. App Store Connect will ask on the first build.

## Consequences
- The first TestFlight upload needs an App Store Connect app record for this bundle id
  (owner action; see `docs/IOS-DISTRIBUTION.md`).
- If cloud-managed signing is unavailable for the key's role, the fallback is importing a
  distribution certificate (`.p12`) into a temporary CI keychain; that would be a new ADR.
