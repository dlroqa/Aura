"""Schema migration 2 (KI-035; ADR-0013 schema revision addendum): persisted ordering sequences.

A synthetic schema-v1 database is written the way the v1 repository wrote it (rowid = insertion order,
millisecond wall-clock timestamps, including identical and backward-moving ones), then migrated.
The container repeats the essential checks with the image's own SQLite (``tests/container/storage_check.py``).
"""

from __future__ import annotations

import sqlite3
import stat
from contextlib import closing
from pathlib import Path

import pytest

from aura_server.harness import repository
from aura_server.storage import Database, StorageError, is_storage_full
from aura_server.storage.database import connect, migrate, schema_version
from aura_server.storage.migrations import MIGRATIONS, Migration

CANARY = "AURA-SYNTHETIC-MIGRATION-CANARY-35d2"
T = "2026-12-15T10:00:0{}.000Z".format
EARLY = "2026-12-15T09:00:00.000Z"

# (conversation, turn, role, timestamp) in insertion (rowid) order, as the v1 code wrote them.
# - A and B: identical timestamps across conversations;
# - A's second turn: the wall clock moved backwards (t0 < t2);
# - C: an assistant row stored before its user row (not producible by the v1 code; checks that the
#   backfill keeps each turn's user message first).
V1_MESSAGES = (
    ("A", "a1", "user", T(1)),
    ("B", "b1", "user", T(1)),
    ("B", "b1", "assistant", T(1)),
    ("A", "a1", "assistant", T(2)),
    ("A", "a2", "user", T(0)),
    ("A", "a2", "assistant", T(0)),
    ("C", "c1", "assistant", T(3)),
    ("C", "c1", "user", T(3)),
)
# Conversations in insertion order: F and G stay empty; F is older than every message, G was created
# at T(2) (after A's last message by running-maximum time), E after everything.
V1_CONVERSATIONS = (("F", EARLY), ("A", T(0)), ("B", T(0)), ("C", T(0)), ("G", T(2)), ("E", T(5)))

# Expected best-effort reconstruction (ADR-0013 addendum §B), one shared sequence:
EXPECTED_MESSAGE_SEQ = {
    ("A", "a1", "user"): 2,
    ("B", "b1", "user"): 3,
    ("B", "b1", "assistant"): 4,
    ("A", "a1", "assistant"): 5,
    ("A", "a2", "user"): 6,
    ("A", "a2", "assistant"): 7,
    ("C", "c1", "user"): 9,
    ("C", "c1", "assistant"): 10,
}
EXPECTED_ACTIVITY = {"F": 1, "B": 4, "A": 7, "G": 8, "C": 10, "E": 11}


def write_v1_fixture(path: Path) -> list[str]:
    """Schema-v1 database with the rows above; returns its ``iterdump`` for later comparison."""
    conn = connect(path)
    migrate(conn, path, MIGRATIONS[:1])
    assert schema_version(conn) == 1
    for cid, created in V1_CONVERSATIONS:
        last = [ts for c, _, _, ts in V1_MESSAGES if c == cid]
        conn.execute(
            "INSERT INTO conversations (id, created_at, updated_at, title, profile_id)"
            " VALUES (?, ?, ?, ?, ?)",
            (cid, created, last[-1] if last else created, f"title {cid}", "synthetic"),
        )
    for n, (cid, turn, role, ts) in enumerate(V1_MESSAGES):
        conn.execute(
            "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at, model)"
            " VALUES (?, ?, ?, ?, ?, 'complete', ?, 'fake')",
            (f"m{n}", cid, turn, role, f"{CANARY} {cid} {turn} {role}", ts),
        )
    conn.commit()
    dump = list(conn.iterdump())
    conn.close()
    return dump


def activity(conn: sqlite3.Connection) -> dict[str, int]:
    return dict(conn.execute("SELECT id, activity_seq FROM conversations").fetchall())


def rows(conn: sqlite3.Connection, table: str, columns: str) -> list[tuple[object, ...]]:
    return conn.execute(f"SELECT {columns} FROM {table} ORDER BY id").fetchall()  # noqa: S608 (constants)


V1_CONVERSATION_COLUMNS = "id, created_at, updated_at, title, profile_id"
V1_MESSAGE_COLUMNS = (
    "id, conversation_id, turn_id, role, content, status, created_at, profile_id, model,"
    " finish_reason, error_code, device_id"
)


