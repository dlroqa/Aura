"""Storage tiers and memory provider interfaces (ADR-0013 §8, §10; ADR-0015; M1 acceptance A-10)."""

from __future__ import annotations

import asyncio

import pytest

from aura_server.memory import FakeMemoryProvider, MemoryItem, MemoryQuery, NullMemoryProvider
from aura_server.storage.tiers import (
    ArchiveRecord,
    ArchiveUnavailableError,
    HotEntryTooLargeError,
    HotStore,
    NullArchiveStore,
    StorageManager,
)


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_hot_store_total_cap_evicts_least_recently_used() -> None:
    hot = HotStore(total_bytes=100, entry_bytes=60)
    hot.put("turn", "a", "A", size=40, ttl=60)
    hot.put("turn", "b", "B", size=40, ttl=60)
    assert hot.get("turn", "a") == "A"  # a is now more recent than b
    hot.put("turn", "c", "C", size=40, ttl=60)
    assert hot.get("turn", "b") is None
    assert hot.get("turn", "a") == "A" and hot.get("turn", "c") == "C"
    assert hot.used_bytes == 80 and hot.evictions == 1


def test_hot_store_entry_cap_is_enforced() -> None:
    hot = HotStore(total_bytes=100, entry_bytes=10)
    with pytest.raises(HotEntryTooLargeError):
        hot.put("turn", "big", "x", size=11, ttl=60)
    assert len(hot) == 0 and hot.used_bytes == 0


def test_hot_store_ttl_expires_entries() -> None:
    clock = Clock()
    hot = HotStore(clock=clock)
    hot.put("retrieval", "q", "result", size=6, ttl=300)
    clock.now = 299.9
    assert hot.get("retrieval", "q") == "result"
    clock.now = 300.0
    assert hot.get("retrieval", "q") is None
    assert hot.used_bytes == 0


def test_hot_store_replacing_a_key_keeps_accounting_exact() -> None:
    hot = HotStore(total_bytes=100)
    hot.put("n", "k", "v1", size=30, ttl=60)
    hot.put("n", "k", "v2", size=50, ttl=60)
    assert hot.get("n", "k") == "v2" and hot.used_bytes == 50 and len(hot) == 1


def test_hot_store_purges_by_namespace_and_predicate() -> None:
    hot = HotStore()
    hot.put("device:d1", "a", 1, size=1, ttl=60)
    hot.put("device:d1", "b", 2, size=1, ttl=60)
    hot.put("conversation:c1", "t", 3, size=1, ttl=60)
    assert hot.purge_namespace("device:d1") == 2
    assert hot.purge_where(lambda ns, key: ns == "conversation:c1") == 1
    assert len(hot) == 0 and hot.used_bytes == 0


def test_null_archive_is_never_required() -> None:
    archive = NullArchiveStore()
    assert archive.available() is False
    for operation in (
        archive.archive(ArchiveRecord("r", "sha", 1)),
        archive.restore("r"),
        archive.delete("r"),
    ):
        with pytest.raises(ArchiveUnavailableError):
            asyncio.run(operation)
    manager = StorageManager()
    assert manager.cold.available() is False and manager.warm is None


def test_memory_providers() -> None:
    query = MemoryQuery("c1", "a preference about tea")
    assert asyncio.run(NullMemoryProvider().retrieve(query)) == ()
    items = (
        MemoryItem("m1", "prefers green tea", "synthetic"),
        MemoryItem("m2", "lives near a synthetic park", "synthetic"),
    )
    assert asyncio.run(FakeMemoryProvider(items).retrieve(query)) == (items[0],)
