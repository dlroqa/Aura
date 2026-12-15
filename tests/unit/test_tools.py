"""Tool registry, validation, authorisation and routing (ADR-0016; M1 acceptance A-11, server part).

Deterministic test tools only (``tests/support``); the production registry is empty in M1A.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import aura_test_support as support
import pytest

from aura_server.errors import ErrorCode
from aura_server.inference.base import ToolCallRequested
from aura_server.tools.registry import PRODUCTION_TOOLS, Consequence, Location, Permission, ToolRegistry
from aura_server.tools.router import (
    MAX_ARGUMENT_BYTES,
    MAX_RESULT_CHARS,
    AuthorizationContext,
    ConfirmationRequiredEvent,
    Decision,
    ToolEvent,
    ToolRequestEvent,
    ToolResult,
    ToolResultEvent,
    ToolRouter,
    ToolStartedEvent,
    ToolStatus,
    TurnToolBroker,
    ValidatedCall,
    authorise,
    canonical_arguments,
    select,
    sha256_hex,
    validate,
)
from aura_server.tools.schema import SchemaError, check_schema
from aura_server.tools.schema import validate as validate_schema


def call(name: str, arguments: Any = None, raw: str | None = None, call_id: str = "c1") -> ToolCallRequested:
    return ToolCallRequested(call_id, name, raw if raw is not None else json.dumps(arguments or {}))


class Recorder:
    def __init__(self) -> None:
        self.events: list[ToolEvent] = []

    async def __call__(self, event: ToolEvent) -> None:
        self.events.append(event)


def router(context: AuthorizationContext | None = None, **kwargs: Any) -> tuple[ToolRouter, Recorder]:
    recorder = Recorder()
    return (
        ToolRouter(
            support.synthetic_tool_registry(),
            TurnToolBroker(),
            context or AuthorizationContext(),
            recorder,
            **kwargs,
        ),
        recorder,
    )


def test_production_registry_is_empty_in_m1a() -> None:
    assert len(PRODUCTION_TOOLS) == 0
    assert PRODUCTION_TOOLS.specs() == ()


# --- schema subset ---


def test_schema_subset_refuses_unsupported_schemas() -> None:
    for schema in (
        {"type": "object", "properties": {}},  # additionalProperties must be false
        {"type": "array", "additionalProperties": False},
        {"type": "object", "additionalProperties": False, "properties": {"x": {"type": "array"}}},
        {
            "type": "object",
            "additionalProperties": False,
            "properties": {"x": {"type": "string", "pattern": "."}},
        },
        {"type": "object", "additionalProperties": False, "required": ["x"]},
        {"type": "object", "additionalProperties": False, "oneOf": []},
    ):
        with pytest.raises(SchemaError):
            check_schema(schema)


def test_schema_validation_rules() -> None:
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["s"],
        "properties": {
            "s": {"type": "string", "maxLength": 3, "minLength": 1},
            "i": {"type": "integer", "minimum": 0, "maximum": 5},
            "b": {"type": "boolean"},
            "e": {"type": "string", "enum": ["a", "b"]},
        },
    }
    assert validate_schema(schema, {"s": "ab", "i": 3, "b": True, "e": "a"}) == []
    assert validate_schema(schema, []) == ["arguments must be a JSON object"]
    assert validate_schema(schema, {}) == ["missing argument 's'"]
    assert validate_schema(schema, {"s": "abcd"}) == ["argument 's' is too long"]
    assert validate_schema(schema, {"s": ""}) == ["argument 's' is too short"]
    assert validate_schema(schema, {"s": "a", "i": True}) == ["argument 'i' must be integer"]
    assert validate_schema(schema, {"s": "a", "i": 9}) == ["argument 'i' is above the maximum"]
    assert validate_schema(schema, {"s": "a", "e": "z"}) == ["argument 'e' is not an allowed value"]
    assert validate_schema(schema, {"s": "a", "x": 1}) == ["unknown argument 'x'"]


def test_tool_definition_rules() -> None:
    with pytest.raises(ValueError):
        support.tool("Bad-Name")
    with pytest.raises(ValueError):
        support.tool("native_with_executor", location=Location.NATIVE)
    with pytest.raises(ValueError):
        support.tool("remote_without_executor", executor=None)
    with pytest.raises(ValueError):
        ToolRegistry([support.tool("echo"), support.tool("echo")])


# --- stages ---


def test_select_rejects_unknown_tools() -> None:
    result = select(support.synthetic_tool_registry(), call("rm_rf", {}))
    assert isinstance(result, ToolResult) and result.status is ToolStatus.REJECTED
    assert result.code is ErrorCode.TOOL_REJECTED


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        ("not json", "not valid JSON"),
        ('["text"]', "must be a JSON object"),
        ('{"text": 5}', "must be string"),
        ('{"text": "x", "extra": 1}', "unknown argument"),
        ("{}", "missing argument"),
        (json.dumps({"text": "x" * MAX_ARGUMENT_BYTES}), "too large"),
    ],
)
def test_validate_rejects_malformed_and_oversized_arguments(raw: str, reason: str) -> None:
    tool = support.synthetic_tool_registry().get("echo")
    assert tool is not None
    result = validate(tool, call("echo", raw=raw))
    assert isinstance(result, ToolResult) and reason in result.content


def test_canonical_arguments_and_hash_are_stable() -> None:
    a = canonical_arguments({"b": 1, "a": "é"})
    assert a == '{"a":"é","b":1}'
    assert sha256_hex(a) == sha256_hex(canonical_arguments({"a": "é", "b": 1}))


def _validated(name: str, args: dict[str, Any] | None = None) -> ValidatedCall:
    tool = support.synthetic_tool_registry().get(name)
    assert tool is not None
    result = validate(tool, call(name, args if args is not None else {"text": "synthetic"}))
    assert isinstance(result, ValidatedCall)
    return result


def test_authorise_matrix() -> None:
    read_only = _validated("echo")
    changes = _validated("fake_state_change")
    assert authorise(read_only, AuthorizationContext()) is Decision.ALLOW
    assert authorise(read_only, AuthorizationContext(unlocked=False)) is Decision.ALLOW
    assert authorise(changes, AuthorizationContext()) is Decision.CONFIRM
    assert authorise(changes, AuthorizationContext(unlocked=False)) is Decision.DENY
    sends = ValidatedCall(
        "c", support.tool("send", consequence=Consequence.SENDS_DATA), {}, "{}", sha256_hex("{}")
    )
    assert authorise(sends, AuthorizationContext()) is Decision.ALLOW
    assert authorise(sends, AuthorizationContext(tainted=True)) is Decision.CONFIRM
    granted = ValidatedCall("c", support.tool("granted", permission=Permission.USER_GRANT), {}, "{}", "")
    assert authorise(granted, AuthorizationContext()) is Decision.DENY
    assert authorise(granted, AuthorizationContext(grants=frozenset({"granted"}))) is Decision.ALLOW
    per_call = ValidatedCall(
        "c", support.tool("ask", permission=Permission.PER_CALL_CONFIRMATION), {}, "{}", ""
    )
    assert authorise(per_call, AuthorizationContext()) is Decision.CONFIRM


# --- router ---


def test_remote_read_only_tool_runs_and_reports_events() -> None:
    r, rec = router()
    result = asyncio.run(r.handle(call("echo", {"text": "synthetic"})))
    assert result == ToolResult("c1", "echo", ToolStatus.OK, "echo: synthetic")
    assert rec.events == [ToolStartedEvent("c1", "echo"), ToolResultEvent("c1", "echo", ToolStatus.OK)]
    message = result.as_model_message()
    assert message.role == "tool" and message.tool_call_id == "c1"
    assert json.loads(message.content) == {
        "tool": "echo",
        "status": "ok",
        "untrusted_data": "echo: synthetic",
    }


def test_rejections_never_execute_and_are_structured() -> None:
    r, rec = router()
    unknown = asyncio.run(r.handle(call("nope", {})))
    assert unknown.status is ToolStatus.REJECTED
    assert rec.events == [ToolResultEvent("c1", "nope", ToolStatus.REJECTED)]


def test_duplicate_calls_are_suppressed() -> None:
    r, _ = router()

    async def run() -> tuple[ToolResult, ToolResult]:
        first = await r.handle(call("echo", {"text": "same"}, call_id="a"))
        second = await r.handle(call("echo", {"text": "same"}, call_id="b"))
        return first, second

    first, second = asyncio.run(run())
    assert first.status is ToolStatus.OK
    assert second.status is ToolStatus.REJECTED and "duplicate" in second.content


def test_tool_timeout_is_a_structured_result() -> None:
    r, _ = router()
    result = asyncio.run(r.handle(call("fake_slow", {"text": "x"})))
    assert result.status is ToolStatus.TIMEOUT and result.code is ErrorCode.TOOL_TIMEOUT


def test_result_size_is_capped() -> None:
    async def big(arguments: Any) -> str:
        return "x" * (MAX_RESULT_CHARS * 3)

    rec = Recorder()
    r = ToolRouter(
        ToolRegistry([support.tool("big", executor=big)]), TurnToolBroker(), AuthorizationContext(), rec
    )
    result = asyncio.run(r.handle(call("big", {"text": "x"})))
    assert len(result.content) == MAX_RESULT_CHARS


def test_native_tool_round_trip_through_the_broker() -> None:
    r, rec = router()

    async def run() -> ToolResult:
        task = asyncio.create_task(r.handle(call("fake_native_echo", {"text": "synthetic"})))
        while not any(isinstance(e, ToolRequestEvent) for e in rec.events):
            await asyncio.sleep(0)
        assert not r.broker.deliver_native("other-call", True, "wrong call")
        assert r.broker.deliver_native("c1", True, "native: synthetic")
        assert not r.broker.deliver_native("c1", True, "delivered twice")
        return await task

    result = asyncio.run(run())
    assert result == ToolResult("c1", "fake_native_echo", ToolStatus.OK, "native: synthetic")
    assert rec.events[:2] == [
        ToolStartedEvent("c1", "fake_native_echo"),
        ToolRequestEvent("c1", "fake_native_echo", {"text": "synthetic"}),
    ]


def test_native_tool_without_answer_times_out() -> None:
    registry = ToolRegistry(
        [support.tool("native_quiet", location=Location.NATIVE, executor=None, timeout=0.05)]
    )
    rec = Recorder()
    r = ToolRouter(registry, TurnToolBroker(), AuthorizationContext(), rec)
    result = asyncio.run(r.handle(call("native_quiet", {"text": "x"})))
    assert result.status is ToolStatus.TIMEOUT


def _confirmation_flow(answer: tuple[str, bool] | None) -> tuple[ToolResult, Recorder, list[Any]]:
    support.state_changes.clear()
    r, rec = router(confirmation_timeout=0.2)

    async def run() -> ToolResult:
        task = asyncio.create_task(r.handle(call("fake_state_change", {"text": "synthetic"})))
        while not any(isinstance(e, ConfirmationRequiredEvent) for e in rec.events):
            await asyncio.sleep(0)
        event = next(e for e in rec.events if isinstance(e, ConfirmationRequiredEvent))
        assert event.arguments == {"text": "synthetic"}
        assert event.arguments_sha256 == sha256_hex('{"text":"synthetic"}')
        if answer is not None:
            digest, approved = answer
            if digest != event.arguments_sha256:
                assert not r.broker.deliver_confirmation("c1", digest, approved)
            else:
                assert r.broker.deliver_confirmation("c1", digest, approved)
        return await task

    result = asyncio.run(run())
    return result, rec, list(support.state_changes)


def test_confirmed_call_executes_exactly_the_confirmed_arguments() -> None:
    result, _, changes = _confirmation_flow((sha256_hex('{"text":"synthetic"}'), True))
    assert result.status is ToolStatus.OK
    assert changes == [{"text": "synthetic"}]


def test_confirmation_with_a_different_argument_hash_is_refused() -> None:
    result, _, changes = _confirmation_flow((sha256_hex('{"text":"something else"}'), True))
    assert result.status is ToolStatus.DECLINED and result.code is ErrorCode.CONFIRMATION_DECLINED
    assert changes == []


def test_declined_or_unanswered_confirmation_executes_nothing() -> None:
    for answer in ((sha256_hex('{"text":"synthetic"}'), False), None):
        result, _, changes = _confirmation_flow(answer)
        assert result.status is ToolStatus.DECLINED
        assert changes == []


def test_consequential_call_while_locked_is_refused_without_prompt() -> None:
    support.state_changes.clear()
    r, rec = router(AuthorizationContext(unlocked=False))
    result = asyncio.run(r.handle(call("fake_state_change", {"text": "x"})))
    assert result.status is ToolStatus.REJECTED
    assert not any(isinstance(e, ConfirmationRequiredEvent) for e in rec.events)
    assert support.state_changes == []


def test_broker_cancel_all_cancels_pending_waits() -> None:
    r, rec = router()

    async def run() -> None:
        task = asyncio.create_task(r.handle(call("fake_native_echo", {"text": "x"})))
        while not any(isinstance(e, ToolRequestEvent) for e in rec.events):
            await asyncio.sleep(0)
        r.broker.cancel_all()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())


def test_canonical_arguments_match_the_shared_vector() -> None:
    from pathlib import Path

    vector = json.loads(
        (Path(__file__).parents[1] / "vectors" / "tool-arguments-v1.json").read_text(encoding="utf-8")
    )
    for case in vector["cases"]:
        assert canonical_arguments(case["arguments"]) == case["canonical"]
        assert sha256_hex(case["canonical"]) == case["sha256"]
