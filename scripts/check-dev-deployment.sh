#!/usr/bin/env bash
# M1A development deployment checks (docs/DEPLOYMENT-M1A-DEV.md; owner decisions S11-1, S11-2).
# Supplements scripts/check-deployment.sh (gate G-5 tool, unchanged; KI-028) for a backend published on
# a NON-443 Tailscale Serve HTTPS port. macOS host; bash 3.2 compatible; read-only: it changes nothing.
# Prints no secrets: no token is used (protected routes are probed WITHOUT one or with a dummy value).
#
#   scripts/check-dev-deployment.sh preflight BASELINE_FILE [DEV_HTTPS_PORT] [DEV_BACKEND_PORT]
#       Before anything is started: records the stable deployment (container, image, start time, volumes,
#       loopback health, `tailscale serve status --json`) and checks that the dev ports are free.
#   scripts/check-dev-deployment.sh check ORIGIN DEV_BACKEND_PORT BASELINE_FILE
#       After publication, e.g. `check https://<machine>.<tailnet>.ts.net:8444 8001 ~/aura-m1a-baseline`.
#   scripts/check-dev-deployment.sh self-test
#       Offline unit checks of the parsing and comparison helpers (run in CI).
#
# Every line is PASS, FAIL, SKIP (a check that could not run: never counted as passed) or INFO.
# Exit 0 = all checks passed and none skipped; 1 = at least one FAIL; 2 = no FAIL but something SKIPPED.
set -u

STABLE_PORT=${STABLE_PORT:-8000}
DEV_PROJECT=${DEV_PROJECT:-aura-m1a-dev}
DEV_IMAGE=${DEV_IMAGE:-aura-server:m1a-dev}
fails=0
skips=0
ok() { echo "PASS  $1"; }
bad() { echo "FAIL  $1"; fails=$((fails + 1)); }
skip() { echo "SKIP  $1"; skips=$((skips + 1)); }
info() { echo "INFO  $1"; }

# --- helpers (pure; covered by self-test) -------------------------------------------------------

