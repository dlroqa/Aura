"""Adapter-independent stream guard: timeouts and the retry rule (ADR-0011 §1, §2).

- **First-event**, **idle** (between events) and **total** timeouts from the provider profile. A timeout
  ends the attempt with ``provider_timeout``.
- **At most one retry**, only **before the first delta or tool call**, and only for retryable failures
  (connect errors, timeouts, upstream 429/5xx/malformed). Never after output (no duplicate text).
- The upstream iterator is always closed (``aclose``) on timeout, failure, completion or cancellation,
  so the adapter's ``async with`` / ``finally`` cleanup runs.
- An adapter that ends without a terminal event is ``stream_interrupted``.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing
from dataclasses import dataclass

from ..errors import ErrorCode
from .base import Completed, Event, Failed, InferenceAdapter, InferenceRequest


@dataclass(frozen=True)
class Timeouts:
    connect: float = 10.0
    first_event: float = 60.0
    idle: float = 60.0
    total: float = 300.0


MAX_ATTEMPTS = 2


async def guarded_stream(
    adapter: InferenceAdapter,
    request: InferenceRequest,
    timeouts: Timeouts,
    clock: Callable[[], float] = time.monotonic,
) -> AsyncGenerator[Event]:
    """Yields the adapter's events; always ends with exactly one ``Completed`` or ``Failed``."""
    deadline = clock() + timeouts.total
    for attempt in range(1, MAX_ATTEMPTS + 1):
        output_started = False
        retry = False
        async with aclosing(adapter.stream_chat(request)) as upstream:
            while True:
                limit = timeouts.idle if output_started else timeouts.first_event
                remaining = deadline - clock()
                if remaining <= 0:
                    yield Failed(ErrorCode.PROVIDER_TIMEOUT, True, before_output=not output_started)
                    return
                try:
                    async with asyncio.timeout(min(limit, remaining)):
                        event = await anext(upstream)
                except StopAsyncIteration:
                    yield Failed(ErrorCode.STREAM_INTERRUPTED, True, before_output=not output_started)
                    return
                except TimeoutError:
                    event = Failed(ErrorCode.PROVIDER_TIMEOUT, True, before_output=not output_started)
                if isinstance(event, Failed):
                    before = event.before_output and not output_started
                    if event.retryable and before and attempt < MAX_ATTEMPTS:
                        retry = True
                        break
                    yield Failed(event.code, event.retryable, before_output=before)
                    return
                if isinstance(event, Completed):
                    yield event
                    return
                output_started = True
                yield event
        if not retry:
            return
