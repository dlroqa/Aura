"""ADR-0014 rev. 2 (+ 2.1 freshness addendum): proofs, enrollment, challenges, leases and revocation.
M1 acceptance A-12 (server part) and A-15 (source part). Software P-256 keys stand in for the Secure
Enclave keys; everything is synthetic.
"""

from __future__ import annotations

import asyncio
import base64
import json
import pathlib
import threading
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import aura_test_support as support
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from aura_server import tokens as tokens_cli
from aura_server.access import AccessClass, api_route, route_table
from aura_server.app import create_app
from aura_server.auth import TokenStore
from aura_server.config import Settings
from aura_server.device_auth import (
    CODE_MAX_ATTEMPTS,
    DeviceAuthStore,
    EnrolledKeys,
    EnrollmentResult,
    key_id,
    load_p256,
)
from aura_server.errors import ErrorCode
from aura_server.harness import repository
from aura_server.harness.leases import LeaseManager
from aura_server.harness.turns import ActiveTurn, Delta, TurnCompleted, TurnFailed, TurnManager, TurnStarted
from aura_server.inference import Timeouts
from aura_server.inference.fake import FakeAdapter, FakeFailure, FakeScript
from aura_server.proofs import (
    EPOCH_HEADER,
    EpochSource,
    ProofError,
    ProofVerifier,
    b64url_decode,
    body_sha256,
    canonical_string,
    verify_signature,
)
from aura_server.storage import AsyncDatabase

ORIGIN = support.ORIGIN


@pytest.fixture
def store(tmp_path: Path) -> TokenStore:
    return TokenStore(tmp_path / "data" / "tokens.json")


def make_app(store: TokenStore) -> FastAPI:
    app = create_app(Settings(tokens_file=store.path, public_origins=(ORIGIN,)))

    @api_route(app, "/api/test/echo", AccessClass.SENSITIVE, methods=("POST",))
    async def _echo(payload: dict[str, str]) -> dict[str, str]:
        return payload

    @api_route(app, "/api/test/delete-all", AccessClass.ADMIN, methods=("DELETE",), presence_op="delete_all")
    async def _delete_all() -> dict[str, str]:
        return {"deleted": "all"}

    return app


def enrolled(store: TokenStore) -> tuple[FastAPI, support.ProofClient]:
    device, token = store.issue("phone")
    app = make_app(store)
    software = support.SoftwareDevice()
    support.enroll_directly(app.state.device_auth, device.id, software)
    return app, support.ProofClient(TestClient(app), token, device.id, software)


def code_of(response: object) -> str:
    return response.json()["error"]["code"]  # type: ignore[attr-defined, no-any-return]


# --- token alone is never enough ------------------------------------------------------------------


@pytest.mark.parametrize("context", [None, "unlocked", "locked"])
def test_token_alone_is_refused_on_every_sensitive_and_admin_route(
    store: TokenStore, context: str | None
) -> None:
    device, token = store.issue("phone")
    app = make_app(store)
    support.enroll_directly(app.state.device_auth, device.id, support.SoftwareDevice())
    c = TestClient(app)
    headers = {"Authorization": f"Bearer {token}"}
    if context:
        headers["Aura-Access-Context"] = context
    checked = 0
    for key, access in route_table(app.router.routes).items():
        if access in (AccessClass.SENSITIVE, AccessClass.ADMIN):
            method, path = key.split(" ", 1)
            r = c.request(method, path.replace("{", "x").replace("}", "x"), headers=headers)
            assert r.status_code == 403, key
            checked += 1
    assert checked >= 3


def test_valid_proof_is_accepted_and_responses_carry_the_epoch(store: TokenStore) -> None:
    _, client = enrolled(store)
    r = client.request("POST", "/api/test/echo", {"text": "synthetic"})
    assert r.status_code == 200 and r.json() == {"text": "synthetic"}
    assert len(r.headers[EPOCH_HEADER]) == 22


def _send(client: support.ProofClient, proof: str, body: bytes = b'{"text":"x"}') -> object:
    headers = client.headers(proof) | {"Content-Type": "application/json"}
    return client.client.post("/api/test/echo", content=body, headers=headers)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"body": b'{"text":"other"}'}, "proof_invalid"),
        ({"target": "/api/test/other"}, "proof_invalid"),
        ({"method": "PUT"}, "proof_invalid"),
        ({"origin": "https://evil.example"}, "proof_invalid"),
        ({"timestamp_delta": 31}, "proof_stale"),
        ({"timestamp_delta": -31}, "proof_stale"),
        ({"epoch": "AAAAAAAAAAAAAAAAAAAAAA"}, "proof_stale"),
        ({"device_id": "another-device"}, "proof_invalid"),
    ],
)
def test_changed_or_stale_proofs_are_refused(store: TokenStore, change: dict[str, object], code: str) -> None:
    _, client = enrolled(store)
    options: dict[str, Any] = {
        "device_id": client.device_id,
        "epoch": client.epoch(),
        "method": "POST",
        "target": "/api/test/echo",
        "body": b'{"text":"x"}',
    }
    delta: Any = change.pop("timestamp_delta", 0)
    options.update(change)
    proof = client.device.proof(timestamp=int(time.time()) + int(delta), **options)
    r = _send(client, proof)
    assert r.status_code == 403 and code_of(r) == code  # type: ignore[attr-defined]