def test_v1_database_migrates_to_v2_with_a_deterministic_backfill(tmp_path: Path) -> None:
    path = tmp_path / "aura.db"
    write_v1_fixture(path)
    with closing(sqlite3.connect(path)) as v1:
        before_conversations = rows(v1, "conversations", V1_CONVERSATION_COLUMNS)
        before_messages = rows(v1, "messages", V1_MESSAGE_COLUMNS)

    db = Database.open(path)
    try:
        assert (db.report.schema_version_before, db.report.schema_version) == (1, 2)
        conn = db.conn
        # Nothing but the new columns changed: ids, timestamps, titles and content are kept as they were.
        assert rows(conn, "conversations", V1_CONVERSATION_COLUMNS) == before_conversations
        assert rows(conn, "messages", V1_MESSAGE_COLUMNS) == before_messages
        query = "SELECT conversation_id, turn_id, role, seq FROM messages"
        seqs = {(c, t, r): s for c, t, r, s in conn.execute(query)}
        assert seqs == EXPECTED_MESSAGE_SEQ
        assert activity(conn) == EXPECTED_ACTIVITY
        conn.rollback()

        # The repository reads the reconstructed order.
        assert [c.id for c in repository.list_conversations(db)] == ["E", "C", "G", "A", "B", "F"]
        found = repository.get_conversation(db, "A")
        assert found is not None
        assert [(m.turn_id, m.role) for m in found[1]] == [
            ("a1", "user"),
            ("a1", "assistant"),
            ("a2", "user"),
            ("a2", "assistant"),
        ]
        found = repository.get_conversation(db, "C")
        assert found is not None and [m.role for m in found[1]] == ["user", "assistant"]

        # New writes allocate above every migrated value and become the newest activity.
        repository.add_message(db, "F", "f1", "user", "synthetic new", "complete")
        assert [c.id for c in repository.list_conversations(db)][:2] == ["F", "E"]
        assert conn.execute("SELECT activity_seq FROM conversations WHERE id = 'F'").fetchone()[0] == 12
        conn.rollback()
    finally:
        db.close()


def test_v2_schema_constraints_indexes_and_foreign_keys(tmp_path: Path) -> None:
    path = tmp_path / "aura.db"
    write_v1_fixture(path)
    db = Database.open(path)
    try:
        conn = db.conn
        indexes = {
            name: (unique, columns)
            for name, unique, columns in conn.execute(
                'SELECT il.name, il."unique", group_concat(ii.name) FROM sqlite_schema s,'
                " pragma_index_list(s.name) il, pragma_index_info(il.name) ii"
                " WHERE s.type = 'table' GROUP BY il.name"
            )
        }
        assert indexes["conversations_by_activity"] == (1, "activity_seq")
        assert indexes["messages_by_conversation_seq"] == (1, "conversation_id,seq")
        assert "messages_by_conversation" not in indexes and "conversations_by_update" not in indexes
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_schema")}
        assert not {n for n in names if n.endswith("_v2")}
        assert conn.execute("SELECT count(*) FROM sqlite_temp_schema").fetchone()[0] == 0
        references = conn.execute(
            "SELECT \"table\", on_delete FROM pragma_foreign_key_list('messages')"
        ).fetchall()
        assert references == [("conversations", "CASCADE")]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA secure_delete").fetchone()[0] == 1
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
        conn.rollback()

        insert_message = (
            "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at, seq)"
            " VALUES (?, ?, 't', 'user', 'x', 'complete', 'now', ?)"
        )
        bad = [
            ("m-zero", "A", 0),  # positive only
            ("m-negative", "A", -3),
            ("m-null", "A", None),  # NOT NULL
            ("m-text", "A", "twelve"),  # STRICT INTEGER column
            ("m-duplicate", "A", 5),  # UNIQUE (conversation_id, seq): A already has 5
            ("m-orphan", "nope", 50),  # foreign key
        ]
        for row in bad:
            with pytest.raises(sqlite3.IntegrityError), db.transaction() as c:
                c.execute(insert_message, row)
        insert_conversation = (
            "INSERT INTO conversations (id, created_at, updated_at, activity_seq) VALUES (?, 'now', 'now', ?)"
        )
        # positive, NOT NULL, UNIQUE (E already has 11)
        for conversation_row in (("x0", 0), ("x-null", None), ("x-dup", 11)):
            with pytest.raises(sqlite3.IntegrityError), db.transaction() as c:
                c.execute(insert_conversation, conversation_row)

        # Cascade still works through the rewritten reference, and secure_delete leaves no copy of the
        # rebuilt tables' content in the file.
        assert repository.delete_conversation(db, "A") is True
        with db.transaction() as c:
            assert c.execute("SELECT count(*) FROM messages WHERE conversation_id = 'A'").fetchone()[0] == 0
        assert f"{CANARY} A".encode() not in path.read_bytes()
        assert f"{CANARY} B".encode() in path.read_bytes()
    finally:
        db.close()


