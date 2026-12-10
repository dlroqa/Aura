#!/usr/bin/env bash
# Gate G-5 / G-9 evidence on the server host (macOS; bash 3.2 compatible).
# Usage: scripts/check-deployment.sh https://<machine>.<tailnet>.ts.net [port]
# Prints no secrets. Exit 1 if any check fails. Paste the output into the gate record.
set -u
origin=${1:?usage: $0 https://<machine>.<tailnet>.ts.net [port]}
port=${2:-8000}
host=${origin#https://}; host=${host%%/*}
fail=0
ok() { echo "PASS  $1"; }
bad() { echo "FAIL  $1"; fail=1; }
info() { echo "INFO  $1"; }

case "$origin" in https://*) ok "origin uses https" ;; *) bad "origin must start with https://" ;; esac

# 1. Backend listens on loopback only.
listeners=$(lsof -nP -iTCP:"$port" -sTCP:LISTEN 2>/dev/null | awk 'NR>1 {print $9}' | sort -u)
if [ -z "$listeners" ]; then
  bad "nothing listens on port $port (is the server running?)"
else
  info "listeners on $port: $(echo "$listeners" | tr '\n' ' ')"
  if echo "$listeners" | grep -vqE '^(127\.0\.0\.1|\[::1\]|localhost):'"$port"'$'; then
    bad "port $port is bound to a non-loopback address"
  else
    ok "port $port bound to loopback only"
  fi
fi

# 2. Not reachable on the LAN address(es).
for ifc in en0 en1; do
  ip=$(ipconfig getifaddr "$ifc" 2>/dev/null || true)
  [ -n "$ip" ] || continue
  if curl -s -m 3 -o /dev/null "http://$ip:$port/api/health"; then
    bad "reachable on LAN address $ip:$port"
  else
    ok "not reachable on LAN address $ip:$port ($ifc)"
  fi
done

# 3. Tailscale Serve / Funnel state (printed for review; Funnel must be off).
if command -v tailscale > /dev/null 2>&1; then
  echo "--- tailscale serve status"; tailscale serve status 2>&1 | sed 's/^/      /'
  echo "--- tailscale funnel status"; funnel=$(tailscale funnel status 2>&1); echo "$funnel" | sed 's/^/      /'
  if echo "$funnel" | grep -qiE 'funnel on|\(Funnel on\)'; then bad "Funnel appears enabled"; else info "review: no 'Funnel on' in funnel status"; fi
else
  info "tailscale CLI not on PATH; run 'tailscale serve status' and 'tailscale funnel status' manually"
fi

# 4. HTTPS with normal certificate validation (no -k anywhere).
code=$(curl -s -m 10 -o /dev/null -w '%{http_code}' "$origin/api/health" || echo "000")
if [ "$code" = 200 ]; then ok "GET $origin/api/health → 200 with certificate verification"; else bad "GET /api/health → $code"; fi
cert=$(echo | openssl s_client -connect "$host:443" -servername "$host" 2>/dev/null | openssl x509 -noout -issuer -subject -enddate 2>/dev/null)
if [ -n "$cert" ]; then echo "$cert" | sed 's/^/INFO  certificate /'; else bad "could not read the certificate"; fi

# 5. Protected route without a token.
code=$(curl -s -m 10 -o /dev/null -w '%{http_code}' "$origin/api/session" || echo "000")
if [ "$code" = 401 ]; then ok "GET /api/session without token → 401"; else bad "GET /api/session without token → $code (expected 401)"; fi

# 6. Plain HTTP on the tailnet name must not serve the API.
code=$(curl -s -m 5 -o /dev/null -w '%{http_code}' "http://$host/api/health" || echo "000")
info "http://$host/api/health → $code (expected: no 200 over plain HTTP)"
[ "$code" = 200 ] && bad "API served over plain HTTP"

echo
[ "$fail" = 0 ] && echo "ALL CHECKS PASSED" || echo "SOME CHECKS FAILED"
exit "$fail"
