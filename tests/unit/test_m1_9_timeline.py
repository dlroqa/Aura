"""``scripts/m1_9_timeline.py``: the M1-9 server-side verdict from timestamped backend logs.

Log lines are synthetic but use the real formats: Aura's own formatter (``__main__.py``) and uvicorn's
access formatter (``'%(levelprefix)s %(client_addr)s - "%(request_line)s" %(status_code)s'``, uvicorn
``config.py``), prefixed the way ``docker compose logs -t`` prints them.
"""

from __future__ import annotations

import importlib.util
import io
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "m1_9_timeline.py"
CID = "c0ffee00c0ffee00c0ffee00c0ffee00"
TID = "7ea57ea57ea57ea57ea57ea57ea57ea5"
LOCK = "2026-12-16T10:00:10.000Z"


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("m1_9_timeline", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve annotations through sys.modules
    spec.loader.exec_module(module)
    return module


def at(second: float, text: str) -> str:
    whole, frac = divmod(second, 1)
    minutes, seconds = divmod(int(whole), 60)
    return f"aura-1  | 2026-12-16T10:{minutes:02d}:{seconds:02d}.{int(frac * 1e9):09d}Z {text}"


def access(second: float, method: str, path: str, status: int) -> str:
    return at(second, f'INFO:     127.0.0.1:50000 - "{method} {path} HTTP/1.1" {status} OK')


def started(second: float) -> str:
    return at(second, f"INFO:     aura_server.turns turn {TID} started (conversation {CID}, device 0a1b2c3d)")


def ended(second: float, outcome: str, code: str) -> str:
    return at(second, f"INFO:     aura_server.turns turn {TID} ended: {outcome} {code}")


def renewal(second: float, status: int = 200) -> str:
    return access(second, "POST", f"/api/conversations/{CID}/turns/{TID}/lease", status)


def expired(second: float) -> str:
    return at(second, f"INFO:     aura_server.leases turn {TID}: lease expired")


def verdict(lines: list[str], *args: str, monkeypatch: pytest.MonkeyPatch) -> tuple[int, str]:
    module = load()
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n".join(lines)))
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    return module.main(list(args)), out.getvalue()


def lease_run(last_renewal: float, end: float) -> list[str]:
    lines = [started(0.0), access(0.0, "POST", f"/api/conversations/{CID}/turns", 200)]
    second = 5.0
    while second <= last_renewal:
        lines.append(renewal(second))
        second += 5.0
    return [*lines, expired(end), ended(end, "cancelled", "lease_expired")]


def test_lease_bound_after_locking_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    # Locked at 10 s; the last signature the Secure Enclave allowed was renewed at 20 s (lock + 10 s).
    code, out = verdict(lease_run(20.0, 40.5), "--lock-time", LOCK, monkeypatch=monkeypatch)
    assert code == 0, out
    assert "S3 end − last accepted renewal = 20.5 s" in out and "SERVER-SIDE RESULT: PASS" in out


def test_a_renewal_accepted_long_after_locking_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    # Signatures kept working 25 s after locking: the locked-key protection did not hold.
    code, out = verdict(lease_run(35.0, 55.5), "--lock-time", LOCK, monkeypatch=monkeypatch)
    assert code == 1, out
    assert "FAIL         S4 a renewal was accepted 15.0 s after locking" in out


def test_an_end_beyond_the_lease_after_the_last_renewal_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    code, out = verdict(lease_run(20.0, 44.0), monkeypatch=monkeypatch)
    assert code == 1, out
    assert "FAIL         S3" in out


def test_a_disconnect_is_inconclusive_not_a_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [started(0.0), renewal(5.0), ended(14.0, "cancelled", "cancelled")]
    code, out = verdict(lines, "--lock-time", LOCK, monkeypatch=monkeypatch)
    assert code == 2, out
    assert "disconnect" in out


def test_completion_and_client_cancel_are_inconclusive(monkeypatch: pytest.MonkeyPatch) -> None:
    code, out = verdict([started(0.0), ended(20.0, "complete", "stop")], monkeypatch=monkeypatch)
    assert code == 2 and "completed" in out
    cancel = access(8.0, "POST", f"/api/conversations/{CID}/turns/{TID}/cancel", 202)
    code, out = verdict([started(0.0), cancel, ended(8.1, "cancelled", "cancelled")], monkeypatch=monkeypatch)
    assert code == 2 and "client cancelled" in out


def test_revocation_run_expects_unauthorized(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [started(0.0), renewal(5.0), ended(7.0, "cancelled", "unauthorized")]
    code, out = verdict(lines, "--expect", "unauthorized", monkeypatch=monkeypatch)
    assert code == 0, out


def test_a_request_accepted_after_the_end_while_locked_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [*lease_run(20.0, 40.5), access(45.0, "GET", f"/api/conversations/{CID}", 200)]
    code, out = verdict(
        lines, "--lock-time", LOCK, "--unlock-time", "2026-12-16T10:01:00Z", monkeypatch=monkeypatch
    )
    assert code == 1 and "FAIL         S5 GET" in out


def test_missing_lock_time_leaves_s4_inconclusive(monkeypatch: pytest.MonkeyPatch) -> None:
    code, out = verdict(lease_run(20.0, 40.5), monkeypatch=monkeypatch)
    assert code == 2 and "S4 not evaluated" in out


def test_time_parsing_accepts_zones_and_nanoseconds() -> None:
    module = load()
    a = module.parse_time("2026-12-16T10:00:10.123456789Z")
    b = module.parse_time("2026-12-16T11:00:10.123456+01:00")
    assert a == b
    assert module.parse_time("2026-12-16T10:00:10.5Z") == module.parse_time("2026-12-16T10:00:10.500000Z")
    with pytest.raises(ValueError):
        module.parse_time("2026-12-16 10:00:10")
