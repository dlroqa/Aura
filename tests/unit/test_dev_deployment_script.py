"""``scripts/check-dev-deployment.sh`` (M1A step 11, S11-1/S11-2): its offline self-test runs here.

The script's live checks need the owner's Mac (lsof, ifconfig, Docker, Tailscale) and are evidence
only when run there; CI proves the parsing and comparison helpers they rely on: origin host and port
(the dev origin is not on 443), tailnet/loopback/link-local address classes for IPv4 and IPv6, zone-id
URLs, loopback listeners, and the Serve comparison (existing handlers unchanged, only the dev port
added, no Funnel, dev handler proxies only to loopback).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "scripts" / "check-dev-deployment.sh"


def test_script_parses_and_its_self_test_passes() -> None:
    bash = shutil.which("bash")
    assert bash is not None
    subprocess.run([bash, "-n", str(SCRIPT)], check=True)  # noqa: S603 (fixed argv: bash and the repo script)
    result = subprocess.run(  # noqa: S603 (fixed argv: bash and the repo script)
        [bash, str(SCRIPT), "self-test"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "FAIL" not in result.stdout and "SKIP" not in result.stdout
    assert "self-test: 30/30 passed" in result.stdout


def test_unknown_mode_prints_usage_and_fails() -> None:
    bash = shutil.which("bash")
    assert bash is not None
    result = subprocess.run(  # noqa: S603 (fixed argv: bash and the repo script)
        [bash, str(SCRIPT)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 64 and "preflight BASELINE_FILE" in result.stdout
