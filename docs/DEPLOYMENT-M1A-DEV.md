# M1A development backend and device-testing procedure (O-11)

**Status: APPROVED by the owner 2026-12-15** (*Owner authorization — M1A Step 11 preparation and
physical acceptance*), with safeguards: S11-1 approved; S11-2 approved **conditionally** (port free,
Tailscale syntax verified, existing handlers unchanged, never Funnel); S11-3 approved (stay on the
development backend until M1A acceptance, subject to a successful upgrade test); S11-4 approved
(implemented as a separate commit, §4.3); O-13 **deferred** (no separate bundle identifier in M1A).
Execution is **owner-guided, one step at a time** (§6). Nothing is run by an agent on the Mac or the
iPhone. Synthetic data only (D-7); fake provider only (no D-1).

**Stop conditions** (owner directive §10): any required workflow fails; ARM64 not demonstrated;
development isolation fails; stable infrastructure would need a change; physical authentication or
streaming security fails; a new material architectural decision is needed.

## 1. What stays exactly as it is (the stable, accepted deployment)
| Item | Stable deployment (unchanged) |
| --- | --- |
| Checkout | the existing stable checkout, its local signing diff and `stash@{0}` — not opened, rebuilt or changed |
| Compose file / project | `docker-compose.yml`, default project name of its checkout |
| Container, image, volume | never stopped, rebuilt, reconfigured or copied; `<project>_aura-data` (hashed gate tokens) |
| Loopback port | `127.0.0.1:8000` |
| Tailscale Serve | HTTPS 443 → `127.0.0.1:8000`; the 8735 handler and every other handler untouched; tailnet policy untouched |
| Other services | Hermes and everything else on the Mac untouched |
| Stable credentials | no stable token issued or revoked without a separate explicit approval |

Every development command names the development project explicitly (`-p aura-m1a-dev`), so Compose
cannot address the stable project. `scripts/check-dev-deployment.sh` records the stable state before
anything starts and proves afterwards that it did not change (§2.2).

## 2. Development backend (separate in every respect)
| | Development backend |
| --- | --- |
| Source | separate clone at the exact candidate commit recorded in `HANDOFF.md` |
| Compose | `docker-compose.dev.yml`, project **`aura-m1a-dev`** |
| Image tag | `aura-server:m1a-dev` (arm64, built on the Mac) |
| Loopback port | **`127.0.0.1:8001`** |
| Volume | **`aura-m1a-dev_aura-dev-data`** (own tokens, enrollment state, SQLite history; starts empty) |
| Provider | fake only, `deploy/dev/providers.toml` (no key, no network) |
| HTTPS origin | `https://<machine>.<tailnet>.ts.net:8444` (Tailscale Serve, separate HTTPS port; never Funnel) |
| Credentials | separate device token and enrollment code, issued by this backend's CLI only |
| Feature boundary | `features.text_conversation=true` only here; the stable server reports false |

### 2.1 Owner steps on the Mac
1. **Separate checkout** (the stable checkout is not touched):
   `git clone https://github.com/dlroqa/Aura.git ~/aura-m1a-dev && cd ~/aura-m1a-dev && git checkout <candidate>`.
   In this clone only, select the owner's signing team in Xcode for device installs (a local,
   never-committed change, as in the stable checkout).
2. **Preflight record (read-only)**, from the clone, before anything is started:
   `./scripts/check-dev-deployment.sh preflight ~/aura-m1a-baseline 8444 8001` — records the stable
   container id, image id, start time, mounts, loopback health and `tailscale serve status --json`
   (mode 600, no secrets) and checks that 8001, 8444, the project and the dev Serve port are free.
3. **ARM64 build** (UNVERIFIED until this step; CI builds x86_64 only):
   `AURA_DEV_ORIGIN=https://<machine>.<tailnet>.ts.net:8444 AURA_COMMIT=$(git rev-parse HEAD) docker compose -p aura-m1a-dev -f docker-compose.dev.yml build`
   then `docker image inspect aura-server:m1a-dev --format '{{.Architecture}}'` → `arm64`.
4. **Start (loopback only)**:
   `AURA_DEV_ORIGIN=… docker compose -p aura-m1a-dev -f docker-compose.dev.yml up -d`;
   `docker compose -p aura-m1a-dev -f docker-compose.dev.yml ps`; `curl -s http://127.0.0.1:8001/api/health`.
