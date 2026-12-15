# M1A development backend and device-testing procedure (O-11) — PROPOSED, NOT EXECUTED

**Status: PROPOSED — awaiting the owner's approval of this exact procedure** (owner directive
2026-12-15, `milestones/M1.md` §12.1 item 6). Nothing below has been run by an agent. Until it is
approved: no change to the running MacBook Air deployment, no new infrastructure, no Tailscale change,
no development build on the owner's iPhone. Synthetic data only (D-7); fake provider only (no D-1).

## 1. What stays exactly as it is (the stable, accepted deployment)
| Item | Stable deployment (unchanged) |
| --- | --- |
| Compose file / project | `docker-compose.yml`, default project name of its checkout |
| Loopback port | `127.0.0.1:8000` |
| Volume | `<project>_aura-data` (hashed gate tokens) |
| Tailscale Serve | HTTPS 443 → `127.0.0.1:8000`; other handlers (for example 8735) untouched |
| App on the iPhone | the accepted M1 entry-gate build, paired with the stable server |
| Data | diagnostic only |

The stable containers are never stopped, rebuilt or reconfigured by this procedure. Every command
below names the development project explicitly (`-p aura-m1a-dev`), so Compose cannot address the
stable project.

## 2. Development backend (separate in every respect)
| | Development backend |
| --- | --- |
| Source | `milestone/m01-conversation` at the M1A candidate commit (recorded in `HANDOFF.md`) |
| Compose | `docker-compose.dev.yml`, project **`aura-m1a-dev`** |
| Image tag | `aura-server:m1a-dev` (the stable image tag is not reused) |
| Loopback port | **`127.0.0.1:8001`** |
| Volume | **`aura-m1a-dev_aura-dev-data`** (own tokens, enrollment state, SQLite history) |
| Provider | fake only, `deploy/dev/providers.toml` (no key, no network) |
| HTTPS origin | `https://<machine>.<tailnet>.ts.net:<DEV_PORT>` via Tailscale Serve on a **separate HTTPS port** |
| Credentials | separate device token and enrollment code, issued by this backend's CLI only |
| Feature/version boundary | API version 1, `features.text_conversation=true` only here; stable reports it false |

`<DEV_PORT>`: proposed **8444**, to be confirmed free by the owner with `tailscale serve status`
(it must not be 443, 8735 or any other existing handler).

### 2.1 Owner steps on the Mac (after approval)
1. Use a **separate checkout** for the development build so the stable checkout and its signing diff
   and `stash@{0}` stay untouched, for example:
   ```bash
   git clone <repository> ~/aura-m1a-dev && cd ~/aura-m1a-dev
   git checkout <M1A candidate commit>
   ```
   In this clone **only**, select the owner's signing team in Xcode for the development install
   (a local, never-committed change, as in the stable checkout). The stable checkout, its signing diff
   and `stash@{0}` are not opened, rebuilt or changed.
   **ARM64 first check (UNVERIFIED until this step):** CI builds and tests the image on x86_64 only.
   The lockfile pins aarch64 wheels for every compiled dependency (`cryptography 51.0.1`, `cffi`,
   `pydantic-core`; `REFERENCE-VERIFICATION.md`) and the stable image already builds on this Mac, but
   the M1A image on Apple silicon is first proven here:
   `docker compose -p aura-m1a-dev -f docker-compose.dev.yml build` must succeed before anything is
   published; then `docker image inspect aura-server:m1a-dev --format '{{.Architecture}}'` → `arm64`.
2. Start the development backend (loopback only):
   ```bash
   export AURA_DEV_ORIGIN=https://<machine>.<tailnet>.ts.net:8444
   docker compose -p aura-m1a-dev -f docker-compose.dev.yml up --build -d
   docker compose -p aura-m1a-dev -f docker-compose.dev.yml ps        # only aura-m1a-dev
   docker compose ps   # run in the STABLE checkout: stable container still up, unchanged
   ```
3. Publish it to the tailnet on the separate HTTPS port (Serve, never Funnel). Check the syntax with
   `tailscale serve --help` on the Mac first (UNVERIFIED for this Tailscale version):
   ```bash
   tailscale serve --bg --https=8444 http://127.0.0.1:8001
   tailscale serve status       # 443 → :8000 (stable) AND 8444 → :8001 (dev), 8735 untouched
   tailscale funnel status      # no Funnel
   ```
