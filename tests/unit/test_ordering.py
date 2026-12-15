"""KI-035 regression tests: conversation and message order must not depend on wall-clock timestamps.

Original failure: CI run 49667759542 (`0ac6f35`), ``test_repository_round_trip_delete_one_and_delete_all``
— two conversations updated within the same millisecond were listed in random-UUID order. The fix
(schema migration 2, ADR-0013 schema revision addendum) orders by persisted sequences.

These tests use only the repository and turn APIs (no reference to the new columns), so they run
unchanged against the pre-fix code. The clock is frozen or moved backwards on purpose, and ids are
handed out in ascending order so that the pre-fix tie-breakers (``id`` ascending, user rows before
assistant rows) give a deterministic wrong answer instead of a 50 % one. Synthetic text only.
"""

from __future__ import annotations

import asyncio
import itertools
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from aura_server.harness import repository
from aura_server.harness.turns import TurnManager
from aura_server.inference import Timeouts
from aura_server.inference.fake import FakeAdapter
from aura_server.storage import AsyncDatabase, Database

TIMEOUTS = Timeouts(first_event=2.0, idle=2.0, total=10.0)
FROZEN = "2026-12-15T22:52:39.000Z"


@pytest.fixture(autouse=True)
def ascending_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    counter = itertools.count(1)
    monkeypatch.setattr(repository, "new_id", lambda: f"{next(counter):032x}")


def freeze_clock(monkeypatch: pytest.MonkeyPatch, stamp: str = FROZEN) -> None:
    monkeypatch.setattr(repository, "now_iso", lambda: stamp)