# parse_origin URL → prints "host port" (port 443 when absent); returns 1 when not https://host[:port][/].
parse_origin() {
  local rest hostport host port
  case "$1" in https://*) rest=${1#https://} ;; *) return 1 ;; esac
  rest=${rest%/}
  case "$rest" in */* | *\?* | *\#* | *@* | "") return 1 ;; esac
  hostport=$rest
  case "$hostport" in
    \[*) return 1 ;; # literal IPv6 origins are not used for tailnet names
    *:*) host=${hostport%%:*}; port=${hostport#*:} ;;
    *) host=$hostport; port=443 ;;
  esac
  case "$port" in "" | *[!0-9]*) return 1 ;; esac
  [ "$port" -ge 1 ] && [ "$port" -le 65535 ] || return 1
  case "$host" in "" | *[!A-Za-z0-9.-]*) return 1 ;; esac
  echo "$host $port"
}

# classify_addr IP → loopback | tailnet | linklocal | other
classify_addr() {
  local a
  a=$(echo "$1" | tr 'A-F' 'a-f')
  a=${a%%%*}
  case "$a" in
    127.* | ::1) echo loopback; return ;;
    fe80:*) echo linklocal; return ;;
    fd7a:115c:a1e0:*) echo tailnet; return ;; # Tailscale ULA range fd7a:115c:a1e0::/48
    *:*) echo other; return ;;
  esac
  local o1 o2 rest
  o1=${a%%.*}; rest=${a#*.}; o2=${rest%%.*}
  case "$o1.$o2" in *[!0-9.]*) echo other; return ;; esac
  if [ "$o1" = 100 ] && [ "$o2" -ge 64 ] && [ "$o2" -le 127 ]; then echo tailnet; return; fi # 100.64.0.0/10
  case "$a" in 169.254.*) echo linklocal ;; *) echo other ;; esac
}

# url_for_addr IP PORT PATH → URL (IPv6 bracketed, zone id percent-encoded as %25)
url_for_addr() {
  case "$1" in
    *:*) local ip=$1; case "$ip" in *%*) ip="${ip%%%*}%25${ip#*%}" ;; esac; echo "http://[$ip]:$2$3" ;;
    *) echo "http://$1:$2$3" ;;
  esac
}

# listener_is_loopback "ADDR:PORT" → 0 when bound to 127.0.0.1, [::1] or localhost
listener_is_loopback() {
  case "$1" in 127.0.0.1:* | \[::1\]:* | localhost:*) return 0 ;; *) return 1 ;; esac
}

# serve_compare BASELINE_JSON CURRENT_JSON DEV_PORT DEV_BACKEND_PORT → PASS/FAIL/INFO lines (python3)
serve_compare() {
  python3 - "$1" "$2" "$3" "$4" << 'PY'
import json, sys
base_path, cur_path, dev_port, backend = sys.argv[1:5]
def load(path):
    text = open(path).read().strip()
    return json.loads(text) if text else {}
base, cur = load(base_path), load(cur_path)
fail = False
def out(status, text):
    global fail
    fail |= status == "FAIL"
    print(f"{status}  {text}")
def is_dev(key):
    key = str(key)
    return key == dev_port or key.endswith(":" + dev_port)
for top, entries in base.items():
    if not isinstance(entries, dict):
        same = cur.get(top) == entries
        out("PASS" if same else "FAIL", f"serve: '{top}' unchanged" if same else f"serve: '{top}' changed")
        continue
    now = cur.get(top)
    if not isinstance(now, dict):
        out("FAIL", f"serve: section '{top}' missing")
        continue
    for key, value in entries.items():
        if now.get(key) == value:
            out("PASS", f"serve: existing handler {top}[{key}] unchanged")
        else:
            out("FAIL", f"serve: existing handler {top}[{key}] changed or removed")
for top, entries in cur.items():
    if not isinstance(entries, dict):
        if top not in base:
            out("FAIL", f"serve: new non-handler setting '{top}'")
        continue
    for key in entries:
        if key in base.get(top, {}):
            continue
        out("PASS" if is_dev(key) else "FAIL", f"serve: new entry {top}[{key}]" + ("" if is_dev(key) else " is not the dev port"))
funnel = cur.get("AllowFunnel") or {}
if any(bool(v) for v in (funnel.values() if isinstance(funnel, dict) else [funnel])):
    out("FAIL", "serve: AllowFunnel is enabled for at least one host (Funnel must stay off)")
else:
    out("PASS", "serve: no AllowFunnel entry enabled")
proxies = []
for host, web in (cur.get("Web") or {}).items():
    if is_dev(host):
        for handler in (web.get("Handlers") or {}).values():
            proxies.append(handler.get("Proxy"))
target = {f"http://127.0.0.1:{backend}", f"http://localhost:{backend}", f"127.0.0.1:{backend}"}
if proxies and all(p in target for p in proxies):
    out("PASS", f"serve: dev HTTPS port {dev_port} proxies only to loopback :{backend}")
elif proxies:
    out("FAIL", f"serve: dev HTTPS port {dev_port} proxies to {proxies}")
else:
    out("FAIL", f"serve: no Web handler for the dev HTTPS port {dev_port}")
sys.exit(1 if fail else 0)
PY
}

# --- environment probes ------------------------------------------------------------------------

find_tailscale() {
  if command -v tailscale > /dev/null 2>&1; then echo tailscale; return; fi
  local app=/Applications/Tailscale.app/Contents/MacOS/Tailscale
  if [ -x "$app" ]; then echo "$app"; return; fi
  return 1
}

# All interface addresses, one "IFACE ADDR" per line (macOS/BSD `ifconfig`; IPv6 zone kept).
interface_addresses() {
  ifconfig 2> /dev/null | awk '
    /^[a-z0-9]+[:]/ { ifc=$1; sub(":", "", ifc); next }
    $1 == "inet" { print ifc, $2 }
    $1 == "inet6" { a=$2; if (index(a, "%") == 0 && a ~ /^fe80:/) a=a "%" ifc; print ifc, a }'
}

resolve_host() {
  if command -v dscacheutil > /dev/null 2>&1; then
    dscacheutil -q host -a name "$1" 2> /dev/null | awk '/^ip_address:|^ipv6_address:/ {print $2}' | sort -u
  elif command -v getent > /dev/null 2>&1; then
    getent ahosts "$1" 2> /dev/null | awk '{print $1}' | sort -u
  fi
}

listeners_on() {
  lsof -nP -iTCP:"$1" -sTCP:LISTEN 2> /dev/null | awk 'NR>1 {print $9}' | sort -u
}

http_code() { curl -s -g -m "${2:-5}" -o /dev/null -w '%{http_code}' "$1" 2> /dev/null || true; }

stable_container() {
  docker ps --filter "publish=$STABLE_PORT" --format '{{.ID}}' 2> /dev/null | head -1
}

stable_record() {
  local id=$1
  [ -n "$id" ] || return 1
  docker inspect --format \
    'stable_container={{.Id}}{{"\n"}}stable_image={{.Image}}{{"\n"}}stable_started={{.State.StartedAt}}{{"\n"}}stable_mounts={{range .Mounts}}{{.Name}}{{.Source}} {{end}}' \
    "$id" 2> /dev/null
}

# --- preflight (read-only) ---------------------------------------------------------------------

preflight() {
  local file=${1:?baseline file}; local dev_https=${2:-8444}; local dev_port=${3:-8001}
  local ts id health
  [ -e "$file" ] && { echo "refusing to overwrite $file"; exit 1; }
  umask 077
  : > "$file"
  id=$(stable_container)
  if [ -n "$id" ] && stable_record "$id" >> "$file"; then
    ok "stable container publishing :$STABLE_PORT recorded ($(grep '^stable_image=' "$file" | cut -c14-30)…)"
  else
    bad "no running container publishes :$STABLE_PORT (is the stable backend up?)"
  fi
  health=$(curl -s -m 5 "http://127.0.0.1:$STABLE_PORT/api/health" 2> /dev/null || true)
  if [ -n "$health" ]; then
    ok "stable loopback health answers: $health"
    echo "stable_health=$health" >> "$file"
  else
    bad "stable http://127.0.0.1:$STABLE_PORT/api/health does not answer"
  fi
  if ts=$(find_tailscale); then
    if "$ts" serve status --json > "$file.serve.json" 2> /dev/null; then
      ok "tailscale serve status --json recorded ($file.serve.json)"
    else
      bad "tailscale serve status --json failed (needed to prove existing handlers stay unchanged)"
    fi
    "$ts" version 2> /dev/null | head -1 | sed 's/^/INFO  tailscale version /'
    echo "--- tailscale serve status"; "$ts" serve status 2>&1 | sed 's/^/      /'
    if grep -qE "\"[^\"]*:$dev_https\"|\"$dev_https\"" "$file.serve.json" 2> /dev/null; then
      bad "HTTPS port $dev_https already has a Serve handler"
    else
      ok "HTTPS port $dev_https has no Serve handler"
    fi
  else
    skip "tailscale CLI not found: serve configuration not recorded"
  fi
  if [ -n "$(listeners_on "$dev_port")" ]; then bad "port $dev_port is in use: $(listeners_on "$dev_port" | tr '\n' ' ')"; else ok "port $dev_port is free"; fi
  if [ -n "$(listeners_on "$dev_https")" ]; then bad "port $dev_https is in use locally: $(listeners_on "$dev_https" | tr '\n' ' ')"; else ok "port $dev_https is free locally"; fi
  if docker ps -a --filter "label=com.docker.compose.project=$DEV_PROJECT" --format '{{.Names}}' 2> /dev/null | grep -q .; then
    bad "containers of project $DEV_PROJECT already exist"
  else
    ok "no containers of project $DEV_PROJECT"
  fi
  if docker volume ls --format '{{.Name}}' 2> /dev/null | grep -qx "${DEV_PROJECT}_aura-dev-data"; then
    info "volume ${DEV_PROJECT}_aura-dev-data already exists (synthetic dev data from an earlier run?)"
  fi
  echo "dev_https_port=$dev_https" >> "$file"
  echo "dev_backend_port=$dev_port" >> "$file"
  info "baseline written to $file (mode 600; contains no secrets)"
}

# --- check (read-only) -------------------------------------------------------------------------

check() {
  local origin=${1:?origin}; local dev_port=${2:?backend port}; local file=${3:?baseline file}
  local parsed host port listeners l ts code addrs a kind tested4=0 tested6=0 v4=0 v6=0 cur
  [ -f "$file" ] || { echo "baseline $file not found: run 'preflight' before starting anything"; exit 1; }

  # 1. Origin
  if parsed=$(parse_origin "$origin"); then
    host=${parsed% *}; port=${parsed#* }
    ok "origin https://$host:$port parsed (host $host, HTTPS port $port)"
  else
    bad "origin must be https://<host>[:port] without path, credentials or query"; summary
  fi
  [ "$port" != 443 ] && ok "dev origin uses its own HTTPS port ($port, not the stable 443)" || bad "dev origin must not use the stable HTTPS port 443"
  case "$host" in *.ts.net) ok "host is a tailnet name (*.ts.net)" ;; *) bad "host $host is not a *.ts.net name" ;; esac

  # 2. Name resolves to tailnet addresses only (no public address)
  addrs=$(resolve_host "$host")
  if [ -z "$addrs" ]; then
    bad "$host does not resolve"
  else
    for a in $addrs; do
      kind=$(classify_addr "$a")
      case "$a" in *:*) v6=1 ;; *) v4=1 ;; esac
      if [ "$kind" = tailnet ]; then ok "$host → $a (tailnet range)"; else bad "$host → $a is outside the tailnet ranges ($kind)"; fi
    done
  fi

  # 3. HTTPS with normal certificate validation against the actual origin (no -k anywhere)
  for fam in 4 6; do
    if [ "$fam" = 6 ] && [ "$v6" = 0 ]; then skip "IPv6: $host has no IPv6 address; HTTPS over IPv6 not tested"; continue; fi
    if [ "$fam" = 4 ] && [ "$v4" = 0 ]; then skip "IPv4: $host has no IPv4 address; HTTPS over IPv4 not tested"; continue; fi
    code=$(curl -s -"$fam" -m 10 --proto '=https' -o /dev/null -w '%{http_code}' "https://$host:$port/api/health" 2> /dev/null || true)
    if [ "$code" = 200 ]; then ok "IPv$fam: GET https://$host:$port/api/health → 200 with certificate verification"
    elif [ "$fam" = 6 ]; then skip "IPv6: HTTPS not served over IPv6 (got '$code'); no exposure, but not tested"
    else bad "IPv4: GET https://$host:$port/api/health → '$code' (certificate or service problem)"; fi
  done
  cert=$(echo | openssl s_client -connect "$host:$port" -servername "$host" 2> /dev/null | openssl x509 -noout -subject -issuer -enddate -checkend 0 -text 2> /dev/null || true)
  if [ -z "$cert" ]; then
    bad "could not read the certificate presented on $host:$port"
  else
    echo "$cert" | grep -E '^(subject|issuer|notAfter)=' | sed 's/^/INFO  certificate /'
    if echo "$cert" | grep -q 'Certificate will not expire'; then ok "certificate on :$port is currently valid"; else bad "certificate on :$port is expired or its validity could not be read"; fi
    if echo "$cert" | tr ',' '\n' | sed 's/^ *//' | grep -qxF "DNS:$host"; then ok "certificate on :$port names $host"; else bad "certificate on :$port does not name $host"; fi
  fi
  health=$(curl -s -m 10 --proto '=https' "https://$host:$port/api/health" 2> /dev/null || true)
  if echo "$health" | grep -Eq '"text_conversation": *true'; then ok "dev health reports text_conversation: true"; else bad "dev health does not report text_conversation: true"; fi

  # 4. Protected routes refuse unauthenticated and invalid-token requests (no real token is used)
  for route in "GET /api/session" "GET /api/providers" "GET /api/conversations" "POST /api/conversations" \
    "DELETE /api/conversations" "GET /api/auth/challenge" "POST /api/device/keys"; do
    m=${route%% *}; p=${route#* }
    code=$(curl -s -m 10 --proto '=https' -X "$m" -o /dev/null -w '%{http_code}' "https://$host:$port$p" 2> /dev/null || true)
    [ "$code" = 401 ] && ok "$m $p without token → 401" || bad "$m $p without token → '$code' (expected 401)"
  done
  dummy="aura-check-$(date +%s)-not-a-token"
  code=$(curl -s -m 10 --proto '=https' -H "Authorization: Bearer $dummy" -o /dev/null -w '%{http_code}' "https://$host:$port/api/conversations" 2> /dev/null || true)
  [ "$code" = 401 ] && ok "GET /api/conversations with an invalid token → 401" || bad "GET /api/conversations with an invalid token → '$code' (expected 401)"

  # 5. No plain HTTP API on the tailnet name
  for url in "http://$host:$port/api/health" "http://$host/api/health"; do
    code=$(http_code "$url")
    [ "$code" = 200 ] && bad "$url → 200: API served over plain HTTP" || ok "$url → '$code' (no API over plain HTTP)"
  done

  # 6. Backend bound to loopback only, IPv4 and IPv6
  listeners=$(listeners_on "$dev_port")
  if [ -z "$listeners" ]; then
    bad "nothing listens on port $dev_port (is the dev backend running?)"
  else
    for l in $listeners; do
      if listener_is_loopback "$l"; then ok "listener $l is loopback"; else bad "listener $l is NOT loopback"; fi
    done
  fi
  code=$(http_code "http://127.0.0.1:$dev_port/api/health")
  [ "$code" = 200 ] && ok "dev backend answers on 127.0.0.1:$dev_port" || bad "dev backend does not answer on 127.0.0.1:$dev_port ('$code')"

  # 7. Not reachable on any non-loopback interface address (KI-028: ifconfig, IPv4 AND IPv6, no silent skip)
  while read -r ifc a; do
    [ -n "$a" ] || continue
    kind=$(classify_addr "$a")
    [ "$kind" = loopback ] && continue
    code=$(http_code "$(url_for_addr "$a" "$dev_port" /api/health)" 3)
    case "$a" in *:*) tested6=$((tested6 + 1)) ;; *) tested4=$((tested4 + 1)) ;; esac
    if [ "$code" = 000 ]; then ok "not reachable on $ifc $a:$dev_port ($kind)"; else bad "reachable on $ifc $a:$dev_port → $code"; fi
  done << EOF