def test_migration_reclaims_rebuild_pages_and_leaves_no_journal(tmp_path: Path) -> None:
    path = tmp_path / "aura.db"
    write_v1_fixture(path)
    db = Database.open(path)
    try:
        assert db.conn.execute("PRAGMA freelist_count").fetchone()[0] == 0
        assert not Path(f"{path}-journal").exists()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        db.conn.rollback()
    finally:
        db.close()
    reopened = Database.open(path)  # restart: no second migration, no new snapshot
    try:
        assert (reopened.report.schema_version_before, reopened.report.snapshot) == (2, None)
    finally:
        reopened.close()


def test_pre_migration_snapshot_is_an_intact_v1_copy(tmp_path: Path) -> None:
    path = tmp_path / "aura.db"
    dump = write_v1_fixture(path)
    db = Database.open(path)
    try:
        assert db.report.snapshot is not None
        snapshot = Path(db.report.snapshot)
    finally:
        db.close()
    assert snapshot.name.startswith("aura.v1.") and snapshot.parent.name == "backups"
    assert stat.S_IMODE(snapshot.stat().st_mode) == 0o600
    assert stat.S_IMODE(snapshot.parent.stat().st_mode) == 0o700
    with closing(sqlite3.connect(snapshot)) as snap:
        assert snap.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert list(snap.iterdump()) == dump  # byte-for-byte the same schema and rows as before migrating
    # Restoring the snapshot (the documented rollback: previous image + snapshot) and re-running the
    # upgrade gives the same result.
    restored = tmp_path / "restored.db"
    with closing(sqlite3.connect(snapshot)) as source, closing(sqlite3.connect(restored)) as target:
        source.backup(target)
    again = Database.open(restored)
    try:
        assert again.report.schema_version_before == 1
        assert activity(again.conn) == EXPECTED_ACTIVITY
        again.conn.rollback()
    finally:
        again.close()


def test_storage_full_during_migration_rolls_back_and_reports_the_original_error(tmp_path: Path) -> None:
    """KI-033 compatibility: SQLite rolls a SQLITE_FULL transaction back by itself; the migration must
    surface that error (not "no transaction is active"), leave schema v1 exactly as it was, and keep
    the connection usable. A later start-up with space available migrates normally."""
    path = tmp_path / "aura.db"
    dump = write_v1_fixture(path)
    conn = connect(path)
    try:
        assert conn.execute("PRAGMA freelist_count").fetchone()[0] == 0
        pages = conn.execute("PRAGMA page_count").fetchone()[0]
        conn.execute(f"PRAGMA max_page_count = {int(pages)}")
        with pytest.raises(sqlite3.OperationalError) as refused:
            migrate(conn, path)
        assert is_storage_full(refused.value)
        assert schema_version(conn) == 1
        assert list(conn.iterdump()) == dump
        conn.execute("UPDATE conversations SET title = 'still writable' WHERE id = 'F'")
        conn.commit()
        conn.execute("UPDATE conversations SET title = 'title F' WHERE id = 'F'")
        conn.commit()
    finally:
        conn.close()
    db = Database.open(path)
    try:
        assert (db.report.schema_version_before, db.report.schema_version) == (1, 2)
        assert activity(db.conn) == EXPECTED_ACTIVITY
        db.conn.rollback()
    finally:
        db.close()


def test_failed_migration_2_rolls_back_completely(tmp_path: Path) -> None:
    """A failure in the middle of migration 2 (after the old tables were dropped) restores v1 intact."""
    path = tmp_path / "aura.db"
    dump = write_v1_fixture(path)
    second = MIGRATIONS[1]
    drop = second.statements.index("DROP TABLE conversations")
    broken = Migration(2, second.name, (*second.statements[: drop + 1], "THIS IS NOT SQL"))
    with pytest.raises(sqlite3.OperationalError):
        Database.open(path, (MIGRATIONS[0], broken))
    with closing(sqlite3.connect(path)) as conn:
        assert list(conn.iterdump()) == dump


def test_migration_leaving_foreign_key_violations_is_rolled_back(tmp_path: Path) -> None:
    path = tmp_path / "aura.db"
    Database.open(path).close()
    orphan = Migration(
        len(MIGRATIONS) + 1,
        "synthetic orphan",
        (
            "PRAGMA defer_foreign_keys = ON",
            "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at, seq)"
            " VALUES ('orphan', 'no-such-conversation', 't', 'user', 'x', 'complete', 'now', 1)",
        ),
    )
    with pytest.raises(StorageError, match="foreign-key"):
        Database.open(path, (*MIGRATIONS, orphan))
    db = Database.open(path)
    try:
        assert schema_version(db.conn) == len(MIGRATIONS)
        assert db.conn.execute("SELECT count(*) FROM messages").fetchone()[0] == 0
        db.conn.rollback()
    finally:
        db.close()
