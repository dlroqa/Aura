"""``scripts/ci_server_log_check.py`` and its iOS workflow wiring: the A-6 backend log is uploaded only
after a check, withheld on any detection, unexpected format or check error, and the check never changes
the job result.

Synthetic values only: canaries shaped like the real credentials (43-character base64url pairing token,
dashed base32 enrollment code as ``device_auth.format_code`` writes it) and log lines shaped like the
A-6 server log of a real CI run (ids replaced by synthetic hex). Detection is pattern-based; these tests
show that each listed class is caught, not that every possible sensitive value would be.
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "scripts" / "ci_server_log_check.py"
WORKFLOW = ROOT / ".github" / "workflows" / "ios.yml"
UI_TEST = ROOT / "apps" / "mobile" / "ios" / "App" / "AppUITests" / "ConversationEndToEndUITests.swift"

TOKEN = "Canary" + "A" * 34 + "-_z"  # 43 characters, base64url alphabet (as test_ci_redaction.py)
CODE = "QWER-TYUI-OPAS-DFGH-JKLZ-XCVB-NM"  # 32 characters: format_code(16 bytes) shape
CID, TID, DEV = "c0ffee00" * 4, "0123abcd" * 4, "0a1b2c3d"
LEASE = f"/api/conversations/{CID}/turns/{TID}/lease"

# Shaped like logs/e2e-server.log of a real A-6 CI run (two complete turns), plus lease renewals
# (200 and the KI-043 404), the redacted-query line, a timestamped variant and a traceback.
SAFE_LOG = f"""INFO:     Started server process [40518]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on https://127.0.0.1:9443 (Press CTRL+C to quit)
INFO:     127.0.0.1:58006 - "GET /api/health HTTP/1.1" 200 OK
WARNING:     aura_server.auth rejected credential in query string for /api/conversations
INFO:     127.0.0.1:34022 - "GET /api/conversations?[redacted] HTTP/1.1" 401 Unauthorized
INFO:     aura_server.security device {DEV} enrolled (key 9f8e7d6c)
INFO:     127.0.0.1:58784 - "POST /api/device/keys HTTP/1.1" 201 Created
WARNING:     aura_server.auth denied POST /api/conversations for device {DEV}: unknown or expired epoch
INFO:     127.0.0.1:58887 - "POST /api/conversations HTTP/1.1" 403 Forbidden
INFO:     aura_server.auth allowed POST /api/conversations/{CID}/turns for device {DEV} (unlock key)
INFO:     aura_server.turns turn {TID} started (conversation {CID}, device {DEV})
INFO:     127.0.0.1:58895 - "POST /api/conversations/{CID}/turns HTTP/1.1" 200 OK
INFO:     127.0.0.1:58896 - "POST {LEASE} HTTP/1.1" 200 OK
INFO:     aura_server.turns turn {TID} ended: complete stop
2026-12-17T05:11:10.611Z INFO:     127.0.0.1:58897 - "POST {LEASE} HTTP/1.1" 404 Not Found
INFO:     aura_server.turns turn {TID} ended: failed stream_interrupted
ERROR:    Exception in ASGI application
Traceback (most recent call last):
  File "/usr/local/lib/python3.14/site-packages/uvicorn/protocols/http/h11_impl.py", line 403, in run_asgi