4. Check it (no secrets in the output):
   ```bash
   ./scripts/check-deployment.sh https://<machine>.<tailnet>.ts.net:8444 8001
   curl -s https://<machine>.<tailnet>.ts.net:8444/api/health   # text_conversation: true
   curl -s https://<machine>.<tailnet>.ts.net/api/health        # stable: text_conversation: false
   ```

### 2.2 Teardown (reversible; owner)
```bash
tailscale serve --bg --https=8444 off                     # only the dev handler; never `serve reset`
docker compose -p aura-m1a-dev -f docker-compose.dev.yml down   # keeps the dev volume
# deleting the dev volume needs a separate owner decision:
#   docker volume inspect aura-m1a-dev_aura-dev-data   (label com.docker.compose.project=aura-m1a-dev)
```

## 3. The iPhone: one app at a time, and the D-A1 / stable-pairing interaction
Separate backends do **not** allow two Aura builds side by side: both use the bundle identifier
`io.github.dlroqa.aura`, so installing the M1A build **replaces** the gate build. The app holds **one**
pairing (one Keychain credential, bound to one origin).

**Why a separately identified app does not satisfy D-A1 / M1-8:** that check is about the *existing*
Keychain item of the *installed* gate build surviving a different-version install of the same app. A
new bundle identifier (O-13) has its own Keychain items and starts unpaired, so it proves nothing about
the upgrade. D-A1 must be run on `io.github.dlroqa.aura` installed over the paired gate build.

**The interaction:** D-A1 has two halves. (a) *still paired after the upgrade* is checked against the
**stable** server (the pairing that exists). (b) *enrollment with a CLI code* needs a server with M1A
enrollment, i.e. the **development** backend — the stable gate-version server has no enrollment route
(and must not be upgraded). Doing (b) means re-pairing the same app with the development origin, which
**replaces the stable pairing on the phone** (the stable server's token stays valid on the server: local
unpairing never revokes). Returning the phone to the stable server afterwards needs a stable token:
either one the owner still holds, or a **new token issued with the stable server's CLI** — that writes the
stable deployment's token store, i.e. it changes the stable deployment's credentials and needs explicit
owner approval (decision **S11-3** below).

**Proposed sequence (Option A; preserves the stable deployment and the recorded pairing evidence):**
1. Record the stable state first (owner, no secrets): `docker compose ps` in the stable checkout,
   `tailscale serve status`, stable `python -m aura_server.tokens list` (ids and names only), the app's
   Settings line *Paired with … as …*.
2. Install the signed M1A build from the separate clone over the gate build.
3. **D-A1 (a):** Settings still shows the same origin and device name; *Check connection* succeeds (a
   `general` route on the stable server). Text chat stays hidden (stable reports `text_conversation:
   false`). **Do not tap *Enroll this iPhone* while paired with the stable server** (KI-034: it would
   fail with 404 and change nothing). This closes the G-1 different-version upgrade condition.
4. *Unpair this iPhone* (local only), then pair with the development origin and a **development** token.
5. **D-A1 (b):** enroll with a development code; compare the fingerprint with the development CLI's
   `tokens list`.
6. Run D-A2 and M1-1…M1-10 (§4) against the development backend.
7. Return to the stable server per S11-3, or stay on the development backend until M1A is accepted.
   Rolling back to the gate build = reinstall it from the stable checkout with Xcode; it then shows
   whatever pairing the Keychain holds at that moment.

- **Option B (O-13):** a separately identified development app (for example
  `io.github.dlroqa.aura.dev`) for steps 5–6, so the main app stays paired with the stable server
  throughout. Avoids S11-3, but needs a project/signing change (new bundle identifier, display name,
  App Group and widget identifiers) that is **not prepared**, and D-A1 (b) would then be shown on the
  dev app, not on the upgraded install. Not recommended for M1A.

## 4. Device acceptance M1A (`milestones/M1.md` §9.2) — after approval
Signed Xcode build of the M1A candidate, development backend, fake provider, **synthetic prompts only**
(for example "Synthetic check one"). For each row the owner reports PASS / FAIL / NOT RUN with notes.

