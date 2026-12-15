"""Gate items G-7 (lock-screen access policy, ADR-0010) and G-8 (unauthorised/revoked devices).

Routes are enumerated from the real application, so a newly added /api route is covered here
without editing this file; adding a PUBLIC route deliberately requires changing EXPECTED_PUBLIC.
"""

from __future__ import annotations

from pathlib import Path

import aura_test_support as support
import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient

from aura_server.access import ACCESS_CONTEXT_HEADER, AccessClass, api_route, check_routes, route_table
from aura_server.app import create_app
from aura_server.auth import TokenStore
from aura_server.config import Settings

#: The intentional public allow-list. /api/health returns only service name, version, API version
#: and feature flags (asserted in test_health_response_has_no_sensitive_fields).
EXPECTED_PUBLIC = {"/api/health"}


@pytest.fixture
def store(tmp_path: Path) -> TokenStore:
    return TokenStore(tmp_path / "tokens.json")


def make_app(store: TokenStore) -> FastAPI:
    return create_app(Settings(tokens_file=store.path, public_origins=(support.ORIGIN,)))


def bearer(token: str, context: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if context is not None:
        headers[ACCESS_CONTEXT_HEADER] = context
    return headers


def api_table(app: FastAPI) -> dict[str, AccessClass]:
    return check_routes(app.router.routes)


# --- route classification -------------------------------------------------------------------------


def test_every_api_route_is_classified_and_public_is_the_explicit_allow_list(store: TokenStore) -> None:
    table = api_table(make_app(store))
    assert table, "no /api routes found"
    assert {p for p, a in table.items() if a is AccessClass.PUBLIC} == EXPECTED_PUBLIC
    assert table["/api/session"] is AccessClass.GENERAL


def test_unclassified_api_route_fails_start_up() -> None:
    app = FastAPI()

    @app.get("/api/forgot-to-classify")
    def _x() -> dict[str, str]:
        return {}

    with pytest.raises(RuntimeError, match="forgot-to-classify"):
        check_routes(app.router.routes)


def test_api_route_rejects_paths_outside_api() -> None:
    with pytest.raises(ValueError):
        api_route(FastAPI(), "/health", AccessClass.PUBLIC)


def test_health_response_has_no_sensitive_fields(store: TokenStore) -> None:
    body = TestClient(make_app(store)).get("/api/health").json()
    assert set(body) == {"status", "service", "version", "api_version", "features"}


# --- G-8: missing, invalid and revoked credentials on every protected route ----------------------


def protected_paths(app: FastAPI) -> list[str]:
    return sorted(p for p, a in api_table(app).items() if a is not AccessClass.PUBLIC)


def test_public_routes_need_no_credential(store: TokenStore) -> None:
    app = make_app(store)
    c = TestClient(app)
    for path in EXPECTED_PUBLIC:
        assert c.get(path).status_code == 200


@pytest.mark.parametrize("case", ["missing", "malformed", "invalid", "revoked"])
def test_every_protected_route_rejects_bad_credentials(store: TokenStore, case: str) -> None:
    device, token = store.issue("phone")
    app = make_app(store)
    c = TestClient(app)
    paths = protected_paths(app)
    assert paths, "expected at least one protected route"
    if case == "revoked":
        assert store.revoke(device.id)
    headers = {
        "missing": {},
        "malformed": {"Authorization": f"Token {token}"},
        "invalid": bearer("x" * 43, "unlocked"),
        "revoked": bearer(token, "unlocked"),
    }[case]
    for path in paths:
        r = c.get(path, headers=headers)
        assert r.status_code == 401, (path, case)
        assert r.headers["www-authenticate"] == "Bearer"
        assert token not in r.text


def test_valid_credential_reaches_every_general_route(store: TokenStore) -> None:
    # Each route with its own method (M1A added the general POST /api/device/keys). GET routes answer
    # 200; a route that needs a body answers a validation error, never an authentication refusal.
    _, token = store.issue("phone")
    app = make_app(store)
    c = TestClient(app)
    for key, access in route_table(app.router.routes).items():
        if access is AccessClass.GENERAL:
            method, path = key.split(" ", 1)
            status = c.request(method, path, headers=bearer(token)).status_code
            if method == "GET":
                assert status == 200, key
            else:
                assert status not in (401, 403), key


# --- G-7: sensitive / admin routes need an unlocked device ----------------------------------------


@pytest.fixture
def policy_app(store: TokenStore) -> tuple[TestClient, str]:
    _, token = store.issue("phone")
    app = make_app(store)

    @api_route(app, "/api/test/memory/{item}", AccessClass.SENSITIVE)
    def _memory(item: str) -> dict[str, str]:
        return {"item": item}

    @api_route(app, "/api/test/admin", AccessClass.ADMIN, presence_op="test_admin")
    def _admin() -> dict[str, str]:
        return {"ok": "admin"}

    @api_route(app, "/api/test/general", AccessClass.GENERAL)
    def _general() -> dict[str, str]:
        return {"ok": "general"}

    check_routes(app.router.routes)
    return TestClient(app), token


@pytest.mark.parametrize("path", ["/api/test/memory/42", "/api/test/admin"])
@pytest.mark.parametrize("context", [None, "locked", "unknown", "", "UNLOCKED", "unlocked ", "yes"])
def test_sensitive_and_admin_denied_unless_unlocked(
    policy_app: tuple[TestClient, str], path: str, context: str | None
) -> None:
    c, token = policy_app
    r = c.get(path, headers=bearer(token, context))
    assert r.status_code == 403
    assert "item" not in r.text and "admin" not in r.json().get("ok", "")


@pytest.mark.parametrize("path", ["/api/test/memory/42", "/api/test/admin"])
def test_sensitive_and_admin_need_more_than_token_and_unlocked_header(
    policy_app: tuple[TestClient, str], path: str
) -> None:
    # Gate G-7 originally allowed these with token + `unlocked` header. ADR-0014 rev. 2 (accepted
    # 2026-12-15) replaces the client-asserted header with device-bound proofs (M1 acceptance A-12):
    # the same request is now refused, and is allowed only with a valid proof (next test).
    c, token = policy_app
    r = c.get(path, headers=bearer(token, "unlocked"))
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "enrollment_required"


def test_sensitive_and_admin_allowed_when_unlocked_with_valid_proofs(
    store: TokenStore, tmp_path: Path
) -> None:
    device, token = store.issue("phone")
    app = make_app(store)

    @api_route(app, "/api/test/memory/{item}", AccessClass.SENSITIVE)
    def _memory(item: str) -> dict[str, str]:
        return {"item": item}

    @api_route(app, "/api/test/admin", AccessClass.ADMIN, presence_op="test_admin")
    def _admin() -> dict[str, str]:
        return {"ok": "admin"}

    software = support.SoftwareDevice()
    support.enroll_directly(app.state.device_auth, device.id, software)
    client = support.ProofClient(TestClient(app), token, device.id, software)
    assert client.request("GET", "/api/test/memory/42").json() == {"item": "42"}
    challenge = app.state.proof_verifier.challenges.issue(device.id, "test_admin")
    r = client.request("GET", "/api/test/admin", presence=True, challenge=challenge)
    assert r.status_code == 200 and r.json() == {"ok": "admin"}


@pytest.mark.parametrize("context", [None, "locked", "unknown", "unlocked"])
def test_general_allowed_in_every_context(policy_app: tuple[TestClient, str], context: str | None) -> None:
    c, token = policy_app
    assert c.get("/api/test/general", headers=bearer(token, context)).status_code == 200


def test_authentication_is_checked_before_the_lock_policy(policy_app: tuple[TestClient, str]) -> None:
    c, _ = policy_app
    assert c.get("/api/test/memory/1", headers=bearer("x" * 43, "unlocked")).status_code == 401
    assert c.get("/api/test/memory/1", headers={ACCESS_CONTEXT_HEADER: "unlocked"}).status_code == 401


def test_cors_preflight_allows_the_access_context_header(store: TokenStore) -> None:
    r = TestClient(make_app(store)).options(
        "/api/session",
        headers={
            "Origin": "capacitor://localhost",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization, aura-access-context",
        },
    )
    assert r.status_code == 200
    assert "aura-access-context" in r.headers["access-control-allow-headers"].lower()


# --- future transports: WebSocket scopes cannot bypass authentication -----------------------------


@pytest.mark.parametrize("path", ["/api/session", "/api/health", "/api/anything"])
def test_websocket_connections_to_the_api_are_refused(store: TokenStore, path: str) -> None:
    from starlette.websockets import WebSocketDisconnect

    _, token = store.issue("phone")
    app = make_app(store)

    @app.websocket("/api/anything")
    async def _ws(ws: WebSocket) -> None:  # accepts if the middleware lets it through
        await ws.accept()
        await ws.send_text("open")

    c = TestClient(app)
    with (
        pytest.raises(WebSocketDisconnect) as exc,
        c.websocket_connect(path, headers=bearer(token, "unlocked")),
    ):
        pass
    assert exc.value.code == 1008


def test_unclassified_websocket_route_fails_start_up() -> None:
    app = FastAPI()

    @app.websocket("/api/stream")
    async def _ws(ws: object) -> None:
        return None

    with pytest.raises(RuntimeError, match="/api/stream"):
        check_routes(app.router.routes)