5. **Publish (S11-2 conditions first)**: `tailscale version`; `tailscale serve --help` (confirm the
   `--https=<port>` and `--bg` syntax for this version); `tailscale serve status` (no 8444 handler). Then
   `tailscale serve --bg --https=8444 http://127.0.0.1:8001`. Never `tailscale funnel`, never `serve reset`.
6. **Validate**: `./scripts/check-dev-deployment.sh check https://<machine>.<tailnet>.ts.net:8444 8001 ~/aura-m1a-baseline`
   (§2.2). Exit 0 is required; exit 2 (something skipped) is reviewed line by line with the owner and is
   never reported as a pass.

### 2.2 Development validation (`scripts/check-dev-deployment.sh`)
`scripts/check-deployment.sh` (the gate G-5 tool) is **not used** for the development origin: its
certificate check hardcodes port 443 and it keeps the KI-028 limitations (silent interface skip, no
IPv6). It stays unchanged; **KI-028 is not resolved**. The supplementary script checks, read-only and
without any token:

| Area | Check |
| --- | --- |
| Origin | `https://host:port` parsed (no path, credentials or query); port ≠ 443; `*.ts.net` host |
| No public reachability | every DNS answer in the tailnet ranges (100.64.0.0/10, fd7a:115c:a1e0::/48); Funnel off; no `AllowFunnel` entry. Reachability from the public internet itself cannot be tested from the Mac (reported as INFO) |
| TLS | `curl` with normal verification (no `-k`) per IPv4 and IPv6 to the real `host:port`; certificate on that port currently valid and naming the host |
| Authorisation | `GET /api/session`, `/api/providers`, `/api/conversations`, `/api/auth/challenge`, `POST /api/conversations`, `/api/device/keys`, `DELETE /api/conversations` → 401 without a token; 401 with an invalid token |
| Plain HTTP | no API on `http://host:port` or `http://host` |
| Loopback bind | every listener on 8001 is `127.0.0.1` or `[::1]`; backend answers on loopback |
| LAN isolation (KI-028 items) | every non-loopback interface address from `ifconfig`, IPv4 **and** IPv6 (link-local with zone), refuses 8001; no addresses of a family → explicit `SKIP` (exit 2) |
| Stable untouched | stable container id, image, start time, mounts and loopback health equal the preflight record; every existing Serve handler unchanged; only the 8444 entry added, proxying to `127.0.0.1:8001` |
| Dev isolation | dev container publishes only `127.0.0.1:8001`; image `aura-server:m1a-dev`, arm64; the stable container mounts no dev volume |

Its parsing and comparison helpers are covered by `self-test` in CI (`tests/unit/test_dev_deployment_script.py`);
the live checks are evidence only when run on the Mac.

### 2.3 Teardown (reversible; owner)
```bash
tailscale serve --bg --https=8444 off                           # only the dev handler; never `serve reset`
docker compose -p aura-m1a-dev -f docker-compose.dev.yml down   # keeps the dev volume
# deleting the dev volume needs a separate owner decision (synthetic data only)
```

## 3. The iPhone: one app, one pairing
Both builds use `io.github.dlroqa.aura`, so the M1A build **replaces** the gate build; the app holds one
pairing (one Keychain credential bound to one origin). O-13 (a separate bundle identifier) is deferred:
it would start unpaired and prove nothing about D-A1.

D-A1 has two halves: (a) the existing pairing survives a different-version install — checked against the
**stable** server; (b) enrollment with a CLI code — needs M1A enrollment, i.e. the **development**
backend. (b) replaces the stable pairing on the phone.

### 3.1 Stable pairing rollback requirements (S11-3) — explained before unpairing
- *Unpair this iPhone* is **local only**: the phone deletes its stable token and proof keys from the
  Keychain. The stable server is not contacted; the stable token **stays valid** in the stable token store.
- The stable server stores only a **hash** of that token. After unpairing, the phone can return to the
  stable server only with (1) the original stable token string, if the owner kept it somewhere secure, or
  (2) a **new stable token** from the stable CLI — a change to the stable deployment's credentials that
  needs a **separate explicit approval** (not granted). Revoking the old stable entry is the same kind of
  change and is also not done.
- With the M1A build, a re-paired stable server serves `general` routes only (Check connection); text
  chat stays hidden (`text_conversation: false`); *Enroll this iPhone* must not be tapped there (KI-034).
- Rolling the **app** back to the gate build = reinstall from the stable checkout with Xcode (owner);
  it shows whatever pairing the Keychain holds at that moment.
- Per S11-3 the phone stays paired with the development backend until M1A acceptance; returning to the
  stable server is decided after acceptance.

