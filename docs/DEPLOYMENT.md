# Private HTTPS deployment (gate G-5, G-9) — Tailscale Serve on the owner's Mac

Owner decision 2026-12-10: Tailscale **Serve** (not Funnel) is the initial deployment. Tailscale is a
deployment choice, not an application dependency: Aura only needs an HTTPS origin with a publicly
trusted certificate. Nothing here was done by an agent; these are owner steps.

> **Temporary test deployment (owner decision 2026-12-14).** The owner's MacBook Air is a temporary
> development and physical-device acceptance host, **not Aura's permanent production server**. For
> it the owner chose to **keep the existing tailnet policy and machine name unchanged** (no new
> grants, no tags; existing Serve handlers such as port 8735 untouched). Consequences:
> - Step 2 (rename) and step 4 (restrict access) below are **not performed** for this deployment.
> - **There is no device-specific network restriction.** Any device that can reach the Mac in the
>   tailnet can reach Aura's HTTPS endpoint, not only the owner's iPhone: every device signed in to
>   the owner's account and any tagged device the policy allows. Only `/api/health` answers without
>   a paired device token (KI-027).
> - **Diagnostic data only:** no real conversations, personal information or AI memory.
> - The existing machine name is published in Certificate Transparency logs once HTTPS certificates
>   are issued for it.
> - A **permanent production host must have a dedicated access-control architecture**
>   (`SECURITY.md` → *Temporary test deployment vs permanent production host*). Steps 2 and 4 are
>   the starting point for that host, not for this one.

Facts used below (read 2026-12-10, `docs/REFERENCE-VERIFICATION.md`): Serve "lets you share a local
service securely within your Tailscale network"; Funnel would expose it "to the entire internet".
Serve requires HTTPS certificates enabled for the tailnet; certificates come from Let's Encrypt and
**machine names are published in Certificate Transparency logs**. The default tailnet policy allows
all devices in the tailnet to reach each other. A `--bg` Serve configuration persists across reboots.

## 1. One-time setup on the Mac
1. **Install Tailscale** — Standalone variant (recommended by Tailscale) from
   <https://tailscale.com/download/mac>, or the Mac App Store app. Sign in. Both variants include
   the `tailscale` CLI and can Serve ports (not files). If `tailscale version` is not found in
   Terminal, the CLI is inside the app bundle; the exact enable step is not in the pages read
   (UNVERIFIED: `/Applications/Tailscale.app/Contents/MacOS/Tailscale version`).
2. **Machine name** (before enabling HTTPS): admin console → *Machines* → the Mac → menu →
   *Edit machine name* → a non-identifying name such as `aura-host`; untick *Auto-generate from OS
   hostname*. The name becomes `https://aura-host.<tailnet>.ts.net` and is public in CT logs.
   **If the Mac already serves anything with Tailscale Serve, review before renaming.** Serve stores
   each HTTPS handler under `<machine-name>:<port>` and matches the requested name exactly (verified
   in Tailscale v1.106.5 source, `REFERENCE-VERIFICATION.md`). After a rename, an existing handler
   stops answering until it is added again under the new name, and clients that use the old address
   break. Pair the iPhone after any rename, because pairing binds to the address.
3. **HTTPS certificates**: admin console → *DNS* → enable MagicDNS if off → *HTTPS Certificates* →
   *Enable HTTPS* (acknowledge the public ledger notice).
4. **Restrict access to your own devices**: admin console → *Access controls*. On a new tailnet
   with nothing else in its policy, Tailscale's "own devices" example is a minimal starting point:
   ```json
   { "grants": [{ "src": ["autogroup:member"], "dst": ["autogroup:self"], "ip": ["*"] }] }
   ```
   **On a tailnet that already has a policy, tagged devices or other services, do not replace the
   policy.** Grants only allow, and Tailscale applies the union of all matching grants, so adding a
   narrower grant does not restrict access that a broader grant already allows. Review the existing
   policy first, change only the rules that cover the Mac, add `tests` that must keep passing, and
   save a copy of the current policy to roll back to. Keep the tailnet to your own devices; do not
   share the Mac with other users.
5. **Run the Aura server bound to loopback** (from the repository checkout):
   ```bash
   docker compose up --build -d          # listens on 127.0.0.1:8000 only (AURA_BIND unset)
   ```
   Without Docker: `AURA_TOKENS_FILE=$HOME/.aura/tokens.json uv run --frozen python -m aura_server`
   (default bind `127.0.0.1:8000`). Never set `AURA_BIND=0.0.0.0` for this deployment.