$(interface_addresses)
EOF
  [ "$tested4" -gt 0 ] && info "$tested4 IPv4 interface address(es) tested" || skip "no non-loopback IPv4 interface address found to test"
  [ "$tested6" -gt 0 ] && info "$tested6 IPv6 interface address(es) tested" || skip "no non-loopback IPv6 interface address found to test"

  # 8. Funnel off; Serve handlers: existing ones unchanged, only the dev port added
  if ts=$(find_tailscale); then
    funnel=$("$ts" funnel status 2>&1 || true)
    echo "--- tailscale funnel status"; echo "$funnel" | sed 's/^/      /'
    if echo "$funnel" | grep -qiE 'funnel on|\(Funnel on\)'; then bad "Funnel appears enabled"; else ok "no 'Funnel on' in funnel status"; fi
    cur=$(mktemp "${TMPDIR:-/tmp}/aura-serve.XXXXXX")
    if "$ts" serve status --json > "$cur" 2> /dev/null && [ -f "$file.serve.json" ]; then
      if command -v python3 > /dev/null 2>&1; then
        while IFS= read -r line; do
          case "$line" in PASS*) ok "${line#PASS  }" ;; FAIL*) bad "${line#FAIL  }" ;; *) info "$line" ;; esac
        done << EOF
$(serve_compare "$file.serve.json" "$cur" "$port" "$dev_port")
EOF
      else
        skip "python3 not found: Serve configuration not compared with the baseline"
      fi
    else
      bad "could not compare tailscale serve status --json with the baseline"
    fi
    rm -f "$cur"
  else
    skip "tailscale CLI not found: Funnel and Serve handlers not checked"
  fi

  # 9. Stable deployment unchanged; dev container isolated
  id=$(stable_container)
  now=$(stable_record "$id" 2> /dev/null || true)
  for key in stable_container stable_image stable_started stable_mounts; do
    was=$(grep "^$key=" "$file" | head -1); is=$(echo "$now" | grep "^$key=" | head -1)
    if [ -n "$was" ] && [ "$was" = "$is" ]; then ok "stable ${key#stable_} unchanged"; else bad "stable ${key#stable_} changed or not found"; fi
  done
  health=$(curl -s -m 5 "http://127.0.0.1:$STABLE_PORT/api/health" 2> /dev/null || true)
  if [ -n "$health" ] && [ "stable_health=$health" = "$(grep '^stable_health=' "$file" | head -1)" ]; then
    ok "stable loopback health unchanged"
  else
    bad "stable loopback health changed or not answering"
  fi
  dev=$(docker ps --filter "label=com.docker.compose.project=$DEV_PROJECT" --format '{{.Names}}|{{.Image}}|{{.Ports}}' 2> /dev/null)
  if [ -z "$dev" ]; then
    bad "no running container of project $DEV_PROJECT"
  else
    echo "$dev" | while IFS='|' read -r name image ports; do
      info "dev container $name image $image ports $ports"
    done
    if echo "$dev" | awk -F'|' '{print $3}' | tr ',' '\n' | grep -v "^ *127\.0\.0\.1:$dev_port->8000/tcp *$" | grep -q .; then
      bad "a dev container publishes something other than 127.0.0.1:$dev_port->8000/tcp"
    else
      ok "dev container publishes only 127.0.0.1:$dev_port"
    fi
    if echo "$dev" | awk -F'|' '{print $2}' | grep -qvx "$DEV_IMAGE"; then bad "dev container image is not $DEV_IMAGE"; else ok "dev container image $DEV_IMAGE"; fi
  fi
  arch=$(docker image inspect "$DEV_IMAGE" --format '{{.Architecture}}' 2> /dev/null || true)
  [ "$arch" = arm64 ] && ok "dev image architecture arm64" || bad "dev image architecture '$arch' (expected arm64)"
  if grep '^stable_mounts=' "$file" | grep -q "${DEV_PROJECT}_"; then bad "the stable container mounts a dev volume"; else ok "stable container mounts no dev volume"; fi
  info "not testable from this Mac: reachability from the public internet. Evidence instead: Funnel off, Serve only, tailnet-only DNS answers, loopback bind (KI-027 still applies: every tailnet device can reach the origin)"
  summary
}