def test_stale_response_tells_the_client_the_server_time(store: TokenStore) -> None:
    _, client = enrolled(store)
    proof = client.device.proof(
        device_id=client.device_id,
        epoch=client.epoch(),
        method="POST",
        target="/api/test/echo",
        body=b'{"text":"x"}',
        timestamp=int(time.time()) - 120,
    )
    body = _send(client, proof).json()  # type: ignore[attr-defined]
    assert abs(body["error"]["server_time"] - time.time()) < 5


def test_proofs_from_before_the_server_started_are_refused(store: TokenStore) -> None:
    app, client = enrolled(store)
    app.state.proof_verifier.started_at = time.time() + 5  # as if the process had just restarted
    r = client.request("POST", "/api/test/echo", {"text": "x"})
    assert r.status_code == 403 and code_of(r) == "proof_stale"


def test_replayed_proof_is_refused(store: TokenStore) -> None:
    _, client = enrolled(store)
    proof = client.device.proof(
        device_id=client.device_id,
        epoch=client.epoch(),
        method="POST",
        target="/api/test/echo",
        body=b'{"text":"x"}',
    )
    assert _send(client, proof).status_code == 200  # type: ignore[attr-defined]
    replay = _send(client, proof)
    assert replay.status_code == 403 and code_of(replay) == "proof_invalid"  # type: ignore[attr-defined]


def test_wrong_key_and_bad_signature_are_refused(store: TokenStore) -> None:
    _, client = enrolled(store)
    stranger = support.SoftwareDevice()
    base = {
        "device_id": client.device_id,
        "method": "POST",
        "target": "/api/test/echo",
        "body": b'{"text":"x"}',
    }
    # Signed by a key that is not enrolled, under its own id.
    r1 = _send(client, stranger.proof(epoch=client.epoch(), **base))  # type: ignore[arg-type]
    # Signed by a foreign key but claiming the enrolled key's id.
    r2 = _send(
        client,
        client.device.proof(epoch=client.epoch(), key=stranger.unlock, **base),  # type: ignore[arg-type]
    )
    garbage = client.device.proof(epoch=client.epoch(), **base).rsplit(";", 1)[0] + ";AAAA"  # type: ignore[arg-type]
    r3 = _send(client, garbage)
    for r in (r1, r2, r3):
        assert r.status_code == 403 and code_of(r) == "proof_invalid"  # type: ignore[attr-defined]


@pytest.mark.parametrize("header", ["", "v2;x", "v1;a;b;c;d;e;f", "v1;" + "0" * 32 + ";e;1;n;;s"])
def test_malformed_proof_headers_are_refused(store: TokenStore, header: str) -> None:
    _, client = enrolled(store)
    r = _send(client, header)
    assert r.status_code == 403  # type: ignore[attr-defined]


