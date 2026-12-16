"""``scripts/ci_redact_credentials.py``: removal of the throwaway A-6 CI credentials before upload.

Synthetic canaries only, shaped like the real values (43-character base64url pairing token, dashed
base32 enrollment code) and like the truncated XCTest ``Type '...'`` lines found in historical e2e.log
artifacts (an 18-character prefix followed by ``...``). No real credential appears here.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "ci_redact_credentials.py"
# Synthetic canaries, built from parts so they cannot be mistaken for issued values.
TOKEN = "Canary" + "A" * 34 + "-_z"  # 43 characters, base64url alphabet
CODE = "-".join(letter * 4 for letter in "QWERTYUI")  # 39 characters, dashed base32 shape


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ci_redact_credentials", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def mod() -> ModuleType:
    return load()


@pytest.fixture
def secrets_dir(tmp_path: Path) -> Path:
    d = tmp_path / "e2e"
    d.mkdir()
    (d / "token").write_text(TOKEN)
    (d / "code").write_text(CODE + "\n")
    return d


def run(mod: ModuleType, secrets_dir: Path, *args: str) -> int:
    files = ["--secret-file", str(secrets_dir / "token"), "--secret-file", str(secrets_dir / "code")]
    return int(mod.main([*files, *args]))


def test_canary_lengths_match_the_real_formats() -> None:
    assert len(TOKEN) == 43
    assert len(CODE) == 39


def test_self_test_passes(mod: ModuleType) -> None:
    assert mod.main(["--self-test"]) == 0


def test_truncated_and_full_values_are_redacted(mod: ModuleType, secrets_dir: Path, tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    log = logs / "e2e.log"
    log.write_text(
        f"    t =    41.94s Type '{TOKEN[:18]}...' into \"Pairing token\" TextField\n"
        f"    t =    53.71s Type '{CODE[:18]}...' into SecureTextField (First Match)\n"
        f"echo {TOKEN} {CODE}\n"
        f"short {TOKEN[:12]} edge\n"
        "    t =    62.88s Type 'Synthetic check one' into \"Message Aura\" TextView\n"
    )
    assert run(mod, secrets_dir, "--strict", str(logs)) == 0
    text = log.read_text()
    assert TOKEN[:12] not in text and CODE[:12] not in text
    assert text.count("<redacted>") == 5
    assert "Synthetic check one" in text


def test_strict_directories_keep_only_checkable_text(
    mod: ModuleType, secrets_dir: Path, tmp_path: Path
) -> None:
    out = tmp_path / "e2e-result"
    (out / "attachments").mkdir(parents=True)
    (out / "attachments" / "Screenshot at failure.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00" + TOKEN.encode())
    (out / "diagnostics.tar.gz").write_bytes(b"\x1f\x8b\x08\x00" + CODE.encode())
    (out / "tests.json").write_text('{"failure": "nothing secret"}')
    assert run(mod, secrets_dir, "--strict", str(out)) == 0
    assert sorted(p.name for p in out.rglob("*") if p.is_file()) == ["tests.json"]


def test_screenshot_directories_keep_screenshots_and_redact_text(
    mod: ModuleType, secrets_dir: Path, tmp_path: Path
) -> None:
    shots = tmp_path / "shots"
    shots.mkdir()
    (shots / "launch-light.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00pixels")
    (shots / "debugDescription.txt").write_text(f"TextField value: {TOKEN[:20]}...\n")
    (shots / "blob.bin").write_bytes(b"\x00\x01binary")
    assert run(mod, secrets_dir, "--images-ok", str(shots)) == 0
    assert (shots / "launch-light.png").exists()
    assert not (shots / "blob.bin").exists()
    assert TOKEN[:12] not in (shots / "debugDescription.txt").read_text()


def test_missing_credential_files_fail_when_required(mod: ModuleType, tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    args = ["--secret-file", str(tmp_path / "absent-token"), "--require-secrets", "--strict", str(logs)]
    assert mod.main(args) == 1


def test_material_that_survives_redaction_fails_and_is_withheld(
    mod: ModuleType, secrets_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    leaked = logs / "e2e.log"
    leaked.write_text(f"Type '{TOKEN[:18]}...'\n")
    monkeypatch.setattr(mod, "needles", lambda values: [])  # simulate a broken redaction
    assert run(mod, secrets_dir, "--strict", str(logs)) == 1
    assert not leaked.exists()


def test_output_never_prints_credential_material(
    mod: ModuleType, secrets_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "e2e.log").write_text(f"{TOKEN} {CODE}\n")
    assert run(mod, secrets_dir, "--strict", str(logs)) == 0
    printed = capsys.readouterr().out
    assert TOKEN[:12] not in printed and CODE[:12] not in printed
