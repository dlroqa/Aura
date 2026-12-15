"""Storage foundation (ADR-0013 §1–§2; M1 acceptance A-9 and the storage part of A-5).

All data is synthetic. The container repeats the essential checks against the image's own SQLite
(``tests/container/storage_check.py``), because the runner's SQLite differs from the container's.
"""

from __future__ import annotations

import sqlite3
import stat
import uuid
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aura_server.app import create_app
from aura_server.config import Settings
from aura_server.harness.repository import next_sequence
from aura_server.storage import (
    LATEST_VERSION,
    AsyncDatabase,
    Database,
    SchemaTooNewError,
    StorageError,
    is_storage_full,
)
from aura_server.storage.database import (
    backup_to,
    connect,
    migrate,
    read_pragmas,
    schema_version,
    verify_pragmas,
)
from aura_server.storage.migrations import MIGRATIONS, Migration, check_sequence

CANARY = "AURA-SYNTHETIC-CANARY-7f3c9e21"


def _insert_conversation(db: Database, content: str, *, schema: int = LATEST_VERSION) -> str:
    """Raw insert of one conversation with one user message. ``schema=1`` writes a v1 fixture (no
    sequence columns); from schema 2 the persisted sequences are allocated as the repository does."""
    conversation_id = str(uuid.uuid4())
    stamp = "2026-12-15T00:00:00Z"
    with db.transaction() as conn:
        if schema < 2:
            conn.execute(
                "INSERT INTO conversations (id, created_at, updated_at, title) VALUES (?, ?, ?, ?)",
                (conversation_id, stamp, stamp, "synthetic"),
            )
            conn.execute(
                "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at)"
                " VALUES (?, ?, ?, 'user', ?, 'complete', ?)",
                (str(uuid.uuid4()), conversation_id, "t1", content, stamp),
            )
            return conversation_id
        seq = next_sequence(conn)
        conn.execute(
            "INSERT INTO conversations (id, created_at, updated_at, title, activity_seq)"
            " VALUES (?, ?, ?, ?, ?)",
            (conversation_id, stamp, stamp, "synthetic", seq),
        )
        conn.execute(
            "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at, seq)"
            " VALUES (?, ?, ?, 'user', ?, 'complete', ?, ?)",
            (str(uuid.uuid4()), conversation_id, "t1", content, stamp, seq + 1),
        )
        conn.execute("UPDATE conversations SET activity_seq = ? WHERE id = ?", (seq + 1, conversation_id))
    return conversation_id


def test_migration_versions_are_contiguous() -> None:
    check_sequence()
    with pytest.raises(RuntimeError):
        check_sequence((Migration(1, "a", ()), Migration(3, "c", ())))


def test_new_database_gets_required_pragmas_schema_and_private_mode(tmp_path: Path) -> None:
    path = tmp_path / "data" / "aura.db"
    db = Database.open(path)
    try:
        assert db.report.schema_version_before == 0
        assert db.report.schema_version == LATEST_VERSION
        assert db.report.snapshot is None  # nothing to protect in a brand-new file
        assert read_pragmas(db.conn) == {"journal_mode": "delete", "secure_delete": 1, "foreign_keys": 1}
        assert db.conn.autocommit is False
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        tables = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
        assert {"conversations", "messages", "schema_version"} <= tables
        db.conn.rollback()
    finally:
        db.close()


def test_foreign_keys_cascade_is_enforced(tmp_path: Path) -> None:
    db = Database.open(tmp_path / "aura.db")
    try:
        conversation_id = _insert_conversation(db, "synthetic text")
        with pytest.raises(sqlite3.IntegrityError), db.transaction() as conn:
            conn.execute(
                "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at, seq)"
                " VALUES ('m', 'no-such-conversation', 't', 'user', 'x', 'complete', 'now', 1000)"
            )
        with db.transaction() as conn:
            conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        with db.transaction() as conn:
            assert conn.execute("SELECT count(*) FROM messages").fetchone()[0] == 0
    finally:
        db.close()


def test_status_and_role_constraints(tmp_path: Path) -> None:
    db = Database.open(tmp_path / "aura.db")
    try:
        conversation_id = _insert_conversation(db, "synthetic")
        insert = (
            "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at, seq)"
            " VALUES (?, ?, 't', ?, 'x', ?, 'now', 1000)"
        )
        for role, status in (("user", "streaming"), ("system", "complete")):
            with pytest.raises(sqlite3.IntegrityError), db.transaction() as conn:
                conn.execute(insert, (str(uuid.uuid4()), conversation_id, role, status))
    finally:
        db.close()


