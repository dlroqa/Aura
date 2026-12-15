"""Memory provider interface (ADR-0015 §5; M1A component A6).

Memory is independent of inference (AGENTS.md): the harness asks a ``MemoryProvider`` for items and
places them in the context as delimited, untrusted data. M1A ships only the null provider (production)
and a deterministic fake (tests). Basic user-confirmed memories are M1B (B2); Lite Memory (M4) and
Memorilla (M7) will be further implementations. No runtime dependency on any of them.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class MemoryQuery:
    conversation_id: str
    text: str
    limit: int = 5


@dataclass(frozen=True)
class MemoryItem:
    id: str
    text: str
    source: str


class MemoryProvider(Protocol):
    async def retrieve(self, query: MemoryQuery) -> Sequence[MemoryItem]: ...


class NullMemoryProvider:
    """The M1A production provider: no memory."""

    async def retrieve(self, query: MemoryQuery) -> Sequence[MemoryItem]:
        return ()


@dataclass
class FakeMemoryProvider:
    """Deterministic: returns stored items whose text shares a word with the query (synthetic data)."""

    items: Sequence[MemoryItem] = ()

    async def retrieve(self, query: MemoryQuery) -> Sequence[MemoryItem]:
        words = {w.lower() for w in query.text.split() if len(w) > 2}
        hits = [item for item in self.items if words & {w.lower() for w in item.text.split()}]
        return tuple(hits[: query.limit])
