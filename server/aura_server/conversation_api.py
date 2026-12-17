"""Conversation routes and SSE streaming (ADR-0012, ADR-0013 §4, ADR-0014 §4–§6; `milestones/M1.md` §10).

| Route | Class |
| --- | --- |
| ``GET /api/providers`` | general |
| ``POST /api/conversations`` · ``GET /api/conversations`` · ``GET /api/conversations/{id}`` | sensitive |
| ``POST /api/conversations/{id}/turns`` (``text/event-stream``) | sensitive |
| ``POST …/turns/{turn_id}/lease`` · ``POST …/turns/{turn_id}/cancel`` | sensitive |
| ``POST …/turns/{turn_id}/tool-results/{call_id}`` | sensitive |
| ``DELETE /api/conversations/{id}`` | sensitive |
| ``DELETE /api/conversations`` (delete all) | admin (K_presence over a ``delete_all`` challenge) |

SSE: ``event:`` + one-line JSON ``data:``; events ``turn.started``, ``delta``, ``tool.request``,
``tool.started``, ``tool.result``, ``confirmation.required``, ``turn.completed``, ``turn.failed``;
comment heartbeats (``: hb``) every 15 s. Exactly one terminal event. No ``id:`` and no replay: after an
interruption the client reloads the conversation. Before every event and heartbeat the stream re-checks
the token (revocation ends it with ``unauthorized``); a client disconnect cancels the turn.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from dataclasses import asdict
from typing import Any

from fastapi import FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import JSONResponse, Response, StreamingResponse

from .access import AccessClass, api_route
from .auth import Device
from .errors import ErrorCode, error_body, error_response
from .harness import repository
from .harness.leases import RENEW_INTERVAL, LeaseManager, refusal_for
from .harness.turns import (
    ActiveTurn,
    Delta,
    EndedOutcome,
    TurnCompleted,
    TurnEvent,
    TurnFailed,
    TurnManager,
    TurnRejectedError,
    TurnStarted,
    ended_outcome,
)
from .inference.providers import ProviderRegistry, ProviderUnavailableError, build_adapter
from .proofs import VerifiedProof
from .storage import AsyncDatabase, is_storage_full
from .tools.router import ConfirmationRequiredEvent, ToolRequestEvent, ToolResultEvent, ToolStartedEvent

log = logging.getLogger("aura_server.conversations")

HEARTBEAT_SECONDS = 15.0
MAX_TOOL_RESULT_CHARS = 4096


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateConversation(_Strict):
    profile_id: str | None = Field(default=None, max_length=64)


class StartTurn(_Strict):
    text: str = Field(min_length=1, max_length=8_000)


class ToolAnswer(_Strict):
    kind: str = Field(pattern="^(result|confirmation)$")
    ok: bool = True
    content: str = Field(default="", max_length=MAX_TOOL_RESULT_CHARS)
    approved: bool = False
    arguments_sha256: str = Field(default="", max_length=64)


def sse(event: str, data: dict[str, Any]) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n".encode()


def serialize(event: TurnEvent, lease_seconds: float | None = None) -> bytes:
    if isinstance(event, TurnStarted):
        data: dict[str, Any] = {"conversation_id": event.conversation_id, "turn_id": event.turn_id}
        if lease_seconds is not None:
            data |= {"lease_expires_in": round(lease_seconds, 1), "renew_interval": RENEW_INTERVAL}
        return sse("turn.started", data)
    if isinstance(event, Delta):
        return sse("delta", {"text": event.text})
    if isinstance(event, ToolRequestEvent):
        return sse(
            "tool.request", {"call_id": event.call_id, "name": event.name, "arguments": event.arguments}
        )
    if isinstance(event, ToolStartedEvent):
        return sse("tool.started", {"call_id": event.call_id, "name": event.name})
    if isinstance(event, ToolResultEvent):
        return sse(
            "tool.result", {"call_id": event.call_id, "name": event.name, "status": event.status.value}
        )
    if isinstance(event, ConfirmationRequiredEvent):
        return sse(
            "confirmation.required",
            {
                "call_id": event.call_id,
                "name": event.name,
                "description": event.description,
                "arguments": event.arguments,
                "arguments_sha256": event.arguments_sha256,
                "presence_required": event.presence_required,
            },
        )
    if isinstance(event, TurnCompleted):
        data = {"finish_reason": event.finish_reason, "latency_ms": event.latency_ms}
        if event.usage is not None:
            data["usage"] = {k: v for k, v in asdict(event.usage).items() if v is not None}
        return sse("turn.completed", data)
    return sse("turn.failed", error_body(event.code))


def register(
    app: FastAPI,
    *,
    database: AsyncDatabase | None,
    providers: ProviderRegistry,
    turns: TurnManager | None,
    leases: LeaseManager | None,
    device_valid: Callable[[str], bool],
    heartbeat: Callable[[], float] = lambda: HEARTBEAT_SECONDS,
) -> None:
    def device_of(request: Request) -> Device:
        device: Device = request.scope["state"]["device"]
        return device

    def proof_of(request: Request) -> VerifiedProof:
        proof: VerifiedProof = request.scope["state"]["proof"]
        return proof

    def storage() -> tuple[AsyncDatabase, TurnManager, LeaseManager]:
        if database is None or turns is None or leases is None:
            raise _Unavailable
        return database, turns, leases

    def owned_turn(turn_id: str, conversation_id: str, device: Device) -> ActiveTurn | None:
        assert turns is not None  # noqa: S101 (storage() checked by the caller)
        turn = turns.get(turn_id)
        if turn is None or turn.conversation_id != conversation_id or turn.device_id != device.id:
            return None
        return turn

    @api_route(app, "/api/providers", AccessClass.GENERAL)
    def list_providers() -> dict[str, Any]:
        return {"providers": [p.public(providers.default_id) for p in providers.profiles]}

    @api_route(app, "/api/conversations", AccessClass.SENSITIVE, methods=("POST",))
    async def create_conversation(body: CreateConversation) -> Response:
        db, _, _ = storage()
        profile = providers.get(body.profile_id)
        if body.profile_id is not None and profile is None:
            return error_response(ErrorCode.INVALID_REQUEST)
        profile_id = profile.id if profile else None
        try:
            row = await db.run(lambda d: repository.create_conversation(d, profile_id))
        except Exception as err:
            if is_storage_full(err):
                return error_response(ErrorCode.STORAGE_FULL)
            raise
        return JSONResponse(_conversation(row), status_code=201)

    @api_route(app, "/api/conversations", AccessClass.SENSITIVE)
    async def list_conversations() -> dict[str, Any]:
        db, _, _ = storage()
        rows = await db.run(repository.list_conversations)
        return {"conversations": [_conversation(r) for r in rows]}

    @api_route(app, "/api/conversations/{conversation_id}", AccessClass.SENSITIVE)
    async def get_conversation(conversation_id: str) -> Response:
        db, manager, _ = storage()
        found = await db.run(lambda d: repository.get_conversation(d, conversation_id))
        if found is None:
            return error_response(ErrorCode.NOT_FOUND)
        row, messages = found
        active = manager.get_by_conversation(conversation_id)
        return JSONResponse(
            _conversation(row)
            | {"messages": [_message(m) for m in messages], "active_turn_id": active.id if active else None}
        )

    @api_route(app, "/api/conversations/{conversation_id}", AccessClass.SENSITIVE, methods=("DELETE",))
    async def delete_conversation(conversation_id: str) -> Response:
        db, manager, _ = storage()
        if manager.busy(conversation_id):
            return error_response(ErrorCode.TURN_IN_PROGRESS)  # ADR-0013 §4: cancel first, then delete
        deleted = await db.run(lambda d: repository.delete_conversation(d, conversation_id))
        if not deleted:
            return error_response(ErrorCode.NOT_FOUND)
        log.info("conversation %s deleted", conversation_id)
        return Response(status_code=204)

    @api_route(app, "/api/conversations", AccessClass.ADMIN, methods=("DELETE",), presence_op="delete_all")
    async def delete_all() -> Response:
        db, manager, _ = storage()
        if manager.busy():
            return error_response(ErrorCode.TURN_IN_PROGRESS)
        count = await db.run(repository.delete_all)  # rows deleted, then VACUUM; both before replying
        manager.hot.clear()
        log.info("all conversations deleted (%d)", count)
        return JSONResponse({"deleted": count})

    @api_route(app, "/api/conversations/{conversation_id}/turns", AccessClass.SENSITIVE, methods=("POST",))
    async def start_turn(conversation_id: str, body: StartTurn, request: Request) -> Response:
        db, manager, lease_manager = storage()
        device, proof = device_of(request), proof_of(request)
        found = await db.run(lambda d: repository.get_conversation(d, conversation_id))
        if found is None:
            return error_response(ErrorCode.NOT_FOUND)
        profile = providers.get(found[0].profile_id)
        if profile is None:
            return error_response(ErrorCode.PROVIDER_MISCONFIGURED)
        try:
            adapter = build_adapter(profile)
            turn = await manager.start(
                conversation_id, device.id, body.text, adapter, profile.timeouts, profile.id, profile.model
            )
        except ProviderUnavailableError as err:
            return error_response(err.code)
        except TurnRejectedError as err:
            headers = {"Retry-After": str(err.retry_after)} if err.retry_after else None
            return error_response(err.code, headers=headers)
        lease_seconds = lease_manager.attach(turn, anchor=proof.epoch_issued_at)
        return StreamingResponse(
            _stream(turn, manager, device_valid, heartbeat(), lease_seconds),
            media_type="text/event-stream",
            # KI-044 mitigation (turn stream only): the connection is not offered for reuse after the
            # stream, so a client never sends its next request on a socket the server is about to close.
            # Hop-by-hop: it governs only the first HTTP/1.1 hop (Tailscale Serve drops it upstream).
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no", "Connection": "close"},
        )

    turn_path = "/api/conversations/{conversation_id}/turns/{turn_id}"

    def ended_answer(outcome: EndedOutcome | None) -> Response:
        if outcome is EndedOutcome.LEASE_EXPIRED:
            return error_response(ErrorCode.LEASE_EXPIRED)
        if outcome is EndedOutcome.ENDED:
            return error_response(ErrorCode.TURN_ENDED)
        return error_response(ErrorCode.NOT_FOUND)

    @api_route(app, turn_path + "/lease", AccessClass.SENSITIVE, methods=("POST",))
    async def renew_lease(conversation_id: str, turn_id: str, request: Request) -> Response:
        # KI-043 (ADR-0014 §4 rev. 2.2/2.3): own active turn → 200; own ended or committed turn →
        # 409 turn_ended / 409 lease_expired; anything else (unknown, other conversation or device,
        # expired or evicted record, revoked) → the existing 404. Ownership is checked first.
        _, manager, lease_manager = storage()
        device = device_of(request)
        turn = owned_turn(turn_id, conversation_id, device)
        if turn is None:
            return ended_answer(manager.ended(turn_id, conversation_id, device.id))
        remaining = lease_manager.renew(turn_id, anchor=proof_of(request).epoch_issued_at)
        if remaining is not None:
            return JSONResponse({"lease_expires_in": round(remaining, 1), "renew_interval": RENEW_INTERVAL})
        return error_response(refusal_for(turn, lease_manager.remaining(turn_id)))

    @api_route(app, turn_path + "/cancel", AccessClass.SENSITIVE, methods=("POST",))
    async def cancel_turn(conversation_id: str, turn_id: str, request: Request) -> Response:
        # A genuinely active turn is cancelled (202, unchanged). R-2 item D: the device's own turn whose
        # terminal is already committed, or that recently ended legitimately, answers 409 turn_ended,
        # so the client keeps reading the authoritative terminal event instead of showing "stopped".
        # Every other case (unknown, other conversation or device, security stop, evicted) → 404.
        _, manager, _ = storage()
        device = device_of(request)
        turn = owned_turn(turn_id, conversation_id, device)
        if turn is None:
            outcome = manager.ended(turn_id, conversation_id, device.id)
        elif turn.cancel(ErrorCode.CANCELLED) or turn.committed_terminal is None:
            return JSONResponse({"cancelled": True}, status_code=202)
        else:
            outcome = ended_outcome(turn, turn.committed_terminal)
        if outcome is EndedOutcome.ENDED:
            return error_response(ErrorCode.TURN_ENDED)
        return error_response(ErrorCode.NOT_FOUND)

    @api_route(app, turn_path + "/tool-results/{call_id}", AccessClass.SENSITIVE, methods=("POST",))
    async def tool_result(
        conversation_id: str, turn_id: str, call_id: str, body: ToolAnswer, request: Request
    ) -> Response:
        storage()
        turn = owned_turn(turn_id, conversation_id, device_of(request))
        if turn is None:
            return error_response(ErrorCode.NOT_FOUND)
        if body.kind == "result":
            accepted = turn.broker.deliver_native(call_id, body.ok, body.content)
        else:
            pending = turn.broker.pending_confirmation(call_id)
            if pending is not None and pending.tool.presence_required:
                # Highest-risk tools need K_presence over a challenge (ADR-0014 §6); no such tool exists in
                # M1A and no challenge operation is issued for them yet, so this fails closed.
                return error_response(ErrorCode.PRESENCE_REQUIRED)
            accepted = turn.broker.deliver_confirmation(call_id, body.arguments_sha256, body.approved)
        if not accepted:
            # Unknown call, already answered, or a confirmation for different arguments.
            return error_response(ErrorCode.TOOL_REJECTED, status_override=409)
        return JSONResponse({"accepted": True})


class _Unavailable(Exception):
    pass


def install_unavailable_handler(app: FastAPI) -> None:
    @app.exception_handler(_Unavailable)
    async def _handler(request: Request, exc: _Unavailable) -> Response:
        return error_response(ErrorCode.STORAGE_UNAVAILABLE)


async def _stream(
    turn: ActiveTurn,
    manager: TurnManager,
    device_valid: Callable[[str], bool],
    heartbeat: float,
    lease_seconds: float,
) -> AsyncIterator[bytes]:
    terminal_sent = False
    revoked = False
    try:
        while True:
            try:
                event = await asyncio.wait_for(turn.events.get(), timeout=heartbeat)
            except TimeoutError:
                if not revoked and not device_valid(turn.device_id):
                    revoked = True
                    manager.cancel_device(turn.device_id, ErrorCode.UNAUTHORIZED)
                yield b": hb\n\n"
                continue
            if event is None:
                return
            if not revoked and not device_valid(turn.device_id):
                revoked = True
                manager.cancel_device(turn.device_id, ErrorCode.UNAUTHORIZED)
            if revoked and not isinstance(event, (TurnCompleted, TurnFailed)):
                continue  # nothing more is delivered to a revoked device; wait for the terminal event
            if revoked and isinstance(event, TurnCompleted):
                event = TurnFailed(ErrorCode.UNAUTHORIZED)
            yield serialize(event, lease_seconds)
            if isinstance(event, (TurnCompleted, TurnFailed)):
                terminal_sent = True
    finally:
        if not terminal_sent:
            turn.cancel(ErrorCode.CANCELLED)  # the client went away (or the stream was torn down)


def _conversation(row: repository.ConversationRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "title": row.title,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "profile_id": row.profile_id,
        "message_count": row.message_count,
    }


def _message(row: repository.MessageRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "turn_id": row.turn_id,
        "role": row.role,
        "content": row.content,
        "status": row.status,
        "created_at": row.created_at,
        "finish_reason": row.finish_reason,
        "error_code": row.error_code,
    }