def test_history_survives_reopen(tmp_path: Path) -> None:
    path = tmp_path / "aura.db"
    db = Database.open(path)
    conversation_id = _insert_conversation(db, "synthetic persisted text")
    db.close()
    db = Database.open(path)
    try:
        assert db.report.schema_version_before == LATEST_VERSION
        with db.transaction() as conn:
            row = conn.execute("SELECT content FROM messages WHERE conversation_id = ?", (conversation_id,))
            assert row.fetchone()[0] == "synthetic persisted text"
    finally:
        db.close()


def test_deleted_canary_is_not_in_the_database_file(tmp_path: Path) -> None:
    """``secure_delete=ON`` zeroes freed content; the rollback journal is gone after commit."""
    path = tmp_path / "aura.db"
    db = Database.open(path)
    try:
        conversation_id = _insert_conversation(db, f"synthetic {CANARY} text " * 20)
        assert CANARY.encode() in path.read_bytes()
        with db.transaction() as conn:
            conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        assert CANARY.encode() not in path.read_bytes()
        assert not Path(f"{path}-journal").exists()
        db.vacuum()
        assert db.conn.autocommit is False
        assert CANARY.encode() not in path.read_bytes()
    finally:
        db.close()


def test_every_earlier_schema_fixture_migrates_with_a_snapshot(tmp_path: Path) -> None:
    """For every earlier version v (0 = empty file), build a synthetic fixture at v and migrate it."""
    for version in range(LATEST_VERSION):
        path = tmp_path / f"fixture-v{version}.db"
        conn = connect(path)  # version 0: an empty file, as on a host upgraded from the M1 gate build
        if version > 0:
            migrate(conn, path, MIGRATIONS[:version])
            _insert_conversation(Database(conn, path, None), f"synthetic fixture v{version}", schema=version)  # type: ignore[arg-type]
        conn.close()
        db = Database.open(path)
        try:
            assert db.report.schema_version_before == version
            assert db.report.schema_version == LATEST_VERSION
            if version > 0:
                assert db.report.snapshot is not None
                snap = Path(db.report.snapshot)
                assert stat.S_IMODE(snap.stat().st_mode) == 0o600
                assert stat.S_IMODE(snap.parent.stat().st_mode) == 0o700
                with closing(sqlite3.connect(snap)) as s:
                    assert s.execute("SELECT version FROM schema_version").fetchone()[0] == version
        finally:
            db.close()


def test_upgrade_takes_a_pre_migration_snapshot(tmp_path: Path) -> None:
    """A second migration on top of v1 data: snapshot written first, data kept, version advanced."""
    extra = Migration(
        LATEST_VERSION + 1, "synthetic test column", ("ALTER TABLE conversations ADD COLUMN x TEXT",)
    )
    path = tmp_path / "aura.db"
    db = Database.open(path)
    conversation_id = _insert_conversation(db, "synthetic data before upgrade")
    db.close()
    db = Database.open(path, (*MIGRATIONS, extra))
    try:
        assert db.report.schema_version_before == LATEST_VERSION
        assert db.report.schema_version == LATEST_VERSION + 1
        assert db.report.snapshot is not None
        with closing(sqlite3.connect(db.report.snapshot)) as snap:
            assert snap.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert snap.execute("SELECT count(*) FROM conversations").fetchone()[0] == 1
            assert snap.execute("SELECT version FROM schema_version").fetchone()[0] == LATEST_VERSION
        with db.transaction() as conn:
            assert conn.execute("SELECT id FROM conversations").fetchone()[0] == conversation_id
    finally:
        db.close()


def test_failed_migration_rolls_back_completely(tmp_path: Path) -> None:
    broken = Migration(
        LATEST_VERSION + 1,
        "broken",
        ("ALTER TABLE conversations ADD COLUMN y TEXT", "THIS IS NOT SQL"),
    )
    path = tmp_path / "aura.db"
    Database.open(path).close()
    with pytest.raises(sqlite3.OperationalError):
        Database.open(path, (*MIGRATIONS, broken))
    db = Database.open(path)
    try:
        columns = [r[1] for r in db.conn.execute("PRAGMA table_info(conversations)")]
        assert "y" not in columns
        assert schema_version(db.conn) == LATEST_VERSION
    finally:
        db.close()