## 4. Device acceptance M1A (`milestones/M1.md` §9.2)
Signed Xcode builds from the separate clone, development backend, fake provider, **synthetic prompts
only** ("Synthetic check one" …). *Voice activation while locked* stays **OFF** throughout (no approved
test needs it). No device token, enrollment code, proof, key fingerprint or device id is pasted into chat,
screenshots or logs: the owner reports PASS / FAIL / NOT RUN, timings and status words; key-fingerprint
comparisons are done by the owner on the Mac and reported as "match" / "no match".

| # | Check | Steps | Expected |
| --- | --- | --- | --- |
| D-A1(a) / M1-8 | Upgrade keeps the pairing | Install the normal M1A build (scheme **App**) over the paired gate build; Settings; *Check connection* | Same origin and device name; check succeeds; text chat hidden (stable) |
| D-A1(b) | Enrollment | After §3.1 confirmation: unpair; pair with a **dev** token; Mac: `docker compose -p aura-m1a-dev -f docker-compose.dev.yml exec aura python -m aura_server.tokens enroll <id>`; app: *Enroll this iPhone* → native prompt → code | Enrolled; owner compares the app's fingerprint with `… tokens list` on the Mac: match |
| D-A2 | Synthetic conversation | Talk → "Synthetic check one" → Send | Streamed fake reply; in History |
| M1-1 | Incremental text | `synthetic-slow` profile; note time to first text and to completion | Progressive text (MEASURED; transport only) |
| M1-2 | Cancel | **Stop** during a slow reply | Stops; marked "Stopped" |
| M1-3 | Airplane mode | Airplane mode during a slow reply; then off; *Try again* | Clear error; retry works |
| M1-6 | Lock (cooperating client) | Lock during a slow reply; wait 30 s; unlock | Nothing sensitive on the lock screen; turn shown cancelled after reloading |
| M1-4 | Restart | Force-quit; reopen; History | History present |
| M1-5 / M1-10 | Delete, presence | Delete one conversation; *Delete all* → **cancel** the Face ID/passcode prompt (nothing deleted); *Delete all* → confirm | Cancel deletes nothing; confirm deletes all, also after relaunch |
| M1-9 | Server-enforced bound | Diagnostic build, `synthetic-lease-probe`, §4.3 | §4.3 pass conditions |
| M1-7 | Revocation (last) | Mac: `… tokens revoke <id>` during a slow reply (normal build) | Reply ends (`unauthorized`); app returns to pairing; history not visible |

**Progress (2026-12-17; details `HANDOFF.md`):** D-A1(a), D-A1(b), D-A2 PASS with recorded limitations; **M1-1
ACCEPTED by the owner** (M1-1 only). M1-2 procedure PROPOSED, not authorised. M1-3, M1-6, M1-4, M1-5/M1-10, M1-9,
M1-7 and the G-1 upgrade test remain; the matrix as a whole is **not** PASS.

### 4.1 Order (prerequisites first, destructive and revoking steps last)
1. D-A1(a) on the stable server → §3.1 confirmation → D-A1(b) on the development backend.
2. D-A2, M1-1, M1-2, M1-3, M1-6, M1-4 with the normal build (they need an enrolled device and history).
3. M1-5 / M1-10 (deletes history; nothing later depends on it).
4. M1-9 with the diagnostic build, then **reinstall the normal build** over it (Keychain kept: still paired
   and enrolled; banner gone) and run one D-A2 again to confirm.
5. M1-7 last: revocation deletes the phone's dev credential and keys; continuing afterwards needs a new
   dev token and enrollment code from the dev CLI.

