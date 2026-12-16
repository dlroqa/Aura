"""KI-039: GitHub honours workflow commands such as ``::add-mask::`` only at the start of a line.

In the iOS workflow the token's mask once followed ``cat health.json`` (JSON without a trailing
newline), landed mid-line, was never processed, and the full throwaway CI token was printed in the
public job log. These checks keep every mask on a line of its own. Synthetic values only.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

WORKFLOWS = Path(__file__).parents[2] / ".github" / "workflows"
SAFE_MASK = "printf '\\n::add-mask::%s\\n' "


def mask_lines() -> list[tuple[str, int, str]]:
    found = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for number, line in enumerate(path.read_text().splitlines(), start=1):
            code = line.split("#", 1)[0] if "printf" not in line else line
            if "::add-mask::" in code:
                found.append((path.name, number, line.strip()))
    return found


def test_workflows_register_credential_masks() -> None:
    names = {name for name, _, _ in mask_lines()}
    assert {"ios.yml", "ci.yml"} <= names


def test_every_mask_starts_on_its_own_line() -> None:
    # Each mask must be emitted by the safe printf form (also inside loops), never by echo.
    offending = [
        f"{name}:{number}"
        for name, number, line in mask_lines()
        if line.count("::add-mask::") != line.count(SAFE_MASK.strip())
        or "echo" in line.split("::add-mask::")[0]
    ]
    assert offending == [], f"emit masks with {SAFE_MASK!r}: {offending}"


def test_health_json_output_ends_with_a_newline() -> None:
    text = (WORKFLOWS / "ios.yml").read_text()
    cats = re.findall(r"^\s*cat \"\$d/health.json\"(.*)$", text, flags=re.MULTILINE)
    assert cats, "health check output not found"
    assert all(rest.lstrip().startswith("; echo") for rest in cats)


def run_bash(script: str) -> list[str]:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash not available")
    result = subprocess.run(  # noqa: S603 (fixed argv: bash and a constant script)
        [bash, "-c", script], capture_output=True, text=True, check=True
    )
    return result.stdout.splitlines()


def test_safe_mask_form_starts_a_line_after_output_without_newline() -> None:
    health = 'printf \'{"status":"ok"}\'; '
    assert "::add-mask::synthetic-canary-value" in run_bash(health + SAFE_MASK + '"synthetic-canary-value"')
    # The KI-039 failure mode: an echoed mask after newline-less output is not at a line start.
    unsafe = run_bash(health + 'echo "::add-mask::synthetic-canary-value"')
    assert "::add-mask::synthetic-canary-value" not in unsafe
