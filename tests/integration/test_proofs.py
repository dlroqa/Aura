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
from aura_server.harness.turns import TurnFailed, TurnManager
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
