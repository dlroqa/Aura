"""Deterministic, scripted fake inference adapter (ADR-0011 §1). Used by every CI test and by the M1A
development deployment. Everything it produces is **synthetic**; it makes no network call.

Scripted failures mirror the cases the real adapter (M1B) must map: timeout, 401, 429, 5xx, malformed
chunk, connection drop without ``[DONE]`` (interrupted) and with ``[DONE]`` (normal end), plus a stall
that produces no events at all (for lease and idle-timeout tests).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from ..errors import ErrorCode
from .base import (
    Capabilities,
    Completed,
    Event,
    Failed,
    InferenceRequest,
    TextDelta,
    ToolCallRequested,
    Usage,
)


class FakeFailure(StrEnum):
    TIMEOUT = "timeout"
    AUTH = "auth"  # upstream 401
    RATE_LIMIT = "rate_limit"  # upstream 429
    SERVER_ERROR = "server_error"  # upstream 5xx
    MALFORMED = "malformed"  # unparseable chunk
    DROP_WITHOUT_DONE = "drop_without_done"
    DROP_WITH_DONE = "drop_with_done"
    STALL = "stall"  # never produces another event


_FAILURE_EVENTS: dict[FakeFailure, tuple[ErrorCode, bool]] = {
    FakeFailure.TIMEOUT: (ErrorCode.PROVIDER_TIMEOUT, True),
    FakeFailure.AUTH: (ErrorCode.PROVIDER_AUTH, False),
    FakeFailure.RATE_LIMIT: (ErrorCode.PROVIDER_UNAVAILABLE, True),
    FakeFailure.SERVER_ERROR: (ErrorCode.PROVIDER_UNAVAILABLE, True),
    FakeFailure.MALFORMED: (ErrorCode.PROVIDER_UNAVAILABLE, True),
    FakeFailure.DROP_WITHOUT_DONE: (ErrorCode.STREAM_INTERRUPTED, True),
}

DEFAULT_DELTAS: tuple[str, ...] = (
    "This ",
    "is ",
    "a ",
    "synthetic ",
    "reply ",
    "from ",
    "the ",
    "fake ",
    "provider.",
)


@dataclass(frozen=True)
class FakeScript:
    deltas: tuple[str, ...] = DEFAULT_DELTAS
    #: Seconds before each event.
    delay: float = 0.0
    failure: FakeFailure | None = None
    #: Number of deltas emitted before the failure.
    fail_after: int = 0
    tool_calls: tuple[ToolCallRequested, ...] = ()
    finish_reason: str = "stop"
    #: Append a deterministic summary of the received context (counts only, never content).
    describe_context: bool = True


@dataclass
class FakeAdapter:
    """``scripts`` are used one per call, in order; the last one repeats."""

    scripts: Sequence[FakeScript] = (FakeScript(),)
    capabilities_value: Capabilities = field(default_factory=lambda: Capabilities(structured_tools=True))
    opened: int = 0
    closed: int = 0
    requests: list[InferenceRequest] = field(default_factory=list)

    def capabilities(self) -> Capabilities:
        return self.capabilities_value

    def _script(self) -> FakeScript:
        index = min(self.opened, len(self.scripts) - 1)
        return self.scripts[index]

    def stream_chat(self, request: InferenceRequest) -> AsyncGenerator[Event]:
        script = self._script()
        self.opened += 1
        self.requests.append(request)
        return self._stream(script, request)

    async def _stream(self, script: FakeScript, request: InferenceRequest) -> AsyncGenerator[Event]:
        try:
            deltas = list(script.deltas)
            if script.describe_context and script.failure is None and not script.tool_calls:
                users = sum(1 for m in request.messages if m.role == "user")
                deltas.append(f" (context: {len(request.messages)} messages, {users} from the user)")
            emitted = 0
            for index, text in enumerate(deltas):
                if script.failure is not None and index == script.fail_after:
                    break
                if script.delay:
                    await asyncio.sleep(script.delay)
                yield TextDelta(text)
                emitted += 1
            if script.failure is FakeFailure.STALL:
                await asyncio.Event().wait()  # until cancelled
            if script.failure is not None and script.failure is not FakeFailure.DROP_WITH_DONE:
                code, retryable = _FAILURE_EVENTS[script.failure]
                if script.delay:
                    await asyncio.sleep(script.delay)
                yield Failed(code, retryable, before_output=emitted == 0)
                return
            for call in script.tool_calls:
                yield call
            finish = "tool_calls" if script.tool_calls else script.finish_reason
            yield Completed(finish, Usage(input_tokens=len(request.messages), output_tokens=emitted))
        finally:
            self.closed += 1


#: ``lease_probe``: 240 deltas × 0.5 s ≈ 120 s of streaming.
LEASE_PROBE_DELTAS = 240


def named_script(name: str) -> FakeScript:
    """Scripts selectable from a provider profile (``fake_script``) for manual and device testing."""
    if name == "default":
        return FakeScript()
    if name == "slow":  # about 20 s of streaming: time to cancel, lock or lose the network mid-reply
        return FakeScript(deltas=tuple(f"Synthetic sentence {i}. " for i in range(1, 41)), delay=0.5)
    if name == "lease_probe":
        # M1-9 only (server-enforced lease bound): about 120 s of steady output, so the reply is still
        # flowing long after the expected bound (class-key grace ≈ 10 s + LEASE 20 s + TICK 1 s). A turn
        # that ends earlier was ended by something else (lease, revocation, cancel, disconnect), and the
        # stored error code says which. Within the production limits: one delta every 0.5 s (idle 60 s),
        # 120 s < the total timeout and turn deadline (300 s), ≈ 6 KB < the reply cap (64 000 chars).
        return FakeScript(
            deltas=tuple(f"Synthetic probe sentence {i}. " for i in range(1, LEASE_PROBE_DELTAS + 1)),
            delay=0.5,
        )
    if name == "stall":
        return FakeScript(deltas=("Synthetic start. ",), failure=FakeFailure.STALL, fail_after=1)
    if name.startswith("fail_"):
        failure = FakeFailure(name.removeprefix("fail_"))
        return FakeScript(deltas=("Synthetic partial ", "text "), failure=failure, fail_after=2)
    raise ValueError(f"unknown fake script {name!r}")


NAMED_SCRIPTS: tuple[str, ...] = (
    "default",
    "slow",
    "lease_probe",
    "stall",
    *(f"fail_{f.value}" for f in FakeFailure),
)
