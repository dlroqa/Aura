#!/usr/bin/env bash
# Gate G-6: an APK must not permit cleartext HTTP or mixed content.
# Usage: scripts/check-apk-cleartext.sh <aapt2> <apk>...
# Checks the compiled manifest (usesCleartextTraffic, networkSecurityConfig), any network security
# config's base/domain cleartext permission, and Capacitor's runtime config (cleartext,
# allowMixedContent). Android API 28+ (targetSdk here: 37) disables cleartext by default.
set -euo pipefail
aapt2=$1; shift
fail=0
for apk in "$@"; do
  echo "--- $apk"
  manifest=$("$aapt2" dump xmltree --file AndroidManifest.xml "$apk")
  if echo "$manifest" | grep -qE 'usesCleartextTraffic\([^)]*\)=(true|0xffffffff)'; then
    echo "::error::$apk: usesCleartextTraffic=true"; fail=1
  fi
  if echo "$manifest" | grep -q 'networkSecurityConfig'; then
    for xml in $(unzip -Z1 "$apk" | grep -E '^res/xml[^/]*/.*\.xml$'); do
      tree=$("$aapt2" dump xmltree --file "$xml" "$apk" 2>/dev/null || true)
      echo "$tree" | grep -q 'network-security-config' || continue
      if echo "$tree" | grep -qE 'cleartextTrafficPermitted[^=]*=(true|0xffffffff)'; then
        echo "::error::$apk: $xml permits cleartext"; fail=1
      fi
    done
  fi
  capconfig=$(unzip -p "$apk" assets/capacitor.config.json)
  if echo "$capconfig" | node -e '
    const c = JSON.parse(require("fs").readFileSync(0, "utf8"));
    process.exit(c.server?.cleartext === true || c.android?.allowMixedContent === true || c.allowMixedContent === true ? 1 : 0);'; then :
  else
    echo "::error::$apk: capacitor.config.json allows cleartext or mixed content"; fail=1
  fi
done
[ "$fail" = 0 ] && echo "no cleartext or mixed-content allowance in: $*"
exit "$fail"
