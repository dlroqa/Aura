# iOS distribution — owner actions

Decision record: [ADR-0006](adr/0006-ios-distribution-testflight.md). Nothing below has been done
by an agent. **Never paste keys, passwords or certificates into chat, issues, source files or logs.**

## A. Direct install from Xcode (fallback, no App Store Connect needed)
On the Mac (Xcode 27.x; CI uses 27.2), with the iPhone connected by cable or on the same network.
Requires **Node.js 24 or later** (`node --version`): `@capacitor/cli` declares `node >=24.0.0`
(VERIFIED in `package-lock.json`); root `package.json` `engines` says the same since `87b39c1`.
```bash
git clone https://github.com/dlroqa/Aura.git && cd Aura && git checkout milestone/m00-foundation
npm ci && npm run cap:sync:ios
open apps/mobile/ios/App/App.xcodeproj
```
1. Select target **App** → *Signing & Capabilities* → *Team*: your team; do the same for target
   **AuraLiveActivity** (Live Activity extension). Keep the bundle ids `io.github.dlroqa.aura` and
   `io.github.dlroqa.aura.LiveActivity`. Do **not** commit the resulting `DEVELOPMENT_TEAM` change.
2. Choose your iPhone as run destination → *Run*. On first install, trust the developer in
   *Settings → General → VPN & Device Management* if iOS asks. Developer Mode must be enabled
   (*Settings → Privacy & Security → Developer Mode*).
3. The iPhone needs iOS 26.0 or later (deployment target, ADR-0005).

### Updating an existing Xcode installation (keeps your signing Team)
Your Team selection lives as an uncommitted change in `App.xcodeproj/project.pbxproj`. The M1
security-gate build **does change `project.pbxproj`** (three new Swift files), so set your change
aside and re-apply it. Simulated with a test Team id (8 `DEVELOPMENT_TEAM` lines): `git stash pop`
re-applied it without conflicts (MEASURED, `REFERENCE-VERIFICATION.md`). In the existing checkout:
```bash
node --version                     # must print v24 or later
git status                         # expect only project.pbxproj modified (your Team)
git stash                          # set the Team change aside
git fetch origin
git checkout milestone/m01-security-gate   # first time: git checkout -b milestone/m01-security-gate origin/milestone/m01-security-gate
git pull --ff-only
git stash pop                      # re-applies your Team
git log --oneline -1               # note the commit you build
npm ci && npm run cap:sync:ios
open apps/mobile/ios/App/App.xcodeproj
```
In Xcode: check *Signing & Capabilities* still shows your Team for **App** and **AuraLiveActivity**
(if `git stash pop` reported a conflict, run `git checkout -- apps/mobile/ios/App/App.xcodeproj/project.pbxproj`
and select the Team again in Xcode), then select the iPhone → *Run*. Installing over the old build
keeps Aura's data (the Keychain item is new; nothing is migrated).

## B. TestFlight (preferred milestone distribution)
Review of 2026-12-09 (owner authorisation item 3). Status of each item: **VERIFIED** (repo/CI/Apple
docs), **UNVERIFIED** (needs the first authorised run), **OWNER** (account action).

| Item | Status |
| --- | --- |
| Bundle ids: app `io.github.dlroqa.aura`, Live Activity extension `io.github.dlroqa.aura.LiveActivity` (prefix of the app's, as Apple requires for embedded extensions) | VERIFIED in the unsigned archive (CI) |
| Extension version/build = app version/build (App Store Connect rejects mismatches) | VERIFIED in CI archive checks |
| Build number `CFBundleVersion` = `<run_number>.<run_attempt>` — unique even when a run is re-run; valid format (Apple: one to three period-separated integers) | VERIFIED (workflow + Apple docs) |
| Version `CFBundleShortVersionString` = root `package.json` (0.0.1) | VERIFIED in CI |
| Signing: automatic, cloud-managed distribution certificate via App Store Connect API key (`-allowProvisioningUpdates -authenticationKey*`); no certificates, profiles or team id in the repo | VERIFIED: flags exist in Xcode 27.2 (`xcodebuild -help`, CI log). Success UNVERIFIED |
| API key role | Apple: cloud-managed certificates need an *additional permission* available to Admins and Developers. Forum reports (not official docs) say team API keys need the **Admin** role for cloud signing. UNVERIFIED — see step 3 |
| GitHub environment `testflight` with required reviewer | OWNER — **does not exist yet** (checked via the GitHub API 2026-12-09) |
| Secrets only in that environment; job checks they exist, decodes the key with `umask 077` into `$RUNNER_TEMP`, deletes it in an `always()` step; secrets are never echoed | VERIFIED (workflow review) |
| Updates keep data (same bundle id + team + higher build) | Design; device row U-3 |
| Export compliance (`ITSAppUsesNonExemptEncryption`) | OWNER answers in App Store Connect on the first build |

One-time setup (owner, in Apple's web portals; nothing here was done by an agent):
1. **Identifiers** (developer.apple.com → Certificates, Identifiers & Profiles → Identifiers → +
   App IDs, explicit): `io.github.dlroqa.aura` **and** `io.github.dlroqa.aura.LiveActivity`. No
   capabilities required (App Intents need no Siri entitlement; Live Activities need no capability).
   Automatic signing can register them itself if the key is allowed to, but creating them by hand
   removes that dependency.
2. **App record:** App Store Connect → Apps → New App → iOS, bundle id `io.github.dlroqa.aura`, any SKU.
   App Store names are globally unique; the on-device name stays `Aura`.
3. **API key:** App Store Connect → Users and Access → Integrations → App Store Connect API → Team
   Keys → generate. Choose **Admin** (forum-reported requirement for cloud signing; if you prefer to
   try a narrower role first, the job will fail with a cloud-signing permission error — record it).
   Download the `.p8` once; note **Key ID** and **Issuer ID**. You can revoke the key at any time.
4. **GitHub environment:** repository → Settings → Environments → New environment `testflight` →
   *Required reviewers*: yourself; *Deployment branches*: selected — `milestone/*` and `main`.
   Environment secrets (not repository secrets):
   - `APPLE_TEAM_ID` — 10-character team id (Membership details)
   - `ASC_KEY_ID`, `ASC_ISSUER_ID`
   - `ASC_KEY_P8_BASE64` — on the Mac: `base64 -i AuthKey_XXXX.p8 | pbcopy`, paste into the secret
     field only, then delete local copies you do not need.
5. **Internal testing:** App Store Connect → your app → TestFlight → Internal Testing → create a group,
   add yourself. Install the **TestFlight** app on the iPhone.

Each milestone build (only when you decide to):
1. GitHub → Actions → **iOS** → *Run workflow* → branch → tick **testflight** → Run.
2. Approve the `testflight` deployment when GitHub asks (required reviewer).
3. The `ios` job validates first; `testflight` then archives with automatic signing and uploads
   build `<run>.<attempt>`. Processing in App Store Connect takes a while; answer export compliance
   on the first build.
4. In TestFlight on the iPhone → Install/Update. A newer build installs over the previous one.
5. Tell the agent the build number; it records it in `PROJECT-STATE.md`.

If the job stops with `BLOCKED: secret … is not set`, step 4 is incomplete. A cloud-signing
permission error points at step 3 (role). An "App Record not found"/bundle id error points at steps 1–2.

## C. What an agent may and may not do
May: change workflow code, run the unsigned CI, read run logs. May not without explicit owner
authorisation for that run: trigger the `testflight` job, create or change App Store Connect or
Developer resources, or create paid resources.
