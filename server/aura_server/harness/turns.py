"""Turn orchestration (ADR-0012 §3, ADR-0015, ADR-0016 §3; M1A components A1, A2, A12).

A turn runs as its **own task** that writes events to a queue; the HTTP stream only reads that queue.
So anything that must stop a turn — the cancel route, a client disconnect, the lease timer (ADR-0014
§4), revocation — cancels the **turn task** directly, even when the upstream produces no events.

Turn states: started → streaming ⇄ tool round → exactly one terminal outcome:
``complete`` (``TurnCompleted``), ``partial``/``failed`` (``TurnFailed`` with an error code) or
``cancelled`` (``TurnFailed`` with ``cancelled``, ``lease_expired`` or ``unauthorized``). The outcome is
persisted (shielded from cancellation) **before** the terminal event is queued.

Limits: message size, context budget, reply size, whole-turn deadline, one in-flight turn per
conversation (``turn_in_progress``), per-device turn rate (``rate_limited``), ≤ 3 tool rounds × ≤ 4
calls per round, tools offered only to adapters with structured tool support (ADR-0016 §7).
Logs carry ids, timings and outcomes only, never content.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from ..errors import ErrorCode
from ..inference.base import (
    ChatMessage,
    Completed,
    Failed,
    InferenceAdapter,
    InferenceRequest,
    TextDelta,
    ToolCallRequested,
    Usage,
)
from ..inference.guard import Timeouts, guarded_stream
from ..memory import MemoryProvider, MemoryQuery, NullMemoryProvider
from ..storage import AsyncDatabase, is_storage_full
from ..storage.tiers import HotStore
from ..tools.registry import ToolRegistry
from ..tools.router import (
    MAX_CALLS_PER_ROUND,
    MAX_ROUNDS,
    AuthorizationContext,
    ToolEvent,
    ToolResult,
    ToolResultEvent,
    ToolRouter,
    ToolStatus,
    TurnToolBroker,
)
from . import repository
from .context import assemble

log = logging.getLogger("aura_server.turns")


@dataclass(frozen=True)
class Limits:
    max_message_chars: int = 8_000
    context_budget_chars: int = 24_000
    max_reply_chars: int = 64_000
    turn_deadline: float = 300.0
    turns_per_minute: int = 20


# --- events (serialised to SSE by the route layer, ADR-0012 §2) ---


@dataclass(frozen=True)
class TurnStarted:
    conversation_id: str
    turn_id: str


@dataclass(frozen=True)
class Delta:
    text: str


@dataclass(frozen=True)
class TurnCompleted:
    finish_reason: str
    latency_ms: int
    usage: Usage | None = None


@dataclass(frozen=True)
class TurnFailed:
    code: ErrorCode


TurnEvent = TurnStarted | Delta | ToolEvent | TurnCompleted | TurnFailed


class TurnRejectedError(Exception):
    """The turn was not started; nothing was persisted."""

    def __init__(self, code: ErrorCode, retry_after: int | None = None) -> None:
        super().__init__(code.value)
        self.code = code
        self.retry_after = retry_after


class RateLimiter:
    """Sliding one-minute window per key."""

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.per_minute = per_minute
        self.clock = clock
        self._hits: dict[str, deque[float]] = {}

    def check(self, key: str) -> int | None:
        """Records a hit and returns None, or returns the seconds to wait (hit not recorded)."""
        now = self.clock()
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - 60:
            hits.popleft()
        if len(hits) >= self.per_minute:
            return max(1, int(hits[0] + 60 - now + 0.999))
        hits.append(now)
        return None


@dataclass
class ActiveTurn:
    id: str
    conversation_id: str
    device_id: str
    events: asyncio.Queue[TurnEvent | None] = field(default_factory=asyncio.Queue)
    broker: TurnToolBroker = field(default_factory=TurnToolBroker)
    task: asyncio.Task[None] | None = None
    cancel_code: ErrorCode | None = None
    outcome: str | None = None
    #: Set on the task's first step. A task cancelled before that never runs its body (asyncio), so
    #: an early cancel only records the reason and ``_run`` honours it on entry.
    started: bool = False

    @property
    def done(self) -> bool:
        return self.outcome is not None

    def cancel(self, code: ErrorCode = ErrorCode.CANCELLED) -> bool:
        """Stops the turn task (upstream included). Returns False if it already ended."""
        if self.done or self.task is None or self.task.done():
            return False
        if self.cancel_code is None:
            self.cancel_code = code
        self.broker.cancel_all()
        if self.started:
            self.task.cancel()
        return True


@dataclass
class TurnManager:
    database: AsyncDatabase
    memory: MemoryProvider = field(default_factory=NullMemoryProvider)
    tools: ToolRegistry = field(default_factory=ToolRegistry)
    hot: HotStore = field(default_factory=HotStore)
    limits: Limits = field(default_factory=Limits)
    clock: Callable[[], float] = time.monotonic
    _by_conversation: dict[str, ActiveTurn] = field(default_factory=dict)
    _by_id: dict[str, ActiveTurn] = field(default_factory=dict)
    _rate: RateLimiter | None = None

    def __post_init__(self) -> None:
        self._rate = RateLimiter(self.limits.turns_per_minute, self.clock)

    # --- queries ---

    def get(self, turn_id: str) -> ActiveTurn | None:
        return self._by_id.get(turn_id)

    def get_by_conversation(self, conversation_id: str) -> ActiveTurn | None:
        return self._by_conversation.get(conversation_id)

    def busy(self, conversation_id: str | None = None) -> bool:
        if conversation_id is None:
            return bool(self._by_conversation)
        return conversation_id in self._by_conversation

    # --- control ---

    def cancel(self, turn_id: str, code: ErrorCode = ErrorCode.CANCELLED) -> bool:
        turn = self._by_id.get(turn_id)
        return turn.cancel(code) if turn else False

    def cancel_device(self, device_id: str, code: ErrorCode) -> int:
        """Revocation: stop every turn of a device and purge its hot state."""
        turns = [t for t in self._by_id.values() if t.device_id == device_id]
        for turn in turns:
            turn.cancel(code)
        self.hot.purge_namespace(f"device:{device_id}")
        return len(turns)

    async def cancel_all_and_wait(self, code: ErrorCode = ErrorCode.CANCELLED) -> None:
        turns = list(self._by_id.values())
        for turn in turns:
            turn.cancel(code)
        await asyncio.gather(*(t.task for t in turns if t.task is not None), return_exceptions=True)

    async def start(
        self,
        conversation_id: str,
        device_id: str,
        text: str,
        adapter: InferenceAdapter,
        timeouts: Timeouts,
        profile_id: str | None = None,
        model: str | None = None,
    ) -> ActiveTurn:
        text = text.strip()
        if not text or len(text) > self.limits.max_message_chars:
            raise TurnRejectedError(ErrorCode.INVALID_REQUEST)
        if conversation_id in self._by_conversation:
            raise TurnRejectedError(ErrorCode.TURN_IN_PROGRESS)
        assert self._rate is not None  # noqa: S101 (set in __post_init__)
        retry_after = self._rate.check(device_id)
        if retry_after is not None:
            raise TurnRejectedError(ErrorCode.RATE_LIMITED, retry_after)

        # Reserve the conversation before the first await, so a concurrent request sees 409.
        turn = ActiveTurn(repository.new_id(), conversation_id, device_id)
        self._by_conversation[conversation_id] = turn
        self._by_id[turn.id] = turn
        try:
            if not await self.database.run(lambda db: repository.conversation_exists(db, conversation_id)):
                raise TurnRejectedError(ErrorCode.NOT_FOUND)
            history = await self.database.run(lambda db: repository.recent_messages(db, conversation_id))
            memories = await self.memory.retrieve(MemoryQuery(conversation_id, text))
            budget = self.limits.context_budget_chars
            hint = adapter.capabilities().context_chars_hint
            if hint:
                budget = min(budget, hint)
            messages = assemble(history, text, budget_chars=budget, memories=memories)
            size = sum(len(m.content.encode("utf-8")) for m in messages)
            self.hot.put(f"device:{device_id}", turn.id, turn, size=size, ttl=self.limits.turn_deadline + 60)
            await self.database.run(
                lambda db: repository.add_message(
                    db,
                    conversation_id,
                    turn.id,
                    "user",
                    text,
                    "complete",
                    profile_id=profile_id,
                    device_id=device_id,
                )
            )
        except BaseException as err:
            self._release(turn)
            if is_storage_full(err):  # the user's message was not stored; nothing else was touched
                raise TurnRejectedError(ErrorCode.STORAGE_FULL) from err
            raise
        turn.task = asyncio.create_task(
            self._run(turn, adapter, timeouts, messages, profile_id, model), name=f"aura-turn-{turn.id}"
        )
        log.info("turn %s started (conversation %s, device %s)", turn.id, conversation_id, device_id)
        return turn

    def _release(self, turn: ActiveTurn) -> None:
        if self._by_conversation.get(turn.conversation_id) is turn:
            del self._by_conversation[turn.conversation_id]
        self._by_id.pop(turn.id, None)
        self.hot.delete(f"device:{turn.device_id}", turn.id)

    async def _run(
        self,
        turn: ActiveTurn,
        adapter: InferenceAdapter,
        timeouts: Timeouts,
        initial: tuple[ChatMessage, ...],
        profile_id: str | None,
        model: str | None,
    ) -> None:
        turn.started = True
        started = self.clock()
        text: list[str] = []
        reply_chars = 0
        finish: str | None = None
        usage: Usage | None = None
        failure: ErrorCode | None = None
        cancelled = False

        async def emit(event: TurnEvent) -> None:
            turn.events.put_nowait(event)

        offer_tools = adapter.capabilities().structured_tools and len(self.tools) > 0
        router = ToolRouter(self.tools, turn.broker, AuthorizationContext(), emit)
        await emit(TurnStarted(turn.conversation_id, turn.id))
        try:
            if turn.cancel_code is not None:
                raise asyncio.CancelledError  # cancelled before the task's first step
            async with asyncio.timeout(self.limits.turn_deadline):
                messages = list(initial)
                for round_number in range(1, MAX_ROUNDS + 2):
                    tools_now = offer_tools and round_number <= MAX_ROUNDS
                    request = InferenceRequest(tuple(messages), tools=self.tools.specs() if tools_now else ())
                    calls: list[ToolCallRequested] = []
                    round_text: list[str] = []
                    finish = None
                    async for event in guarded_stream(adapter, request, timeouts, self.clock):
                        if isinstance(event, TextDelta):
                            if reply_chars + len(event.text) > self.limits.max_reply_chars:
                                finish = "length"
                                break
                            reply_chars += len(event.text)
                            text.append(event.text)
                            round_text.append(event.text)
                            await emit(Delta(event.text))
                        elif isinstance(event, ToolCallRequested):
                            calls.append(event)
                        elif isinstance(event, Completed):
                            finish, usage = event.finish_reason, event.usage
                        elif isinstance(event, Failed):
                            failure = event.code
                    if failure is not None or finish == "length" or not calls:
                        break
                    if not tools_now:
                        finish = "tool_limit"  # tools were not offered; a request now is not executed
                        break
                    messages.append(ChatMessage("assistant", "".join(round_text), tool_calls=tuple(calls)))
                    for index, call in enumerate(calls):
                        if index >= MAX_CALLS_PER_ROUND:
                            result = ToolResult(
                                call.id,
                                call.name,
                                ToolStatus.REJECTED,
                                "too many calls in one round",
                                ErrorCode.TOOL_REJECTED,
                            )
                            await emit(ToolResultEvent(call.id, call.name, result.status))
                        else:
                            result = await router.handle(call)
                        messages.append(result.as_model_message())
                        router.context = dataclasses.replace(router.context, tainted=True)
        except TimeoutError:
            failure = ErrorCode.TURN_DEADLINE
        except asyncio.CancelledError:
            cancelled = True
            failure = turn.cancel_code or ErrorCode.CANCELLED
        finally:
            turn.broker.cancel_all()
        content = "".join(text)
        terminal: TurnCompleted | TurnFailed
        if cancelled:
            status, terminal = "cancelled", TurnFailed(failure or ErrorCode.CANCELLED)
        elif failure is not None:
            status, terminal = ("partial" if content else "failed"), TurnFailed(failure)
        else:
            latency = int((self.clock() - started) * 1000)
            status, terminal = "complete", TurnCompleted(finish or "stop", latency, usage)
        error = failure.value if failure is not None else None
        try:
            await asyncio.shield(
                self.database.run(
                    lambda db: repository.add_message(
                        db,
                        turn.conversation_id,
                        turn.id,
                        "assistant",
                        content,
                        status,
                        profile_id=profile_id,
                        model=model,
                        finish_reason=finish if status == "complete" else None,
                        error_code=error,
                        device_id=turn.device_id,
                    )
                )
            )
        except asyncio.CancelledError:
            pass  # cancelled again while persisting: the shielded write still completes
        except Exception as err:
            log.exception("turn %s: persisting the outcome failed", turn.id)
            terminal = TurnFailed(
                ErrorCode.STORAGE_FULL if is_storage_full(err) else ErrorCode.STORAGE_UNAVAILABLE
            )
        turn.outcome = status
        self._release(turn)
        log.info("turn %s ended: %s %s", turn.id, status, error or finish or "")
        turn.events.put_nowait(terminal)
        turn.events.put_nowait(None)