### 4.2 Profiles
`deploy/dev/providers.toml` (dev clone) offers `synthetic` (short, default), `synthetic-slow` (≈ 20 s:
M1-1, M1-2, M1-3, M1-6, M1-7) and `synthetic-lease-probe` (≈ 120 s: M1-9 only). M1A has no profile
picker: change `default = "…"` in the dev clone's file, then restart **only** the dev project
(`docker compose -p aura-m1a-dev -f docker-compose.dev.yml restart`) and start a **new** conversation
(a conversation keeps the profile it was created with). Restore `default = "synthetic"` afterwards.
**Current state (owner decision 2026-12-17):** the dev clone runs `synthetic-slow` (uncommitted local override next to
the local signing change; this repository's documentation checkout does not contain it). Restoration (R2) is
deferred until after the remaining slow-profile tests and needs separate authorisation; its expected counts,
statuses and content checks are taken from a fresh pre-R2 baseline.
Production timeouts and limits are unchanged (idle 60 s, total 300 s, turn deadline 300 s, reply cap
64 000 characters); the probe stays within them.

### 4.3 M1-9 — method and pass/fail conditions (fixed before the run)
**Question.** When the phone is locked during a reply and the app does **not** cooperate, does the server
end the turn within the documented bound, and does the Secure Enclave refuse K_unlock signatures while
locked? (ADR-0014 rev. 2.1: bound = class-key grace ≈ 10 s, UNVERIFIED + lease 20 s + tick 1 s.)

**Diagnostic build (S11-4, `AuraDiagnosticBuild.swift`).** Scheme **App-Diagnostic** (configuration
`Diagnostic`, the only place the condition `AURA_DIAGNOSTIC_NO_LOCK_CANCEL` is set). It changes only:
(1) lock/resign-active are recorded, not acted on; (2) a refused renewal does not close the stream;
(3) renewals are sent as a **non-cooperating client** would — no client lock-screen policy, no
locked-state refusal, unlocked context asserted, K_unlock loaded while unlocked at turn start — so the
Secure Enclave key policy (`WhenUnlockedThisDeviceOnly`) and the server are the only barriers;
(4) a background task keeps the app running for the time iOS grants, so renewal attempts after locking are
observed rather than hidden by suspension; (5) a permanent red banner and a UTC timeline (tap the banner;
no ids, tokens, proofs or content). Authentication, signature verification and all server-side security
are unchanged. It is never archived (both schemes archive Release), never uploaded, and CI fails if its
code appears in the Release archive or the normal Debug build (positive control: a Diagnostic build must
contain it). It is installed only for M1-9 and replaced by the normal build right after (§4.1 step 4).

**Measurement.**
1. Dev clone: `default = "synthetic-lease-probe"`; restart the dev project. Mac and iPhone on automatic
   time.
2. Mac, second terminal: `docker compose -p aura-m1a-dev -f docker-compose.dev.yml logs -t -f --no-color aura > ~/aura-m1-9-run1.log`
   (ids, timings and outcomes only).
3. iPhone (diagnostic build, banner visible): *New* conversation → "Synthetic check M1-9" → Send. Wait
   until the timeline shows **two** `renewal [device unlocked]: signed, server accepted (200)` lines.
4. Press the side button once; place the phone face down; do not touch it for **90 s**.
5. Unlock, open Aura, tap the banner, copy the timeline text (UTC times and status words only).
6. Mac: stop the capture (Ctrl-C), then
   `python3 scripts/m1_9_timeline.py --lock-time <willResignActive time> --unlock-time <didBecomeActive time> < ~/aura-m1-9-run1.log`.

**PASS requires all of:**
- P1 `m1_9_timeline.py` → `SERVER-SIDE RESULT: PASS`: S1 the turn ended `cancelled lease_expired`;
  S2 no client cancel and no completion; S3 end ≤ last accepted renewal + 22 s; S4 no renewal accepted
  after lock + 12 s, and end ≤ lock + 33 s; S5 no conversation request accepted between the end and the
  unlock.
- P2 the device timeline shows at least one `SECURE ENCLAVE REFUSED TO SIGN` after lock + 12 s, and **no**
  `signed, …` line after lock + 12 s.
- P3 that refusal precedes any `background time expired` line (the app was running when the Secure
  Enclave refused).
- P4 after unlocking, the conversation shows the turn as cancelled with its partial text.

**FAIL — stop and fail closed** (no further M1 testing; report): any renewal **signed** later than lock +
12 s (accepted *or* refused by the server: the key signed while locked); the server ends the turn later than
lock + 33 s or not at all while locked; the turn completes while locked; a conversation request is accepted
after the end before unlocking.

**INCONCLUSIVE — repeat (at most three runs), never reported as PASS:** server result INCONCLUSIVE
(e.g. `cancelled cancelled` = the connection closed; a client cancel); no renewal attempt between lock +
12 s and the background expiry (suspension hides the Secure Enclave behaviour: the server bound may still
pass, the locked-key claim stays UNVERIFIED).

The measured class-key grace is recorded as the time from `willResignActive` to
`protectedDataWillBecomeUnavailable` and to the first refused signature (MEASURED, one device). Ordinary
suspension or lost connectivity alone is never taken as proof that signing is unavailable while locked.

### 4.4 Expected stale-epoch refusals (owner-approved correction, 2026-12-16)
The D-A2 server check first expected "no 401/403"; that was incomplete (step 11 record in `HANDOFF.md`,
KI-041). Server-side checks of the normal-build tests now apply this rule:
- **Acceptable only together:** a `403` whose audit reason is `unknown or expired epoch` on an ordinary
  (non-challenge) request, followed by exactly **one** retry on the same route that is `allowed … (unlock
  key)` and succeeds, with no duplicate operation (e.g. one `201` create, one started turn).
- **Still stop conditions:** `timestamp outside the window`, any invalid or missing proof, any other refusal
  reason, two refusals in a row, a refusal without a matching success, a retried privileged (challenge)
  request, any other 4xx/5xx, any security-boundary violation.
- Not every `403` or every `proof_stale` is acceptable. Tests that deliberately exercise refusal (M1-6, M1-7,
  M1-9, M1-5/M1-10 cancel) keep their own expectations. No security requirement is relaxed.
- Evidence is read with allow-list log filters that print only timestamps, methods, routes with `<id>`, fixed
  reasons, key kinds and counts (never ids, tokens, proofs, nonces, epochs or bodies).

## 5. Data, migration and rollback rules
- **No real data:** the dev volume starts empty; nothing is copied from the stable volume or any other
  store; synthetic prompts only; fake provider only.
- **Migration:** the dev database is created by the M1A image on first start: migrations 1 and 2 are
  applied to the new empty file (schema **2**, persisted ordering, KI-035; no pre-migration snapshot,
  because there is nothing to protect). A dev database written by an earlier M1A build would get an
  online-backup snapshot in `/data/backups/` (mode 0600) before migration 2. The stable deployment has no
  conversation database and is never migrated. Check after start:
  `docker compose -p aura-m1a-dev -f docker-compose.dev.yml exec aura python -m aura_server.storage status`
  → `schema_version 2`, `journal_mode delete`, `secure_delete 1`, `foreign_keys 1`.
- **Rollback:** §2.3 teardown; app rollback per §3.1. Stable containers, image, volume, tokens and Serve
  handlers are never touched.
- **Not done:** Funnel, tailnet policy changes, new hosts, TestFlight, CloudKit, stable token changes, any
  change to Hermes or other services, real inference or internet providers.

## 6. Execution protocol (owner-guided, one step at a time)
The agent proposes **one** step (one command block); the owner runs it on the Mac or the iPhone and reports
the output (no tokens, codes, proofs, key fingerprints or device ids; the tailnet name may be replaced by
`<tailnet>`). The agent evaluates it as PASS / FAIL / SKIP before proposing the next step. Nothing is run
by the agent on the Mac or the iPhone. A stop condition (top of this file) ends the session with a report.

### 6.1 Read-only Mac preflight (changes nothing; before §2.1 step 1)
| # | Check | Command (Mac) | Expected |
| --- | --- | --- | --- |
| P-a | Host architecture and OS | `uname -m; sw_vers -productVersion` | `arm64` |
| P-b | Tools present | `docker version --format '{{.Server.Version}} {{.Server.Arch}}'; docker compose version; tailscale version; xcodebuild -version; git --version` | Docker server `arm64`; Xcode 27.2 |
| P-c | Stable deployment running, unchanged | `docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'`; `curl -s http://127.0.0.1:8000/api/health` | stable container up, `127.0.0.1:8000->8000`; health answers, `text_conversation` false |
| P-d | Serve / Funnel state | `tailscale serve status`; `tailscale funnel status` | 443 → `127.0.0.1:8000`, 8735 handler as before, no 8444 entry; no Funnel |
| P-e | Dev ports and project free | `lsof -nP -iTCP:8001 -sTCP:LISTEN; docker compose ls --all \| grep aura-m1a-dev; docker volume ls \| grep aura-m1a-dev` | no output from each |
| P-f | Stable checkout preserved | in the stable checkout: `git status --short; git stash list \| head -3` | only the local signing change; `stash@{0}` present |
| P-g | Disk space for the arm64 image | `df -h ~` | several GB free |
| P-h | Other services | `tailscale status --self --peers=false` (owner glances; nothing pasted beyond "connected") | Tailscale connected; Hermes left as it is |

### 6.2 Then
§2.1 steps 1–6 (clone at the candidate commit → preflight record → arm64 build → loopback start → S11-2
checks and Serve → validation), §4 in the order of §4.1, teardown only on the owner's decision (§2.3).
Results are recorded in `HANDOFF.md` as owner-reported evidence; M1A stays unaccepted until the owner
approves the completed device acceptance report.
