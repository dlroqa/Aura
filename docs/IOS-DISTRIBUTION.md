# iOS distribution — owner actions

Decision record: [ADR-0006](adr/0006-ios-distribution-testflight.md). Nothing below has been done
by an agent. **Never paste keys, passwords or certificates into chat, issues, source files or logs.**

## A. Direct install from Xcode (fallback, no App Store Connect needed)
On the Mac (Xcode 27.x; CI uses 27.2), with the iPhone connected by cable or on the same network:
```bash
git clone https://github.com/dlroqa/Aura.git && cd Aura && git checkout milestone/m00-foundation
npm ci && npm run cap:sync:ios
open apps/mobile/ios/App/App.xcodeproj
```
1. Select target **App** → *Signing & Capabilities* → *Team*: your team. Keep the bundle id
   `io.github.dlroqa.aura`. Do **not** commit the resulting `DEVELOPMENT_TEAM` change.
2. Choose your iPhone as run destination → *Run*. On first install, trust the developer in
   *Settings → General → VPN & Device Management* if iOS asks. Developer Mode must be enabled
   (*Settings → Privacy & Security → Developer Mode*).
3. The iPhone needs iOS 26.0 or later (deployment target, ADR-0005).

## B. TestFlight (preferred milestone distribution)
One-time setup (owner, in Apple's web portals):
1. **Identifier:** developer.apple.com → Certificates, Identifiers & Profiles → Identifiers → App
   ID `io.github.dlroqa.aura` (explicit). Capabilities: none required for M0.1 (App Intents need no
   Siri entitlement — ADR-0005).
2. **App record:** App Store Connect → Apps → New App → iOS, name of your choice (App Store names are
   globally unique; "Aura" may be taken — the on-device name stays `Aura`), bundle id above, SKU of your choice.
3. **API key:** App Store Connect → Users and Access → Integrations → App Store Connect API → generate
   a team key with the least role that allows signing and uploading builds. Download the `.p8` once.
   Note the **Key ID** and **Issuer ID**.
4. **GitHub environment:** repository → Settings → Environments → New environment `testflight` →
   add yourself as *required reviewer*, restrict to branch `milestone/*` and `main`. Add **environment
   secrets** (not repository secrets):
   - `APPLE_TEAM_ID` — 10-character team id (Membership details)
   - `ASC_KEY_ID`, `ASC_ISSUER_ID`
   - `ASC_KEY_P8_BASE64` — on the Mac: `base64 -i AuthKey_XXXX.p8 | pbcopy`, paste into the secret
     field only. Then delete local copies you do not need.
5. **Internal testing group:** App Store Connect → your app → TestFlight → Internal Testing → add yourself.

Each upload (only when you decide to):
1. GitHub → Actions → **iOS** → *Run workflow* → branch → tick **testflight** → Run.
2. Approve the `testflight` environment deployment when GitHub asks.
3. The `ios` job validates first; `testflight` then archives with automatic signing and uploads
   build number = run number. App Store Connect processing takes a while; answer the export-compliance
   question on the first build.
4. Install from the TestFlight app on the iPhone. Updates install over the previous build.

If the job stops with `BLOCKED: secret … is not set`, step 4 of the setup is incomplete.

## C. What an agent may and may not do
May: change workflow code, run the unsigned CI, read run logs. May not without explicit owner
authorisation for that run: trigger the `testflight` job, create or change App Store Connect or
Developer resources, or create paid resources.