def test_newer_schema_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "aura.db"
    db = Database.open(path)
    with db.transaction() as conn:
        conn.execute("UPDATE schema_version SET version = ?", (LATEST_VERSION + 1,))
    db.close()
    with pytest.raises(SchemaTooNewError):
        Database.open(path)
    # The refused file is left untouched.
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("SELECT version FROM schema_version").fetchone()[0] == LATEST_VERSION + 1


def test_online_backup_restores_with_integrity(tmp_path: Path) -> None:
    db = Database.open(tmp_path / "aura.db")
    try:
        conversation_id = _insert_conversation(db, "synthetic text to back up")
        destination = db.backup(tmp_path / "backups" / "copy.db")
    finally:
        db.close()
    assert stat.S_IMODE(destination.stat().st_mode) == 0o600
    restored = Database.open(destination)
    try:
        assert restored.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        with restored.transaction() as conn:
            assert conn.execute("SELECT id FROM conversations").fetchone()[0] == conversation_id
    finally:
        restored.close()


def test_wrong_pragmas_are_refused(tmp_path: Path) -> None:
    conn = sqlite3.connect(tmp_path / "wal.db", autocommit=True)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA secure_delete=OFF")
        with pytest.raises(StorageError, match="journal_mode"):
            verify_pragmas(conn)
    finally:
        conn.close()


def test_non_database_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "aura.db"
    path.write_bytes(b"this is not an sqlite database, synthetic garbage " * 100)
    with pytest.raises(StorageError):
        Database.open(path)


def test_full_database_refuses_the_write_and_the_connection_stays_usable(tmp_path: Path) -> None:
    """SQLITE_FULL (database at ``max_page_count``, a deterministic stand-in for a full disk): the write is
    refused with the original error (``storage_full``, M1.md §11), nothing earlier is lost, and the
    single connection keeps working. SQLite rolls such a transaction back by itself; before this was
    handled, the ``rollback()`` that followed raised "no transaction is active" and every later commit
    failed until a restart."""
    db = Database.open(tmp_path / "aura.db")
    try:
        kept = _insert_conversation(db, "synthetic kept")
        assert db.conn.execute("PRAGMA freelist_count").fetchone()[0] == 0
        pages = db.conn.execute("PRAGMA page_count").fetchone()[0]
        db.conn.execute(f"PRAGMA max_page_count = {int(pages)}")
        with pytest.raises(sqlite3.OperationalError) as refused:
            _insert_conversation(db, CANARY * 2000)
        assert is_storage_full(refused.value)
        assert not is_storage_full(sqlite3.OperationalError("database is locked"))
        assert not is_storage_full(StorageError("x"))
        with db.transaction() as conn:  # reads and small writes still work on the same connection
            ids = [row[0] for row in conn.execute("SELECT id FROM conversations")]
            conn.execute("UPDATE conversations SET title = 'still writable' WHERE id = ?", (kept,))
        assert ids == [kept]
        assert db.conn.execute("SELECT title FROM conversations").fetchone()[0] == "still writable"
        assert CANARY.encode() not in (tmp_path / "aura.db").read_bytes()
        assert db.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        db.close()


def test_backup_helper_writes_an_integrity_checked_copy(tmp_path: Path) -> None:
    db = Database.open(tmp_path / "aura.db")
    try:
        out = backup_to(db.conn, tmp_path / "b" / "x.db")
        assert out.exists()
    finally:
        db.close()


def test_async_database_runs_on_one_worker_thread(tmp_path: Path) -> None:
    import asyncio
    import threading

    database = AsyncDatabase(tmp_path / "aura.db")
    database.open_sync()
    try:

        async def scenario() -> set[str]:
            names = await asyncio.gather(
                *(database.run(lambda _db: threading.current_thread().name) for _ in range(8))
            )
            return set(names)

        names = asyncio.run(scenario())
        assert len(names) == 1 and next(iter(names)).startswith("aura-db")
        assert database.call(lambda db: schema_version(db.conn)) == LATEST_VERSION
    finally:
        database.close()


def test_app_start_up_opens_and_migrates_the_database(tmp_path: Path) -> None:
    path = tmp_path / "aura.db"
    app = create_app(Settings(database_file=path))
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert app.state.database.report.schema_version == LATEST_VERSION
    assert path.exists()


def test_app_start_up_refuses_a_newer_schema(tmp_path: Path) -> None:
    path = tmp_path / "aura.db"
    db = Database.open(path)
    with db.transaction() as conn:
        conn.execute("UPDATE schema_version SET version = ?", (LATEST_VERSION + 1,))
    db.close()
    with pytest.raises(SchemaTooNewError):
        create_app(Settings(database_file=path))