6. **Serve it to the tailnet over HTTPS** (Serve, not Funnel):
   ```bash
   tailscale serve --bg http://127.0.0.1:8000
   tailscale serve status                 # shows https://aura-host.<tailnet>.ts.net → 127.0.0.1:8000
   tailscale funnel status                # must not show Funnel enabled
   ```
   To remove Aura later, turn off only its port: `tailscale serve --bg --https=443 off` (full
   procedure: §4 *Teardown*). Do not use `tailscale serve reset`: it removes every Serve
   configuration on the Mac, not only Aura's.
7. **Check the deployment** and keep the output for the gate record (it contains no secrets):
   ```bash
   ./scripts/check-deployment.sh https://aura-host.<tailnet>.ts.net
   ```

## 2. Pair the iPhone
1. Install **Tailscale** from the App Store on the iPhone, sign in with the same account, and turn
   the VPN on.
2. On the Mac, issue a device token (shown **once**):
   ```bash
   docker compose exec aura python -m aura_server.tokens issue "Owner iPhone"
   # or: AURA_TOKENS_FILE=$HOME/.aura/tokens.json uv run --frozen python -m aura_server.tokens issue "Owner iPhone"
   ```
3. In Aura on the iPhone: *Settings → Security & pairing* → server address
   `https://aura-host.<tailnet>.ts.net`, paste the token → *Pair*. Then clear the Mac terminal
   (`clear`, and close the window). Never paste the token into chat, issues or screenshots.
4. Revoke a device: `… python -m aura_server.tokens list`, then `… revoke <id>`. Takes effect on the
   next request, without a restart. *Unpair* in the app only forgets the token on the iPhone.

## 3. What must hold (G-5)
| Check | Expected | How |
| --- | --- | --- |
| Backend listens only on loopback | `127.0.0.1:8000` / `[::1]:8000`, never `*:8000` | `check-deployment.sh` (`lsof`) |
| Not reachable on the Mac's LAN address | connection refused / timeout | `check-deployment.sh` |
| Tailnet HTTPS with a trusted certificate | `/api/health` 200 with normal verification; issuer + expiry recorded | `check-deployment.sh` |
| Protected routes need a token | `/api/session` 401 without a token | `check-deployment.sh` |
| Funnel off | no Funnel in `tailscale funnel status` | `check-deployment.sh` prints it for review |
| Unreachable outside the tailnet | iPhone with Tailscale **off**, on cellular: Safari to the address fails | owner (P-7) |

Not checked by G-5 in the temporary deployment: which tailnet devices can reach the endpoint. The
existing policy is kept, so access inside the tailnet is not limited to the iPhone (KI-027).

## 4. Teardown after testing (temporary deployment; reversible)
Run on the Mac, from the repository checkout. Nothing here deletes data.
1. Revoke the test iPhone's token: `docker compose exec aura python -m aura_server.tokens list`,
   then `… revoke <id>`. Unpair in the app (*Settings → Security & pairing*).
2. Remove **only Aura's** Serve handler and confirm the others remain:
   ```bash
   tailscale serve --bg --https=443 off
   tailscale serve status                 # port 8735 (and any other existing handler) still listed
   tailscale funnel status                # still no Funnel
   ```
   Never `tailscale serve reset`. Do not change the tailnet policy, tags or machine name.
3. Stop the containers **without** removing volumes: `docker compose down` (no `-v`).
4. Data is kept. The `aura-data` volume (named `<project>_aura-data`; check with
   `docker volume ls`) holds only hashed device tokens. Before deleting it or any other Docker data,
   check that it belongs to Aura (`docker volume inspect <name>`, label
   `com.docker.compose.project`) and get the owner's explicit approval.
5. To redeploy later: `docker compose up --build -d` and §1 step 6 again.

## Notes for future inference traffic (not implemented; requirements for M1+)
- Inference providers are called **by the server**; no provider endpoint or key is ever exposed to
  the tailnet or the app. Any separate inference host (Haru, Memorilla) stays private: loopback, or
  the tailnet with its own access rule, never Funnel.
- Streaming HTTP and WebSockets go through the same native HTTPS client and the same origin binding;
  see `docs/SECURITY.md` → *Future transports*.
