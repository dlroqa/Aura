"""ADR-0007 backend authentication: unauthorized access, credential leakage and endpoint validation."""

from __future__ import annotations

import json
import logging
import stat
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aura_server import tokens as tokens_cli
from aura_server.app import create_app
from aura_server.auth import RedactQueryFilter, TokenStore, digest, install_log_redaction
from aura_server.config import Settings


@pytest.fixture
def store(tmp_path: Path) -> TokenStore:
    return TokenStore(tmp_path / "data" / "tokens.json")


def client_for(store: TokenStore, **kwargs: object) -> TestClient:
    return TestClient(create_app(Settings(tokens_file=store.path, **kwargs)))  # type: ignore[arg-type]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# --- unauthorized access -------------------------------------------------------------------------


def test_health_stays_public(store: TokenStore) -> None:
    assert client_for(store).get("/api/health").status_code == 200


def test_protected_route_requires_a_token(store: TokenStore) -> None:
    store.issue("phone")
    r = client_for(store).get("/api/session")
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "header",
    ["", "Bearer", "Bearer ", "Basic dXNlcjpwYXNz", "Token abc", "bearer-abc"],
)
def test_malformed_authorization_is_rejected(store: TokenStore, header: str) -> None:
    store.issue("phone")
    r = client_for(store).get("/api/session", headers={"Authorization": header})
    assert r.status_code == 401


def test_wrong_token_is_rejected(store: TokenStore) -> None:
    _, token = store.issue("phone")
    r = client_for(store).get("/api/session", headers=bearer(token[:-1] + ("A" if token[-1] != "A" else "B")))
    assert r.status_code == 401


def test_fails_closed_without_tokens_file() -> None:
    c = TestClient(create_app(Settings(tokens_file=None)))
    assert c.get("/api/session", headers=bearer("anything")).status_code == 401
    assert c.get("/api/health").status_code == 200


def test_fails_closed_with_empty_store(store: TokenStore) -> None:
    assert client_for(store).get("/api/session", headers=bearer("anything")).status_code == 401


def test_unknown_api_paths_do_not_reveal_routes(store: TokenStore) -> None:
    store.issue("phone")
    c = client_for(store)
    assert c.get("/api/does-not-exist").status_code == 401
    assert c.get("/api").status_code == 401


def test_percent_encoded_path_is_still_protected(store: TokenStore) -> None:
    store.issue("phone")
    assert client_for(store).get("/%61pi/session").status_code == 401


def test_static_web_client_does_not_need_a_token(store: TokenStore, tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<!doctype html><title>Aura</title>")
    c = client_for(store, web_dist=tmp_path)
    assert c.get("/").status_code == 200


# --- valid tokens and revocation ----------------------------------------------------------------


def test_valid_token_identifies_the_device(store: TokenStore) -> None:
    device, token = store.issue("Owner iPhone")
    store.issue("Other device")
    r = client_for(store).get("/api/session", headers=bearer(token))
    assert r.status_code == 200
    assert r.json() == {
        "device_id": device.id,
        "device_name": "Owner iPhone",
        # M1A (ADR-0014): client class and enrollment state; a gate token is an unenrolled ios token.
        "client": "ios",
        "enrolled": False,
        "unlock_key_id": None,
    }


def test_revocation_takes_effect_without_restart(store: TokenStore) -> None:
    device, token = store.issue("phone")
    c = client_for(store)
    assert c.get("/api/session", headers=bearer(token)).status_code == 200
    assert store.revoke(device.id)
    assert c.get("/api/session", headers=bearer(token)).status_code == 401


def test_revoking_unknown_id_changes_nothing(store: TokenStore) -> None:
    _, token = store.issue("phone")
    assert not store.revoke("nope")
    assert client_for(store).get("/api/session", headers=bearer(token)).status_code == 200


# --- credential leakage ---------------------------------------------------------------------------


def test_tokens_file_holds_only_digests_and_is_private(store: TokenStore) -> None:
    _, token = store.issue("phone")
    assert store.path is not None
    text = store.path.read_text()
    assert token not in text
    assert digest(token) in text
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    assert set(json.loads(text)["devices"][0]) == {"id", "name", "sha256", "created"}


def test_tokens_are_high_entropy_and_unique(store: TokenStore) -> None:
    issued = {store.issue(f"d{i}")[1] for i in range(20)}
    assert len(issued) == 20
    assert all(len(t) >= 43 for t in issued)  # 32 random bytes, base64url


def test_query_string_credentials_are_rejected(store: TokenStore) -> None:
    _, token = store.issue("phone")
    c = client_for(store)
    assert c.get(f"/api/session?token={token}").status_code == 401
    assert c.get(f"/api/session?access_token={token}", headers=bearer(token)).status_code == 401


def test_rejections_never_log_or_echo_the_token(store: TokenStore, caplog: pytest.LogCaptureFixture) -> None:
    _, token = store.issue("phone")
    wrong = "x" * 43
    c = client_for(store)
    with caplog.at_level(logging.DEBUG):
        responses = [
            c.get("/api/session", headers=bearer(wrong)),
            c.get(f"/api/session?token={token}"),
            c.get("/api/session", headers=bearer(token)),
        ]
    for r in responses:
        assert token not in r.text and wrong not in r.text
    # Server-side loggers only: the "httpx2" records come from the test's own HTTP client, which logs
    # the URL it requested. The server's access log is covered by the redaction test below.
    server_logs = "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))
    assert token not in server_logs and wrong not in server_logs
    assert "rejected invalid bearer token" in server_logs


def test_access_log_redacts_query_strings() -> None:
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("10.0.0.2:5000", "GET", "/api/session?token=SECRETVALUE", "1.1", 401),
        None,
    )
    assert RedactQueryFilter().filter(record)
    assert "SECRETVALUE" not in record.getMessage()
    assert "/api/session?[redacted]" in record.getMessage()


