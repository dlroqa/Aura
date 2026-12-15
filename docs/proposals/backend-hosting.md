# Backend hosting options and transition from the temporary MacBook Air (PROPOSED)

> **Status: PROPOSED DESIGN, not authorised (2026-12-14).** Nothing here has been done. The
> temporary MacBook Air deployment **stays up** (owner instruction 2026-12-14). Any host change,
> tailnet policy change or teardown needs explicit owner authorisation. If the chosen option changes
> the deployment decision in ADR-0007, it needs an ADR first (`SECURITY.md`). No prices, quotas or
> uptime figures are claimed here: they are checked when an option is chosen.

## Why move
VERIFIED FACT (repository records): the MacBook Air is a **temporary development and
device-acceptance host, not the permanent production server** (owner decision, `SECURITY.md`). It
keeps the existing tailnet policy, so it has **no device-specific network isolation** (KI-027). The
owner's admin-console check (E-3, 2026-12-14) found one human user, device approval required and no
external sharing, but every device in the tailnet can still reach the endpoint. It is diagnostic-data
only. ENGINEERING HYPOTHESIS: a laptop is a weak always-on server (sleep, travel, network changes),
and it shares the machine with the owner's other services, including Hermes.

## Requirements for the permanent host (from accepted gate items and `SECURITY.md`)
1. **Device-specific access control:** only the owner's approved client devices reach Aura's HTTPS
   port, and the rule is proven by policy tests (closes KI-027 for that host).
2. Loopback-bound backend behind a private HTTPS front (Serve-style); no public exposure (G-5); a
   publicly trusted certificate with normal validation (G-4, G-9). The machine name must be
   non-sensitive, because certificate names are published in CT logs (VERIFIED, Tailscale kb/1153).
3. Disk encryption at rest (M1 history relies on it; `milestones/M1.md` §6) and encrypted backups of
   the history database, with restore tested.
4. Always on, automatic OS security updates, and a reproducible deployment of a tagged commit.
5. Provider keys only on this host, as files outside the repository (M1 §4).
6. A working `check-deployment.sh` for that platform: KI-028 fixed (visible SKIP that fails, IPv6,
   `ifconfig` fallback), and a Linux variant if the host is Linux.
7. Not shared with unrelated workloads that could read Aura's data volume.

## Options
| Option | Summary | For | Against |
| --- | --- | --- | --- |
| **A. Dedicated always-on home machine** (small Mac or Linux box), joined to the tailnet, tagged | Same Serve model as today on a host used only for Aura | Conversation history stays on owner hardware; no third-party host operator; closest to the validated deployment (same Docker image, Serve, script) | Depends on home power and network; physical security and backups are the owner's job; hardware purchase if none is spare |
| **B. Small cloud VM**, tailnet-only (no public inbound ports), tagged | Same container and Serve on a rented Linux VM; host firewall denies all public inbound traffic | Uptime and network independent of home; easy rebuild from scratch | A third-party operator hosts the data; disk-encryption and snapshot behaviour depend on the provider (UNVERIFIED per provider); Linux variant of the check script needed |
| C. Keep the MacBook Air | Make the temporary host permanent | No new hardware | **Not recommended:** laptop availability, shared with other services (Hermes, port 8735), and the owner chose to keep its broad tailnet policy (KI-027) |
| D. Public HTTPS endpoint (domain, reverse proxy or PaaS), token auth only | Internet-reachable server | Reachable without Tailscale on the phone | **Not recommended:** contradicts ADR-0007's private-first choice; the whole attack surface moves to the internet; needs a new ADR and stronger authentication |
| E. Separate private GPU inference host | For Haru (M3) / Memorilla (M7) only | Needed for local full-duplex models (KI-007) | Not needed for M1 if a hosted OpenAI-compatible provider is used; stays private (loopback or tailnet with its own rule, never Funnel; `DEPLOYMENT.md`) |

**Recommendation (agent):** **Option A** if the owner has or accepts a dedicated machine, because a
personal companion's history then stays on owner hardware. Otherwise **Option B**. Both use the
same access-control design below, so the choice depends only on decision H-1 (where conversation
history may physically live). For M1 development before the move, keep using the MacBook Air with
diagnostic prompts only (M1 §9).

## Access-control design for A or B (PROPOSED; owner applies all policy changes)
- Tag the host (for example `tag:aura-server`). VERIFIED (Tailscale docs, read 2026-12-14):
  grants are "deny-by-default"; access is "the union of all granted capabilities", so **any existing
  broad rule that also matches the new host must be narrowed**, or it widens access again.
  Whether the owner's current rules match a tagged host is checked against the actual policy file
  (UNVERIFIED until read).
- Grant `tcp:443` on the tagged host only to the owner's approved client devices. VERIFIED: `src`
  accepts host aliases and IPs; `autogroup:self` "does not apply to tagged devices", so it cannot be
  used here. PROPOSED: a host alias for the iPhone (plus one admin device if the owner wants it).
- Policy `tests` (VERIFIED: a failing test rejects the policy change): iPhone → `aura-server:443`
  accept; another of the owner's devices → `aura-server:443` deny. Then, on the devices themselves:
  a non-granted device fails to connect (negative check) and the iPhone succeeds (P-1).
- Existing services and grants (Hermes, port 8735 on the MacBook Air, other devices) stay as they
  are. Changes affect only rules that match the new tagged host.

## Transition plan (each step needs owner approval; the MacBook Air keeps running until step 8)
1. Owner decisions H-1…H-4 (below); an ADR if ADR-0007's deployment decision changes.
2. Fix KI-028 and, for Option B, add a Linux path to the check script (a separate code change with
   CI evidence).
3. Provision the host: disk encryption on, automatic security updates, Docker, Tailscale; a
   non-sensitive machine name; nothing else installed.
4. The owner applies the tag, grants and policy tests.
5. Deploy the **accepted** commit (the gate merge on `main` or a tag). `docker compose up` with the
   loopback bind; Serve `443 → 127.0.0.1:8000`; no Funnel.
6. Verify on the new host, gate-style, and record the results in `DEVICE-TESTING-IOS.md`: check
   script exit 0 with no SKIP; LAN refused; certificate issuer and expiry; `/api/session` 401
   without a token; P-7 from cellular with Tailscale off; the negative check from a non-granted
   tailnet device.
7. Issue a **new** device token on the new host and re-pair the iPhone. The credential is bound to
   one origin, so re-pairing replaces the binding (G-3 design). Do not copy the old token store:
   the MacBook Air volume holds only hashed device tokens and diagnostic state (`DEPLOYMENT.md` §4),
   so there is nothing to migrate.
8. Only after step 6 passes, and with explicit owner authorisation: tear down the MacBook Air
   deployment per `DEPLOYMENT.md` §4 (revoke its tokens, remove only Aura's Serve handler, never
   `serve reset`, `docker compose down` without `-v`, keep the volume until the owner decides).
   Port 8735, Hermes and the tailnet policy stay untouched.
9. Then the owner decides on real conversational data (M1 decision D-7).

## Owner decisions
- H-1 Option A (home hardware) or B (cloud VM): where may conversation history physically live?
- H-2 Which devices are allowed (iPhone only, or iPhone plus one admin device)?
- H-3 Backup target and retention for the history database (encrypted, restore-tested).
- H-4 Timing: move before M1 development, or before the first real conversational data (proposed:
  before real data; M1 development can use the temporary host with diagnostic prompts).