def backward_clock(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every call returns a timestamp one second *earlier* than the previous one (clock stepped back).
    Returns the list of stamps handed out, so tests can check that stored timestamps are not rewritten."""
    issued: list[str] = []
    seconds = itertools.count(59, -1)

    def stamp() -> str:
        value = f"2026-12-15T22:52:{next(seconds):02d}.000Z"
        issued.append(value)
        return value

    monkeypatch.setattr(repository, "now_iso", stamp)
    return issued


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database.open(tmp_path / "aura.db")
    try:
        yield database
    finally:
        database.close()


def listed(db: Database) -> list[str]:
    return [c.id for c in repository.list_conversations(db)]


def say(db: Database, conversation_id: str, turn: str, text: str) -> None:
    repository.add_message(db, conversation_id, turn, "user", f"{text}?", "complete")
    repository.add_message(db, conversation_id, turn, "assistant", f"{text}!", "complete")


def contents(db: Database, conversation_id: str) -> list[str]:
    found = repository.get_conversation(db, conversation_id)
    assert found is not None
    return [m.content for m in found[1]]


def new(db: Database) -> str:
    return repository.create_conversation(db, "synthetic").id


@pytest.mark.parametrize("clock", [freeze_clock, backward_clock], ids=["identical", "backward"])
def test_conversations_are_listed_by_latest_activity(
    db: Database, monkeypatch: pytest.MonkeyPatch, clock: Callable[[pytest.MonkeyPatch], object]
) -> None:
    clock(monkeypatch)
    a, b, c = new(db), new(db), new(db)
    repository.add_message(db, a, "t1", "user", "a", "complete")
    repository.add_message(db, c, "t2", "user", "c", "complete")
    repository.add_message(db, b, "t3", "user", "b", "complete")
    assert listed(db) == [b, c, a]


@pytest.mark.parametrize("clock", [freeze_clock, backward_clock], ids=["identical", "backward"])
def test_turns_keep_user_assistant_order(
    db: Database, monkeypatch: pytest.MonkeyPatch, clock: Callable[[pytest.MonkeyPatch], object]
) -> None:
    clock(monkeypatch)
    cid = new(db)
    for n in (1, 2, 3):
        say(db, cid, f"t{n}", f"turn {n}")
    assert contents(db, cid) == ["turn 1?", "turn 1!", "turn 2?", "turn 2!", "turn 3?", "turn 3!"]
    found = repository.get_conversation(db, cid)
    assert found is not None
    assert [(m.role, m.turn_id) for m in found[1]] == [
        (role, f"t{n}") for n in (1, 2, 3) for role in ("user", "assistant")
    ]


def test_backward_clock_does_not_rewrite_stored_timestamps(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    issued = backward_clock(monkeypatch)
    cid = new(db)
    say(db, cid, "t1", "first")
    found = repository.get_conversation(db, cid)
    assert found is not None
    conversation, messages = found
    assert [m.created_at for m in messages] == issued[1:3]  # wall-clock values as given, in write order
    assert conversation.created_at == issued[0] and conversation.updated_at == issued[2]


def test_interleaved_activity_across_conversations(db: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    freeze_clock(monkeypatch)
    a, b = new(db), new(db)
    say(db, a, "a1", "a one")
    say(db, b, "b1", "b one")
    say(db, a, "a2", "a two")
    assert listed(db) == [a, b]
    say(db, b, "b2", "b two")
    assert listed(db) == [b, a]
    assert contents(db, a) == ["a one?", "a one!", "a two?", "a two!"]
    assert contents(db, b) == ["b one?", "b one!", "b two?", "b two!"]


def test_empty_conversations_are_ordered_with_active_ones(
    db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    freeze_clock(monkeypatch)
    a = new(db)
    say(db, a, "t1", "a")
    e = new(db)  # created after a's last message, still empty
    assert listed(db) == [e, a]
    say(db, a, "t2", "again")
    assert listed(db) == [a, e]
    f = new(db)
    assert listed(db) == [f, a, e]
    assert repository.list_conversations(db)[0].message_count == 0


@pytest.mark.parametrize("clock", [freeze_clock, backward_clock], ids=["identical", "backward"])
def test_limit_selects_the_newest_messages_oldest_first(
    db: Database, monkeypatch: pytest.MonkeyPatch, clock: Callable[[pytest.MonkeyPatch], object]
) -> None:
    clock(monkeypatch)
    cid = new(db)
    for n in range(1, 6):
        say(db, cid, f"t{n}", f"turn {n}")
    recent = repository.recent_messages(db, cid, limit=3)
    assert [m.content for m in recent] == ["turn 4!", "turn 5?", "turn 5!"]


@pytest.mark.parametrize("clock", [freeze_clock, backward_clock], ids=["identical", "backward"])
def test_context_assembly_receives_history_in_chronological_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, clock: Callable[[pytest.MonkeyPatch], object]
) -> None:
    clock(monkeypatch)
    adapter = FakeAdapter()

    async def scenario() -> list[tuple[str, str]]:
        database = AsyncDatabase(tmp_path / "aura.db")
        database.open_sync()
        turns = TurnManager(database)
        try:
            cid = (await database.run(lambda d: repository.create_conversation(d, "synthetic"))).id
            for text in ("first", "second", "third"):
                turn = await turns.start(cid, "dev", text, adapter, TIMEOUTS)
                while await turn.events.get() is not None:
                    pass
            found = await database.run(lambda d: repository.get_conversation(d, cid))
            assert found is not None
            return [(m.role, m.content) for m in found[1]]
        finally:
            await turns.cancel_all_and_wait()
            database.close()

    stored = asyncio.run(scenario())
    third = adapter.requests[2].messages
    assert [m.role for m in third] == ["system", "user", "assistant", "user", "assistant", "user"]
    assert [m.content for m in third if m.role == "user"] == ["first", "second", "third"]
    # The history handed to the model is exactly the stored history of the first two turns, in order.
    assert [(m.role, m.content) for m in third[1:5]] == stored[:4]
    assert [role for role, _ in stored] == ["user", "assistant"] * 3


def test_order_survives_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    freeze_clock(monkeypatch)
    path = tmp_path / "aura.db"
    db = Database.open(path)
    a, b = new(db), new(db)
    say(db, b, "t1", "b")
    say(db, a, "t2", "a")
    db.close()
    db = Database.open(path)
    try:
        assert listed(db) == [a, b]
        say(db, b, "t3", "b again")  # activity after the restart goes to the top
        assert listed(db) == [b, a]
        assert contents(db, b) == ["b?", "b!", "b again?", "b again!"]
    finally:
        db.close()


def test_order_survives_deleting_the_newest_and_vacuum(db: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    freeze_clock(monkeypatch)
    a, b, c = new(db), new(db), new(db)
    say(db, a, "t1", "a")
    say(db, b, "t2", "b")
    say(db, c, "t3", "c")
    assert repository.delete_conversation(db, c) is True  # the newest activity is gone
    assert listed(db) == [b, a]
    d = new(db)
    assert listed(db) == [d, b, a]
    say(db, a, "t4", "a again")
    assert listed(db) == [a, d, b]
    db.vacuum()
    assert listed(db) == [a, d, b]
    assert contents(db, a) == ["a?", "a!", "a again?", "a again!"]


def test_delete_all_then_new_conversations(db: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    freeze_clock(monkeypatch)
    for n in range(3):
        say(db, new(db), f"t{n}", "old")
    assert repository.delete_all(db) == 3
    assert listed(db) == []
    x, y = new(db), new(db)
    say(db, x, "t1", "x")
    assert listed(db) == [x, y]
    say(db, y, "t2", "y")
    say(db, y, "t3", "y again")
    assert listed(db) == [y, x]
    assert contents(db, y) == ["y?", "y!", "y again?", "y again!"]


def test_backup_restores_the_same_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    freeze_clock(monkeypatch)
    db = Database.open(tmp_path / "aura.db")
    try:
        a, b, c = new(db), new(db), new(db)
        say(db, c, "t1", "c")
        say(db, a, "t2", "a")
        say(db, a, "t3", "a again")
        before = (listed(db), contents(db, a))
        copy = db.backup(tmp_path / "backups" / "copy.db")
    finally:
        db.close()
    restored = Database.open(copy)
    try:
        assert (listed(restored), contents(restored, a)) == before
        assert before == ([a, c, b], ["a?", "a!", "a again?", "a again!"])
        say(restored, b, "t4", "b")  # the restored copy keeps allocating above its surviving values
        assert listed(restored) == [b, a, c]
    finally:
        restored.close()