summary() {
  echo
  if [ "$fails" -gt 0 ]; then echo "SOME CHECKS FAILED ($fails failed, $skips skipped)"; exit 1; fi
  if [ "$skips" -gt 0 ]; then echo "NO FAILURES, BUT $skips CHECK(S) SKIPPED: not a full pass"; exit 2; fi
  echo "ALL CHECKS PASSED"; exit 0
}

# --- self-test ---------------------------------------------------------------------------------

self_test() {
  local t=0 f=0 got dir
  expect() { t=$((t + 1)); if [ "$2" = "$3" ]; then :; else echo "FAIL  $1: expected '$3', got '$2'"; f=$((f + 1)); fi; }
  expect "origin with port" "$(parse_origin https://mac.tail1234.ts.net:8444)" "mac.tail1234.ts.net 8444"
  expect "origin default port" "$(parse_origin https://mac.tail1234.ts.net/)" "mac.tail1234.ts.net 443"
  for badorigin in http://mac.ts.net:8444 https://mac.ts.net:8444/api https://u@mac.ts.net https://mac.ts.net:x \
    https://mac.ts.net:70000 "https://[fd7a:115c:a1e0::1]:8444" https:// "https://mac.ts.net:8444?x=1"; do
    if parse_origin "$badorigin" > /dev/null; then got=accepted; else got=refused; fi
    expect "refuse $badorigin" "$got" refused
  done
  expect "tailnet v4" "$(classify_addr 100.101.102.103)" tailnet
  expect "cgnat edge" "$(classify_addr 100.127.255.1)" tailnet
  expect "outside cgnat" "$(classify_addr 100.128.0.1)" other
  expect "public v4" "$(classify_addr 203.0.113.7)" other
  expect "lan v4" "$(classify_addr 192.168.1.20)" other
  expect "loopback" "$(classify_addr 127.0.0.1)" loopback
  expect "tailnet v6" "$(classify_addr FD7A:115C:A1E0::5)" tailnet
  expect "linklocal v6" "$(classify_addr fe80::1%en0)" linklocal
  expect "global v6" "$(classify_addr 2001:db8::1)" other
  expect "v6 loopback" "$(classify_addr ::1)" loopback
  expect "url v4" "$(url_for_addr 192.168.1.20 8001 /api/health)" "http://192.168.1.20:8001/api/health"
  expect "url v6 zone" "$(url_for_addr fe80::1%en0 8001 /x)" "http://[fe80::1%25en0]:8001/x"
  if listener_is_loopback 127.0.0.1:8001; then got=yes; else got=no; fi; expect "lo v4" "$got" yes
  if listener_is_loopback '[::1]:8001'; then got=yes; else got=no; fi; expect "lo v6" "$got" yes
  if listener_is_loopback '*:8001'; then got=yes; else got=no; fi; expect "wildcard" "$got" no
  if listener_is_loopback 192.168.1.20:8001; then got=yes; else got=no; fi; expect "lan" "$got" no
  if command -v python3 > /dev/null 2>&1; then
    dir=$(mktemp -d)
    echo '{"TCP":{"443":{"HTTPS":true}},"Web":{"m.ts.net:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8000"}}}}}' > "$dir/base"
    echo '{"TCP":{"443":{"HTTPS":true},"8444":{"HTTPS":true}},"Web":{"m.ts.net:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8000"}}},"m.ts.net:8444":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8001"}}}}}' > "$dir/good"
    echo '{"TCP":{"443":{"HTTPS":true},"8444":{"HTTPS":true}},"Web":{"m.ts.net:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:9999"}}},"m.ts.net:8444":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8001"}}}}}' > "$dir/changed"
    echo '{"TCP":{"443":{"HTTPS":true},"8444":{"HTTPS":true}},"Web":{"m.ts.net:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8000"}}},"m.ts.net:8444":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8001"}}}},"AllowFunnel":{"m.ts.net:8444":true}}' > "$dir/funnel"
    echo '{"TCP":{"443":{"HTTPS":true},"9000":{"HTTPS":true}},"Web":{"m.ts.net:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8000"}}},"m.ts.net:8444":{"Handlers":{"/":{"Proxy":"http://0.0.0.0:8001"}}}}}' > "$dir/other"
    if serve_compare "$dir/base" "$dir/good" 8444 8001 > /dev/null; then got=pass; else got=fail; fi; expect "serve good" "$got" pass
    if serve_compare "$dir/base" "$dir/changed" 8444 8001 > /dev/null; then got=pass; else got=fail; fi; expect "serve changed" "$got" fail
    if serve_compare "$dir/base" "$dir/funnel" 8444 8001 > /dev/null; then got=pass; else got=fail; fi; expect "serve funnel" "$got" fail
    if serve_compare "$dir/base" "$dir/other" 8444 8001 > /dev/null; then got=pass; else got=fail; fi; expect "serve other port" "$got" fail
    rm -rf "$dir"
  else
    echo "SKIP  python3 not found: serve_compare not self-tested"; f=$((f + 1))
  fi
  echo "self-test: $((t - f))/$t passed"
  [ "$f" = 0 ]
}

case "${1:-}" in
  preflight) shift; preflight "$@"; summary ;;
  check) shift; check "$@" ;;
  self-test) self_test ;;
  *) sed -n '2,16p' "$0"; exit 64 ;;
esac
