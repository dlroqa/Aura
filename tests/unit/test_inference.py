"""Inference contract, fake adapter and stream guard (ADR-0011 §1; M1 acceptance A-3/A-4, server).

Everything here is synthetic: the fake adapter makes no network call.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from dataclasses import dataclass

import pytest

from aura_server.errors import ErrorCode
from aura_server.harness.leases import LEASE_SECONDS, TICK
from aura_server.harness.turns import Limits
from aura_server.inference import (
    ChatMessage,
    Completed,
    Event,
    Failed,
    InferenceRequest,
    TextDelta,
    Timeouts,
    ToolCallRequested,
    guarded_stream,
)
from aura_server.inference.fake import NAMED_SCRIPTS, FakeAdapter, FakeFailure, FakeScript, named_script

REQUEST = InferenceRequest(
    messages=(ChatMessage("system", "synthetic"), ChatMessage("user", "synthetic hello"))
)
FAST = Timeouts(first_event=1.0, idle=1.0, total=5.0)


def collect(adapter: FakeAdapter | object, timeouts: Timeouts = FAST) -> list[Event]:
    async def run() -> list[Event]:
        return [e async for e in guarded_stream(adapter, REQUEST, timeouts)]  # type: ignore[arg-type]

    return asyncio.run(run())


def text(events: list[Event]) -> str:
    return "".join(e.text for e in events if isinstance(e, TextDelta))


def test_default_script_streams_deltas_then_one_completion() -> None:
    adapter = FakeAdapter()
    events = collect(adapter)
    assert all(isinstance(e, TextDelta) for e in events[:-1])
    assert isinstance(events[-1], Completed) and events[-1].finish_reason == "stop"
    assert text(events).startswith("This is a synthetic reply")
    assert text(events).endswith("(context: 2 messages, 1 from the user)")
    assert adapter.opened == adapter.closed == 1
    assert adapter.requests == [REQUEST]


def test_tool_calls_are_requests_with_finish_reason_tool_calls() -> None:
    call = ToolCallRequested("c1", "echo", '{"text":"synthetic"}')
    events = collect(FakeAdapter(scripts=(FakeScript(deltas=(), tool_calls=(call,)),)))
    assert events == [call, Completed("tool_calls", events[-1].usage)]  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("failure", "code", "retryable"),
    [
        (FakeFailure.TIMEOUT, ErrorCode.PROVIDER_TIMEOUT, True),
        (FakeFailure.AUTH, ErrorCode.PROVIDER_AUTH, False),
        (FakeFailure.RATE_LIMIT, ErrorCode.PROVIDER_UNAVAILABLE, True),
        (FakeFailure.SERVER_ERROR, ErrorCode.PROVIDER_UNAVAILABLE, True),
        (FakeFailure.MALFORMED, ErrorCode.PROVIDER_UNAVAILABLE, True),
        (FakeFailure.DROP_WITHOUT_DONE, ErrorCode.STREAM_INTERRUPTED, True),
    ],
)
def test_failure_after_output_is_mapped_and_never_retried(
    failure: FakeFailure, code: ErrorCode, retryable: bool
) -> None:
    adapter = FakeAdapter(scripts=(FakeScript(failure=failure, fail_after=2),))
    events = collect(adapter)
    assert text(events) == "This is "  # partial text is kept (stored as partial by the harness)
    assert events[-1] == Failed(code, retryable, before_output=False)
    assert adapter.opened == adapter.closed == 1


def test_drop_with_done_is_a_normal_end() -> None:
    events = collect(FakeAdapter(scripts=(FakeScript(failure=FakeFailure.DROP_WITH_DONE, fail_after=3),)))
    assert text(events) == "This is a "
    assert isinstance(events[-1], Completed)


def test_retryable_failure_before_output_is_retried_once() -> None:
    adapter = FakeAdapter(scripts=(FakeScript(failure=FakeFailure.SERVER_ERROR), FakeScript()))
    events = collect(adapter)
    assert isinstance(events[-1], Completed)
    assert text(events).startswith("This is a synthetic reply")
    assert adapter.opened == adapter.closed == 2


def test_retry_happens_at_most_once() -> None:
    adapter = FakeAdapter(scripts=(FakeScript(failure=FakeFailure.RATE_LIMIT),))
    events = collect(adapter)
    assert events == [Failed(ErrorCode.PROVIDER_UNAVAILABLE, True, before_output=True)]
    assert adapter.opened == adapter.closed == 2


def test_non_retryable_failure_is_not_retried() -> None:
    adapter = FakeAdapter(scripts=(FakeScript(failure=FakeFailure.AUTH), FakeScript()))
    events = collect(adapter)
    assert events == [Failed(ErrorCode.PROVIDER_AUTH, False, before_output=True)]
    assert adapter.opened == 1


def test_first_event_timeout_retries_once_then_fails() -> None:
    adapter = FakeAdapter(scripts=(FakeScript(delay=0.5),))
    events = collect(adapter, Timeouts(first_event=0.05, idle=1.0, total=5.0))
    assert events == [Failed(ErrorCode.PROVIDER_TIMEOUT, True, before_output=True)]
    assert adapter.opened == adapter.closed == 2


def test_idle_timeout_after_output_closes_a_stalled_upstream() -> None:
    adapter = FakeAdapter(scripts=(FakeScript(failure=FakeFailure.STALL, fail_after=2),))
    events = collect(adapter, Timeouts(first_event=1.0, idle=0.05, total=5.0))
    assert text(events) == "This is "
    assert events[-1] == Failed(ErrorCode.PROVIDER_TIMEOUT, True, before_output=False)
    assert adapter.opened == adapter.closed == 1


def test_total_deadline_ends_a_slow_but_steady_stream() -> None:
    adapter = FakeAdapter(scripts=(FakeScript(deltas=tuple("abcdefghij"), delay=0.04),))
    events = collect(adapter, Timeouts(first_event=1.0, idle=1.0, total=0.15))
    assert isinstance(events[-1], Failed) and events[-1].code is ErrorCode.PROVIDER_TIMEOUT
    assert 0 < len(text(events)) < 10
    assert adapter.opened == adapter.closed == 1


def test_adapter_ending_without_terminal_event_is_interrupted() -> None:
    @dataclass
    class Truncating:
        def capabilities(self) -> object:
            return None

        async def stream_chat(self, request: InferenceRequest) -> AsyncGenerator[Event]:
            yield TextDelta("synthetic partial")

    events = collect(Truncating())
    assert events[-1] == Failed(ErrorCode.STREAM_INTERRUPTED, True, before_output=False)


def test_consumer_cancellation_closes_the_upstream() -> None:
    adapter = FakeAdapter(scripts=(named_script("slow"),))

    async def run() -> None:
        seen: list[Event] = []

        async def consume() -> None:
            async for event in guarded_stream(adapter, REQUEST, FAST):
                seen.append(event)

        task = asyncio.create_task(consume())
        while not seen:
            await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert adapter.opened == adapter.closed == 1


def test_every_named_script_exists() -> None:
    for name in NAMED_SCRIPTS:
        assert isinstance(named_script(name), FakeScript)
    with pytest.raises(ValueError):
        named_script("unknown")


def test_lease_probe_outlasts_the_m1_9_bound_within_the_production_limits() -> None:
    """M1-9: the probe must still be streaming well after grace (≈ 10 s) + lease + tick, so only the
    server's lease or revocation enforcement (or a cancel/disconnect, told apart by the stored error
    code) can end it early — and it must never need a relaxed production limit."""
    script = named_script("lease_probe")
    duration = script.delay * len(script.deltas)
    production, limits = Timeouts(), Limits()
    assert duration >= 3 * (10.0 + LEASE_SECONDS + TICK)  # ≈ 120 s against a ≈ 31 s bound
    assert script.delay < production.first_event and script.delay < production.idle
    assert duration < production.total and duration < limits.turn_deadline
    assert sum(len(d) for d in script.deltas) < limits.max_reply_chars
    assert script.failure is None and not script.tool_calls
