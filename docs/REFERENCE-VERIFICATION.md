# Reference verification

Upstream projects inspected from source. Inspection method: shallow clone into a scratch
directory (not vendored), read of README, packaging metadata and the named source files.

## Haru — VERIFIED (inspection only; not executed)

| Item | Value |
| --- | --- |
| Repository | https://github.com/higurashi-ai/Haru |
| Commit inspected | `91b2450779f1afdf1a877d7e3ff08c519ab50995` (2026-12-08, merge of PR #24) |
| Package version | `haru-speech` `__version__ = "0.2.1"` (`haru/haru/__init__.py`) |
| License | Apache-2.0 for code and the Haru-4B / Haru-122B-A10B-Preview weights (README, LICENSE). Third-party notices in `THIRD_PARTY_NOTICES.md`. |
| Models | `higurashi-ai/Haru-4B` (pretrained **base** model); `Haru-122B-A10B-Preview` (MoE, also NVFP4 and GGUF) |

**VERIFIED FACTS (source: README.md, haru/haru/server.py, haru/haru/config.py, haru/haru/webrtc.py, haru/haru/prompt.py)**
- Native full-duplex at 7.5 Hz: each 133 ms frame takes one user audio frame and produces one model
  audio frame plus text. `FRAME_SAMPLES = 3200`, `SAMPLE_RATE = 24_000`.
- Codec: causal VibeVoice acoustic tokenizer; 64-dim continuous latent per 3200 samples.
- Python API: `HaruModel.from_pretrained`, `DuplexSession(model, system_prompt=card, reference=voice)`,
  `session.start()` → frame 0, `session.step(user_audio)` (3200 samples in, 3200 out). Model is one frame ahead.
- Demo server (`python -m haru.server`, aiohttp, default port 8998, `--host localhost` by default):
  - `POST /api/reference_audio` (upload voice clip; 3 s–180 s of speech, 50 MB max) → `{id, seconds, trimmed}`.
  - `POST /api/session` JSON `{system_prompt, reference_audio_id, guidance_scale}` → `{id}`.
    `system_prompt` ≤ 4000 chars; reference audio **required**; guidance clamped to [1.0, 2.0].
  - `GET /api/chat?session_id=…` WebSocket, binary messages = 1 kind byte + payload:
    `0x00` handshake (server), `0x01` Ogg/Opus pages 24 kHz mono (both directions),
    `0x02` UTF-8 model text, `0x06` ping (every 3 s). Errors are sent as text `"[error] …"`
    (no dedicated error kind). Server closes after 15 s without client audio.
  - `POST /api/webrtc/offer` (optional `webrtc` extra, aiortc 1.15.0): Opus track at 48 kHz +
    an "events" DataChannel (negotiated id 4); recommended over lossy networks.
  - Other routes: `/api/ready`, `/api/config`, `/api/default_reference`, `/api/webrtc/config`,
    `/api/webrtc/cancel`, `/api/client_stats`.
  - `--max-sessions` default 1 (others queue), `--time-limit` default 3600 s.
- Character card fields (`CARD_FIELDS`): persona, name, gender, backchannel, other_name,
  relationship, situation; templates for ja, en, zh, ko, es, fr, de, pt, ru.
- Backends: PyTorch (`haru`), MLX (`haru_mlx`, Apple silicon), vLLM-Omni plugin (`haru_vllm`),
  llama.cpp (`haru_llama`, 122B only). Third-party: vLLM-Omni, SGLang-Omni, mlx-audio, speech.cpp.
- Hardware (README): Haru-4B needs an NVIDIA GPU of about 12 GB; 122B variants need far more.
- README recommends wired audio; "Bluetooth devices add 100 ms or more".

**KNOWN LIMITATIONS (stated upstream)**
- "not a reliable source of facts and do not follow instructions the way an assistant does".
- No tool calling, no text-completion API, no documented mid-session context injection: the system
  prompt is fixed when the session is created. → Aura memory can only reach Haru through the
  character card at session start (≤ 4000 chars). ENGINEERING HYPOTHESIS, to verify in M3/M4.
- No authentication on the demo server; it is a demo. Aura must not expose it directly to the internet.
- Voice cloning from a reference clip: only use voices you have the right to use.

**Integration feasibility:** the WebSocket protocol is small and documented in source, so an Aura
server-side adapter that proxies Opus frames is feasible (PROPOSED DESIGN, M3). **BLOCKED for
execution:** no GPU is available in the current environment (Codespace, 4 CPU, no `nvidia-smi`).

## Memorilla — VERIFIED (inspection only; not executed)

| Item | Value |
| --- | --- |
| Repository | https://github.com/snap-stanford/memorilla |
| Commit inspected | `1876c59ab98752f5736961c95a53848a90bd32b6` (2026-12-04) |
| Package version | `memorilla` `__version__ = "1.0.0"` |
| License | Apache-2.0 code; datasets keep source licenses; PersonalizationV4 is CC BY 4.0 |
| Paper | arXiv 2610.21375 |
| Checkpoints | `memorilla/Memorilla-Qwen3-8B` (stage1/2/3, pv4, pmv2), trained with Qwen3-8B decoder + Qwen3-Embedding-4B encoder |

**VERIFIED FACTS (README.md, pyproject.toml, memorilla/vllm.py)**
- Reads a document collection and gives a **frozen decoder** 16 query-dependent memory tokens
  (latent embeddings scattered into `<|memory|>` positions via vLLM prompt embeddings).
- Requirements: Linux + CUDA GPUs, Python 3.11 (`requires-python >=3.11`), hard pins
  `torch==2.7.0`, `vllm==0.9.1`, `transformers==4.53.3`. README example needs one 80 GB GPU and
  downloads ~25 GB of models.
- API: `MemoryVLLM.from_pretrained(path, config, memory_cache=…, compile_memory=…)`,
  `write(documents) -> Collection` (encodes whole collection), `answer(question, documents|Collection, system_prompt, max_new_tokens)`.
  `Collection` holds `doc_embeds`, `doc_padding_mask` or a `MemoryCache`.
- No incremental update or delete API in `MemoryVLLM`: a changed collection is re-`write()`n.
- Upstream security note: pinned vLLM/transformers/PyTorch have advisories for untrusted checkpoints.

**Consequences for Aura**
- Memory tokens only work with the decoder they were trained with (Qwen3-8B served by Memorilla's
  own vLLM). They **cannot** be injected into arbitrary providers (OpenAI-compatible APIs, Haru).
- Native Memorilla is therefore an optional server-side backend that answers recall queries as text
  (a "text recall bridge"), whose output Aura would inject as ordinary context. PROPOSED DESIGN (M7).
- Deletion = remove the document and rebuild the collection/cache. Must be verified in M7.
- **BLOCKED for execution:** no GPU; Python 3.14 here vs upstream's 3.11 pin → separate environment needed.

## App-stack dependencies (verified against registries on 2026-12-09)
Pinned exactly in `package.json`/`package-lock.json` and `pyproject.toml`/`uv.lock`.
- TypeScript is **6.0.3**, not 7.0.2: `typescript-eslint@8.75.0` declares peer `typescript >=4.8.4 <6.1.0` (npm ERESOLVE observed).
- Capacitor 9.1.1 (from installed source): Android origin `https://localhost` (`androidScheme` default `https`),
  iOS `capacitor://localhost`; `android.path` supported; local plugins registered with
  `registerPlugin()` before `super.onCreate()` (`BridgeActivity.java`).
- Generated Android project: AGP 9.4.1, Gradle 9.8.2, compileSdk/targetSdk 37, minSdk 26, Java 21.
  AGP 9.4.1 compiles Kotlin without the separate Kotlin plugin (built-in Kotlin; verified by building).
- Starlette's TestClient warns that `httpx` is deprecated in favour of `httpx2` → we use `httpx2==2.18.1`.

## Apple platform documentation — VERIFIED (read 2026-12-09)
Read from Apple's documentation JSON (`developer.apple.com/tutorials/data/documentation/<path>.json`)
and the App Store Review Guidelines page. Facts, URLs and their use are listed in
`docs/validation/m0.1-ios-siri-activation.md`. Key availability: `AppShortcutsProvider`, `AppShortcut`,
`IntentAuthenticationPolicy` iOS 16.0+; `IntentModes`/`supportedModes`/`continueInForeground` iOS 26.0+;
`openAppWhenRun` deprecated iOS 26.0; `AudioRecordingIntent` iOS 18.0+ (Live Activity required);
`AVAudioApplication.requestRecordPermission`/`recordPermission` iOS 17.0+;
`AVAudioSession.CategoryOptions.allowBluetoothHFP` (replaces deprecated `allowBluetooth`).

## Capacitor iOS 9.1.1 — VERIFIED from installed source (`node_modules/@capacitor/ios`, `@capacitor/cli`)
- `Package.swift`: `platforms: [.iOS(.v16)]`; package scripts test against an iOS 27.0 simulator.
- `cap add ios` uses `ios-spm-template.tar.gz` (Swift Package Manager; no CocoaPods). The template app is
  SwiftUI (`App.swift`, `CapacitorView.swift` returning a `CAPBridgeViewController`).
- `CAPBridgeViewController.capacitorDidLoad()` is `open` and runs after the bridge is created;
  `CapacitorBridge.registerPluginInstance(_:)` requires `CAPBridgedPlugin` (`identifier`, `jsName`,
  `pluginMethods`); `addListener`/`removeListener` are exported automatically (`JSExport.swift`).
- `cap sync ios` rewrites `CapApp-SPM/Package.swift` with `.iOS(.v<major deployment target>)` and
  `// swift-tools-version: <experimental.ios.spm.swiftToolsVersion, default 5.9>` (`util/spm.js`).
  It does not modify `project.pbxproj` (checked: md5 unchanged after sync).

## GitHub-hosted macOS runner — VERIFIED (actions/runner-images @ `fb760e6754e2`, 2026-12-09)
- Label `xcode-27` (GA, runner-images issue #15397): macOS 27.0.1, Xcode 27.0 / 27.1 (default) /
  27.2 at `/Applications/Xcode_27.2.app`, iOS 27.2 simulator runtime with "iPhone 17".
- `macos-26` image: Xcode 26.0.1–26.6, iOS 26.x simulators (not used).

## Xcode project edits — tool record
The Capacitor-generated `App.xcodeproj` was edited once with the `xcodeproj` Ruby gem 1.28.1
(CocoaPods project library): `Aura/*` sources added to the App target, hosted `AppTests` and
`AppUITests` targets created, deployment target 26.0, `MARKETING_VERSION` 0.0.1, shared scheme `App`.
SDK-pinned `Foundation.framework` references that the gem adds were removed. Validated by the CI build.

## Python and inference dependency compatibility (R12) — VERIFIED from sources above
| Component | Python / runtime | Hardware | Relation to the Aura server (Python 3.14, uv 0.13.13) |
| --- | --- | --- | --- |
| Aura server | 3.14 (`pyproject.toml`, `uv.lock`) | CPU | — |
| Haru 0.2.1 | its own environment (PyTorch / vLLM-Omni / MLX backends) | NVIDIA ≈12 GB (4B) | Separate process on a GPU host; Aura talks to its HTTP/WebSocket API. No shared interpreter. |
| Memorilla 1.0.0 | `>=3.11`, hard pins torch 2.7.0, vLLM 0.9.1, transformers 4.53.3 | Linux + CUDA, 80 GB GPU | Separate service with its own Python 3.11 environment; text recall bridge (M7). Cannot be imported into the 3.14 server. |
| OpenAI-compatible providers | n/a (HTTP API) | remote | HTTP adapter inside the server (M1). |

## Security tooling (2026-12-09) — VERIFIED via GitHub API and release checksum files
| Item | Pin | Verification |
| --- | --- | --- |
| actions/checkout v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` | `gh api repos/actions/checkout/commits/v7.0.1` |
| actions/upload-artifact v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` | same method |
| actions/setup-node v7.2.0 | `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` | same method |
| astral-sh/setup-uv v10.4.2 | `36300bab3f61b84e19f32b6bd26b7897f3c7e951` | same method |
| pypa/gh-action-pip-audit v1.1.0 (latest) | `1220774d901786e6f652ae159f7b6bc8fea6d266` | same; inputs `require-hashes`, `no-deps` read from its `action.yml` (`no-deps` dropped: pip-audit warns it is redundant with hashes) |
| gitleaks CLI v8.30.1 (latest, MIT) | tag commit `83d9cd684c87`; linux_x64 sha256 `551f6fc8…2470eb` | `gitleaks_8.30.1_checksums.txt` from the release; CI log "OK" |
| actionlint v1.7.12 (latest, MIT) | tag commit `914e7df21a07`; linux_amd64 sha256 `8aca8db9…49a3d8` | `actionlint_1.7.12_checksums.txt`; CI log "OK"; shellcheck 0.9.0 present on ubuntu-24.04 |

## Live Activities / AudioRecordingIntent (2026-12-09) — VERIFIED (Apple documentation JSON)
Pages and facts: `docs/validation/m0.1-locked-activation-feasibility.md`. SDK interface lines are
printed by the `ios.yml` step "Report SDK declarations" (see PROJECT-STATE for the run).
`CFBundleVersion`: "one to three period-separated integers" (Apple docs) → build `<run>.<attempt>`.

## TestFlight signing roles (2026-12-09)
- VERIFIED (developer.apple.com/help/account/create-certificates/cloud-managed-certificates/): cloud-
  managed certificates; "Additional permissions are available in App Store Connect to enable Admins
  and Developers to sign apps and software with these certificates."
- UNVERIFIED (Apple Developer Forums threads 698117, 810658; not official docs): team API keys need the
  Admin role for xcodebuild cloud signing.

## Tailscale Serve (2026-12-09) — VERIFIED (tailscale.com/kb/1153, /kb/1312, /kb/1242, encryption page)
Serve = tailnet-only (Funnel = public); HTTPS certs from Let's Encrypt for `*.ts.net`, keys generated
locally, names appear in Certificate Transparency logs; `tailscale serve --bg 8000` proxies
`http://127.0.0.1:8000`; data plane WireGuard end-to-end. UNVERIFIED: iOS app terms, plan limits.

## Xcode project edit 2 (2026-12-09) — tool record
`xcodeproj` gem 1.28.1 script (kept in the session scratchpad, recorded here): added
`Aura/LiveActivity/{Shared/AuraActivityAttributes.swift, LiveActivitySessionCoordinator.swift}`,
`Aura/Intents/LockScreenCheckIntent.swift` to App; `LiveActivitySessionCoordinatorTests.swift` to
AppTests; new app-extension target `AuraLiveActivity` (iOS 26.0, Swift 5, bundle id
`io.github.dlroqa.aura.LiveActivity`, `SKIP_INSTALL`, `APPLICATION_EXTENSION_API_ONLY`) compiling
`AuraLiveActivity/AuraLiveActivity.swift` + the shared attributes file; App depends on it and embeds it
("Embed Foundation Extensions", PlugIns). App `SWIFT_ACTIVE_COMPILATION_CONDITIONS` += `AURA_APP`.

## Siri voice trigger during app audio capture (2026-12-09) — UNVERIFIED
Searched developer.apple.com / support.apple.com: no Apple documentation found stating whether
"Hey Siri" is available while a third-party app runs a `.playAndRecord`/`.voiceChat` (voice
processing) session. Apple Developer Forums threads (AVAudioSession, Core Audio, CarPlay tags) report
"Hey Siri" stops responding once an app's audio session/voice-processing I/O is active — anecdotal,
no Apple answer. Used only to rank KI-022 hypothesis (b); not a verified fact.

## On-device speech recognition (2026-12-09) — for ADR-0009 candidates
Read from `developer.apple.com/tutorials/data/documentation/<path>.json` (HTTP 200 each):
`speech/speechanalyzer`, `speech/speechtranscriber`, `speech/speechtranscriber/isavailable`,
`speech/dictationtranscriber`, `speech/assetinventory`, `speech/sfspeechrecognizer`,
`speech/sfspeechrecognizer/supportsondevicerecognition`,
`speech/sfspeechrecognitionrequest/requiresondevicerecognition`,
`speech/sfspeechrecognitionrequest/contextualstrings`, `speech/sfspeechaudiobufferrecognitionrequest`,
`speech/sfspeechrecognizer/requestauthorization(_:)`, `speech/asking-permission-to-use-speech-recognition`.
- VERIFIED: `SpeechAnalyzer`, `SpeechTranscriber`, `DictationTranscriber`, `AssetInventory` — iOS 26.0+.
- VERIFIED (permission article): "`SpeechAnalyzer` transcriber modules don't send audio data of the
  user's voice to Apple's servers"; the server-permission process "only applies to … `SFSpeechRecognizer`".
- VERIFIED (`AssetInventory`): models are system-managed assets "downloaded from Apple's servers",
  shared between apps, possibly preinstalled; locale reservations are limited.
- VERIFIED (`SpeechTranscriber`): check `isAvailable`/`supportedLocales`; otherwise consider
  `DictationTranscriber` (same models as dictation / on-device `SFSpeechRecognizer`).
- VERIFIED (`SFSpeechRecognizer`): network-based service with per-device/per-app limits; "Plan for a
  one-minute limit on audio duration"; `requiresOnDeviceRecognition` honoured only when
  `supportsOnDeviceRecognition` is true; `NSSpeechRecognitionUsageDescription` required.
- NOT FOUND: Apple statement on SpeechAnalyzer with a voice-processing (`.voiceChat`) input tap,
  locked/background operation, or resource cost → UNVERIFIED (ADR-0009 evidence list).

## App Intents modes (2026-12-09) — KI-022
Read `appintents/intentmodes`, `appintents/intentmodes/background`, `appintents/appintent/supportedmodes`
(documentation JSON, HTTP 200). VERIFIED: iOS 26.0+; "Specify `background` to run the action entirely in
the background"; `perform()` can read `systemContext.currentMode`. NOT FOUND: whether a `.background`
intent runs inside an already-running app process → UNVERIFIED.

## KI-022 diagnostic build (2026-12-09)
Read from `developer.apple.com/tutorials/data/documentation/<path>.json` (HTTP 200 each):
`appintents/appintent/systemcontext`, `appintents/intentsystemcontext`,
`appintents/intentsystemcontext/currentmode`, `appintents/intentmodes/current` (+ `/background`,
`/foreground`, `/cancontinueinforeground`), `appintents/intentdialog`,
`appintents/intentresult/result(dialog:)`, `uikit/uiapplication/isprotecteddataavailable`,
`foundation/nsdata/writingoptions/completefileprotectionuntilfirstuserauthentication`,
`uikit/uipasteboard/string`, `uikit/uipasteboard/changecount`.
- VERIFIED: `var systemContext: IntentSystemContext` (iOS 16); `var currentMode: IntentModes.Current`
  (iOS 26); `IntentModes.Current` is `Equatable`, has `static var background/foreground` and
  `canContinueInForeground: Bool`. Compiled in iOS run 48398465370.
- VERIFIED: `IntentDialog` is `ExpressibleByStringInterpolation`; `result(dialog:)` exists.
- VERIFIED: `isProtectedDataAvailable` is false "if data protection is enabled and the device is
  currently locked", true "if the device is unlocked or if content protection is not enabled".
- VERIFIED: `completeFileProtectionUntilFirstUserAuthentication`: file accessible after the first
  unlock (also while later locked).
- VERIFIED: `UIPasteboard.changeCount` increments "at the end of the current event loop" (copy
  confirmation waits 300 ms instead of reading the text back).
- VERIFIED (lockfile): `@capacitor/cli` `engines.node` = `>=24.0.0` → root `engines` raised to
  `>=24.0.0`; `npm install --package-lock-only` regenerates the identical lockfile.

## Bluetooth routing + Siri during capture (2026-12-10) — KI-022 §9, KI-024
Read from `developer.apple.com/tutorials/data/documentation/<path>.json` (HTTP 200 each):
`avfaudio/avaudiosession/categoryoptions-swift.struct/allowbluetoothhfp`, `…/allowbluetooth`,
`…/bluetoothhighqualityrecording`, `…/defaulttospeaker`, `avfaudio/avaudiosession/setpreferredinput(_:)`,
`avfaudio/avaudiosession/mode-swift.struct/voicechat`.
- VERIFIED (`defaultToSpeaker`): audio goes to the speaker "even when other accessories, such as
  headphones and wireless Bluetooth headphones, are in use"; "the route remains to the built-in mic
  and speaker when you've set this override"; only a category change resets it.
- VERIFIED (`allowBluetoothHFP`): makes HFP devices available for input; `record`/`playAndRecord` only.
  (`allowBluetooth`): selecting an HFP input via `setPreferredInput(_:)` moves output to HFP too;
  selecting HFP output in the route picker moves input too.
- VERIFIED (`voiceChat`): automatically applies `allowBluetoothHFP`; reduces routes to those suitable
  for voice chat.
- VERIFIED (`setPreferredInput(_:)`): port must be from `availableInputs`; set after category, mode
  and activation; confirm with `currentRoute`.
- VERIFIED (`bluetoothHighQualityRecording`, iOS 26.0+): default mode only; may increase latency, "isn't
  recommended for real-time communication"; not supported in the EU.
- Siri voice trigger during app capture: web search restricted to developer.apple.com /
  support.apple.com (2026-12-10) found **no Apple statement**. Only a developer-forum thread
  (VoIP app asking whether "Hey Siri" works during an in-app call; no Apple answer) → still UNVERIFIED.
- Applied to the device evidence (validation note §9.3): B matches the `defaultToSpeaker` text, D-4a
  (HFP input at start) does not, and the mixed route in C and D-4a matches neither documented coupling.
  The documentation does not explain the difference → UNVERIFIED. Aura records `routeChange` reasons as
  raw `AVAudioSessionRouteChangeReasonKey` values (`NativeAudioSessionDriver.swift`). The docs do not
  interpret them because the value-to-name mapping was not re-read from Apple's documentation.
- Source check (`git diff 705d875 87b39c1`, 2026-12-10): `apps/web/src/lib/theme.ts` (theme in WebView
  `localStorage`, key `aura.theme`) and `apps/mobile/ios/App/App/Info.plist` (microphone purpose text)
  are unchanged between the two installed builds. Used for the U-2/U-3 checklist.

## M1 entry security gate (2026-12-10) — sources read for G-1…G-9
- **Apple (developer.apple.com documentation JSON):**
  - `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`: "cannot be accessed after a restart until the
    device has been unlocked once by the user"; "After the first unlock, the data remains accessible
    until the next restart"; items do not migrate to a new device or another device's backup.
    `…WhenUnlockedThisDeviceOnly`: accessible "only while the device is unlocked".
    `…WhenPasscodeSetThisDeviceOnly`: items deleted when the passcode is disabled. Article
    *Restricting keychain item accessibility*: "Always use the most restrictive option that makes
    sense for your app." → ADR-0010 §5 choice.
  - `urlSession(_:task:willPerformHTTPRedirection:newRequest:completionHandler:)`: pass nil "to
    refuse the redirect and return the body of the redirect response"; not called for background
    sessions (Aura uses an ephemeral session).
  - `NSURLRequest` *Reserved HTTP headers* include `Authorization`; "the system may ignore the value
    you set" → KI-026, device check P-1.
  - `webSocketTask(with: URLRequest)`: "The custom HTTP headers provided by the client remain
    unchanged for the handshake with the server."
  - `UIApplication.isProtectedDataAvailable`: false "if data protection is enabled and the device is
    currently locked".
  - App Transport Security applies by default for current SDKs; requires TLS 1.2+; web-view
    exceptions exist only through explicit keys (none used).
- **Tailscale (tailscale.com, read 2026-12-10):** kb/1312 + kb/1242 (Serve syntax
  `tailscale serve [--bg] <target>`, `status`, `reset`, `off`; only `http://127.0.0.1` targets for
  proxies; `--bg` persists across reboots; Serve shares "within your Tailscale network"; recommends
  backends listen on localhost; Serve sets `Tailscale-User-*` identity headers and strips spoofed
  copies); kb/1153 (HTTPS via Let's Encrypt, CT logs publish machine names, "Do not enable the HTTPS
  feature if any of your machine names contain sensitive information"); kb/1223 + CLI reference
  (`tailscale funnel status`; Funnel needs a `funnel` node attribute; kb/1223 says disabled by
  default while kb/1312 says "enabled by default" — contradictory, so the check script prints the
  status for review); kb/1018 (default policy allows all devices); docs/reference/examples/grants
  (`autogroup:member` → `autogroup:self` example, verbatim in `DEPLOYMENT.md`); kb/1098 (rename via
  *Edit machine name*, `tailscale set --hostname`); docs/concepts/macos-variants (CLI available in
  Standalone, App Store and open-source variants; how to enable it on the app variants NOT FOUND);
  kb/1016, kb/1020 (install). Not read: exact `serve status`/`funnel status` output formats.
- **Tailscale source v1.106.5 (`github.com/tailscale/tailscale`, tag commit
  `9427c4b5d01e9f0374794cfa58dd3afd987f617a`, read 2026-12-14; owner's Mac runs 1.106.5):** Serve web
  handlers are stored under `<FQDN>:<port>` keys. The CLI builds the key from `Self.DNSName`
  (`cmd/tailscale/cli/serve_v2.go`). At TLS time the handler and certificate are looked up by
  `<lower-cased SNI>:<port>` (`ipn/ipnlocal/serve.go` `webServerConfig`, `getTLSServeCertForPort`;
  `ipn/serve.go` `FindWeb`, exact map lookup with no fallback). VERIFIED consequence: after a machine
  rename, a handler created under the old name no longer matches the new name. It has to be added
  again under the new name. Not tested on a device.
- **Tailscale policy docs (read 2026-12-14):** docs/reference/syntax/grants ("deny-by-default";
  "the union of all granted capabilities" when several grants match; `src`/`dst` accept host aliases
  and IPs; `ip` `tcp:443` = TCP only, bare `443` = TCP, UDP and ICMP); docs/reference/syntax/policy-file
  (`tests`: `src` is a user, group, tag or host alias, not a raw IP; `accept`/`deny` are `host:port`;
  a failing test rejects the policy change; `autogroup:self` "does not apply to tagged devices").
  NOT FOUND: the default policy of a new tailnet; whether rules apply to a device's traffic to itself.
  CLI per-port removal `tailscale serve --bg --https=443 off` VERIFIED in v1.106.5
  `cmd/tailscale/cli/serve_v2_test.go`.
- **Capacitor 9 CLI source (`node_modules/@capacitor/cli/dist`):** `server.cleartext` sets
  `cleartextTrafficPermitted="true"` on the main `network_security_config.xml` base-config (all build
  types) and reverts it when removed (marker comment `capacitor:cleartext created ref`). Observed:
  `npx cap sync android` after removal deleted the file and the manifest reference.
- **Experiment (agent, Codespace):** simulated owner Team change (8 × `DEVELOPMENT_TEAM` lines) survives
  `git stash` → gate `project.pbxproj` → `git stash pop` without conflicts.

## M1 verification spike (2026-12-14) — sources for ADR-0011…0014
Branch `milestone/m01-conversation` from `main` @ `d32a6dd`. Labels per `ENGINEERING-RULES.md`.
- **OpenAI Chat Completions streaming — VERIFIED (official reference, read 2026-12-14).**
  `platform.openai.com/docs/api-reference/chat*` now 301-redirects to
  `developers.openai.com/api/reference/resources/chat` (+ `…/completions/streaming-events`).
  `stream: true` → "server-sent events"; `stream_options.include_usage` → "an additional chunk …
  before the `data: [DONE]` message", `choices` "always an empty array", and "If the stream is
  interrupted, you may not receive the final usage chunk". Chunk `object` is always
  `chat.completion.chunk`; `choices[].delta.content` string or null; `finish_reason` `stop`, `length`,
  `tool_calls`, `content_filter`, `function_call` (deprecated). `max_tokens` "deprecated in favor of
  `max_completion_tokens`". **NOT FOUND:** any documented error event or error format inside a Chat
  Completions stream (the Responses API guide documents one; not applicable). The chat page was read
  partly through a summary (page about 229k characters); the quotes above are verbatim.
- **Apple Platform Security — VERIFIED (support.apple.com, read 2026-12-14).** *Data Protection
  classes*: Class A key discarded "Shortly after the user locks a device (10 seconds, if the Require
  Password setting is Immediately)". *Keychain data protection*: `kSecAttrAccessibleWhenUnlocked` →
  Complete (Class A), `AfterFirstUnlock` → Class C; `WhenPasscodeSetThisDeviceOnly` not backed up and
  not synced; ACLs can require Optic ID, Face ID, Touch ID or the passcode and "are evaluated inside
  the Secure Enclave".
- **Apple developer reference pages — NOT READABLE by the agent.** `developer.apple.com` pages for
  `SecAccessControlCreateFlags`, `protectedDataWillBecomeUnavailableNotification`,
  `URLSession.bytes(for:delegate:)` and the redirect delegate returned only their titles (rendered by
  JavaScript). Replaced by the SDK header/interface report in iOS CI (step *M1 verification spike —
  SDK declarations*). Results: see *Spike CI results* below.
- **SQLite — VERIFIED (sqlite.org, read 2026-12-14).** `wal.html`: changes "appended into a separate
  WAL file"; a checkpoint "does not normally truncate the WAL file … merely causes SQLite to start
  overwriting the WAL file from the beginning"; WAL deleted when the last connection closes cleanly;
  WAL-reset bug "fixed in version 3.51.3 (2026-03-13) and later". `lang_vacuum.html`: "Running VACUUM
  will clean the database of all traces of deleted content", an "alternative to setting PRAGMA
  secure_delete=ON"; up to about twice the file size in free space. `pragma.html#pragma_secure_delete`
  read only through a summary (ON zeroes deleted content in ordinary tables; FAST leaves freelist
  traces; FTS shadow tables not covered): **re-read verbatim before ADR-0013 code.**
- **Python 3.14 `sqlite3` — VERIFIED (docs.python.org/3.14).** `autocommit` "currently defaults to
  LEGACY_TRANSACTION_CONTROL. The default will change to False in a future Python release";
  `check_same_thread=False` → "write operations may need to be serialized by the user".
- **MDN `Response.body` — VERIFIED:** a `ReadableStream`, Baseline "widely available". Safari table
  not captured; WebKit behaviour is proven by Playwright in CI.
- **`httpx2` 2.18.1 / `httpcore2` 2.18.1 — VERIFIED from installed source (`.venv`, uv.lock hashes).**
  BSD-3-Clause; maintainer Pydantic Services Inc. `AsyncClient(follow_redirects=False, trust_env=True,
  verify=True)` defaults; `DEFAULT_TIMEOUT_CONFIG = Timeout(timeout=5.0)`; `DEFAULT_MAX_REDIRECTS =
  20`; `aiter_lines` default `max_line_length` 1 MiB. `httpcore2._ssl.default_ssl_context`: with
  `trust_env`, `SSL_CERT_FILE`/`SSL_CERT_DIR` override trust; on Windows/macOS `truststore`; on Linux
  `VERIFY_X509_PARTIAL_CHAIN | VERIFY_X509_STRICT` with OpenSSL compiled-in paths and fallbacks. The
  client does not read netrc unless `NetRCAuth` is used. Runtime deps: `anyio`, `httpcore2`, `idna`,
  `truststore` (+ `httpx2-jsfetch` on Emscripten only). pip-audit already covers them (Security
  workflow audits `--all-groups`).
- **Starlette 1.10.0 / Uvicorn 0.56.0 — VERIFIED from installed source.** All Uvicorn HTTP protocol
  implementations report ASGI `spec_version` "2.3"; for `< 2.4`, `StreamingResponse` runs the body
  and a `http.disconnect` listener in one task group and cancels the body on disconnect.
- **Experiment (agent, local preflight, NOT CI evidence):** scratch script, FastAPI relay of an
  `httpx2` SSE upstream; the client disconnected after 3 events; Aura's generator received
  `CancelledError`, a shielded cleanup ran, the upstream generator was cancelled. Exit 0.
- **Capacitor 9.1.1 — VERIFIED from installed source:** `CAPPlugin.notifyListeners(_:data:)` and
  `notifyListeners(_:data:retainUntilConsumed:)` (`Sources/Capacitor/CAPPlugin+Bridge.swift`).
- **`cryptography` (candidate, not a dependency) — PyPI JSON 2026-12-14:** latest 51.0.1,
  `Apache-2.0 OR BSD-3-Clause`, requires `cffi>=2.0.0` (CPython). pip-audit: see *Spike CI results*.
- **Local measurement (preflight):** Python 3.14.6, SQLite 3.53.1, `secure_delete` 0, OpenSSL 3.5.7.
  The container image is measured in CI (spike step in the container job).
- **Spike CI results (`388ab06`; CI [49473104227](https://github.com/dlroqa/Aura/actions/runs/49473104227),
  Security [49473104079](https://github.com/dlroqa/Aura/actions/runs/49473104079), iOS
  [49473104020](https://github.com/dlroqa/Aura/actions/runs/49473104020), all ✓, logs inspected).**
  MEASURED, container (`python:3.14-slim-bookworm`): Python 3.14.11, **SQLite 3.40.1** (< 3.51.3 →
  WAL rejected in ADR-0013), compile option `SECURE_DELETE` (default 1), FTS3/4/5 enabled; OpenSSL
  3.0.22; `/usr/lib/ssl/cert.pem` and `/usr/lib/ssl/certs` present. Candidate audit:
  `pip-audit==2.10.1 -r cryptography==51.0.1` → "No known vulnerabilities found". VERIFIED, iOS 27.2
  SDK (Xcode 27.2): `URLSession.AsyncBytes` (iOS 15.0+, `lines`); CryptoKit `SecureEnclave` (13.0+),
  `isAvailable`, P-256 `derRepresentation` (14.0+); `kSecAccessControlUserPresence`,
  `BiometryCurrentSet` ("invalidated" when "Face ID is re-enrolled"), `DevicePasscode`,
  `PrivateKeyUsage` (iOS 9.0+); `kSecAttrAccessibleWhenUnlockedThisDeviceOnly`;
  `UIApplicationProtectedDataWillBecomeUnavailable`, `isProtectedDataAvailable` (iOS 4.0+);
  `DCAppAttestService.isSupported`. **Not captured** (agent's pattern did not match the interface's
  module-qualified spelling, e.g. `Foundation::URLRequest`, `Swift::Bool`): `bytes(for:delegate:)`
  and `SecureEnclave.P256.Signing.PrivateKey(…accessControl:)`. Captured on `79977da` (iOS [49476327108](https://github.com/dlroqa/Aura/actions/runs/49476327108)):
  `func bytes(for request: URLRequest, delegate: (any URLSessionTaskDelegate)? = nil) async throws ->
  (URLSession.AsyncBytes, URLResponse)` (also `bytes(from:delegate:)`); Secure Enclave P-256
  `init(compactRepresentable:accessControl:authenticationContext:)` (iOS 13.0+) whose **default
  `accessControl` is `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`** (Aura must override it,
  ADR-0014). VERIFIED. Two initialisers with this signature are captured; the captured context does
  not show which is `Signing` and which `KeyAgreement` (identical signatures). The `iOS 18.0`
  attribute adjacent to `bytes(for:delegate:)` belongs to the `Failure` typealias, not the method.
- **Harness spike (added 2026-12-15, report-only iOS step).** Prints the SDK `sqlite3.h` version,
  the **simulator** runtime `libsqlite3` version, compile options and default `secure_delete`, and
  the `NSFileProtectionComplete`, CloudKit `encryptedValues`/`privateCloudDatabase` and
  `LAPolicyDeviceOwnerAuthentication` declarations. The simulator is not the owner's iPhone
  (iOS 26.6.2): the device SQLite runtime stays UNVERIFIED until measured on the device.
- **Harness spike results (`a7e386e`, iOS [49484208759](https://github.com/dlroqa/Aura/actions/runs/49484208759),
  log inspected; the run ✗ for an unrelated test, KI-031).** MEASURED, iOS 27.2 **simulator** runtime:
  `sqlite3_libversion` **3.54.0** (source id `2026-04-09 12:25:13 8fa8248e…aapl`, an Apple build; SDK
  header also 3.54.0); `threadsafe=2`; **default `secure_delete` = 2 (FAST)** — so any iPhone database
  must set `secure_delete=ON` explicitly; compile options include `ENABLE_FTS5`, `ENABLE_FTS3/4`,
  `ENABLE_SNAPSHOT`, `DEFAULT_WAL_SYNCHRONOUS=1`, `DEFAULT_SYNCHRONOUS=2`, `DEFAULT_AUTOVACUUM`,
  `OMIT_LOAD_EXTENSION`, `CODEC=see-cccrypt`, `HAS_CODEC_RESTRICTED`. 3.54.0 is newer than the
  3.51.3 WAL-reset fix, unlike the container's 3.40.1: **the backend and iOS runtimes differ**, and the
  device runtime (iOS 26.6.2) is still UNVERIFIED (proposal D-A device check). VERIFIED, iOS 27.2 SDK
  headers: `NSFileProtectionComplete` ("cannot be read from or written to while the device is locked
  or booting", iOS 4.0+); CloudKit `privateCloudDatabase`, `deleteRecordZoneWithID:completionHandler:`,
  `CKModifyRecordZonesOperation.recordZoneIDsToDelete`, `CKErrorQuotaExceeded = 25`,
  `CKErrorZoneNotFound = 26`; `kLAPolicyDeviceOwnerAuthentication = 2`. **Not captured:** CloudKit
  `encryptedValues` (the grep limit was filled by `privateCloudDatabase` doc examples; pattern split
  for the next run) — stays UNVERIFIED.

## M1A implementation (2026-12-15) — facts measured while implementing

- **`sqlite3` transaction control and pragmas** (MEASURED, local preflight, uv Python 3.14.6 / SQLite
  3.53.1; not CI evidence): `sqlite3.connect(..., autocommit=False)` reports `in_transaction == True`
  immediately after connecting and after every `commit()`; `PRAGMA foreign_keys=ON` issued inside that
  transaction reads back **0** (silent no-op). Set in `autocommit=True` mode it reads back 1, and
  switching `conn.autocommit = False` afterwards keeps it. `VACUUM` runs after switching to
  `autocommit=True`. Hence `storage/database.py` sets and reads back the pragmas before switching
  (ADR-0013 §1). The container (SQLite 3.40.1) repeats the pragma read-back in CI
  (`tests/container/storage_check.py`).
- `with sqlite3.connect(...)` commits or rolls back but does **not** close the connection (Python
  `sqlite3` docs, context manager section; observed as `ResourceWarning` under `pytest -W error`).
  Tests use `contextlib.closing`.
- SQLite `STRICT` tables need SQLite ≥ 3.37.0 (sqlite.org `stricttables.html`); container 3.40.1 and
  local 3.53.1 both accept them (CI container check, local tests).
- **D-3b dependency review, `cryptography==51.0.1`** (2026-12-15, before installation, as the owner
  required): PyPI JSON API — license `Apache-2.0 OR BSD-3-Clause`, not yanked, no PyPI-listed
  vulnerabilities; requires `cffi>=2.0.0` on CPython. Wheels: `cp311-abi3` manylinux_2_28/2_34 for
  **x86_64 and aarch64** (CI runner and the owner's Apple-silicon Docker host; the container's Debian
  bookworm has glibc 2.36). `uvx pip-audit==2.10.1 -r` (`cryptography==51.0.1`, resolved with its
  dependencies): "No known vulnerabilities found" (MEASURED locally; the Security workflow re-audits the
  hash-locked `uv.lock` on every push). Locked with the CI-pinned uv 0.13.13 (`uv.lock` version 1,
  revision 5 unchanged): `cryptography 51.0.1`, `cffi 2.1.1` (cp314 wheels for x86_64 and aarch64),
  `pycparser 3.12`. Used only through `load_der_public_key`, `EllipticCurvePublicKey.verify` with
  `ECDSA(SHA256)` and, in tests only, key generation and signing.
- Python logging: filters attached to a **logger** apply only to records created by that logger, not to
  records propagated from child loggers; filters on **handlers** see every record the handler emits
  (Python `logging` docs, *Filter Objects*). Hence the key-redaction filter is attached to handlers
  (`__main__.py`), after `uvicorn.Config` has configured uvicorn's handlers.
- asyncio: a task cancelled before its first step never executes its coroutine body (no `try/finally`
  runs). MEASURED in `test_turns.py` (hang before the fix in `harness/turns.py`).

## R-2 facts and failing-first evidence record (2026-12-17)

Facts relied on by the R-2 corrections (VERIFIED from the installed sources or MEASURED locally, Python 3.14.6):
- CPython: an `async for` that leaves an async generator early (`break` or an exception) does **not** close it;
  the event loop's async-generator finalizer schedules `aclose()` later. MEASURED: an adapter with a 5-step
  asynchronous cleanup was still open when the turn's terminal was committed
  (`test_ki043_the_adapter_is_closed_before_the_terminal_is_committed` failed before `contextlib.aclosing` was used).
- asyncio `Timeout.__aexit__` converts only a `CancelledError` to `TimeoutError`; an adapter that swallows the
  deadline's cancellation and completes leaves the block without an exception, so `deadline.expired()` must be
  checked explicitly (gate-1 auditor finding F1, MEASURED).
- uvicorn 0.56.0: a response `Connection: close` header disables keep-alive for that connection in all three HTTP
  implementations (auditor, source review); hop-by-hop, so Tailscale Serve's reverse proxy does not forward it
  (upstream `ae1087cf`, R-0). The native URLSession cause of KI-044 remains UNVERIFIED.

### Preserved failing-first evidence (all attempt 1; none re-run or cancelled; re-read 2026-12-17 via `gh api`)

| Run | Workflow | Head | Conclusion | Key counts / expected failures |
| --- | --- | --- | --- | --- |
| [49699946715](https://github.com/dlroqa/Aura/actions/runs/49699946715) / [49699946657](https://github.com/dlroqa/Aura/actions/runs/49699946657) / [49699946751](https://github.com/dlroqa/Aura/actions/runs/49699946751) | CI / Security / iOS | `54cb67e` (deployed candidate) | success ×3 | pytest 330; 109 XCTest + 4 XCUITest |
| [49962866970](https://github.com/dlroqa/Aura/actions/runs/49962866970) | iOS | `ee54363` | failure | KI-044 A-6 second-turn transport failure |
| [49981614861](https://github.com/dlroqa/Aura/actions/runs/49981614861) | CI | `81dbb30` (R-1) | failure (intended) | 340 collected, 7 failed: 6 KI-043 contract + `test_only_the_turn_stream_asks_the_client_to_close_the_connection` |
| [49981614833](https://github.com/dlroqa/Aura/actions/runs/49981614833) | Security | `81dbb30` | success | gitleaks 168 commits |
| [49981614918](https://github.com/dlroqa/Aura/actions/runs/49981614918) | iOS | `81dbb30` (R-1) | failure (intended) | 122 total, 3 failed: `testATurnEndedRenewalBeforeTheCompletionStillDeliversTheReply`, `testATurnEndedRenewalAfterAConfirmedCancelStillDeliversTheCancelledOutcome`, `testAStreamEndingWithoutTerminalAfterATurnEndedRenewalIsInterrupted` |
| [50052221903](https://github.com/dlroqa/Aura/actions/runs/50052221903) | CI | `089e8bf` (R-1B) | failure (intended) | 382 tests, 37 failed (7 R-1 + 12 KI-045 + 18 KI-046), all `AssertionError` |
| [50052222009](https://github.com/dlroqa/Aura/actions/runs/50052222009) | Security | `089e8bf` | success | gitleaks 174 commits |
| [50052222029](https://github.com/dlroqa/Aura/actions/runs/50052222029) | iOS | `089e8bf` (R-1B) | failure (intended) | 122 total, the same 3 R-1 XCTests failed |

GitHub artifact digests (SHA-256 of the artifact zip as reported by GitHub; decisive test-result artifacts only —
simulator apps, APKs and screenshots are rebuildable from the SHA):

| Run | Artifact (name prefix) | Expires (UTC) | Digest |
| --- | --- | --- | --- |
| 49699946751 | `ios-test-results-54cb67e` | 2027-03-16T02:15:53Z | `sha256:7a94394384fd5ce46d86ae82711d3e0123c63764ec3a81158873657a5c2c8e1a` |
| 49962866970 | `ios-test-results-ee54363` | 2027-03-17T02:52:15Z | `sha256:51249b7d7118642d70c3effef8c1cf04eb8172ae35fb6e1777fdeffb23be6b9c` |
| 49981614861 | `backend-test-results-81dbb30` | 2027-03-17T05:11:19Z | `sha256:8b04f1fb2b870a4a9242ada5c6f023bca8f1444996fb93ab154faee9af5c7b12` |
| 49981614918 | `ios-test-results-81dbb30` | 2027-03-17T05:11:19Z | `sha256:64af0a8d7fa6acd500f0cca40197c865d347d658ffbb09d49e2751e90da76aee` |
| 49981614833 | `dependency-audit-81dbb30` | 2027-03-17T05:11:19Z | `sha256:5714d424372457872effa70b3fa7e659a1679ba9d0986a3d4590cddd3ea54468` |
| 50052221903 | `backend-test-results-089e8bf` | 2027-03-17T12:24:45Z | `sha256:54e62e5abde2fcb9bf02141503872b8f02f9a706f6a9e272b537bab7fa50c073` |
| 50052222029 | `ios-test-results-089e8bf` | 2027-03-17T12:24:45Z | `sha256:2bf015f63b501382957352dd20481dbfce668fe54a6111189913d4747a79b009` |
| 50052222009 | `dependency-audit-089e8bf` | 2027-03-17T12:24:45Z | `sha256:f5ab06fe9d23f0aba610f96074b984c7dcc2b6187d420912aea29119de198cb8` |

Retention is already at GitHub's 90-day maximum. **Optional owner-held private copies (owner decision; act before
≈ 2027-03-01):** on a trusted machine with `gh` signed in, outside any repository, one command per run, for example
`gh run download 50052222029 -n ios-test-results-089e8bf301182cdc9b2b4f6d9fe6dfeb6e2211f8 -D aura-evidence/50052222029`
(full artifact names: `gh run view <run> --json artifacts`); then compare `shasum -a 256` of the downloaded zip
(`gh api repos/dlroqa/Aura/actions/artifacts/<id>/zip > a.zip`) with the digest above and keep the copies in
owner-controlled private storage. Do not copy artifact contents, crash reports, server or job logs into the
repository or a chat. No external service is introduced and nothing is transferred automatically. The historical
KI-039 artifact exposure stays a separate owner decision.
