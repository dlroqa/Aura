"""Turn orchestration (ADR-0012 §3, ADR-0015, ADR-0016 §3; M1A components A1, A2, A12).

A turn runs as its **own task** that writes events to a queue; the HTTP stream only reads that queue.
So anything that must stop a turn — the cancel route, a client disconnect, the lease timer (ADR-0014
§4), revocation — cancels the **turn task** directly, even when the upstream produces no events.

Turn states: started → streaming ⇄ tool round → exactly one terminal outcome:
``complete`` (``TurnCompleted``), ``partial``/``failed`` (``TurnFailed`` with an error code) or
``cancelled`` (``TurnFailed`` with ``cancelled``, ``lease_expired`` or ``unauthorized``). The outcome is
persisted (shielded from cancellation) **before** the terminal event is queued.

**Committed terminal (KI-043, ADR-0014 §4 rev. 2.3).** Once the turn's loop has ended (the adapter is
closed, so no further output can be produced) the terminal outcome is fixed synchronously in
``ActiveTurn.committed_terminal``, before the outcome is persisted. From then on an ordinary cancellation
is not applied and cannot replace the selected reason, and the lease can no longer be renewed. The flag
does **not** mean the outcome was stored: if persisting fails, the terminal event reports the storage
failure instead. Security stops after that point are still recorded (``lease_expired``, revocation) and
stay authoritative for renewal answers.

Limits: message size, context budget, reply size, whole-turn deadline, one in-flight turn per
conversation (``turn_in_progress``), per-device turn rate (``rate_limited``), ≤ 3 tool rounds × ≤ 4
calls per round, tools offered only to adapters with structured tool support (ADR-0016 §7).
Logs carry ids, timings and outcomes only, never content.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import logging
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from contextlib import aclosing
from dataclasses import dataclass, field
from enum import StrEnum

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

#: Ended-turn records (KI-043, ADR-0014 §4 rev. 2.2): a renewal or cancel that races a turn's end is
#: answered ``turn_ended`` / ``lease_expired`` instead of ``not_found``. Monotonic TTL, read from
#: ``TurnManager.clock`` at call time; strict caps with oldest-first eviction (eviction may happen before
#: the TTL); an expired or evicted record answers the existing ``not_found``. Ids, outcome and end time
#: only, never content or credentials. A record never holds, extends or resurrects a lease.
ENDED_TURN_TTL = 60.0
ENDED_TURN_MAX_PER_DEVICE = 128
ENDED_TURN_MAX = 1024


class EndedOutcome(StrEnum):
    ENDED = "turn_ended"
    LEASE_EXPIRED = "lease_expired"


@dataclass(frozen=True, slots=True)
class EndedTurn:
    turn_id: str
    conversation_id: str
    device_id: str
    outcome: EndedOutcome
    ended_at: float


#: Allow-list of terminal failure codes that count as a legitimate end (``turn_ended``; ADR-0014 §4
#: rev. 2.2): ``cancelled`` (cancel route or client disconnect), ``turn_deadline``, ``provider_*``,
#: ``stream_interrupted`` and ``storage_*``. ``unauthorized`` is never an ordinary end, ``lease_expired``
#: has its own answer, and any other or future code is not allow-listed (fail closed → ``not_found``).
ENDED_FAILURE_CODES = frozenset(
    {
        ErrorCode.CANCELLED,
        ErrorCode.TURN_DEADLINE,
        ErrorCode.PROVIDER_UNAVAILABLE,
        ErrorCode.PROVIDER_TIMEOUT,
        ErrorCode.PROVIDER_AUTH,
        ErrorCode.PROVIDER_MISCONFIGURED,
        ErrorCode.STREAM_INTERRUPTED,  # also the server-detected KI-046 path
        ErrorCode.STORAGE_FULL,
        ErrorCode.STORAGE_UNAVAILABLE,
    }
)
#: Stops that stay authoritative after the terminal is committed (recorded, never turned into an end).
SECURITY_STOP_CODES = frozenset({ErrorCode.LEASE_EXPIRED, ErrorCode.UNAUTHORIZED})


def ended_outcome(turn: ActiveTurn, terminal: TurnCompleted | TurnFailed | None) -> EndedOutcome | None:
    """How a renewal or cancel for the device's own turn that has passed the irreversible point is
    answered: security stops first, then the allow-list; None = the existing ``not_found`` refusal."""
    if turn.revoked or turn.cancel_code == ErrorCode.UNAUTHORIZED:
        return None
    if turn.cancel_code == ErrorCode.LEASE_EXPIRED:
        return EndedOutcome.LEASE_EXPIRED
    if isinstance(terminal, TurnCompleted):
        return EndedOutcome.ENDED
    if isinstance(terminal, TurnFailed) and terminal.code in ENDED_FAILURE_CODES:
        return EndedOutcome.ENDED
    return None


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
    #: The terminal outcome fixed at the irreversible point (see the module docstring). Set
    #: synchronously after the adapter closed and before persistence; it does NOT mean "persisted".
    committed_terminal: TurnCompleted | TurnFailed | None = None
    #: Set by ``TurnManager.cancel_device`` (revocation): such a turn is never recorded as ended.
    revoked: bool = False

    @property
    def done(self) -> bool:
        return self.outcome is not None

    def cancel(self, code: ErrorCode = ErrorCode.CANCELLED) -> bool:
        """Stops the turn task (upstream included). Returns False if it already ended or its terminal
        is already committed: an ordinary cancellation then changes nothing, while a security stop
        (``lease_expired``, ``unauthorized``) is still recorded without replacing the terminal."""
        if self.done or self.task is None or self.task.done():
            return False
        if self.committed_terminal is not None:
            if code in SECURITY_STOP_CODES and self.cancel_code is None:
                self.cancel_code = code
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
    #: True while the device's token is valid (KI-043: no ended-turn answer for an invalid device).
    device_valid: Callable[[str], bool] = lambda _: True
    _by_conversation: dict[str, ActiveTurn] = field(default_factory=dict)
    _by_id: dict[str, ActiveTurn] = field(default_factory=dict)
    _rate: RateLimiter | None = None
    _ended: OrderedDict[str, EndedTurn] = field(default_factory=OrderedDict)
    _ended_by_device: dict[str, OrderedDict[str, None]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._rate = RateLimiter(self.limits.turns_per_minute, self.clock)

    # --- queries ---

    def get(self, turn_id: str) -> ActiveTurn | None:
        return self._by_id.get(turn_id)

    def get_by_conversation(self, conversation_id: str) -> ActiveTurn | None:
        return self._by_conversation.get(conversation_id)

    def ended(self, turn_id: str, conversation_id: str, device_id: str) -> EndedOutcome | None:
        """The outcome of the device's own recently ended turn, else None (unknown, other device or
        conversation, expired, evicted, revoked or invalid device)."""
        self._expire_ended(self.clock())
        record = self._ended.get(turn_id)
        if record is None or record.conversation_id != conversation_id or record.device_id != device_id:
            return None
        return record.outcome if self._device_ok(device_id) else None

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
            turn.revoked = True
            turn.cancel(code)
        self._forget_device_records(device_id)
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

    # --- ended-turn records (KI-043) ---

    def _device_ok(self, device_id: str) -> bool:
        try:
            return self.device_valid(device_id)
        except Exception:  # an unreadable token store fails closed (no record, no answer)
            return False

    def _forget_record(self, turn_id: str) -> None:
        record = self._ended.pop(turn_id, None)
        if record is None:
            return
        own = self._ended_by_device.get(record.device_id)
        if own is not None:
            own.pop(turn_id, None)
            if not own:
                del self._ended_by_device[record.device_id]

    def _forget_device_records(self, device_id: str) -> None:
        for turn_id in list(self._ended_by_device.get(device_id, ())):
            self._forget_record(turn_id)

    def _expire_ended(self, now: float) -> None:
        while self._ended:
            oldest = next(iter(self._ended.values()))
            if now - oldest.ended_at < ENDED_TURN_TTL:
                return
            self._forget_record(oldest.turn_id)

    def _record_ended(self, turn: ActiveTurn, terminal: TurnCompleted | TurnFailed) -> None:
        """Synchronous; called in the same step as ``outcome``/``_release`` (no await in between)."""
        outcome = ended_outcome(turn, terminal)
        if outcome is None or not self._device_ok(turn.device_id):
            return
        now = self.clock()
        self._expire_ended(now)
        while len(self._ended_by_device.get(turn.device_id, ())) >= ENDED_TURN_MAX_PER_DEVICE:
            self._forget_record(next(iter(self._ended_by_device[turn.device_id])))
        while len(self._ended) >= ENDED_TURN_MAX:
            self._forget_record(next(iter(self._ended)))
        self._ended[turn.id] = EndedTurn(turn.id, turn.conversation_id, turn.device_id, outcome, now)
        self._ended_by_device.setdefault(turn.device_id, OrderedDict())[turn.id] = None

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
        # KI-046: whatever is raised below, the turn gets exactly one terminal event, is released (and
        # recorded) and its stream gets the end marker. The defaults apply only if ``_drive`` escapes.
        status: str = "failed"
        terminal: TurnCompleted | TurnFailed = TurnFailed(ErrorCode.STREAM_INTERRUPTED)
        try:
            status, terminal = await self._drive(turn, adapter, timeouts, initial, profile_id, model)
        finally:
            if turn.committed_terminal is None:
                turn.committed_terminal = terminal
            turn.outcome = status
            try:
                self._record_ended(turn, terminal)
                self._release(turn)
            finally:
                turn.events.put_nowait(terminal)
                turn.events.put_nowait(None)

    async def _drive(
        self,
        turn: ActiveTurn,
        adapter: InferenceAdapter,
        timeouts: Timeouts,
        initial: tuple[ChatMessage, ...],
        profile_id: str | None,
        model: str | None,
    ) -> tuple[str, TurnCompleted | TurnFailed]:
        started = self.clock()
        text: list[str] = []
        reply_chars = 0
        finish: str | None = None
        usage: Usage | None = None
        failure: ErrorCode | None = None
        cancelled = False

        async def emit(event: TurnEvent) -> None:
            turn.events.put_nowait(event)

        deadline = asyncio.timeout(self.limits.turn_deadline)
        await emit(TurnStarted(turn.conversation_id, turn.id))
        try:
            if turn.cancel_code is not None:
                raise asyncio.CancelledError  # cancelled before the task's first step
            offer_tools = adapter.capabilities().structured_tools and len(self.tools) > 0
            router = ToolRouter(self.tools, turn.broker, AuthorizationContext(), emit)
            async with deadline:
                messages = list(initial)
                for round_number in range(1, MAX_ROUNDS + 2):
                    tools_now = offer_tools and round_number <= MAX_ROUNDS
                    request = InferenceRequest(tuple(messages), tools=self.tools.specs() if tools_now else ())
                    calls: list[ToolCallRequested] = []
                    round_text: list[str] = []
                    finish = None
                    # Closed deterministically on every exit (break, error, cancel) before the terminal
                    # is committed: the adapter has closed and can produce no further output (KI-043).
                    upstream = guarded_stream(adapter, request, timeouts, self.clock)
                    async with aclosing(upstream) as events:
                        async for event in events:
                            if turn.cancel_code is not None:
                                # R-2 item C: the adapter suppressed the cancellation; stop consuming.
                                raise asyncio.CancelledError
                            if deadline.expired():
                                raise TimeoutError  # same for the turn deadline (gate-1 finding F1)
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
        except Exception as err:
            # KI-046: anything unexpected (adapter, router, setup) still ends the turn through the path
            # below (persisted outcome, release, exactly one terminal event). A stop already under way
            # keeps its reason (an adapter may turn the CancelledError of a cancel or of the turn
            # deadline into another exception). Type only: an exception message may carry content.
            log.warning("turn %s: unexpected %s", turn.id, type(err).__name__)
            if turn.cancel_code is not None:
                cancelled, failure = True, turn.cancel_code
            elif deadline.expired():
                failure = ErrorCode.TURN_DEADLINE
            else:
                failure = ErrorCode.STREAM_INTERRUPTED
        finally:
            turn.broker.cancel_all()
        if turn.cancel_code is not None and not cancelled:
            # R-2 item C: the cancellation was swallowed (an adapter contract violation) and the stream
            # still ended; the stop reason wins over the ordinary completion or failure.
            cancelled, failure = True, turn.cancel_code
        elif not cancelled and failure is None and deadline.expired():
            failure = ErrorCode.TURN_DEADLINE  # the deadline's cancellation was swallowed (finding F1)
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
        # The irreversible point (KI-043): synchronous, the adapter is closed, nothing was awaited since
        # the loop ended. Not "persisted": a storage failure below still replaces the terminal event.
        turn.committed_terminal = terminal
        # R-2 item B: the write runs as its own task and the turn waits for it, however often it is
        # cancelled meanwhile, so the turn is never released and its terminal never queued before the
        # outcome is stored (or its storage failure is known and reported).
        write = asyncio.ensure_future(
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
        while not write.done():
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait({write})
        try:
            write.result()
        except asyncio.CancelledError:  # the write task itself was cancelled (shutdown): not known stored
            log.warning("turn %s: persisting the outcome was cancelled", turn.id)
            terminal = TurnFailed(ErrorCode.STORAGE_UNAVAILABLE)
        except Exception as err:
            # R-2 item E: type only; an exception's text (and a traceback) may carry paths or content.
            log.error("turn %s: persisting the outcome failed (%s)", turn.id, type(err).__name__)
            terminal = TurnFailed(
                ErrorCode.STORAGE_FULL if is_storage_full(err) else ErrorCode.STORAGE_UNAVAILABLE
            )
        log.info("turn %s ended: %s %s", turn.id, status, error or finish or "")
        return status, terminal
