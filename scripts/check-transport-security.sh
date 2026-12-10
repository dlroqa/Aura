#!/usr/bin/env bash
# M1 entry security gate G-4 / G-6 source checks (run in CI; Linux or macOS).
# Fails if any committed configuration or native source weakens transport security:
# - iOS: an App Transport Security exception in any Info.plist, or code that overrides
#   certificate validation (server-trust challenge handling, SecTrust APIs, custom credentials).
# - Android / Capacitor: cleartext or mixed-content allowances.
set -euo pipefail
cd "$(dirname "$0")/.."
fail=0
report() { echo "::error::$1"; fail=1; }

while IFS= read -r plist; do
  if grep -q "NSAppTransportSecurity" "$plist"; then report "ATS exception in $plist"; fi
done < <(git ls-files '*Info.plist')

swift_files=$(git ls-files 'apps/mobile/ios/*.swift')
pattern='serverTrust|SecTrust|didReceive challenge|didReceive: URLAuthenticationChallenge|URLAuthenticationChallenge|\.useCredential|NSAllowsArbitraryLoads|allowsArbitraryLoads|NSExceptionDomains'
# shellcheck disable=SC2086
if hits=$(grep -nE "$pattern" $swift_files); then
  # Comments that merely mention the rule are fine; code is not.
  code_hits=$(echo "$hits" | grep -vE ':[0-9]+:[[:space:]]*//' || true)
  [ -z "$code_hits" ] || report "certificate-validation override in Swift sources:
$code_hits"
fi

config=apps/web/capacitor.config.ts
if grep -nE "cleartext[[:space:]]*:[[:space:]]*true|allowMixedContent[[:space:]]*:[[:space:]]*true" "$config"; then
  report "cleartext or mixed content allowed in $config"
fi
while IFS= read -r xml; do
  [ -f "$xml" ] || continue
  if grep -q 'cleartextTrafficPermitted="true"' "$xml"; then report "cleartext permitted in $xml"; fi
done < <(git ls-files 'apps/mobile/android/**/network_security_config.xml')
while IFS= read -r manifest; do
  if grep -q 'usesCleartextTraffic="true"' "$manifest"; then report "usesCleartextTraffic in $manifest"; fi
done < <(git ls-files 'apps/mobile/android/**/AndroidManifest.xml')

[ "$fail" = 0 ] && echo "transport security source checks passed"
exit "$fail"
