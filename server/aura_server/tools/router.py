"""Deterministic tool router (ADR-0016 §2–§6).

Pipeline per requested call: **select → validate → (duplicate check) → authorise → (confirm) →
execute → result**. Each stage is a separate function with its own tests. Unknown, malformed, oversized,
duplicated or unauthorised requests become a structured ``ToolResult`` the model sees; nothing executes
from free text. Tool results go back to the model as delimited **data** with provenance, never as
instructions.

Confirmations (ADR-0014 §6): the router emits ``ConfirmationRequired`` with the canonical arguments and
their SHA-256; only an answer carrying **the same hash** (delivered by the proof-checked route) lets the
exact call run. Native tools: the router emits ``ToolRequest`` and waits for the native result (posted
by the iPhone with a proof); the iPhone re-validates its own tools before executing.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..errors import ErrorCode
from ..inference.base import ChatMessage, ToolCallRequested
from .registry import Consequence, Location, Permission, ToolDefinition, ToolRegistry
from .schema import validate as validate_schema

MAX_ARGUMENT_BYTES = 8 * 1024
MAX_RESULT_CHARS = 4 * 1024
MAX_ROUNDS = 3
MAX_CALLS_PER_ROUND = 4
CONFIRMATION_TIMEOUT = 120.0


class ToolStatus(StrEnum):
    OK = "ok"
    REJECTED = "rejected"
    TIMEOUT = "timeout"
    DECLINED = "declined"
    ERROR = "error"


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    name: str
    status: ToolStatus
    content: str = ""
    code: ErrorCode | None = None

    def as_model_message(self) -> ChatMessage:
        """Delimited data with provenance (ADR-0016 §5)."""
        payload = {"tool": self.name, "status": self.status.value, "untrusted_data": self.content}
        if self.code is not None:
            payload["error"] = self.code.value
        return ChatMessage("tool", json.dumps(payload, ensure_ascii=False), tool_call_id=self.call_id)


@dataclass(frozen=True)
class ValidatedCall:
    call_id: str
    tool: ToolDefinition
    arguments: Mapping[str, Any]
    canonical: str
    arguments_sha256: str


class Decision(StrEnum):
    ALLOW = "allow"
    CONFIRM = "confirm"
    DENY = "deny"


@dataclass(frozen=True)
class AuthorizationContext:
    unlocked: bool = True
    tainted: bool = False
    grants: frozenset[str] = frozenset()


# --- events for the stream (serialised by the SSE layer) ---


@dataclass(frozen=True)
class ToolRequestEvent:
    call_id: str
    name: str
    arguments: Mapping[str, Any]


@dataclass(frozen=True)
class ToolStartedEvent:
    call_id: str
    name: str


@dataclass(frozen=True)
class ToolResultEvent:
    call_id: str
    name: str
    status: ToolStatus


@dataclass(frozen=True)
class ConfirmationRequiredEvent:
    call_id: str
    name: str
    description: str
    arguments: Mapping[str, Any]
    arguments_sha256: str
    presence_required: bool


ToolEvent = ToolRequestEvent | ToolStartedEvent | ToolResultEvent | ConfirmationRequiredEvent


def canonical_arguments(arguments: Mapping[str, Any]) -> str:
    """Canonical JSON: sorted keys, no whitespace, UTF-8 (not ASCII-escaped). Hashed for confirmations."""
    return json.dumps(arguments, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _rejected(
    request: ToolCallRequested, reason: str, code: ErrorCode = ErrorCode.TOOL_REJECTED
) -> ToolResult:
    return ToolResult(request.id, request.name, ToolStatus.REJECTED, reason, code)


# --- stages ---


def select(registry: ToolRegistry, request: ToolCallRequested) -> ToolDefinition | ToolResult:
    tool = registry.get(request.name)
    return tool if tool is not None else _rejected(request, "unknown tool")


def validate(tool: ToolDefinition, request: ToolCallRequested) -> ValidatedCall | ToolResult:
    if len(request.arguments_json.encode("utf-8")) > MAX_ARGUMENT_BYTES:
        return _rejected(request, "arguments too large")
    try:
        arguments = json.loads(request.arguments_json)
    except json.JSONDecodeError:
        return _rejected(request, "arguments are not valid JSON")
    problems = validate_schema(tool.parameters, arguments)
    if problems:
        return _rejected(request, "; ".join(problems))
    canonical = canonical_arguments(arguments)
    return ValidatedCall(request.id, tool, arguments, canonical, sha256_hex(canonical))


def authorise(call: ValidatedCall, context: AuthorizationContext) -> Decision:
    tool = call.tool
    consequential = tool.consequence is not Consequence.READ_ONLY
    if consequential and not context.unlocked:
        return Decision.DENY  # ADR-0010: consequential actions are refused while locked
    if tool.permission is Permission.USER_GRANT and tool.name not in context.grants:
        return Decision.DENY
    if tool.consequence is Consequence.CHANGES_STATE or tool.permission is Permission.PER_CALL_CONFIRMATION:
        return Decision.CONFIRM
    if context.tainted and consequential:
        return Decision.CONFIRM  # ADR-0016 §5: after untrusted content, consequential calls need a person
    return Decision.ALLOW


@dataclass
class _Pending:
    call: ValidatedCall
    future: asyncio.Future[Any]


@dataclass
class TurnToolBroker:
    """Per-turn rendezvous for native results and confirmations delivered by proof-checked routes."""

    _native: dict[str, _Pending] = field(default_factory=dict)
    _confirmations: dict[str, _Pending] = field(default_factory=dict)

    def expect_native(self, call: ValidatedCall) -> asyncio.Future[tuple[bool, str]]:
        future: asyncio.Future[tuple[bool, str]] = asyncio.get_running_loop().create_future()
        self._native[call.call_id] = _Pending(call, future)
        return future

    def expect_confirmation(self, call: ValidatedCall) -> asyncio.Future[bool]:
        future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self._confirmations[call.call_id] = _Pending(call, future)
        return future

    def deliver_native(self, call_id: str, ok: bool, content: str) -> bool:
        pending = self._native.pop(call_id, None)
        if pending is None or pending.future.done():
            return False
        pending.future.set_result((ok, content))
        return True

    def deliver_confirmation(self, call_id: str, arguments_sha256: str, approved: bool) -> bool:
        """Accepts only an answer for a pending call whose argument hash matches exactly."""
        pending = self._confirmations.get(call_id)
        if pending is None or pending.future.done() or pending.call.arguments_sha256 != arguments_sha256:
            return False
        del self._confirmations[call_id]
        pending.future.set_result(approved)
        return True

    def pending_confirmation(self, call_id: str) -> ValidatedCall | None:
        pending = self._confirmations.get(call_id)
        return pending.call if pending else None

    def cancel_all(self) -> None:
        for pending in [*self._native.values(), *self._confirmations.values()]:
            if not pending.future.done():
                pending.future.cancel()
        self._native.clear()
        self._confirmations.clear()


Emit = Callable[[ToolEvent], Awaitable[None]]


@dataclass
class ToolRouter:
    registry: ToolRegistry
    broker: TurnToolBroker
    context: AuthorizationContext
    emit: Emit
    confirmation_timeout: float = CONFIRMATION_TIMEOUT
    _seen: set[tuple[str, str]] = field(default_factory=set)

    async def handle(self, request: ToolCallRequested) -> ToolResult:
        selected = select(self.registry, request)
        if isinstance(selected, ToolResult):
            return await self._finish(selected)
        validated = validate(selected, request)
        if isinstance(validated, ToolResult):
            return await self._finish(validated)
        key = (validated.tool.name, validated.canonical)
        if key in self._seen:
            return await self._finish(_rejected(request, "duplicate call suppressed"))
        self._seen.add(key)
        decision = authorise(validated, self.context)
        if decision is Decision.DENY:
            return await self._finish(_rejected(request, "not authorised"))
        if decision is Decision.CONFIRM and not await self._confirm(validated):
            return await self._finish(
                ToolResult(
                    validated.call_id, request.name, ToolStatus.DECLINED, "", ErrorCode.CONFIRMATION_DECLINED
                )
            )
        await self.emit(ToolStartedEvent(validated.call_id, request.name))
        return await self._finish(await self._execute(validated))

    async def _confirm(self, call: ValidatedCall) -> bool:
        future = self.broker.expect_confirmation(call)
        await self.emit(
            ConfirmationRequiredEvent(
                call.call_id,
                call.tool.name,
                call.tool.description,
                call.arguments,
                call.arguments_sha256,
                call.tool.presence_required,
            )
        )
        try:
            async with asyncio.timeout(self.confirmation_timeout):
                return await future
        except TimeoutError:
            return False

    async def _execute(self, call: ValidatedCall) -> ToolResult:
        tool = call.tool
        try:
            async with asyncio.timeout(tool.timeout):
                if tool.location is Location.REMOTE:
                    assert tool.executor is not None  # noqa: S101 (enforced in ToolDefinition)
                    ok, content = True, await tool.executor(call.arguments)
                else:
                    future = self.broker.expect_native(call)
                    await self.emit(ToolRequestEvent(call.call_id, tool.name, call.arguments))
                    ok, content = await future
        except TimeoutError:
            return ToolResult(call.call_id, tool.name, ToolStatus.TIMEOUT, "", ErrorCode.TOOL_TIMEOUT)
        except asyncio.CancelledError:
            raise
        except Exception:  # a tool failure is a structured result for the model, not a crash
            return ToolResult(
                call.call_id, tool.name, ToolStatus.ERROR, "tool failed", ErrorCode.TOOL_REJECTED
            )
        status = ToolStatus.OK if ok else ToolStatus.ERROR
        return ToolResult(call.call_id, tool.name, status, content[:MAX_RESULT_CHARS])

    async def _finish(self, result: ToolResult) -> ToolResult:
        await self.emit(ToolResultEvent(result.call_id, result.name, result.status))
        return result
