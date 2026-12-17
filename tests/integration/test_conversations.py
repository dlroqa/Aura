"""Conversation routes and SSE streaming (ADR-0012, ADR-0013 §4, ADR-0014 §4–§6).
M1 acceptance A-1, A-2, A-3 (server), A-4 (server), A-5, A-11 (server, through HTTP), A-13, A-14.

Real SQLite, the deterministic fake provider, software P-256 proof keys; synthetic text only. Streams
are driven through the raw ASGI interface (``RawClient``) so cancellation, disconnects, leases and
heartbeats are exercised as they happen.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import aura_test_support as support
import pytest
from fastapi import FastAPI

from aura_server import conversation_api
from aura_server.access import AccessClass, route_table
from aura_server.app import create_app
from aura_server.auth import TokenStore
from aura_server.config import Settings
from aura_server.harness import repository
from aura_server.harness import turns as turns_module
from aura_server.harness.turns import Limits
from aura_server.inference import Capabilities, Event, InferenceRequest, TextDelta, ToolCallRequested
from aura_server.inference.fake import FakeAdapter, FakeScript, named_script
from aura_server.inference.providers import ProviderProfile

CANARY_KEY = "sk-aura-conversation-canary-5c1e0b7a"
CANARY_TEXT = "AURA-SYNTHETIC-CONVERSATION-CANARY-77aa"


@dataclass
class Env:
    app: FastAPI
    client: support.RawClient
    store: TokenStore
    db_path: Path


def write_providers(tmp_path: Path, script: str) -> Path:
    key = tmp_path / "provider.key"
    key.write_text(CANARY_KEY)
    os.chmod(key, 0o600)
    path = tmp_path / "providers.toml"
    path.write_text(
        f'default = "synthetic"\n[[profiles]]\nid = "synthetic"\ndisplay_name = "Synthetic"\nkind = "fake"\n'
        f'fake_script = "{script}"\nkey_file = "{key}"\n'
    )
    return path


@asynccontextmanager
async def environment(
    tmp_path: Path, script: str = "default", heartbeat: float = 15.0, **kwargs: Any
) -> AsyncIterator[Env]:
    store = TokenStore(tmp_path / "data" / "tokens.json")
    device, token = store.issue("phone")
    db_path = tmp_path / "data" / "aura.db"
    settings = Settings(
        tokens_file=store.path,
        database_file=db_path,
        providers_file=write_providers(tmp_path, script),
        public_origins=(support.ORIGIN,),
    )
    app = create_app(settings, heartbeat_seconds=heartbeat, **kwargs)
    software = support.SoftwareDevice()
    support.enroll_directly(app.state.device_auth, device.id, software)
    try:
        yield Env(app, support.RawClient(app, token, device.id, software), store, db_path)
    finally:
        await app.state.turns.cancel_all_and_wait()
        await app.state.leases.close()
        app.state.database.close()


def run(tmp_path: Path, scenario: Callable[[Env], Awaitable[Any]], **kwargs: Any) -> Any:
    async def main() -> Any:
        async with environment(tmp_path, **kwargs) as env:
            return await scenario(env)

    return asyncio.run(main())


async def new_conversation(env: Env) -> str:
    r = await env.client.request("POST", "/api/conversations", {})
    assert r.status == 201
    return str((await r.json())["id"])


async def collect(response: support.RawResponse) -> list[tuple[str, Any]]:
    return [event async for event in response.events()]


def names(events: list[tuple[str, Any]]) -> list[str]:
    return [name for name, _ in events]


# --- A-1: classification of every route ----------------------------------------------------------

EXPECTED_ROUTES = {
    "GET /api/health": AccessClass.PUBLIC,
    "GET /api/session": AccessClass.GENERAL,
    "GET /api/providers": AccessClass.GENERAL,
    "POST /api/device/keys": AccessClass.GENERAL,
    "GET /api/auth/challenge": AccessClass.SENSITIVE,
    "POST /api/conversations": AccessClass.SENSITIVE,
    "GET /api/conversations": AccessClass.SENSITIVE,
    "DELETE /api/conversations": AccessClass.ADMIN,
    "GET /api/conversations/{conversation_id}": AccessClass.SENSITIVE,
    "DELETE /api/conversations/{conversation_id}": AccessClass.SENSITIVE,
    "POST /api/conversations/{conversation_id}/turns": AccessClass.SENSITIVE,
    "POST /api/conversations/{conversation_id}/turns/{turn_id}/lease": AccessClass.SENSITIVE,
    "POST /api/conversations/{conversation_id}/turns/{turn_id}/cancel": AccessClass.SENSITIVE,
    "POST /api/conversations/{conversation_id}/turns/{turn_id}/tool-results/{call_id}": AccessClass.SENSITIVE,
}


def test_route_table_matches_the_m1a_specification(tmp_path: Path) -> None:
    async def scenario(env: Env) -> dict[str, AccessClass]:
        return route_table(env.app.router.routes)

    assert run(tmp_path, scenario) == EXPECTED_ROUTES


@pytest.mark.parametrize("case", ["missing", "invalid", "revoked"])
def test_every_route_and_method_refuses_bad_tokens_with_401(tmp_path: Path, case: str) -> None:
    async def scenario(env: Env) -> None:
        if case == "revoked":
            assert env.store.revoke(env.client.device_id)
        token = {"missing": " ", "invalid": "x" * 43, "revoked": env.client.token}[case]
        for key, access in EXPECTED_ROUTES.items():
            if access is AccessClass.PUBLIC:
                continue
            method, path = key.split(" ", 1)
            concrete = (
                path.replace("{conversation_id}", "c").replace("{turn_id}", "t").replace("{call_id}", "k")
            )
            r = await env.client.request(method, concrete, {} if method != "GET" else None, token=token)
            assert r.status == 401, (key, case)
            assert CANARY_KEY not in (await r.body()).decode()

    run(tmp_path, scenario)


def test_health_reports_text_conversation_and_providers_hide_the_key(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[Any, Any]:
        health = await (await env.client.request("GET", "/api/health", sign=False)).json()
        listed = await (await env.client.request("GET", "/api/providers", sign=False)).json()
        return health, listed

    health, listed = run(tmp_path, scenario)
    assert health["features"] == {"text_conversation": True, "voice": False, "duplex": False, "memory": False}
    assert listed == {
        "providers": [
            {
                "id": "synthetic",
                "display_name": "Synthetic",
                "kind": "fake",
                "model": None,
                "configured": True,
                "available": True,
                "default": True,
            }
        ]
    }


# --- A-2: streaming --------------------------------------------------------------------------------


def test_turn_streams_deltas_then_exactly_one_terminal_event_and_persists(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[Any, list[tuple[str, Any]], Any]:
        cid = await new_conversation(env)
        r = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "synthetic hello"})
        headers = r.headers
        events = await collect(r)
        conversation = await (await env.client.request("GET", f"/api/conversations/{cid}")).json()
        return headers, events, conversation

    headers, events, conversation = run(tmp_path, scenario)
    assert headers["content-type"].startswith("text/event-stream")
    assert headers["cache-control"] == "no-store"
    assert names(events)[0] == "turn.started" and names(events)[-1] == "turn.completed"
    assert set(names(events)[1:-1]) == {"delta"}
    assert sum(n in ("turn.completed", "turn.failed") for n in names(events)) == 1
    started = events[0][1]
    assert set(started) == {"conversation_id", "turn_id", "lease_expires_in", "renew_interval"}
    assert 9.5 <= started["lease_expires_in"] <= 20.0
    text = "".join(data["text"] for name, data in events if name == "delta")
    assert [(m["role"], m["status"], m["content"]) for m in conversation["messages"]] == [
        ("user", "complete", "synthetic hello"),
        ("assistant", "complete", text),
    ]
    assert conversation["active_turn_id"] is None and conversation["title"] == "synthetic hello"


def test_only_the_turn_stream_asks_the_client_to_close_the_connection(tmp_path: Path) -> None:
    # KI-044: the turn stream's connection is not offered for reuse; ordinary JSON routes keep the default.
    async def scenario(env: Env) -> tuple[Any, Any, Any, Any]:
        cid = await new_conversation(env)
        r = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "synthetic hello"})
        stream_headers = r.headers
        events = await collect(r)
        listed = await env.client.request("GET", "/api/conversations")
        await listed.body()
        one = await env.client.request("GET", f"/api/conversations/{cid}")
        await one.body()
        return stream_headers, events, listed.headers, one.headers

    stream_headers, events, list_headers, one_headers = run(tmp_path, scenario)
    assert stream_headers.get("connection") == "close"
    assert names(events)[-1] == "turn.completed"
    assert "connection" not in list_headers
    assert "connection" not in one_headers


def test_history_survives_a_restart(tmp_path: Path) -> None:
    async def first(env: Env) -> str:
        cid = await new_conversation(env)
        await collect(
            await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "remember"})
        )
        return cid

    cid = run(tmp_path / "a", first)
    # A second app on the same files (a restart): history and enrollment are still there.
    store = TokenStore(tmp_path / "a" / "data" / "tokens.json")
    app = create_app(
        Settings(
            tokens_file=store.path,
            database_file=tmp_path / "a" / "data" / "aura.db",
            providers_file=tmp_path / "a" / "providers.toml",
            public_origins=(support.ORIGIN,),
        )
    )
    try:
        assert app.state.device_auth.keys(store.devices()[0].id) is not None
        rows = app.state.database.call(repository.list_conversations)
    finally:
        app.state.database.close()
    assert [r.id for r in rows] == [cid] and rows[0].message_count == 2


def test_cancel_route_stops_the_reply_and_persists_cancelled(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[list[tuple[str, Any]], Any]:
        cid = await new_conversation(env)
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        events: list[tuple[str, Any]] = []
        async for event in stream.events():
            events.append(event)
            if event[0] == "delta":
                turn_id = events[0][1]["turn_id"]
                r = await env.client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/cancel", {})
                assert r.status == 202
        conversation = await (await env.client.request("GET", f"/api/conversations/{cid}")).json()
        return events, conversation

    events, conversation = run(tmp_path, scenario, script="slow")
    assert events[-1] == (
        "turn.failed",
        {"error": {"code": "cancelled", "message": "The reply was cancelled.", "retryable": False}},
    )
    assistant = conversation["messages"][-1]
    assert assistant["status"] == "cancelled" and assistant["error_code"] == "cancelled"


def test_client_disconnect_cancels_the_turn(tmp_path: Path) -> None:
    async def scenario(env: Env) -> Any:
        cid = await new_conversation(env)
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        async for name, _ in stream.events():
            if name == "delta":
                break
        await stream.close()  # http.disconnect, as when the phone drops the connection
        for _ in range(100):
            if not env.app.state.turns.busy(cid):
                break
            await asyncio.sleep(0.02)
        return await (await env.client.request("GET", f"/api/conversations/{cid}")).json()

    conversation = run(tmp_path, scenario, script="slow")
    assert conversation["messages"][-1]["status"] == "cancelled"
    assert conversation["active_turn_id"] is None


def test_lease_expiry_stops_a_stalled_upstream_without_any_event(tmp_path: Path) -> None:
    async def scenario(env: Env) -> list[tuple[str, Any]]:
        env.app.state.leases.lease = 0.4
        env.app.state.leases.tick = 0.05
        cid = await new_conversation(env)
        return await collect(
            await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        )

    events = run(tmp_path, scenario, script="stall")
    assert names(events)[0] == "turn.started"
    assert events[-1][0] == "turn.failed" and events[-1][1]["error"]["code"] == "lease_expired"


def test_lease_expiry_ends_a_flowing_lease_probe_reply_with_lease_expired(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """M1-9 server side, scaled down: the probe reply is still flowing (one delta every 0.5 s for
    ≈ 120 s) when an unrenewed lease runs out; the turn ends with ``lease_expired`` — not completion,
    not ``cancelled`` — the partial text is stored with that code, and the log names the lease."""

    async def scenario(env: Env) -> tuple[list[tuple[str, Any]], dict[str, Any], float]:
        env.app.state.leases.lease = 1.2
        env.app.state.leases.tick = 0.05
        cid = await new_conversation(env)
        started = time.monotonic()
        events = await collect(
            await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        )
        elapsed = time.monotonic() - started
        conversation = await (await env.client.request("GET", f"/api/conversations/{cid}")).json()
        return events, conversation, elapsed

    with caplog.at_level(logging.INFO, logger="aura_server"):
        events, conversation, elapsed = run(tmp_path, scenario, script="lease_probe")
    assert names(events).count("delta") >= 1
    assert events[-1][0] == "turn.failed" and events[-1][1]["error"]["code"] == "lease_expired"
    assert elapsed < 10  # the 120 s reply was cut by the lease, not completed
    assistant = conversation["messages"][-1]
    assert assistant["status"] == "cancelled" and assistant["error_code"] == "lease_expired"
    assert assistant["content"].startswith("Synthetic probe sentence 1.")
    log = caplog.text
    assert "lease expired" in log and "ended: cancelled lease_expired" in log


def test_lease_renewal_keeps_the_turn_alive(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[list[float], str]:
        # Scaled-down timing. Epoch rotation/validity scale with the lease: a renewal's expiry is
        # anchored to the issue time of the epoch it signed (ADR-0014 rev. 2.1).
        env.app.state.leases.lease = 0.6
        env.app.state.leases.tick = 0.05
        env.app.state.proof_verifier.epochs.rotation = 0.1
        env.app.state.proof_verifier.epochs.validity = 0.2
        cid = await new_conversation(env)
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        remaining: list[float] = []
        events = stream.events()
        _, started = await anext(events)
        turn_id = started["turn_id"]
        for _ in range(4):  # 1.2 s in total: twice the lease
            await asyncio.sleep(0.3)
            r = await env.client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/lease", {})
            assert r.status == 200
            remaining.append((await r.json())["lease_expires_in"])
        assert env.app.state.turns.busy(cid)
        cancel = await env.client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/cancel", {})
        assert cancel.status == 202
        last = [e async for e in events][-1]
        return remaining, last[1]["error"]["code"]

    remaining, code = run(tmp_path, scenario, script="stall")
    assert all(r > 0 for r in remaining)
    assert code == "cancelled"


# --- KI-043: renewal of a recently ended turn (PROPOSED contract) ---------------------------------


async def renew(client: support.RawClient, cid: str, turn_id: str) -> tuple[int, str | None]:
    r = await client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/lease", {})
    body = await r.json()
    return r.status, (body.get("error") or {}).get("code")


async def finished_turn(env: Env, cancel: bool = False) -> tuple[str, str, list[tuple[str, Any]]]:
    """Runs one turn to its terminal event; returns (conversation id, turn id, events)."""
    cid = await new_conversation(env)
    stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
    events = stream.events()
    first = await anext(events)
    turn_id = first[1]["turn_id"]
    if cancel:
        cancelled = await env.client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/cancel", {})
        assert cancelled.status == 202
    rest = [e async for e in events]
    return cid, turn_id, [first, *rest]


def second_device(env: Env) -> support.RawClient:
    device, token = env.store.issue("tablet")
    software = support.SoftwareDevice()
    support.enroll_directly(env.app.state.device_auth, device.id, software)
    return support.RawClient(env.app, token, device.id, software)


def test_renewing_a_completed_turn_says_turn_ended(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[str, tuple[int, str | None]]:
        cid, turn_id, events = await finished_turn(env)
        return events[-1][0], await renew(env.client, cid, turn_id)

    terminal, (status, code) = run(tmp_path, scenario)
    assert terminal == "turn.completed"
    assert (status, code) == (409, "turn_ended")


def test_turn_ended_body_is_the_fixed_error_shape(tmp_path: Path) -> None:
    async def scenario(env: Env) -> dict[str, Any]:
        cid, turn_id, _ = await finished_turn(env)
        r = await env.client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/lease", {})
        return dict(await r.json())

    body = run(tmp_path, scenario)
    assert body == {
        "error": {"code": "turn_ended", "message": "The reply has already ended.", "retryable": False}
    }


def test_renewing_a_cancelled_turn_says_turn_ended(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[Any, tuple[int, str | None]]:
        cid, turn_id, events = await finished_turn(env, cancel=True)
        return events[-1], await renew(env.client, cid, turn_id)

    terminal, (status, code) = run(tmp_path, scenario, script="stall")
    assert terminal[0] == "turn.failed" and terminal[1]["error"]["code"] == "cancelled"
    assert (status, code) == (409, "turn_ended")


def test_another_devices_ended_turn_is_not_found(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[tuple[int, str | None], tuple[int, str | None]]:
        cid, turn_id, _ = await finished_turn(env)
        other = await renew(second_device(env), cid, turn_id)
        own = await renew(env.client, cid, turn_id)  # the record is still there for its own device
        return other, own

    other, own = run(tmp_path, scenario)
    assert other == (404, "not_found")
    assert own == (409, "turn_ended")


def test_an_ended_turn_under_another_conversation_id_is_not_found(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[int, str | None]:
        _, turn_id, _ = await finished_turn(env)
        other_cid = await new_conversation(env)
        return await renew(env.client, other_cid, turn_id)

    assert run(tmp_path, scenario) == (404, "not_found")


def test_renewing_an_unknown_turn_is_not_found(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[int, str | None]:
        cid, _, _ = await finished_turn(env)
        return await renew(env.client, cid, repository.new_id())

    assert run(tmp_path, scenario) == (404, "not_found")


def test_an_ended_turn_is_forgotten_after_the_ttl(tmp_path: Path) -> None:
    """The ended-turn record is bounded in time: on the turn manager's own (injected) clock, an hour
    later the same renewal is an unknown turn again (404, which the client treats as refused)."""

    async def scenario(env: Env) -> tuple[tuple[int, str | None], tuple[int, str | None]]:
        turns = env.app.state.turns
        cid, turn_id, _ = await finished_turn(env)
        fresh = await renew(env.client, cid, turn_id)
        base = turns.clock
        turns.clock = lambda: base() + 3600.0  # no real waiting (KI-031-F)
        return fresh, await renew(env.client, cid, turn_id)

    fresh, stale = run(tmp_path, scenario)
    assert fresh == (409, "turn_ended")
    assert stale == (404, "not_found")


def test_a_lease_expired_turn_is_not_reported_as_ended(tmp_path: Path) -> None:
    """A turn the server stopped because its lease lapsed answers with that refusal (409
    ``lease_expired``), never ``turn_ended``: the client must treat it as refused and stop."""

    async def scenario(env: Env) -> tuple[Any, tuple[int, str | None]]:
        env.app.state.leases.lease = 0.4
        env.app.state.leases.tick = 0.05
        cid, turn_id, events = await finished_turn(env)
        return events[-1], await renew(env.client, cid, turn_id)

    terminal, (status, code) = run(tmp_path, scenario, script="stall")
    assert terminal[0] == "turn.failed" and terminal[1]["error"]["code"] == "lease_expired"
    assert code != "turn_ended"
    assert (status, code) == (409, "lease_expired")


def test_revocation_mid_stream_ends_it_with_unauthorized(tmp_path: Path) -> None:
    async def scenario(env: Env) -> list[tuple[str, Any]]:
        cid = await new_conversation(env)
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        events: list[tuple[str, Any]] = []
        async for event in stream.events():
            events.append(event)
            if event[0] == "delta" and names(events).count("delta") == 1:
                env.store.revoke(env.client.device_id, env.app.state.device_auth)
        return events

    events = run(tmp_path, scenario, script="slow", heartbeat=0.2)
    assert events[-1][0] == "turn.failed" and events[-1][1]["error"]["code"] == "unauthorized"
    assert names(events).count("delta") <= 2  # nothing more once the revocation was seen


def test_heartbeats_flow_while_the_upstream_is_quiet(tmp_path: Path) -> None:
    async def scenario(env: Env) -> list[tuple[str, Any]]:
        env.app.state.leases.lease = 1.0
        cid = await new_conversation(env)
        return await collect(
            await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        )

    events = run(tmp_path, scenario, script="stall", heartbeat=0.2)
    assert names(events).count(":") >= 2  # comment heartbeats (": hb") while nothing else flows
    assert events[-1][1]["error"]["code"] == "lease_expired"


# --- KI-045 (route level): a renewal at or after the lease deadline fails closed (R-1B) ------------
#
# One fake monotonic clock drives both the lease manager and the epoch source (so the renewal's proof
# signs a fresh epoch issued "at" the fake time). ``tick=3600``: the watcher sleeps the whole 20 s lease
# in real time and cannot run during the test, so the renewal is the first code that sees the deadline.
# KI-045 alone makes a late renewal non-200 (with no KI-043 change the route maps the refusal to 404);
# the exact ``409 lease_expired`` answer belongs to the separate KI-043 change and is already asserted
# by ``test_a_lease_expired_turn_is_not_reported_as_ended`` (R-1), so these tests only require != 200.


def fake_lease_clock(env: Env) -> list[float]:
    now = [time.monotonic()]
    env.app.state.leases.clock = lambda: now[0]
    env.app.state.leases.tick = 3600.0
    env.app.state.proof_verifier.epochs.clock = lambda: now[0]
    return now


async def stalled_turn(env: Env) -> tuple[str, str, support.RawResponse, float]:
    """Starts a stalled turn on the fake clock; returns (conversation, turn, stream, lease deadline)."""
    cid = await new_conversation(env)
    stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
    name, started = await anext(stream.events())
    assert name == "turn.started" and started["lease_expires_in"] == 20.0
    return cid, started["turn_id"], stream, env.app.state.leases.clock() + 20.0


async def rest_of(stream: support.RawResponse, bound: float = 2.0) -> list[tuple[str, Any]] | None:
    try:
        return await asyncio.wait_for(collect(stream), bound)
    except TimeoutError:
        return None


def test_ki045_renewal_just_before_the_deadline_answers_200(tmp_path: Path) -> None:
    """KI-045 case 1 (route), GUARD: 0.5 s before the deadline a renewal is a normal 200."""

    async def scenario(env: Env) -> tuple[int, Any, str]:
        now = fake_lease_clock(env)
        cid, turn_id, stream, deadline = await stalled_turn(env)
        now[0] = deadline - 0.5
        r = await env.client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/lease", {})
        body = await r.json()
        await env.client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/cancel", {})
        events = await rest_of(stream)
        assert events is not None
        return r.status, body, events[-1][1]["error"]["code"]

    status, body, code = run(tmp_path, scenario, script="stall")
    assert status == 200 and body["lease_expires_in"] == 20.0
    assert code == "cancelled"


@pytest.mark.parametrize("late", [0.0, 1.0], ids=["at-deadline", "after-deadline"])
def test_ki045_late_renewal_is_refused_and_the_stream_ends_lease_expired(tmp_path: Path, late: float) -> None:
    """KI-045 cases 2, 3, 8, 10 (route), REGRESSION: a renewal processed at/after the deadline, before
    the watcher has checked, must not be answered 200 and must not keep the turn alive: the stream ends
    with ``lease_expired`` and the stored reply says so."""

    async def scenario(env: Env) -> tuple[int, list[tuple[str, Any]] | None, dict[str, Any]]:
        now = fake_lease_clock(env)
        cid, turn_id, stream, deadline = await stalled_turn(env)
        now[0] = deadline + late
        r = await env.client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/lease", {})
        events = await rest_of(stream)
        conversation = await (await env.client.request("GET", f"/api/conversations/{cid}")).json()
        return r.status, events, conversation

    status, events, conversation = run(tmp_path, scenario, script="stall")
    assert status != 200, "KI-045: a renewal at/after the lease deadline was answered 200 (lease revived)"
    assert events is not None, "KI-045: the turn kept running after a late renewal (lease resurrected)"
    terminal = [e for e in events if e[0] in ("turn.completed", "turn.failed")]
    assert len(terminal) == 1, f"KI-045: expected exactly one terminal event, got {terminal!r}"
    assert terminal[0][0] == "turn.failed" and terminal[0][1]["error"]["code"] == "lease_expired"
    assistant = conversation["messages"][-1]
    assert assistant["status"] == "cancelled" and assistant["error_code"] == "lease_expired"


# --- A-14: limits ---------------------------------------------------------------------------------


def test_one_turn_in_flight_and_deletes_refused_while_streaming(tmp_path: Path) -> None:
    async def scenario(env: Env) -> list[tuple[int, str]]:
        cid = await new_conversation(env)
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        events = stream.events()
        _, started = await anext(events)
        results = []
        for method, path, payload in (
            ("POST", f"/api/conversations/{cid}/turns", {"text": "y"}),
            ("DELETE", f"/api/conversations/{cid}", None),
        ):
            r = await env.client.request(method, path, payload)
            results.append((r.status, (await r.json())["error"]["code"]))
        challenge = (await (await env.client.request("GET", "/api/auth/challenge?op=delete_all")).json())[
            "challenge"
        ]
        r = await env.client.request("DELETE", "/api/conversations", presence=True, challenge=challenge)
        results.append((r.status, (await r.json())["error"]["code"]))
        await env.client.request("POST", f"/api/conversations/{cid}/turns/{started['turn_id']}/cancel", {})
        _ = [e async for e in events]
        return results

    assert run(tmp_path, scenario, script="slow") == [(409, "turn_in_progress")] * 3


@pytest.mark.parametrize(
    "payload",
    [{"text": ""}, {"text": "x" * 8001}, {"text": "x", "extra": 1}, {"txt": "x"}, ["x"]],
)
def test_invalid_turn_requests_are_422_without_echo(tmp_path: Path, payload: Any) -> None:
    async def scenario(env: Env) -> tuple[int, str]:
        cid = await new_conversation(env)
        r = await env.client.request("POST", f"/api/conversations/{cid}/turns", payload)
        return r.status, (await r.body()).decode()

    status, body = run(tmp_path, scenario)
    assert status == 422
    assert json.loads(body) == {"error": {"code": "invalid_request", "message": "The request is not valid.",
                                          "retryable": False}}  # fmt: skip


def test_turn_rate_limit_answers_429_with_retry_after(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[int, str | None]:
        cid = await new_conversation(env)
        for _ in range(2):
            await collect(await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"}))
        r = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        return r.status, r.headers.get("retry-after")

    status, retry_after = run(tmp_path, scenario, limits=Limits(turns_per_minute=2))
    assert status == 429 and retry_after is not None and int(retry_after) >= 1


def test_unknown_conversation_and_turn_are_404(tmp_path: Path) -> None:
    async def scenario(env: Env) -> list[int]:
        statuses = []
        for method, path in (
            ("GET", "/api/conversations/nope"),
            ("POST", "/api/conversations/nope/turns"),
            ("POST", "/api/conversations/nope/turns/t/lease"),
            ("POST", "/api/conversations/nope/turns/t/cancel"),
            ("DELETE", "/api/conversations/nope"),
        ):
            payload = {"text": "x"} if path.endswith("/turns") else ({} if method == "POST" else None)
            statuses.append((await env.client.request(method, path, payload)).status)
        return statuses

    assert run(tmp_path, scenario) == [404] * 5


# --- A-3 (server): every failure has its code and the partial text is kept ---------------------------


@pytest.mark.parametrize(
    ("script", "code", "status"),
    [
        ("fail_server_error", "provider_unavailable", "partial"),
        ("fail_timeout", "provider_timeout", "partial"),
        ("fail_auth", "provider_auth", "partial"),
        ("fail_drop_without_done", "stream_interrupted", "partial"),
        ("fail_malformed", "provider_unavailable", "partial"),
    ],
)
def test_provider_failures_reach_the_client_and_the_store(
    tmp_path: Path, script: str, code: str, status: str
) -> None:
    async def scenario(env: Env) -> tuple[list[tuple[str, Any]], Any]:
        cid = await new_conversation(env)
        events = await collect(
            await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        )
        return events, await (await env.client.request("GET", f"/api/conversations/{cid}")).json()

    events, conversation = run(tmp_path, scenario, script=script)
    assert events[-1][0] == "turn.failed" and events[-1][1]["error"]["code"] == code
    assistant = conversation["messages"][-1]
    assert assistant["status"] == status and assistant["error_code"] == code
    assert assistant["content"] == "Synthetic partial text "


def test_conversation_whose_profile_is_no_longer_configured_is_provider_misconfigured(tmp_path: Path) -> None:
    """§11 `provider_misconfigured` (502, not retryable) through HTTP: the stored profile was removed from
    the server configuration (for example after a restart with a changed providers file)."""

    async def scenario(env: Env) -> tuple[int, dict[str, Any], int]:
        cid = await new_conversation(env)
        await env.app.state.database.run(
            lambda d: (
                d.conn.execute("UPDATE conversations SET profile_id = 'removed' WHERE id = ?", (cid,))
                and d.conn.commit()
            )
        )
        r = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "Synthetic check"})
        body = await r.json()
        messages = (await (await env.client.request("GET", f"/api/conversations/{cid}")).json())["messages"]
        return r.status, body, len(messages)

    status, body, stored = run(tmp_path, scenario)
    assert status == 502
    assert body == {
        "error": {
            "code": "provider_misconfigured",
            "message": "The model provider is not configured correctly.",
            "retryable": False,
        }
    }
    assert stored == 0  # nothing was sent upstream and nothing was stored


def test_full_storage_refuses_new_writes_with_507_and_deletes_nothing(tmp_path: Path) -> None:
    """§11 `storage_full` (507) and ADR-0013 §12 "nothing is deleted silently": SQLite reports SQLITE_FULL
    once the database reaches ``max_page_count`` (a deterministic stand-in for a full disk). New turns and
    new conversations are refused, existing history stays readable and intact, and deleting a
    conversation frees space for new writes."""

    async def limit_to_current_size(env: Env) -> None:
        def apply(d: Any) -> None:
            assert d.conn.execute("PRAGMA freelist_count").fetchone()[0] == 0
            pages = d.conn.execute("PRAGMA page_count").fetchone()[0]
            d.conn.execute(f"PRAGMA max_page_count = {int(pages)}")

        await env.app.state.database.run(apply)

    async def scenario(env: Env) -> None:
        cid = await new_conversation(env)
        await collect(
            await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x" * 8000})
        )
        before = await (await env.client.request("GET", f"/api/conversations/{cid}")).json()
        assert [m["status"] for m in before["messages"]] == ["complete", "complete"]
        await limit_to_current_size(env)

        r = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "y" * 8000})
        assert r.status == 507
        assert await r.json() == {
            "error": {
                "code": "storage_full",
                "message": "Storage is full; delete or archive conversations.",
                "retryable": False,
            }
        }
        after = await (await env.client.request("GET", f"/api/conversations/{cid}")).json()
        assert after["messages"] == before["messages"] and after["active_turn_id"] is None

        created = 0
        for _ in range(2000):  # small rows: fill the remaining space until SQLite refuses
            r = await env.client.request("POST", "/api/conversations", {})
            if r.status != 201:
                break
            created += 1
        assert r.status == 507 and (await r.json())["error"]["code"] == "storage_full"
        listed = (await (await env.client.request("GET", "/api/conversations")).json())["conversations"]
        assert len(listed) == created + 1  # every earlier conversation is still there

        assert (await env.client.request("DELETE", f"/api/conversations/{cid}")).status == 204
        fresh = await new_conversation(env)  # the freed pages are reused under the same limit
        events = await collect(
            await env.client.request("POST", f"/api/conversations/{fresh}/turns", {"text": "Synthetic check"})
        )
        assert events[-1][0] == "turn.completed"

    run(tmp_path, scenario)


# --- A-5: deletion ---------------------------------------------------------------------------------


def test_delete_one_and_delete_all_remove_content_from_the_file(tmp_path: Path) -> None:
    async def scenario(env: Env) -> None:
        cids = []
        for _ in range(2):
            cid = await new_conversation(env)
            await collect(
                await env.client.request(
                    "POST", f"/api/conversations/{cid}/turns", {"text": f"{CANARY_TEXT} " * 30}
                )
            )
            cids.append(cid)
        assert CANARY_TEXT.encode() in env.db_path.read_bytes()
        r = await env.client.request("DELETE", f"/api/conversations/{cids[0]}")
        assert r.status == 204
        assert (await env.client.request("GET", f"/api/conversations/{cids[0]}")).status == 404
        no_presence = await env.client.request("DELETE", "/api/conversations")
        assert (
            no_presence.status == 403 and (await no_presence.json())["error"]["code"] == "presence_required"
        )
        challenge = (await (await env.client.request("GET", "/api/auth/challenge?op=delete_all")).json())[
            "challenge"
        ]
        r = await env.client.request("DELETE", "/api/conversations", presence=True, challenge=challenge)
        assert r.status == 200 and await r.json() == {"deleted": 1}
        assert (await (await env.client.request("GET", "/api/conversations")).json()) == {"conversations": []}
        assert CANARY_TEXT.encode() not in env.db_path.read_bytes()

    run(tmp_path, scenario)


# --- A-4 (server): the provider key never leaves the server ----------------------------------------


def test_provider_key_is_absent_from_responses_events_and_logs(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    async def scenario(env: Env) -> str:
        seen = []
        cid = await new_conversation(env)
        for method, path, payload in (
            ("GET", "/api/health", None),
            ("GET", "/api/providers", None),
            ("GET", "/api/session", None),
            ("GET", "/api/conversations", None),
            ("POST", f"/api/conversations/{cid}/turns", {"text": "x"}),
            ("GET", f"/api/conversations/{cid}", None),
        ):
            r = await env.client.request(method, path, payload)
            seen.append(json.dumps(r.headers) + (await r.body()).decode())
        return "".join(seen)

    with caplog.at_level(logging.DEBUG):
        everything = run(tmp_path, scenario, script="fail_auth")
    assert CANARY_KEY not in everything
    assert CANARY_KEY not in caplog.text


# --- A-11 (server, over HTTP): native tool round trip and confirmations ----------------------------


def _tool_profile_adapter(monkeypatch: pytest.MonkeyPatch, *calls: ToolCallRequested) -> None:
    def build(profile: ProviderProfile) -> FakeAdapter:
        return FakeAdapter(scripts=(FakeScript(deltas=(), tool_calls=calls), FakeScript()))

    monkeypatch.setattr(conversation_api, "build_adapter", build)


def test_native_tool_and_confirmation_over_http(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    support.state_changes.clear()
    _tool_profile_adapter(
        monkeypatch,
        ToolCallRequested("n1", "fake_native_echo", '{"text":"native"}'),
        ToolCallRequested("s1", "fake_state_change", '{"text":"change"}'),
    )

    async def scenario(env: Env) -> list[tuple[str, Any]]:
        cid = await new_conversation(env)
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "x"})
        events: list[tuple[str, Any]] = []
        turn_id = ""
        async for name, data in stream.events():
            events.append((name, data))
            if name == "turn.started":
                turn_id = data["turn_id"]
            base = f"/api/conversations/{cid}/turns/{turn_id}/tool-results/"
            if name == "tool.request":
                r = await env.client.request(
                    "POST", base + data["call_id"], {"kind": "result", "content": "ok"}
                )
                assert r.status == 200
            if name == "confirmation.required":
                wrong = {"kind": "confirmation", "approved": True, "arguments_sha256": "0" * 64}
                assert (await env.client.request("POST", base + data["call_id"], wrong)).status == 409
                right = {
                    "kind": "confirmation",
                    "approved": True,
                    "arguments_sha256": data["arguments_sha256"],
                }
                assert (await env.client.request("POST", base + data["call_id"], right)).status == 200
        return events

    events = run(tmp_path, scenario, tools=support.synthetic_tool_registry())
    assert (
        "tool.request",
        {"call_id": "n1", "name": "fake_native_echo", "arguments": {"text": "native"}},
    ) in events
    results = {data["call_id"]: data["status"] for name, data in events if name == "tool.result"}
    assert results == {"n1": "ok", "s1": "ok"}
    assert support.state_changes == [{"text": "change"}]
    assert events[-1][0] == "turn.completed"


def test_production_app_offers_no_tools(tmp_path: Path) -> None:
    async def scenario(env: Env) -> int:
        return len(env.app.state.turns.tools)

    assert run(tmp_path, scenario) == 0


# --- A-13: features without configuration --------------------------------------------------------


def test_features_stay_hidden_without_storage_provider_or_origins(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    for settings in (
        Settings(),
        Settings(database_file=tmp_path / "x.db", public_origins=(support.ORIGIN,)),  # no provider
        Settings(providers_file=write_providers(tmp_path, "default"), public_origins=(support.ORIGIN,)),
        Settings(database_file=tmp_path / "y.db", providers_file=tmp_path / "providers.toml"),  # no origin
    ):
        app = create_app(settings)
        assert TestClient(app).get("/api/health").json()["features"]["text_conversation"] is False
        if app.state.database is not None:
            app.state.database.close()


# --- KI-043 regression support: exact settled partial text and preserved earlier data (HTTP) ---


def test_cancel_route_persists_exactly_the_streamed_partial_text_and_keeps_earlier_messages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Turn 1 uses the instant "default" script, turn 2 the "slow" one (time to cancel mid-reply);
    # same seam as _tool_profile_adapter in test_conversations.py.
    built: list[str] = []

    def build(profile: ProviderProfile) -> FakeAdapter:
        built.append(profile.id)
        return FakeAdapter(scripts=(named_script("default" if len(built) == 1 else "slow"),))

    monkeypatch.setattr(conversation_api, "build_adapter", build)

    async def scenario(env: Env) -> tuple[Any, list[tuple[str, Any]], Any, Any]:
        cid = await new_conversation(env)
        # Turn 1 completes normally: the data that must survive the cancelled turn 2.
        first = await collect(
            await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "one"})
        )
        assert names(first)[-1] == "turn.completed"
        before = await (await env.client.request("GET", f"/api/conversations/{cid}")).json()
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "two"})
        events: list[tuple[str, Any]] = []
        async for event in stream.events():
            events.append(event)
            if names(events).count("delta") == 2 and event[0] == "delta":
                turn_id = events[0][1]["turn_id"]
                r = await env.client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/cancel", {})
                assert r.status == 202
        after = await (await env.client.request("GET", f"/api/conversations/{cid}")).json()
        return before, events, after, first

    before, events, after, first = run(tmp_path, scenario)
    assert events[-1][0] == "turn.failed" and events[-1][1]["error"]["code"] == "cancelled"
    streamed = "".join(data["text"] for name, data in events if name == "delta")
    assert names(events).count("delta") >= 2 and streamed.startswith(
        "Synthetic sentence 1. Synthetic sentence 2. "
    )
    # Earlier data preserved exactly (same rows, same content, same status).
    assert after["messages"][: len(before["messages"])] == before["messages"]
    assert [(m["role"], m["status"]) for m in after["messages"]] == [
        ("user", "complete"),
        ("assistant", "complete"),
        ("user", "complete"),
        ("assistant", "cancelled"),
    ]
    assert after["messages"][1]["content"] == "".join(d["text"] for n, d in first if n == "delta")
    # The cancelled reply stores exactly what the client was shown — no more, no less.
    assistant = after["messages"][-1]
    assert assistant["content"] == streamed
    assert assistant["error_code"] == "cancelled"
    assert after["messages"][2]["content"] == "two"
    assert after["active_turn_id"] is None
    assert len(built) == 2


# --- KI-046 failing-first checkpoint (HTTP): an adapter that raises an unexpected exception ---
#
# GUARD / REGRESSION labels as in tests/unit/test_turns.py. The adapter implements the existing
# InferenceAdapter protocol and is injected through the same build_adapter seam as the tests above; its
# synthetic RuntimeError carries a canary. Every stream read is bounded; a stream that does not end
# becomes an AssertionError (then the stream is disconnected), never a hang.

KI046_CANARY = "AURA-KI046-HTTP-EXCEPTION-CANARY-0c4d"
KI046_WAIT = 3.0


class RaisingAdapter:
    """Synthetic: yields ``deltas``, then raises RuntimeError with the canary in its message."""

    def __init__(self, deltas: tuple[str, ...]) -> None:
        self.deltas = deltas
        self.opened = 0
        self.closed = 0

    def capabilities(self) -> Capabilities:
        return Capabilities()

    def stream_chat(self, request: InferenceRequest) -> AsyncGenerator[Event]:
        self.opened += 1
        return self._stream()

    async def _stream(self) -> AsyncGenerator[Event]:
        try:
            for text in self.deltas:
                yield TextDelta(text)
            raise RuntimeError(f"synthetic adapter failure {KI046_CANARY}")
        finally:
            self.closed += 1


def _raising_first_turn(monkeypatch: pytest.MonkeyPatch, deltas: tuple[str, ...]) -> list[RaisingAdapter]:
    """The first turn gets the raising adapter, later turns the default fake script."""
    raising: list[RaisingAdapter] = []

    def build(profile: ProviderProfile) -> RaisingAdapter | FakeAdapter:
        if not raising:
            raising.append(RaisingAdapter(deltas))
            return raising[0]
        return FakeAdapter(scripts=(named_script("default"),))

    monkeypatch.setattr(conversation_api, "build_adapter", build)
    return raising


def _parse_sse(raw: bytes) -> list[tuple[str, Any]]:
    events: list[tuple[str, Any]] = []
    for block in raw.decode("utf-8").split("\n\n"):
        if not block:
            continue
        if block.startswith(":"):
            events.append((":", block[1:].strip()))
            continue
        name = data = ""
        for line in block.split("\n"):
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data = line[6:]
        events.append((name, json.loads(data)))
    return events


async def bounded_stream(response: support.RawResponse, seconds: float = KI046_WAIT) -> tuple[bytes, bool]:
    """Reads the SSE body until the server ends it, at most ``seconds``. Returns (raw bytes, ended);
    a stream still open at the limit is disconnected (as a client giving up would)."""
    raw = bytearray()

    async def read() -> None:
        async for chunk in response.chunks():
            raw.extend(chunk)

    try:
        await asyncio.wait_for(read(), seconds)
    except TimeoutError:
        await response.close()
        return bytes(raw), False
    return bytes(raw), True


@pytest.mark.parametrize("deltas", [(), ("Synthetic ", "partial ")], ids=["before-output", "after-output"])
def test_ki046_adapter_exception_ends_the_stream_with_one_turn_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, deltas: tuple[str, ...]
) -> None:
    """REGRESSION (KI-046): with a short heartbeat the stream ends within a bounded wait with
    ``turn.started``, the deltas, exactly one ``turn.failed`` (``stream_interrupted``, the fixed
    502-class body) — no endless heartbeats."""
    raising = _raising_first_turn(monkeypatch, deltas)

    async def scenario(env: Env) -> tuple[bytes, bool]:
        cid = await new_conversation(env)
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "synthetic"})
        assert stream.status == 200
        return await bounded_stream(stream)

    raw, ended = run(tmp_path, scenario, heartbeat=0.05)
    events = _parse_sse(raw)
    heartbeats = names(events).count(":")
    assert ended, f"KI-046: the stream was still open after {KI046_WAIT} s ({heartbeats} heartbeats)"
    real = [e for e in events if e[0] != ":"]
    assert names(real)[0] == "turn.started"
    assert [d["text"] for n, d in real if n == "delta"] == list(deltas)
    assert sum(n in ("turn.completed", "turn.failed") for n in names(real)) == 1
    assert real[-1] == (
        "turn.failed",
        {"error": {"code": "stream_interrupted", "message": "The reply was interrupted.", "retryable": True}},
    )
    assert raising[0].opened == raising[0].closed == 1


def test_ki046_failed_turn_frees_the_conversation_for_turns_and_deletes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """REGRESSION (KI-046): after the adapter raised mid-reply, the conversation is not busy
    (``active_turn_id`` None), the lease watcher is gone, the partial reply is stored exactly as
    streamed with ``stream_interrupted``, a new turn on the same conversation completes, and DELETE
    of one conversation and delete-all are not refused with ``turn_in_progress``."""
    _raising_first_turn(monkeypatch, ("Synthetic ", "partial ", "text"))

    async def scenario(env: Env) -> dict[str, Any]:
        env.app.state.leases.tick = 0.02
        facts: dict[str, Any] = {}
        cid = await new_conversation(env)
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "synthetic"})
        raw, facts["ended"] = await bounded_stream(stream)
        events = _parse_sse(raw)
        turn_id = events[0][1]["turn_id"]
        facts["streamed"] = "".join(d["text"] for n, d in events if n == "delta")
        for _ in range(int(KI046_WAIT / 0.02)):
            if env.app.state.leases.remaining(turn_id) is None:
                break
            await asyncio.sleep(0.02)
        facts["lease_remaining"] = env.app.state.leases.remaining(turn_id)
        facts["conversation"] = await (await env.client.request("GET", f"/api/conversations/{cid}")).json()
        again = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "again"})
        if again.status == 200:
            raw2, ended2 = await bounded_stream(again)
            facts["again"] = (200, ended2, [n for n, _ in _parse_sse(raw2) if n != ":"][-1:])
        else:
            facts["again"] = (again.status, (await again.json())["error"]["code"])
        r = await env.client.request("DELETE", f"/api/conversations/{cid}")
        facts["delete_one"] = (r.status, (await r.body()).decode())
        await new_conversation(env)  # delete-all has something to delete
        challenge = (await (await env.client.request("GET", "/api/auth/challenge?op=delete_all")).json())[
            "challenge"
        ]
        r = await env.client.request("DELETE", "/api/conversations", presence=True, challenge=challenge)
        facts["delete_all"] = (r.status, await r.json())
        return facts

    facts = run(tmp_path, scenario, heartbeat=0.05)
    conversation = facts["conversation"]
    assert conversation["active_turn_id"] is None, f"KI-046: conversation still busy; facts {facts!r}"
    assert facts["ended"], "KI-046: the stream did not end"
    assert facts["lease_remaining"] is None, "KI-046: the lease watcher outlived the failed turn"
    assistant = conversation["messages"][-1]
    assert (assistant["role"], assistant["status"], assistant["error_code"]) == (
        "assistant",
        "partial",
        "stream_interrupted",
    )
    assert assistant["content"] == facts["streamed"] == "Synthetic partial text"
    assert facts["again"] == (200, True, ["turn.completed"]), f"KI-046: next turn {facts['again']!r}"
    assert facts["delete_one"] == (204, ""), f"KI-046: DELETE answered {facts['delete_one']!r}"
    assert facts["delete_all"] == (200, {"deleted": 1}), (
        f"KI-046: delete-all answered {facts['delete_all']!r}"
    )


def test_ki046_exception_text_reaches_no_client_store_or_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """REGRESSION (KI-046) with a privacy GUARD part: the stream ends (bounded) and the exception's
    message (canary) is in no SSE byte, no HTTP body, no database byte and no log record (logs may carry
    the turn id and the exception type name only)."""
    _raising_first_turn(monkeypatch, ("Synthetic ",))

    async def scenario(env: Env) -> tuple[bool, str]:
        seen: list[str] = []
        cid = await new_conversation(env)
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": "synthetic"})
        raw, ended = await bounded_stream(stream)
        seen.append(raw.decode("utf-8", "replace"))
        for method, path in (("GET", f"/api/conversations/{cid}"), ("GET", "/api/conversations")):
            r = await env.client.request(method, path)
            seen.append(json.dumps(r.headers) + (await r.body()).decode())
        return ended, "".join(seen)

    with caplog.at_level(logging.DEBUG):
        ended, everything = run(tmp_path, scenario, heartbeat=0.05)
    assert KI046_CANARY not in everything
    stored = sorted((tmp_path / "data").glob("aura.db*"))
    assert stored, "the database file was not found (the storage check would be vacuous)"
    for path in stored:
        assert KI046_CANARY.encode() not in path.read_bytes(), path.name
    assert KI046_CANARY not in caplog.text
    for record in caplog.records:
        assert KI046_CANARY not in record.getMessage()
        assert record.exc_info is None or KI046_CANARY not in str(record.exc_info[1])
    assert ended, "KI-046: the stream did not end (heartbeats until the client gives up)"


# --- KI-043 ended-turn records over HTTP (B2 round 4): ownership, revocation, lease state ---


async def raw_renew(client: support.RawClient, cid: str, turn_id: str) -> tuple[int, bytes, str]:
    r = await client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/lease", {})
    return r.status, await r.body(), r.headers.get("content-type", "")


def test_ki043_foreign_device_and_other_conversation_are_byte_identical_to_unknown(tmp_path: Path) -> None:
    async def scenario(env: Env) -> list[tuple[int, bytes, str]]:
        cid, turn_id, _ = await finished_turn(env)
        other_cid = await new_conversation(env)
        return [
            await raw_renew(env.client, cid, repository.new_id()),
            await raw_renew(second_device(env), cid, turn_id),
            await raw_renew(env.client, other_cid, turn_id),
        ]

    unknown, foreign, other = run(tmp_path, scenario)
    assert unknown[0] == 404
    assert foreign == unknown and other == unknown


@pytest.mark.parametrize("script", ["default", "stall"], ids=["completed", "lease-expired"])
def test_ki043_a_revoked_token_gets_401_never_409(tmp_path: Path, script: str) -> None:
    async def scenario(env: Env) -> tuple[int, str | None]:
        if script == "stall":
            env.app.state.leases.lease = 0.4
            env.app.state.leases.tick = 0.05
        cid, turn_id, _ = await finished_turn(env)
        env.store.revoke(env.client.device_id, env.app.state.device_auth)
        return await renew(env.client, cid, turn_id)

    assert run(tmp_path, scenario, script=script)[0] == 401


def test_ki043_lease_expired_is_409_lease_expired_in_flight_and_after_the_end(tmp_path: Path) -> None:
    async def scenario(env: Env) -> list[tuple[int, str | None]]:
        now = fake_lease_clock(env)
        cid, turn_id, stream, deadline = await stalled_turn(env)
        now[0] = deadline
        first = await renew(env.client, cid, turn_id)  # this renewal stops the turn (KI-045)
        second = await renew(env.client, cid, turn_id)
        events = await rest_of(stream)
        assert events is not None and events[-1][1]["error"]["code"] == "lease_expired"
        return [first, second, await renew(env.client, cid, turn_id)]

    assert run(tmp_path, scenario, script="stall") == [(409, "lease_expired")] * 3


def test_ki043_an_evicted_record_answers_404_over_http(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[tuple[int, str | None], tuple[int, str | None]]:
        cid, turn_id, _ = await finished_turn(env)
        before = await renew(env.client, cid, turn_id)
        turns = env.app.state.turns
        for n in range(turns_module.ENDED_TURN_MAX_PER_DEVICE):
            synthetic = turns_module.ActiveTurn(f"t{n}", f"c{n}", env.client.device_id)
            turns._record_ended(synthetic, turns_module.TurnCompleted("stop", 1))
        return before, await renew(env.client, cid, turn_id)

    before, after = run(tmp_path, scenario)
    assert before == (409, "turn_ended") and after == (404, "not_found")


def test_ki043_a_turn_ended_answer_never_touches_lease_state(tmp_path: Path) -> None:
    async def scenario(env: Env) -> list[Any]:
        leases = env.app.state.leases
        leases.tick = 0.05
        cid, turn_id, _ = await finished_turn(env)
        for _ in range(40):  # bounded: the watcher pops the ended turn's lease on its next tick
            if leases.remaining(turn_id) is None:
                break
            await asyncio.sleep(0.05)
        before = (dict(leases._leases), leases.remaining(turn_id))
        answers = [await renew(env.client, cid, turn_id) for _ in range(3)]
        after = (dict(leases._leases), leases.remaining(turn_id))
        return [before, answers, after, env.app.state.turns.get(turn_id)]

    before, answers, after, active = run(tmp_path, scenario)
    assert answers == [(409, "turn_ended")] * 3
    assert before == after == ({}, None) and active is None


def test_ki043_records_and_logs_carry_no_conversation_content(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    canary = "AURA-SYNTHETIC-KI043-CANARY-3e1f"

    async def scenario(env: Env) -> str:
        cid = await new_conversation(env)
        stream = await env.client.request("POST", f"/api/conversations/{cid}/turns", {"text": canary})
        events = stream.events()
        turn_id = (await anext(events))[1]["turn_id"]
        async for _ in events:
            pass
        assert await renew(env.client, cid, turn_id) == (409, "turn_ended")
        return repr(list(env.app.state.turns._ended.values()))

    with caplog.at_level(logging.DEBUG, logger="aura_server"):
        records = run(tmp_path, scenario)
    assert canary not in records and canary not in caplog.text
    assert "synthetic" not in records.lower()


def test_ki043_a_late_renewal_from_another_device_does_not_touch_the_owners_turn(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[tuple[int, str | None], Any, bool]:
        now = fake_lease_clock(env)
        cid, turn_id, _, deadline = await stalled_turn(env)
        now[0] = deadline + 1.0
        other = await renew(second_device(env), cid, turn_id)
        turn = env.app.state.turns.get(turn_id)
        cancel_code = turn.cancel_code if turn else "gone"
        now[0] = deadline - 1.0  # the owner is still entitled to its live lease
        return other, cancel_code, env.app.state.turns.busy(cid)

    other, cancel_code, busy = run(tmp_path, scenario, script="stall")
    assert other == (404, "not_found") and cancel_code is None and busy


# --- R-2 item D: Stop after the terminal is committed (cancel route) ---


async def cancel(client: support.RawClient, cid: str, turn_id: str) -> tuple[int, Any]:
    r = await client.request("POST", f"/api/conversations/{cid}/turns/{turn_id}/cancel", {})
    return r.status, await r.json()


class FinalWriteGate:
    """Holds the next ``database.run`` call (installed once the turn's setup is done, so the next call
    is the turn's final write) until released."""

    def __init__(self, env: Env) -> None:
        self.database = env.app.state.turns.database
        self.real = self.database.run
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.database.run = self.run

    async def run(self, fn: Callable[[Any], Any]) -> Any:
        self.database.run = self.real
        self.entered.set()
        await self.release.wait()
        return await self.real(fn)


def test_ki043_stop_after_the_commit_answers_turn_ended_and_the_terminal_still_arrives(
    tmp_path: Path,
) -> None:
    """REGRESSION (item D): a Stop that reaches the server after the turn's outcome is committed (here a
    first cancel, persistence held) answers 409 ``turn_ended`` (fixed body), the stream still delivers
    the authoritative terminal, and after the end the record gives the same answer."""

    async def scenario(env: Env) -> list[Any]:
        fake_lease_clock(env)
        cid, turn_id, stream, _ = await stalled_turn(env)
        gate = FinalWriteGate(env)
        first = await cancel(env.client, cid, turn_id)
        await asyncio.wait_for(gate.entered.wait(), 2.0)
        during = await cancel(env.client, cid, turn_id)
        gate.release.set()
        events = await rest_of(stream)
        after = await cancel(env.client, cid, turn_id)
        return [first, during, events, after]

    first, during, events, after = run(tmp_path, scenario, script="stall")
    assert first == (202, {"cancelled": True})
    expected = {
        "error": {"code": "turn_ended", "message": "The reply has already ended.", "retryable": False}
    }
    assert during == (409, expected)
    assert events is not None and events[-1] == (
        "turn.failed",
        {"error": {"code": "cancelled", "message": "The reply was cancelled.", "retryable": False}},
    )
    assert after == (409, expected)


def test_ki043_stop_after_a_completed_reply_answers_turn_ended(tmp_path: Path) -> None:
    async def scenario(env: Env) -> tuple[str, tuple[int, Any]]:
        cid, turn_id, events = await finished_turn(env)
        return events[-1][0], await cancel(env.client, cid, turn_id)

    last, (status, body) = run(tmp_path, scenario)
    assert last == "turn.completed"
    assert (status, body["error"]["code"]) == (409, "turn_ended")


def test_ki043_stop_for_a_foreign_unknown_or_evicted_turn_stays_404(tmp_path: Path) -> None:
    """GUARD (item D): ownership is checked first; byte-identical 404 for another device's or another
    conversation's ended turn, an unknown turn and an evicted record."""

    async def scenario(env: Env) -> list[tuple[int, Any]]:
        cid, turn_id, _ = await finished_turn(env)
        other_cid = await new_conversation(env)
        answers = [
            await cancel(env.client, cid, repository.new_id()),
            await cancel(second_device(env), cid, turn_id),
            await cancel(env.client, other_cid, turn_id),
        ]
        turns = env.app.state.turns
        for n in range(turns_module.ENDED_TURN_MAX_PER_DEVICE):
            synthetic = turns_module.ActiveTurn(f"t{n}", f"c{n}", env.client.device_id)
            turns._record_ended(synthetic, turns_module.TurnCompleted("stop", 1))
        answers.append(await cancel(env.client, cid, turn_id))
        return answers

    answers = run(tmp_path, scenario)
    assert answers[0][0] == 404
    assert all(a == answers[0] for a in answers)


def test_ki043_stop_after_a_security_stop_is_never_turn_ended(tmp_path: Path) -> None:
    """GUARD (item D): a lease-expired turn is not a legitimate end: its Stop answers 404 (in flight
    while the write is held, and after the end); a revoked token gets 401 from the middleware."""

    async def scenario(env: Env) -> list[Any]:
        now = fake_lease_clock(env)
        cid, turn_id, stream, deadline = await stalled_turn(env)
        gate = FinalWriteGate(env)
        now[0] = deadline
        expired = await renew(env.client, cid, turn_id)  # stops the turn with lease_expired (KI-045)
        await asyncio.wait_for(gate.entered.wait(), 2.0)
        during = await cancel(env.client, cid, turn_id)
        gate.release.set()
        events = await rest_of(stream)
        after = await cancel(env.client, cid, turn_id)
        env.store.revoke(env.client.device_id, env.app.state.device_auth)
        revoked = await cancel(env.client, cid, turn_id)
        return [expired, during[0], events, after[0], revoked[0]]

    expired, during, events, after, revoked = run(tmp_path, scenario, script="stall")
    assert expired == (409, "lease_expired")
    assert events is not None and events[-1][1]["error"]["code"] == "lease_expired"
    assert (during, after, revoked) == (404, 404, 401)


def test_ki043_stop_of_a_genuinely_active_turn_is_unchanged(tmp_path: Path) -> None:
    """GUARD (item D): a Stop before the commit still cancels the turn (202, stored cancelled)."""

    async def scenario(env: Env) -> tuple[tuple[int, Any], list[tuple[str, Any]] | None]:
        fake_lease_clock(env)
        cid, turn_id, stream, _ = await stalled_turn(env)
        return await cancel(env.client, cid, turn_id), await rest_of(stream)

    answer, events = run(tmp_path, scenario, script="stall")
    assert answer == (202, {"cancelled": True})
    assert events is not None and events[-1][1]["error"]["code"] == "cancelled"