| # | Check | Steps | Expected |
| --- | --- | --- | --- |
| D-A1 / M1-8 | Upgrade, pairing, enrollment | Install over the gate build; open Settings → still paired (stable). Re-pair to the dev origin with a dev token. Mac: `docker compose -p aura-m1a-dev -f docker-compose.dev.yml exec aura python -m aura_server.tokens enroll <id>`; app: *Enroll this iPhone* → native prompt → code | Gate pairing survived the upgrade; enrollment succeeds; `… tokens list` fingerprint = app's fingerprint |
| D-A2 | Synthetic conversation | Talk → type "Synthetic check one" → Send | Streamed reply from the fake provider; appears in History |
| M1-1 | Incremental text, timing | Send with the **slow** profile (see §5); note time to first text and to completion | Text appears progressively (MEASURED; transport only) |
| M1-2 | Cancel | During a slow reply press **Stop** | Reply stops, marked "Stopped" |
| M1-3 | Airplane mode | During a slow reply enable airplane mode | Clear error; after reconnecting *Try again* works |
| M1-4 | Restart | Force-quit, reopen, History | History present |
| M1-5 | Delete | Delete one conversation, then *Delete all* (Face ID) | Gone, also after relaunch |
| M1-6 | Lock during a reply | Lock the iPhone during a slow reply, unlock | Nothing sensitive on the lock screen; turn shown as cancelled after reloading |
| M1-7 | Revocation | Mac: `… tokens revoke <id>` during a reply | Reply ends; app returns to pairing; history not visible |
| M1-9 | Server-enforced bound | Diagnostic build with the app's own cancellation disabled (switch prepared separately, needs approval); lock during a slow reply | Server ends the turn within the stated bound (≈ class-key grace + 20 s lease + 1 s); nothing sensitive fetched afterwards. First physical evidence for locked Secure Enclave signing |
| M1-10 | Presence for delete-all | *Delete all* → cancel the Face ID/passcode prompt; then confirm | Cancel deletes nothing; confirm deletes |

**M1-9 needs a diagnostic build switch** (KI-032), which is **not implemented**. Proposal for owner
approval (decision S11-4): a Swift compilation condition `AURA_DIAGNOSTIC_NO_LOCK_CANCEL` set **only** in
a separate `Diagnostic` build configuration that no scheme archives; with it, `LeaseKeeper` does not stop
the turn on lock/resign-active, so only the server lease ends it. Safeguards: the Release archive is
built without it and the iOS workflow checks that the marker string is absent from the archived binary
(as for the simulator-only keys); the diagnostic build shows a permanent "Diagnostic build" banner; it is
installed only for the M1-9 run and replaced by the normal M1A build immediately afterwards; the server
needs no change (the lease is enforced for every client). Until approved and implemented, **M1-9 is NOT
RUNNABLE**; M1-6 (cooperating client) is unaffected.

## 4.1 Data, migration and rollback rules
- **No real data:** the development volume starts empty; nothing is copied from the stable volume or
  any other store; synthetic prompts only; fake provider only (no key, no network).
- **Migration:** the development database is created and migrated by the M1A image on first start
  (schema 1; a pre-migration snapshot is taken automatically for upgrades). The stable deployment has
  no conversation database and is never migrated.
- **Rollback:** §2.2 teardown (removes only the dev Serve handler and the dev containers); app rollback
  per §3 step 7. The stable containers, image, volume, tokens and Serve handler are never touched.
- **Not done by this procedure:** Funnel, tailnet policy changes, new hosts, TestFlight, CloudKit,
  stable token changes (except S11-3 if approved), any change to Hermes or other services.

## 4.2 Owner decisions for step 11
| ID | Decision | Recommendation |
| --- | --- | --- |
| S11-1 | Approve this procedure (dev backend, separate clone, project `aura-m1a-dev`, port 8001) | Approve |
| S11-2 | Approve the Tailscale Serve handler on a separate HTTPS port (proposed 8444, after `tailscale serve status`) | Approve |
| S11-3 | How the phone returns to the stable server after D-A1 (b): existing stable token / new stable token via the stable CLI / stay on dev until M1A acceptance | Stay on dev until acceptance, then decide |
| S11-4 | Implement the M1-9 diagnostic build switch as proposed above (KI-032) | Approve, as a separate commit with CI evidence before the M1-9 run |
| O-13 | Separately identified dev app | Not for M1A |

## 5. Choosing the slow fake profile
The development backend offers two fake profiles (`deploy/dev/providers.toml`): `synthetic` (short
reply, default) and `synthetic-slow` (about 20 s). M1A has no profile picker in the app; for the slow
rows the owner switches the **default** in the dev checkout's `deploy/dev/providers.toml`
(`default = "synthetic-slow"`) and restarts only the dev project:
`docker compose -p aura-m1a-dev -f docker-compose.dev.yml restart`. A conversation keeps the
profile it was created with, so start a **new** conversation (*New* on the Talk screen) afterwards.
