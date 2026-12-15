"""Storage tiers (ADR-0013 §8, §10; M1A component A8): hot-tier store with caps, the cold-tier
``ArchiveStore`` interface with its null implementation, and the manager that holds the tiers.

- **Hot** = bounded in-memory state only, never written to disk: a total byte cap (default 32 MiB), a
  per-entry cap, a TTL per entry and LRU eviction. Purged on restart (process memory), on revocation
  (``purge_namespace``) and when the related records are deleted.
- **Warm** = the authoritative SQLite database (``database.py``); the only authority for every record.
- **Cold** = optional archive. Core operation never depends on it: the null implementation reports
  ``available() == False`` and refuses every operation.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from .database import AsyncDatabase

DEFAULT_TOTAL_BYTES = 32 * 1024 * 1024
DEFAULT_ENTRY_BYTES = 1024 * 1024


class HotEntryTooLargeError(ValueError):
    pass


@dataclass
class _Entry:
    value: object
    size: int
    expires: float


@dataclass
class HotStore:
    """In-memory LRU with total and per-entry byte caps and per-entry TTL. Keys are (namespace, key)."""

    total_bytes: int = DEFAULT_TOTAL_BYTES
    entry_bytes: int = DEFAULT_ENTRY_BYTES
    clock: Callable[[], float] = time.monotonic
    _entries: OrderedDict[tuple[str, str], _Entry] = field(default_factory=OrderedDict)
    _used: int = 0
    evictions: int = 0

    @property
    def used_bytes(self) -> int:
        return self._used

    def __len__(self) -> int:
        return len(self._entries)

    def put(self, namespace: str, key: str, value: object, size: int, ttl: float) -> None:
        if size > self.entry_bytes or size > self.total_bytes:
            raise HotEntryTooLargeError(f"hot entry of {size} bytes exceeds the cap")
        self._drop((namespace, key))
        self._expire()
        while self._used + size > self.total_bytes and self._entries:
            _, oldest = self._entries.popitem(last=False)
            self._used -= oldest.size
            self.evictions += 1
        self._entries[(namespace, key)] = _Entry(value, size, self.clock() + ttl)
        self._used += size

    def get(self, namespace: str, key: str) -> object | None:
        entry = self._entries.get((namespace, key))
        if entry is None:
            return None
        if entry.expires <= self.clock():
            self._drop((namespace, key))
            return None
        self._entries.move_to_end((namespace, key))
        return entry.value

    def delete(self, namespace: str, key: str) -> None:
        self._drop((namespace, key))

    def purge_namespace(self, namespace: str) -> int:
        keys = [k for k in self._entries if k[0] == namespace]
        for k in keys:
            self._drop(k)
        return len(keys)

    def purge_where(self, predicate: Callable[[str, str], bool]) -> int:
        keys = [k for k in self._entries if predicate(*k)]
        for k in keys:
            self._drop(k)
        return len(keys)

    def clear(self) -> None:
        self._entries.clear()
        self._used = 0

    def _drop(self, key: tuple[str, str]) -> None:
        entry = self._entries.pop(key, None)
        if entry is not None:
            self._used -= entry.size

    def _expire(self) -> None:
        now = self.clock()
        for k in [k for k, e in self._entries.items() if e.expires <= now]:
            self._drop(k)


class ArchiveUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class ArchiveRecord:
    record_id: str
    checksum: str
    size: int


class ArchiveStore(Protocol):
    """Cold tier (ADR-0013 §10, M1B/O-5). The server never holds iCloud credentials; a real
    implementation is phone-bridged. Core operation must work when ``available()`` is False."""

    def available(self) -> bool: ...

    async def archive(self, record: ArchiveRecord) -> None: ...

    async def restore(self, record_id: str) -> ArchiveRecord: ...

    async def delete(self, record_id: str) -> None: ...


class NullArchiveStore:
    def available(self) -> bool:
        return False

    async def archive(self, record: ArchiveRecord) -> None:
        raise ArchiveUnavailableError("no archive configured")

    async def restore(self, record_id: str) -> ArchiveRecord:
        raise ArchiveUnavailableError("no archive configured")

    async def delete(self, record_id: str) -> None:
        raise ArchiveUnavailableError("no archive configured")


@dataclass
class StorageManager:
    """Holds the three tiers. ``warm`` is None when no database is configured (no history)."""

    hot: HotStore = field(default_factory=HotStore)
    warm: AsyncDatabase | None = None
    cold: ArchiveStore = field(default_factory=NullArchiveStore)