def test_server_entry_point_installs_access_log_redaction() -> None:
    logger = logging.getLogger("uvicorn.access")
    before = list(logger.filters)
    try:
        install_log_redaction()
        assert any(isinstance(f, RedactQueryFilter) for f in logger.filters)
    finally:
        logger.filters[:] = before


def test_cors_headers_on_401_for_allowed_origin_only(store: TokenStore) -> None:
    c = client_for(store)
    ok = c.get("/api/session", headers={"Origin": "capacitor://localhost"})
    assert ok.status_code == 401
    assert ok.headers["access-control-allow-origin"] == "capacitor://localhost"
    bad = c.get("/api/session", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers


def test_cors_preflight_allows_authorization_header(store: TokenStore) -> None:
    r = client_for(store).options(
        "/api/session",
        headers={
            "Origin": "capacitor://localhost",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert r.status_code == 200
    assert "authorization" in r.headers["access-control-allow-headers"].lower()


# --- administration CLI ---------------------------------------------------------------------------


def test_cli_issue_list_revoke(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "tokens.json"
    monkeypatch.setenv("AURA_TOKENS_FILE", str(path))
    assert tokens_cli.main(["issue", "Owner iPhone"]) == 0
    out = capsys.readouterr().out
    token = out.strip().splitlines()[-1]
    device_id = out.split("Device id: ")[1].split()[0]
    assert client_for(TokenStore(path)).get("/api/session", headers=bearer(token)).status_code == 200

    assert tokens_cli.main(["list"]) == 0
    listing = capsys.readouterr().out
    assert device_id in listing and "Owner iPhone" in listing and token not in listing

    assert tokens_cli.main(["revoke", device_id]) == 0
    assert tokens_cli.main(["revoke", device_id]) == 1
    assert client_for(TokenStore(path)).get("/api/session", headers=bearer(token)).status_code == 401


def test_cli_requires_tokens_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AURA_TOKENS_FILE", raising=False)
    assert tokens_cli.main(["list"]) == 2


def test_real_server_access_log_never_contains_query_credentials(tmp_path: Path) -> None:
    """End to end: run `python -m aura_server` (uvicorn configures its own logging) and inspect its output."""
    import http.client
    import os
    import socket
    import subprocess
    import sys
    import time

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    def get(path: str) -> int:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            resp.read()
            return resp.status
        finally:
            conn.close()

    env = {**os.environ, "AURA_PORT": str(port), "AURA_TOKENS_FILE": str(tmp_path / "t.json")}
    proc = subprocess.Popen(
        [sys.executable, "-m", "aura_server"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        deadline = time.monotonic() + 15
        while True:
            try:
                assert get("/api/health") == 200
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.1)
        assert get("/api/session?token=SECRETVALUE123") == 401
    finally:
        proc.terminate()
        output, _ = proc.communicate(timeout=10)
    assert "/api/session?[redacted]" in output
    assert "SECRETVALUE123" not in output