RuntimeError: synthetic failure for the test
INFO:     Shutting down
"""

UNSAFE = {
    "credential_value": [
        f"INFO:     typed {TOKEN}\n",
        f"INFO:     Type '{TOKEN[:18]}...'\n",
        f"INFO:     code {CODE}\n",
        f"INFO:     code {CODE.replace('-', '').lower()}\n",
    ],
    "conversation_content": [
        "INFO:     message Synthetic check one\n",
        "INFO:     message SYNTHETIC CHECK TWO\n",
        "INFO:     This is a synthetic reply from the fake provider.\n",
        "INFO:     reply (context: 3 messages, 2 from the user)\n",
    ],
    "authorization_header": [
        "INFO:     headers authorization: x\n",
        "INFO:     Bearer abcdefghijklmnop\n",
    ],
    "proof_or_signature": [
        "INFO:     Aura-Proof: x\n",
        "INFO:     v1;kid;epoch;1765950000;nonce;;" + "MEUCIQ" * 4 + "\n",
        "INFO:     signature=" + "MEUCIQ" * 4 + "\n",
    ],
    "pem_block": ["-----BEGIN " + "EC PRIVATE KEY-----\nINFO:     x\n"],
    "api_key_or_password": [
        "INFO:     api_key = x\n",
        "INFO:     password: x\n",
        "INFO:     sk-" + "a1B2" * 6 + "\n",
        "INFO:     eyJhbGciOiJFUzI1NiJ9.eyJzdWIiOiJ4In0.sig\n",
    ],
    "token_shape": ["INFO:     " + "Xy7" * 14 + "q\n"],
    "enrollment_code_shape": ["INFO:     WXYZ-2345-ABCD-EFGH\n"],
    "unredacted_query": ['INFO:     127.0.0.1:1 - "GET /api/session?token=x HTTP/1.1" 401 Unauthorized\n'],
    "private_address": [
        "INFO:     10.1.2.3:5000\n",
        "INFO:     peer 172.20.0.5\n",
        "INFO:     peer 192.168.1.20\n",
        "INFO:     peer 169.254.10.1\n",
        "INFO:     peer fd12:3456::1\n",
        "INFO:     peer fe80::1\n",
    ],
    "private_hostname": ["INFO:     origin https://runner-mac.local:9443\n", "INFO:     db.internal\n"],
}
CASES = [(category, text) for category, texts in UNSAFE.items() for text in texts]
SUMMARY_LINE = re.compile(
    r"^(?:[a-z0-9_.-]+: (?:uploaded|withheld)"
    r"|withheld_reasons: [a-z_,]+"
    r"|[a-z_]+: \d+"
    r"|request [A-Z]+ (?:/[a-z/{}-]+|other) \d{3}: \d+"
    r"|turn_ended [a-z]+ [a-z_]+: \d+)$"
)


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ci_server_log_check", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def mod() -> ModuleType:
    return load()


@pytest.fixture
def e2e(tmp_path: Path) -> Path:
    d = tmp_path / "e2e"
    d.mkdir()
    (d / "token").write_text(TOKEN)
    (d / "code").write_text(CODE + "\n")
    return d


def check(mod: ModuleType, e2e: Path, log: str | bytes, *extra: str) -> tuple[int, Path, Path]:
    src = e2e / "server.log"
    if isinstance(log, str):
        src.write_text(log)
    else:
        src.write_bytes(log)
    out, summary = e2e.parent / "logs" / "e2e-server.log", e2e.parent / "logs" / "e2e-server-summary.txt"
    args = ["--secret-file", str(e2e / "token"), "--secret-file", str(e2e / "code"), "--require-secrets"]
    args += ["--log", str(src), "--output", str(out), "--summary", str(summary), *extra]
    return int(mod.main(args)), out, summary


def assert_summary_is_counts_only(summary: Path) -> None:
    lines = summary.read_text().splitlines()
    assert lines and all(SUMMARY_LINE.match(line) for line in lines), lines


def test_canaries_match_the_real_formats() -> None:
    from aura_server.device_auth import format_code

    assert len(TOKEN) == 43
    assert [len(g) for g in CODE.split("-")] == [len(g) for g in format_code(bytes(16)).split("-")]


def test_self_test_passes(mod: ModuleType) -> None:
    assert mod.main(["--self-test"]) == 0


def test_safe_log_is_kept_byte_for_byte_with_diagnostics(mod: ModuleType, e2e: Path) -> None:
    status, out, summary = check(mod, e2e, SAFE_LOG)
    assert status == 0
    assert out.read_bytes() == SAFE_LOG.encode()
    text = summary.read_text()
    assert text.startswith("e2e-server.log: uploaded\nwithheld_reasons: none\n")
    for line in (
        "request POST /api/conversations/{id}/turns 200: 1",
        "request POST /api/conversations/{id}/turns/{id}/lease 200: 1",
        "request POST /api/conversations/{id}/turns/{id}/lease 404: 1",
        "request GET /api/conversations 401: 1",
        "turn_started: 1",
        "turn_ended complete stop: 1",
        "turn_ended failed stream_interrupted: 1",
        "auth_allowed: 1",
        "auth_denied: 1",
        "auth_rejected: 1",
        "tracebacks: 1",
        "level_error: 1",
        "lines_unrecognized: 3",
    ):
        assert line in text.splitlines(), line
    assert "detected_" not in text
    assert_summary_is_counts_only(summary)


@pytest.mark.parametrize(("category", "extra"), CASES)
def test_each_sensitive_class_withholds_the_log(
    mod: ModuleType, e2e: Path, category: str, extra: str, capsys: pytest.CaptureFixture[str]
) -> None:
    previous = e2e.parent / "logs" / "e2e-server.log"
    previous.parent.mkdir()
    previous.write_text(SAFE_LOG)  # the e2e step's own copy on the success path
    status, out, summary = check(mod, e2e, SAFE_LOG + extra)
    assert status == 2
    assert not out.exists()
    lines = summary.read_text().splitlines()
    assert lines[0] == "e2e-server.log: withheld"
    assert category in lines[1].removeprefix("withheld_reasons: ").split(",")
    assert any(line.startswith(f"detected_{category}: ") for line in lines)
    assert "turn_ended complete stop: 1" in lines  # diagnostics are kept when the log is withheld
    assert_summary_is_counts_only(summary)
    printed = capsys.readouterr()
    payload = extra.removeprefix("INFO:     ").strip()
    for shown in (printed.out, printed.err, summary.read_text()):
        assert payload not in shown and TOKEN[:12] not in shown and CODE[:12] not in shown


@pytest.mark.parametrize(
    "harmless",
    [
        'INFO:     ::1:5000 - "GET /api/health HTTP/1.1" 200 OK\n',
        "INFO:     Uvicorn running on https://127.0.0.1:9443\n",
        "INFO:     aura_server.storage applied migration 3 (v3_turns)\n",
        f"INFO:     aura_server.turns turn {TID * 2} started (conversation {CID}, device {DEV})\n",
        '  File "/usr/local/lib/python3.14/asyncio/runners.py", line 118, in run\n',
    ],
)
def test_ordinary_lines_are_not_mistaken_for_sensitive_material(
    mod: ModuleType, e2e: Path, harmless: str
) -> None:
    status, out, _ = check(mod, e2e, SAFE_LOG + harmless)
    assert status == 0 and out.exists()


@pytest.mark.parametrize(
    ("log", "reason"),
    [
        (b"", "empty_log"),
        (b"\xff\xfeINFO:     x\n", "unexpected_format_not_utf8"),
        (b"INFO:     x\x00\n", "unexpected_format_control_characters"),
        (b"INFO:     x\x1b[31m\n", "unexpected_format_control_characters"),
        (b"Traceback (most recent call last):\nOSError: boom\n", "unexpected_format_no_log_lines"),
    ],
)
def test_unexpected_format_is_withheld(mod: ModuleType, e2e: Path, log: bytes, reason: str) -> None:
    status, out, summary = check(mod, e2e, log)
    assert status == 2 and not out.exists()
    assert summary.read_text().splitlines()[1] == f"withheld_reasons: {reason}"


def test_oversized_log_is_withheld(mod: ModuleType, e2e: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "MAX_BYTES", 64)
    status, out, summary = check(mod, e2e, SAFE_LOG)
    assert status == 2 and not out.exists()
    assert "unexpected_format_size" in summary.read_text()


@pytest.mark.parametrize("broken", ["absent", "empty", "short"])
def test_missing_credential_files_withhold_when_required(mod: ModuleType, e2e: Path, broken: str) -> None:
    token = e2e / "token"
    if broken == "absent":
        token.unlink()
    else:
        token.write_text("" if broken == "empty" else TOKEN[:5])
    status, out, summary = check(mod, e2e, SAFE_LOG)
    assert status == 2 and not out.exists()
    assert "credential_files_missing" in summary.read_text()


def test_missing_log_is_withheld(mod: ModuleType, e2e: Path) -> None:
    # Outputs in logs/, as in CI: the staging directory (e2e/) must lie outside every output directory.
    out, summary = e2e.parent / "logs" / "o.log", e2e.parent / "logs" / "s.txt"
    args = ["--log", str(e2e / "absent.log"), "--output", str(out), "--summary", str(summary)]
    assert mod.main(args) == 2
    assert not out.exists() and "log_missing" in summary.read_text()


def test_extra_markers_are_honoured(mod: ModuleType, e2e: Path) -> None:
    status, out, _ = check(mod, e2e, SAFE_LOG + "INFO:     hello orchid\n", "--marker", "Hello Orchid")
    assert status == 2 and not out.exists()


def test_validator_error_fails_closed_without_printing_the_message(
    mod: ModuleType, e2e: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError(f"leaky message {TOKEN}")

    monkeypatch.setattr(mod, "detect", broken)
    previous = e2e.parent / "logs" / "e2e-server.log"
    previous.parent.mkdir()
    previous.write_text(SAFE_LOG)
    status, out, summary = check(mod, e2e, SAFE_LOG)
    assert status == 1
    assert not out.exists() and not summary.exists()
    printed = capsys.readouterr()
    assert "RuntimeError" in printed.out
    assert TOKEN[:12] not in printed.out + printed.err


def test_a_broken_self_test_fails(mod: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(mod.DETECTORS, "pem_block", ())
    assert mod.main(["--self-test"]) == 1


def test_error_codes_and_routes_match_the_server(tmp_path: Path, mod: ModuleType) -> None:
    from aura_server.app import create_app
    from aura_server.config import Settings
    from aura_server.errors import ErrorCode

    assert {code.value for code in ErrorCode} <= mod.TURN_DETAILS
    assert mod.TURN_DETAILS - {code.value for code in ErrorCode} == {
        "stop",
        "length",
        "tool_calls",
        "content_filter",
    }
    settings = Settings(tokens_file=tmp_path / "tokens.json", database_file=tmp_path / "aura.db")
    app = create_app(settings)
    try:
        paths = {getattr(route, "path", "") for route in app.routes}
    finally:
        app.state.database.close()
    api = {re.sub(r"\{\w+\}", "{id}", p) for p in paths if p.startswith("/api/")}
    assert api == set(mod.ROUTES)


def test_default_markers_cover_the_text_the_a6_test_sends_and_receives(mod: ModuleType) -> None:
    typed = set(re.findall(r'typeText\("([^"]+)"\)', UI_TEST.read_text()))
    assert typed == {"Synthetic check one", "Synthetic check two"}
    assert typed <= set(mod.DEFAULT_MARKERS)
    from aura_server.inference.fake import DEFAULT_DELTAS

    reply = "".join(DEFAULT_DELTAS)
    assert any(marker in reply for marker in mod.DEFAULT_MARKERS)


# ---- workflow wiring (text parsing, as test_ci_workflow_masking.py; no YAML library) ----


def steps() -> list[str]:
    text = WORKFLOW.read_text()
    build = text.split("\n  testflight:", 1)[0]
    return ["      - " + block for block in re.split(r"\n      - ", build)[1:]]


def step(name: str) -> str:
    found = [s for s in steps() if f"name: {name}" in s.splitlines()[0]]
    assert len(found) == 1, name
    return found[0]


def run_block(block: str) -> str:
    lines = block.split("        run: |\n", 1)[1].splitlines()
    body = []
    for line in lines:
        if line.strip() and not line.startswith("          "):
            break
        body.append(line[10:])
    return "\n".join(body).strip() + "\n"


CHECK = "A-6 backend log check"


def names() -> list[str]:
    return [s.splitlines()[0].removeprefix("      - name: ") for s in steps()]


def index_of(prefix: str) -> int:
    matches = [i for i, n in enumerate(names()) if n.startswith(prefix)]
    assert len(matches) == 1, prefix
    return matches[0]


def test_check_step_cannot_change_the_job_result() -> None:
    block = step(CHECK)
    assert "        if: always()\n" in block
    assert "        continue-on-error: true\n" in block
    assert run_block(block).rstrip().endswith("exit 0")
    assert "set -e" not in run_block(block)  # a failing command must reach the withhold branch
    # Its outcome gates nothing: no other step reads it, so it cannot skip or fail another step.
    assert sum("steps.e2e_server_log" in s for s in steps()) == 0


def test_check_step_runs_after_the_test_and_before_credentials_are_deleted() -> None:
    assert index_of("End-to-end conversation UI test") < index_of(CHECK)
    assert index_of(CHECK) < index_of("A-6 result export and credential redaction")
    assert index_of(CHECK) < index_of("Withhold unsanitized test outputs")
    assert index_of("Withhold unsanitized test outputs") < min(
        i for i, s in enumerate(steps()) if "actions/upload-artifact" in s
    )


def test_test_steps_keep_their_assertions_and_failure_status() -> None:
    e2e = run_block(step("End-to-end conversation UI test"))
    assert e2e.startswith("set -euo pipefail\n")
    assert '|| { tail -200 "$RUNNER_TEMP/logs/e2e.log"; exit 1; }' in e2e
    assert "testSyntheticConversationStreamsEndToEnd\\]' passed" in e2e
    assert 'if [ "$completed" != "2" ] || [ "$others" != "0" ]' in e2e
    assert '"Synthetic check one" "Synthetic check two"' in e2e
    diagnostics = step("Simulator diagnostics on test failure")
    assert "steps.e2e.outcome == 'failure'" in diagnostics


def test_no_step_prints_the_raw_server_log() -> None:
    for block in steps():
        script = run_block(block) if "run: |" in block else ""
        assert not re.search(r"\b(?:cat|tail|head|less|more)\b[^\n|;]*server\.log", script), (
            block.splitlines()[0]
        )


def test_withhold_step_removes_an_unchecked_backend_log_first() -> None:
    script = run_block(step("Withhold unsanitized test outputs"))
    guard = script.index('if [ ! -f "$RUNNER_TEMP/e2e-server-log.ok" ]')
    assert guard < script.index('if [ -f "$RUNNER_TEMP/sanitized.ok" ]')
    assert 'rm -f "$RUNNER_TEMP/logs/e2e-server.log"' in script[guard:]


def test_upload_still_runs_always_and_carries_the_logs() -> None:
    upload = next(s for s in steps() if "name: ios-test-results-" in s)
    assert upload.startswith("      - if: always()\n")
    assert "${{ runner.temp }}/logs/" in upload


# ---- the check step's shell, executed with fake runner directories ----


@pytest.fixture
def runner() -> Iterator[Path]:
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


def bash_step(name: str, runner: Path, cwd: Path, **env: str) -> subprocess.CompletedProcess[str]:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash not available")
    full = {**os.environ, "RUNNER_TEMP": str(runner), **env}
    return subprocess.run(  # noqa: S603 (fixed argv: bash and the workflow's own step script)
        [bash, "-c", run_block(step(name))], cwd=cwd, env=full, capture_output=True, text=True, check=False
    )


def prepare(runner: Path, log: str) -> None:
    (runner / "e2e").mkdir()
    (runner / "logs").mkdir()
    (runner / "e2e" / "server.log").write_text(log)
    (runner / "e2e" / "token").write_text(TOKEN)
    (runner / "e2e" / "code").write_text(CODE)
    (runner / "logs" / "e2e-server.log").write_text(log)  # the e2e step's unchecked copy


def test_step_keeps_a_safe_log(runner: Path) -> None:
    prepare(runner, SAFE_LOG)
    result = bash_step(CHECK, runner, ROOT, BACKEND_OUTCOME="success", E2E_OUTCOME="failure")
    assert result.returncode == 0
    assert (runner / "logs" / "e2e-server.log").read_text() == SAFE_LOG
    assert (runner / "e2e-server-log.ok").exists()
    assert "turn_ended complete stop: 1" in result.stdout


@pytest.mark.parametrize("e2e_outcome", ["success", "failure"])
def test_step_withholds_an_unsafe_log_and_exits_zero(runner: Path, e2e_outcome: str) -> None:
    prepare(runner, SAFE_LOG + f"INFO:     leaked {TOKEN}\nINFO:     Synthetic check one\n")
    result = bash_step(CHECK, runner, ROOT, BACKEND_OUTCOME="success", E2E_OUTCOME=e2e_outcome)
    assert result.returncode == 0
    assert not (runner / "logs" / "e2e-server.log").exists()
    assert not (runner / "e2e-server-log.ok").exists()
    assert "::warning::A-6 backend log withheld" in result.stdout
    assert TOKEN[:12] not in result.stdout + result.stderr
    assert "Synthetic check one" not in result.stdout + result.stderr


def test_step_fails_closed_when_the_checker_errors(runner: Path) -> None:
    fake = runner / "repo"
    (fake / "scripts").mkdir(parents=True)
    # Passes its self-test, then crashes during the real check (an unexpected checker error).
    (fake / "scripts" / "ci_server_log_check.py").write_text(
        "import sys\nif '--self-test' in sys.argv:\n    sys.exit(0)\nraise RuntimeError('boom')\n"
    )
    prepare(runner, SAFE_LOG)
    result = bash_step(CHECK, runner, fake, BACKEND_OUTCOME="success", E2E_OUTCOME="failure")
    assert result.returncode == 0
    assert not (runner / "logs" / "e2e-server.log").exists()
    summary = (runner / "logs" / "e2e-server-summary.txt").read_text()
    assert summary == "e2e-server.log: withheld\nwithheld_reasons: check_not_completed\n"


def test_step_without_a_server_log_collects_nothing(runner: Path) -> None:
    result = bash_step(CHECK, runner, ROOT, BACKEND_OUTCOME="skipped", E2E_OUTCOME="skipped")
    assert result.returncode == 0 and "not collected" in result.stdout
    assert not (runner / "logs" / "e2e-server.log").exists()


def test_withhold_step_drops_an_unchecked_log_even_after_sanitization(runner: Path) -> None:
    (runner / "logs").mkdir()
    (runner / "logs" / "e2e-server.log").write_text(SAFE_LOG)
    (runner / "sanitized.ok").touch()
    result = bash_step("Withhold unsanitized test outputs", runner, ROOT)
    assert result.returncode == 0
    assert not (runner / "logs" / "e2e-server.log").exists()


def test_error_after_the_log_was_written_still_withholds_it(
    mod: ModuleType, e2e: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> str:
        raise OSError("disk full")

    monkeypatch.setattr(mod, "summary_text", broken)  # fails after the checked copy was written
    status, out, summary = check(mod, e2e, SAFE_LOG)
    assert status == 1
    assert not out.exists() and not summary.exists()


def test_step_withholds_when_the_backend_ran_but_credentials_are_missing(runner: Path) -> None:
    prepare(runner, SAFE_LOG)
    (runner / "e2e" / "code").unlink()  # the log cannot be checked for the enrollment code
    result = bash_step(CHECK, runner, ROOT, BACKEND_OUTCOME="success", E2E_OUTCOME="failure")
    assert result.returncode == 0
    assert not (runner / "logs" / "e2e-server.log").exists()
    assert "credential_files_missing" in (runner / "logs" / "e2e-server-summary.txt").read_text()


def test_step_withholds_when_the_self_test_fails(runner: Path) -> None:
    fake = runner / "repo"
    (fake / "scripts").mkdir(parents=True)
    real = SCRIPT.read_text()
    # The real checker with a self-test that reports failure: the real check would pass.
    (fake / "scripts" / "ci_server_log_check.py").write_text(
        real.replace("def self_test() -> bool:", "def _unused() -> bool:")
        + "\n\ndef self_test() -> bool:\n    return False\n"
    )
    prepare(runner, SAFE_LOG)
    result = bash_step(CHECK, runner, fake, BACKEND_OUTCOME="success", E2E_OUTCOME="success")
    assert result.returncode == 0
    assert not (runner / "logs" / "e2e-server.log").exists()
    assert not (runner / "e2e-server-log.ok").exists()


# ---- round 4 (A2 review C1/C2): temporary files can never reach an uploaded directory ----


def files_in(directory: Path) -> list[str]:
    return sorted(p.name for p in directory.iterdir()) if directory.is_dir() else []


def test_temporary_files_are_staged_outside_the_output_directory(
    mod: ModuleType, e2e: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    staged: list[Path] = []
    real_replace = os.replace

    def recording_replace(src: str, dst: Path) -> None:
        staged.append(Path(src).parent)
        real_replace(src, dst)

    monkeypatch.setattr(mod.os, "replace", recording_replace)
    status, out, summary = check(mod, e2e, SAFE_LOG)
    assert status == 0 and out.exists() and summary.exists()
    assert staged == [e2e, e2e]  # the checked log and the summary, both staged in e2e/ (never uploaded)
    assert files_in(out.parent) == ["e2e-server-summary.txt", "e2e-server.log"]


def test_interruption_between_write_and_rename_leaves_nothing_in_logs(
    mod: ModuleType, e2e: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt  # e.g. the runner's cancellation signal, after the temp file was written

    monkeypatch.setattr(mod.os, "replace", interrupted)
    with pytest.raises(KeyboardInterrupt):
        check(mod, e2e, SAFE_LOG)
    logs = e2e.parent / "logs"
    assert not any(name.startswith(".check-") or name == "e2e-server.log" for name in files_in(logs))
    assert not [n for n in files_in(e2e) if n.startswith(".check-")]  # cleaned up on the way out


def test_hard_kill_between_write_and_rename_leaves_the_partial_copy_only_in_staging(e2e: Path) -> None:
    # SIGKILL cannot be caught: the temporary file survives, but only in the staging directory.
    (e2e / "server.log").write_text(SAFE_LOG)
    logs = e2e.parent / "logs"
    probe = (
        "import importlib.util, os, signal, sys\n"
        "spec = importlib.util.spec_from_file_location('c', sys.argv[1])\n"
        "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)\n"
        "os.replace = lambda *a: os.kill(os.getpid(), signal.SIGKILL)\n"
        "mod.main(sys.argv[2:])\n"
    )
    args = [str(SCRIPT), "--log", str(e2e / "server.log"), "--output", str(logs / "e2e-server.log")]
    args += ["--summary", str(logs / "e2e-server-summary.txt")]
    result = subprocess.run(  # noqa: S603 (fixed argv: this interpreter, a constant probe, test paths)
        [sys.executable, "-I", "-c", probe, *args], capture_output=True, text=True, check=False
    )
    assert result.returncode == -9
    assert files_in(logs) == []  # no partial, temporary or unchecked copy where upload-artifact looks
    leftovers = [n for n in files_in(e2e) if n.startswith(".check-")]
    assert len(leftovers) == 1 and (e2e / leftovers[0]).read_text() == SAFE_LOG


@pytest.mark.parametrize("where", ["same", "inside"])
def test_staging_inside_an_output_directory_is_refused(mod: ModuleType, e2e: Path, where: str) -> None:
    logs = e2e.parent / "logs"
    staging = logs if where == "same" else logs / "tmp"
    staging.mkdir(parents=True)
    status, out, summary = check(mod, e2e, SAFE_LOG, "--staging", str(staging))
    assert status == 1
    assert not out.exists() and not summary.exists()
    assert not list(logs.rglob(".check-*"))


def test_check_step_stages_outside_logs_and_silences_the_self_test() -> None:
    script = run_block(step(CHECK))
    assert '--staging "$d"' in script and 'd="$RUNNER_TEMP/e2e"' in script
    assert "scripts/ci_server_log_check.py --self-test 2> /dev/null" in script
    uploads = "".join(s for s in steps() if "actions/upload-artifact" in s)
    uploaded = re.findall(r"\$\{\{ runner\.temp \}\}(/[^\s]*)", uploads)
    assert uploaded and all(
        not re.fullmatch(r"/(?:e2e/?)?", path) for path in uploaded
    )  # staging never uploaded
    withhold = run_block(step("Withhold unsanitized test outputs"))
    assert 'rm -f "$RUNNER_TEMP"/logs/.check-*' in withhold


def test_withhold_step_removes_stray_temporary_files(runner: Path) -> None:
    (runner / "logs").mkdir()
    (runner / "logs" / ".check-abc123").write_text(SAFE_LOG)
    (runner / "logs" / "test.log").write_text("kept\n")
    (runner / "sanitized.ok").touch()
    result = bash_step("Withhold unsanitized test outputs", runner, ROOT)
    assert result.returncode == 0
    assert files_in(runner / "logs") == ["test.log"]


def test_step_hides_self_test_stderr(runner: Path) -> None:
    fake = runner / "repo"
    (fake / "scripts").mkdir(parents=True)
    (fake / "scripts" / "ci_server_log_check.py").write_text(
        "import sys\nsys.stderr.write('stderr-canary-value\\n')\nsys.exit(1)\n"
    )
    prepare(runner, SAFE_LOG)
    result = bash_step(CHECK, runner, fake, BACKEND_OUTCOME="success", E2E_OUTCOME="success")
    assert result.returncode == 0
    assert "stderr-canary-value" not in result.stdout + result.stderr
    assert not (runner / "logs" / "e2e-server.log").exists()