def test_concurrent_use_of_one_proof_succeeds_at_most_once() -> None:
    verifier = ProofVerifier((ORIGIN,))
    software = support.SoftwareDevice()
    keys = EnrolledKeys(
        software.unlock_id,
        software.presence_id,
        load_p256(software.unlock_der),
        load_p256(software.presence_der),
        "now",
    )
    proof = software.proof(device_id="d", epoch=verifier.current_epoch(), method="GET", target="/api/x")
    outcomes: list[str] = []
    barrier = threading.Barrier(16)

    def attempt() -> None:
        barrier.wait()
        try:
            verifier.verify(header=proof, keys=keys, device_id="d", method="GET", target="/api/x", body=b"")
            outcomes.append("ok")
        except ProofError as err:
            outcomes.append(err.code.value)

    threads = [threading.Thread(target=attempt) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert outcomes.count("ok") == 1
    assert outcomes.count("proof_invalid") == 15


def test_repeated_proof_failures_are_rate_limited(store: TokenStore) -> None:
    _, client = enrolled(store)
    for _ in range(20):
        _send(client, "v1;garbage")
    r = client.request("POST", "/api/test/echo", {"text": "x"})
    assert r.status_code == 429 and code_of(r) == "rate_limited"


# --- epochs: server freshness (rev. 2.1) -----------------------------------------------------------


def test_epochs_rotate_and_expire() -> None:
    now = [100.0]
    epochs = EpochSource(rotation=5.0, validity=10.0, clock=lambda: now[0])
    first = epochs.current()
    assert epochs.issued_at(first) == 100.0
    now[0] = 104.9
    assert epochs.current() == first
    now[0] = 105.0
    second = epochs.current()
    assert second != first and epochs.issued_at(first) == 100.0
    now[0] = 110.1
    assert epochs.issued_at(first) is None  # older than the validity: a pre-signed proof is dead
    assert epochs.issued_at(second) == 105.0
    assert epochs.issued_at("AAAAAAAAAAAAAAAAAAAAAA") is None


def test_canonical_string_matches_the_shared_vector() -> None:
    vector = json.loads(
        (pathlib.Path(__file__).parents[1] / "vectors" / "proof-v1.json").read_text(encoding="utf-8")
    )
    for case in vector["cases"]:
        fields = case["fields"]
        assert fields["body_hash"] == body_sha256(case["body_utf8"].encode("utf-8"))
        assert canonical_string(**fields) == "\n".join(case["canonical_lines"])
        for signed in case["signatures"]:
            der = base64.b64decode(signed["public_key_spki_der_b64"])
            assert signed["key_id"] == key_id(der)
            key = load_p256(der)
            assert verify_signature(
                key, b64url_decode(signed["signature_b64url"]), canonical_string(**fields)
            )


# --- privileged operations: fresh, operation-bound presence ---------------------------------------


def _challenge(client: support.ProofClient, op: str = "delete_all") -> str:
    r = client.request("GET", f"/api/auth/challenge?op={op}")
    assert r.status_code == 200, r.text
    return str(r.json()["challenge"])


def test_admin_needs_a_presence_proof_over_a_fresh_challenge(store: TokenStore) -> None:
    _, client = enrolled(store)
    assert code_of(client.request("DELETE", "/api/test/delete-all")) == "presence_required"
    challenge = _challenge(client)
    unlock_signed = client.request("DELETE", "/api/test/delete-all", challenge=challenge)
    assert unlock_signed.status_code == 403 and code_of(unlock_signed) == "presence_required"
    no_challenge = client.request("DELETE", "/api/test/delete-all", presence=True)
    assert code_of(no_challenge) == "presence_required"
    ok = client.request("DELETE", "/api/test/delete-all", presence=True, challenge=challenge)
    assert ok.status_code == 200 and ok.json() == {"deleted": "all"}
    reused = client.request("DELETE", "/api/test/delete-all", presence=True, challenge=challenge)
    assert reused.status_code == 403 and code_of(reused) == "presence_required"


def test_challenges_are_bound_to_operation_device_and_time(store: TokenStore) -> None:
    app, client = enrolled(store)
    verifier: ProofVerifier = app.state.proof_verifier
    other_op = verifier.challenges.issue(client.device_id, "some_other_op")
    assert code_of(client.request("DELETE", "/api/test/delete-all", presence=True, challenge=other_op)) == (
        "presence_required"
    )
    foreign = verifier.challenges.issue("another-device", "delete_all")
    assert code_of(client.request("DELETE", "/api/test/delete-all", presence=True, challenge=foreign)) == (
        "presence_required"
    )
    expired = _challenge(client)
    issued_clock = verifier.challenges.clock
    verifier.challenges.clock = lambda: issued_clock() + 61  # 61 s later: past the 60 s validity
    assert code_of(client.request("DELETE", "/api/test/delete-all", presence=True, challenge=expired)) == (
        "presence_required"
    )
    assert client.request("GET", "/api/auth/challenge?op=format_disk").status_code == 422


# --- enrollment --------------------------------------------------------------------------------------


def _enroll_request(
    client: TestClient, token: str, device_id: str, software: support.SoftwareDevice, code: str, **kw: object
) -> object:
    payload = {
        "code": code,
        "unlock_key": base64.b64encode(software.unlock_der).decode(),
        "presence_key": base64.b64encode(software.presence_der).decode(),
    }
    body = json.dumps(payload).encode()
    epoch = client.get("/api/session", headers={"Authorization": f"Bearer {token}"}).headers[EPOCH_HEADER]
    proof = software.proof(
        device_id=device_id,
        epoch=epoch,
        method="POST",
        target="/api/device/keys",
        body=body,
        **kw,  # type: ignore[arg-type]
    )
    headers = {"Authorization": f"Bearer {token}", "Aura-Proof": proof, "Content-Type": "application/json"}
    return client.post("/api/device/keys", content=body, headers=headers)


def test_enrollment_with_a_cli_code_then_sensitive_access(store: TokenStore) -> None:
    device, token = store.issue("phone")
    app = make_app(store)
    c = TestClient(app)
    software = support.SoftwareDevice()
    code = app.state.device_auth.issue_code(device.id)
    r = _enroll_request(c, token, device.id, software, code.lower().replace("-", " "))  # forgiving input
    assert r.status_code == 201, r.text  # type: ignore[attr-defined]
    assert r.json()["unlock_key_id"] == software.unlock_id  # type: ignore[attr-defined]
    session = c.get("/api/session", headers={"Authorization": f"Bearer {token}"}).json()
    assert session["enrolled"] is True and session["unlock_key_id"] == software.unlock_id
    client = support.ProofClient(c, token, device.id, software)
    assert client.request("POST", "/api/test/echo", {"text": "x"}).status_code == 200
    second = _enroll_request(c, token, device.id, support.SoftwareDevice(), code)
    assert second.status_code == 409 and code_of(second) == "already_enrolled"  # type: ignore[attr-defined]


def test_enrollment_refusals(store: TokenStore) -> None:
    device, token = store.issue("phone")
    app = make_app(store)
    c = TestClient(app)
    software = support.SoftwareDevice()
    no_code = _enroll_request(c, token, device.id, software, "AAAA-BBBB")
    assert no_code.status_code == 403 and code_of(no_code) == "enrollment_invalid"  # type: ignore[attr-defined]
    code = app.state.device_auth.issue_code(device.id)
    wrong_key_proof = _enroll_request(
        c, token, device.id, software, code, key=support.SoftwareDevice().unlock
    )
    assert code_of(wrong_key_proof) == "proof_invalid"
    for _ in range(CODE_MAX_ATTEMPTS):
        assert code_of(_enroll_request(c, token, device.id, software, "WRONG-CODE")) == "enrollment_invalid"
    # The real code no longer works: too many attempts invalidated it.
    assert code_of(_enroll_request(c, token, device.id, software, code)) == "enrollment_invalid"
    assert app.state.device_auth.keys(device.id) is None


def test_enrollment_code_expires(tmp_path: Path) -> None:
    now = [1000.0]
    auth = DeviceAuthStore(tmp_path / "device-auth.json", clock=lambda: now[0])
    software = support.SoftwareDevice()
    code = auth.issue_code("d1")
    now[0] += 601
    assert auth.enroll("d1", code, software.unlock_der, software.presence_der) is EnrollmentResult.EXPIRED
    assert auth.enroll("d1", code, software.unlock_der, software.presence_der) is EnrollmentResult.NO_CODE


def test_enrollment_code_is_bound_to_its_token(tmp_path: Path) -> None:
    auth = DeviceAuthStore(tmp_path / "device-auth.json")
    software = support.SoftwareDevice()
    code = auth.issue_code("d1")
    assert auth.enroll("d2", code, software.unlock_der, software.presence_der) is EnrollmentResult.NO_CODE
    assert auth.enroll("d1", code, software.unlock_der, software.presence_der) is EnrollmentResult.ENROLLED


def test_concurrent_enrollments_consume_the_code_once(tmp_path: Path) -> None:
    path = tmp_path / "device-auth.json"
    code = DeviceAuthStore(path).issue_code("d1")
    results: list[EnrollmentResult] = []
    barrier = threading.Barrier(8)

    def attempt() -> None:
        software = support.SoftwareDevice()
        barrier.wait()
        results.append(DeviceAuthStore(path).enroll("d1", code, software.unlock_der, software.presence_der))

    threads = [threading.Thread(target=attempt) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(EnrollmentResult.ENROLLED) == 1
    assert set(results) <= {EnrollmentResult.ENROLLED, EnrollmentResult.ALREADY_ENROLLED}


def test_codes_are_random_and_stored_hashed(tmp_path: Path) -> None:
    auth = DeviceAuthStore(tmp_path / "device-auth.json")
    codes = {auth.issue_code(f"d{i}") for i in range(20)}
    assert len(codes) == 20
    text = (tmp_path / "device-auth.json").read_text()
    assert all(code not in text for code in codes)
    assert oct((tmp_path / "device-auth.json").stat().st_mode & 0o777) == "0o600"


# --- client classes, upgrade, revocation ------------------------------------------------------------


def test_browser_tokens_never_reach_sensitive_routes_or_enroll(
    store: TokenStore, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("AURA_TOKENS_FILE", str(store.path))
    assert tokens_cli.main(["issue", "Laptop", "--browser"]) == 0
    out = capsys.readouterr().out.splitlines()
    device_id, token = out[0].split()[2], out[-1]
    app = make_app(store)
    c = TestClient(app)
    session = c.get("/api/session", headers={"Authorization": f"Bearer {token}"}).json()
    assert session["client"] == "browser"
    r = c.post("/api/test/echo", json={"text": "x"}, headers={"Authorization": f"Bearer {token}",
                                                             "Aura-Access-Context": "unlocked"})  # fmt: skip
    assert r.status_code == 403 and code_of(r) == "forbidden_client"
    assert tokens_cli.main(["enroll", device_id]) == 1
    code_attempt = _enroll_request(c, token, device_id, support.SoftwareDevice(), "AAAA")
    assert code_of(code_attempt) in ("forbidden_client", "enrollment_invalid")
    assert app.state.device_auth.keys(device_id) is None


def test_gate_token_survives_the_upgrade_and_needs_separate_enrollment(store: TokenStore) -> None:
    """A tokens.json written by the M1 entry-gate build (no device-auth file) keeps working."""
    device, token = store.issue("Owner iPhone")
    gate_format = json.loads(store.path.read_text())  # type: ignore[union-attr]
    assert set(gate_format["devices"][0]) == {"id", "name", "sha256", "created"}
    app = make_app(store)
    c = TestClient(app)
    session = c.get("/api/session", headers={"Authorization": f"Bearer {token}"})
    assert session.status_code == 200 and session.json()["enrolled"] is False
    r = c.post("/api/test/echo", json={"text": "x"}, headers={"Authorization": f"Bearer {token}",
                                                             "Aura-Access-Context": "unlocked"})  # fmt: skip
    assert r.status_code == 403 and code_of(r) == "enrollment_required"
    code = app.state.device_auth.issue_code(device.id)
    software = support.SoftwareDevice()
    assert _enroll_request(c, token, device.id, software, code).status_code == 201  # type: ignore[attr-defined]
    client = support.ProofClient(c, token, device.id, software)
    assert client.request("POST", "/api/test/echo", {"text": "x"}).status_code == 200
    assert json.loads(store.path.read_text()) == gate_format  # type: ignore[union-attr]  # gate file unchanged


def test_revocation_deletes_token_and_keys(store: TokenStore, monkeypatch: pytest.MonkeyPatch) -> None:
    app, client = enrolled(store)
    monkeypatch.setenv("AURA_TOKENS_FILE", str(store.path))
    assert tokens_cli.main(["revoke", client.device_id]) == 0
    r = client.client.get("/api/session", headers=client.headers())
    assert r.status_code == 401
    assert app.state.device_auth.keys(client.device_id) is None
    assert client.device_id not in (store.path.parent / "device-auth.json").read_text()  # type: ignore[union-attr]


def test_cli_lists_enrollment_state(
    store: TokenStore, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _, client = enrolled(store)
    monkeypatch.setenv("AURA_TOKENS_FILE", str(store.path))
    assert tokens_cli.main(["list"]) == 0
    line = capsys.readouterr().out.strip()
    assert client.device.unlock_id in line and "ios" in line


def test_no_proofs_without_a_configured_public_origin(store: TokenStore) -> None:
    device, token = store.issue("phone")
    app = create_app(Settings(tokens_file=store.path))  # AURA_PUBLIC_ORIGINS unset: fail closed

    @api_route(app, "/api/test/echo", AccessClass.SENSITIVE)
    def _echo() -> dict[str, str]:
        return {"ok": "should not be reachable"}

    support.enroll_directly(app.state.device_auth, device.id, support.SoftwareDevice())
    r = TestClient(app).get("/api/test/echo", headers={"Authorization": f"Bearer {token}",
                                                       "Aura-Access-Context": "unlocked"})  # fmt: skip
    assert r.status_code == 403


# --- no test bypass in the package (A-15, source part) ---------------------------------------------


def test_server_package_contains_no_authentication_bypass() -> None:
    package = pathlib.Path(__file__).parents[2] / "server" / "aura_server"
    forbidden = ("ALLOW_UNPROVEN", "aura_test_support", "TEST_MODE", "SKIP_PROOF", "SoftwareDevice")
    for source in package.rglob("*.py"):
        text = source.read_text(encoding="utf-8")
        for word in forbidden:
            assert word not in text, f"{word} in {source}"


# --- leases: independent expiry, anchored to server freshness ---------------------------------------


def _lease_setup(tmp_path: Path) -> tuple[AsyncDatabase, TurnManager]:
    database = AsyncDatabase(tmp_path / "aura.db")
    database.open_sync()
    return database, TurnManager(database)


def test_lease_expiry_cancels_a_stalled_turn_without_events(tmp_path: Path) -> None:
    database, turns = _lease_setup(tmp_path)

    async def scenario() -> tuple[list[Any], float]:
        leases = LeaseManager(turns, lambda _: True, lease=0.3, tick=0.05)
        cid = (await database.run(lambda db: repository.create_conversation(db, None))).id
        stall = FakeAdapter(scripts=(FakeScript(deltas=(), failure=FakeFailure.STALL),))
        turn = await turns.start(cid, "d", "x", stall, Timeouts(first_event=30, idle=30, total=60))
        started = time.monotonic()
        leases.attach(turn, anchor=time.monotonic())
        events: list[Any] = []
        while (event := await turn.events.get()) is not None:
            events.append(event)
        return events, time.monotonic() - started

    try:
        events, elapsed = asyncio.run(scenario())
    finally:
        database.close()
    assert events[-1] == TurnFailed(ErrorCode.LEASE_EXPIRED)
    assert 0.25 <= elapsed < 1.0


def test_renewal_extends_but_an_old_signature_cannot(tmp_path: Path) -> None:
    database, turns = _lease_setup(tmp_path)

    async def scenario() -> None:
        leases = LeaseManager(turns, lambda _: True, lease=20.0, tick=0.05)
        cid = (await database.run(lambda db: repository.create_conversation(db, None))).id
        stall = FakeAdapter(scripts=(FakeScript(deltas=(), failure=FakeFailure.STALL),))
        turn = await turns.start(cid, "d", "x", stall, Timeouts(first_event=30, idle=30, total=60))
        now = time.monotonic()
        assert leases.attach(turn, anchor=now - 8.0) == pytest.approx(12.0, abs=0.1)  # 8 s old epoch
        assert leases.renew(turn.id, anchor=time.monotonic()) == pytest.approx(20.0, abs=0.1)
        # A renewal signed long ago (old epoch) never extends, and never shortens, the lease.
        assert leases.renew(turn.id, anchor=now - 15.0) == pytest.approx(20.0, abs=0.1)
        turn.cancel()
        while await turn.events.get() is not None:
            pass
        assert leases.renew(turn.id, anchor=time.monotonic()) is None
        await leases.close()

    try:
        asyncio.run(scenario())
    finally:
        database.close()


def test_revocation_stops_a_streaming_turn_within_one_tick(tmp_path: Path) -> None:
    database, turns = _lease_setup(tmp_path)
    revoked = {"d": False}

    async def scenario() -> tuple[list[Any], float]:
        leases = LeaseManager(turns, lambda device: not revoked[device], lease=20.0, tick=0.05)
        cid = (await database.run(lambda db: repository.create_conversation(db, None))).id
        slow = FakeAdapter(scripts=(FakeScript(deltas=("a",) * 100, delay=0.05),))
        turn = await turns.start(cid, "d", "x", slow, Timeouts(first_event=30, idle=30, total=60))
        leases.attach(turn, anchor=time.monotonic())
        await asyncio.sleep(0.2)
        revoked["d"] = True
        at = time.monotonic()
        events: list[Any] = []
        while (event := await turn.events.get()) is not None:
            events.append(event)
        return events, time.monotonic() - at

    try:
        events, elapsed = asyncio.run(scenario())
    finally:
        database.close()
    assert events[-1] == TurnFailed(ErrorCode.UNAUTHORIZED)
    assert elapsed < 0.5


# --- KI-045: a renewal at or after the lease deadline fails closed (R-1B failing-first) -------------
#
# KI-045 (docs/KNOWN-ISSUES.md): ``LeaseManager.renew`` never compares ``clock()`` with ``expires_at``,
# so a renewal processed at/after the deadline but before the watcher's next check revives the lease,
# and a turn whose cancellation has already begun (``cancel_code`` set) can still be renewed.
# Owner-approved semantics (2026-12-17): a renewal at/after the deadline returns None and stops the turn
# with ``lease_expired`` in the same synchronous step (an existing cancel reason is preserved); a
# renewal of a turn whose cancellation has begun returns None. Bounds (lease, tick, renew interval) are
# unchanged.
#
# Determinism: a fake monotonic clock is injected into the LeaseManager. With ``tick=3600`` the watcher
# sleeps ``min(tick, expires_at - clock())`` = the whole 20 s lease in real time, so it cannot run during
# a test and the renewal is the first code that sees the deadline. Tests that need the watcher use a
# 10 ms tick. Every wait is bounded; a timeout becomes an AssertionError naming the behaviour.
# Labels: GUARD = passes on 8c319f2 (must keep passing); REGRESSION = fails on 8c319f2.

KI045_LEASE = 20.0
KI045_BOUND = 2.0  # seconds, upper bound for every wait
KI045_TIMEOUTS = Timeouts(first_event=600, idle=600, total=600)
KI045_STALL = FakeScript(deltas=(), failure=FakeFailure.STALL)


class _FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@dataclass
class _Ki045:
    database: AsyncDatabase
    turns: TurnManager
    leases: LeaseManager
    clock: _FakeClock

    async def start(
        self, script: FakeScript = KI045_STALL, running: bool = True
    ) -> tuple[ActiveTurn, str, float]:
        """Starts a turn and attaches its lease like the route does; returns (turn, conversation, deadline).
        ``running``: wait (bounded) until the turn task has taken its first step (``TurnStarted``)."""
        cid = (await self.database.run(lambda db: repository.create_conversation(db, None))).id
        turn = await self.turns.start(cid, "d", "x", FakeAdapter(scripts=(script,)), KI045_TIMEOUTS)
        remaining = self.leases.attach(turn, anchor=self.clock())
        assert remaining == KI045_LEASE
        if running:
            first = await asyncio.wait_for(turn.events.get(), KI045_BOUND)
            assert isinstance(first, TurnStarted) and turn.started
        return turn, cid, self.clock() + KI045_LEASE

    async def assistant_rows(self, cid: str) -> list[repository.MessageRow]:
        found = await self.database.run(lambda db: repository.get_conversation(db, cid))
        assert found is not None
        return [m for m in found[1] if m.role == "assistant"]


def _ki045(
    tmp_path: Path,
    body: Callable[[_Ki045], Awaitable[None]],
    tick: float = 3600.0,
    device_valid: Callable[[str], bool] = lambda _: True,
) -> None:
    database, turns = _lease_setup(tmp_path)
    clock = _FakeClock()

    async def main() -> None:
        leases = LeaseManager(turns, device_valid, clock=clock, lease=KI045_LEASE, tick=tick)
        try:
            await body(_Ki045(database, turns, leases, clock))
        finally:
            await turns.cancel_all_and_wait()
            await leases.close()

    try:
        asyncio.run(main())
    finally:
        database.close()


async def _drain(turn: ActiveTurn, bound: float = KI045_BOUND) -> list[Any] | None:
    """The turn's remaining events up to its end-of-stream marker, or None if it did not end in time."""
    events: list[Any] = []

    async def read() -> None:
        while (event := await turn.events.get()) is not None:
            events.append(event)

    try:
        await asyncio.wait_for(read(), bound)
    except TimeoutError:
        return None
    return events


async def _eventually(condition: Callable[[], bool], bound: float = KI045_BOUND) -> bool:
    deadline = time.monotonic() + bound
    while not condition():
        if time.monotonic() >= deadline:
            return False
        await asyncio.sleep(0.005)
    return True


def _block_the_event_loop(seconds: float) -> None:
    """Simulates event-loop lag: the watcher's timer falls due but its callback cannot run yet."""
    time.sleep(seconds)


def test_ki045_renewal_just_before_the_deadline_extends_the_lease(tmp_path: Path) -> None:
    """KI-045 case 1, GUARD: a renewal 1 ms before the deadline is a normal renewal (fresh epoch)."""

    async def body(k: _Ki045) -> None:
        turn, _, deadline = await k.start()
        k.clock.now = deadline - 0.001
        assert k.leases.renew(turn.id, anchor=k.clock.now) == pytest.approx(KI045_LEASE)
        assert turn.cancel_code is None and not turn.done
        assert k.leases.remaining(turn.id) == pytest.approx(KI045_LEASE)

    _ki045(tmp_path, body)


def test_ki045_renewal_exactly_at_the_deadline_fails_closed(tmp_path: Path) -> None:
    """KI-045 case 2, REGRESSION: ``clock() == expires_at`` is expired (the watcher's own predicate is
    ``now >= expires_at``); the renewal must refuse and stop the turn with ``lease_expired`` at once."""

    async def body(k: _Ki045) -> None:
        turn, _, deadline = await k.start()
        k.clock.now = deadline
        remaining = k.leases.renew(turn.id, anchor=k.clock.now)
        assert remaining is None, f"KI-045: a renewal at the deadline was accepted ({remaining} s granted)"
        assert turn.cancel_code == ErrorCode.LEASE_EXPIRED  # same synchronous step
        assert await _drain(turn) == [TurnFailed(ErrorCode.LEASE_EXPIRED)]

    _ki045(tmp_path, body)


def test_ki045_renewal_after_the_deadline_before_the_watcher_runs_fails_closed(tmp_path: Path) -> None:
    """KI-045 case 3, REGRESSION: 1 s past the deadline, the watcher has not checked yet (it sleeps the
    whole lease in real time); the renewal must not revive the lease."""

    async def body(k: _Ki045) -> None:
        turn, _, deadline = await k.start()
        k.clock.now = deadline + 1.0
        assert turn.cancel_code is None  # precondition: the watcher has not acted
        remaining = k.leases.renew(turn.id, anchor=k.clock.now)
        assert remaining is None, f"KI-045: an expired lease was renewed ({remaining} s granted)"
        assert turn.cancel_code == ErrorCode.LEASE_EXPIRED
        assert await _drain(turn) == [TurnFailed(ErrorCode.LEASE_EXPIRED)]

    _ki045(tmp_path, body)


def test_ki045_renewal_while_the_watcher_is_delayed_fails_closed(tmp_path: Path) -> None:
    """KI-045 case 4, REGRESSION: the watcher (10 ms tick) is running, but the event loop lags: its timer
    is due and it has not run when a renewal arrives 5 s (the measured worst-case lag) past the deadline."""

    async def body(k: _Ki045) -> None:
        turn, _, deadline = await k.start()
        await asyncio.sleep(0.03)  # the watcher has looped a few times
        k.clock.now = deadline + 5.0
        _block_the_event_loop(0.05)  # its 10 ms sleep is over; its callback has not run
        assert turn.cancel_code is None  # precondition: the watcher has not acted
        remaining = k.leases.renew(turn.id, anchor=k.clock.now)
        assert remaining is None, f"KI-045: a renewal during loop lag revived the lease ({remaining} s)"
        assert await _drain(turn) == [TurnFailed(ErrorCode.LEASE_EXPIRED)]

    _ki045(tmp_path, body, tick=0.01)


@pytest.mark.parametrize("running", [True, False], ids=["task-running", "task-not-started"])
def test_ki045_no_renewal_once_cancellation_has_begun(tmp_path: Path, running: bool) -> None:
    """KI-045 case 5, REGRESSION: the turn is being cancelled (``cancel_code`` set, task not finished);
    even with a live lease the renewal must be refused, and the reason stays ``cancelled``."""

    async def body(k: _Ki045) -> None:
        turn, _, deadline = await k.start(running=running)
        assert turn.cancel(ErrorCode.CANCELLED)
        assert turn.cancel_code == ErrorCode.CANCELLED and turn.task is not None and not turn.task.done()
        k.clock.now = deadline - 10.0
        remaining = k.leases.renew(turn.id, anchor=k.clock.now)
        assert remaining is None, f"KI-045: a turn being cancelled was renewed ({remaining} s granted)"
        events = await _drain(turn)
        assert events is not None and events[-1] == TurnFailed(ErrorCode.CANCELLED)

    _ki045(tmp_path, body)


def test_ki045_renewal_after_the_turn_terminated_is_refused(tmp_path: Path) -> None:
    """KI-045 case 6, GUARD: once the turn has ended (its lease entry still exists while the watcher
    sleeps), renewals before or after the deadline are refused and change nothing."""

    async def body(k: _Ki045) -> None:
        turn, _, deadline = await k.start()
        turn.cancel(ErrorCode.CANCELLED)
        assert await _drain(turn) == [TurnFailed(ErrorCode.CANCELLED)]
        assert turn.done and k.leases.remaining(turn.id) is not None
        k.clock.now = deadline - 1.0
        assert k.leases.renew(turn.id, anchor=k.clock.now) is None
        k.clock.now = deadline + 1.0
        assert k.leases.renew(turn.id, anchor=k.clock.now) is None
        assert turn.cancel_code == ErrorCode.CANCELLED and turn.events.empty()

    _ki045(tmp_path, body)


@pytest.mark.parametrize("offset", [-10.0, 0.0], ids=["lease-live", "at-deadline"])
def test_ki045_no_renewal_once_revocation_has_begun(tmp_path: Path, offset: float) -> None:
    """KI-045 case 7, REGRESSION: revocation has begun (``cancel_device`` with ``unauthorized``; task not
    finished); a renewal must be refused and must not turn ``unauthorized`` into ``lease_expired``."""
    revoked = {"d": False}

    async def body(k: _Ki045) -> None:
        turn, _, deadline = await k.start()
        revoked["d"] = True
        assert k.turns.cancel_device("d", ErrorCode.UNAUTHORIZED) == 1
        assert turn.task is not None and not turn.task.done()
        k.clock.now = deadline + offset
        remaining = k.leases.renew(turn.id, anchor=k.clock.now)
        assert remaining is None, f"KI-045: a turn being revoked was renewed ({remaining} s granted)"
        assert turn.cancel_code == ErrorCode.UNAUTHORIZED
        assert await _drain(turn) == [TurnFailed(ErrorCode.UNAUTHORIZED)]

    _ki045(tmp_path, body, device_valid=lambda device: not revoked[device])


def test_ki045_a_late_renewal_does_not_resurrect_a_streaming_turn(tmp_path: Path) -> None:
    """KI-045 case 8, REGRESSION: a reply is flowing and the watcher (10 ms tick) is live. A renewal
    processed at the deadline, before the watcher's next check, must not let the turn keep streaming:
    it ends ``lease_expired`` and no delta is produced after the renewal."""

    async def body(k: _Ki045) -> None:
        flowing = FakeScript(deltas=("a",) * 10_000, delay=0.005)
        turn, _, deadline = await k.start(script=flowing)
        assert isinstance(await asyncio.wait_for(turn.events.get(), KI045_BOUND), Delta)
        k.clock.now = deadline
        k.leases.renew(turn.id, anchor=k.clock.now)  # no await between the deadline and the renewal
        already_queued = turn.events.qsize()
        events = await _drain(turn, bound=1.0)
        assert events is not None, "KI-045: the turn kept streaming after a late renewal (lease resurrected)"
        assert events[-1] == TurnFailed(ErrorCode.LEASE_EXPIRED)
        assert not any(isinstance(e, Delta) for e in events[already_queued:])

    _ki045(tmp_path, body, tick=0.01)


@pytest.mark.parametrize("code", [ErrorCode.CANCELLED, ErrorCode.UNAUTHORIZED])
def test_ki045_a_late_renewal_keeps_an_earlier_cancel_reason(tmp_path: Path, code: ErrorCode) -> None:
    """KI-045 case 9a, GUARD: a turn already stopping as ``cancelled``/``unauthorized`` keeps that reason
    when a renewal arrives after the deadline; it never becomes ``lease_expired``."""

    async def body(k: _Ki045) -> None:
        turn, _, deadline = await k.start()
        turn.cancel(code)
        k.clock.now = deadline + 1.0
        k.leases.renew(turn.id, anchor=k.clock.now)
        assert turn.cancel_code == code
        assert await _drain(turn) == [TurnFailed(code)]

    _ki045(tmp_path, body)


@pytest.mark.parametrize("detector", ["watcher", "renewal"])
def test_ki045_lease_expired_is_not_overwritten_by_a_later_cancel(tmp_path: Path, detector: str) -> None:
    """KI-045 case 9b: once the lease has expired, a later cancel (cancel route, client disconnect) must
    not turn ``lease_expired`` into ``cancelled``. ``watcher``: GUARD. ``renewal`` (the expiry is first
    seen by a renewal at the deadline): REGRESSION."""

    async def body(k: _Ki045) -> None:
        turn, _, deadline = await k.start()
        k.clock.now = deadline
        if detector == "renewal":
            k.leases.renew(turn.id, anchor=k.clock.now)
        else:
            assert await _eventually(lambda: turn.cancel_code is not None), "the watcher did not act"
        turn.cancel(ErrorCode.CANCELLED)
        events = await _drain(turn)
        assert events == [TurnFailed(ErrorCode.LEASE_EXPIRED)], f"KI-045: terminal events were {events}"

    _ki045(tmp_path, body, tick=0.01 if detector == "watcher" else 3600.0)


@pytest.mark.parametrize("detector", ["watcher", "renewal"])
def test_ki045_lease_expired_terminal_records(tmp_path: Path, detector: str) -> None:
    """KI-045 case 10: a lease-expired turn ends with exactly one terminal event,
    ``TurnFailed(lease_expired)``, outcome ``cancelled`` and one persisted assistant row with status
    ``cancelled`` and error code ``lease_expired`` — also when the expiry is detected by a renewal (two
    late renewals in a row must not produce a second terminal effect). ``watcher``: GUARD.
    ``renewal``: REGRESSION."""

    async def body(k: _Ki045) -> None:
        turn, cid, deadline = await k.start()
        k.clock.now = deadline
        if detector == "renewal":
            first = k.leases.renew(turn.id, anchor=k.clock.now)
            second = k.leases.renew(turn.id, anchor=k.clock.now)
            assert (first, second) == (None, None), f"KI-045: late renewals granted {first}, {second}"
        events = await _drain(turn)
        assert events is not None, "KI-045: the lease-expired turn did not end"
        terminals = [e for e in events if isinstance(e, (TurnCompleted, TurnFailed))]
        assert terminals == [TurnFailed(ErrorCode.LEASE_EXPIRED)] and events[-1] == terminals[0]
        assert turn.outcome == "cancelled"
        rows = await k.assistant_rows(cid)
        assert [(r.turn_id, r.status, r.error_code) for r in rows] == [
            (turn.id, "cancelled", "lease_expired")
        ]
        assert k.leases.renew(turn.id, anchor=k.clock.now) is None and turn.events.empty()

    _ki045(tmp_path, body, tick=0.01 if detector == "watcher" else 3600.0)
