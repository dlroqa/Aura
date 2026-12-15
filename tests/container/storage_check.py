"""Storage checks inside the production container (ADR-0013; M1 acceptance A-5, A-9).

Run from CI with the image's own Python and SQLite, without copying tests into the image:

    docker exec -i aura python -I - < tests/container/storage_check.py

Synthetic data only, in a scratch directory on the container's tmpfs. Exits non-zero on failure.
"""

import os
import sqlite3
import stat
import tempfile
import uuid
from contextlib import closing
from pathlib import Path

from aura_server.app import create_app
from aura_server.config import Settings
from aura_server.harness import repository
from aura_server.storage import LATEST_VERSION, Database, SchemaTooNewError
from aura_server.storage.database import connect, migrate, read_pragmas, schema_version
from aura_server.storage.migrations import MIGRATIONS

CANARY = "AURA-CONTAINER-CANARY-" + uuid.uuid4().hex


def insert(db: Database, content: str) -> str:
    cid = str(uuid.uuid4())
    with db.transaction() as conn:
        seq = repository.next_sequence(conn)
        conn.execute(
            "INSERT INTO conversations (id, created_at, updated_at, activity_seq)"
            " VALUES (?, 'now', 'now', ?)",
            (cid, seq),
        )
        conn.execute(
            "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at, seq)"
            " VALUES (?, ?, 't', 'user', ?, 'complete', 'now', ?)",
            (str(uuid.uuid4()), cid, content, seq + 1),
        )
        conn.execute("UPDATE conversations SET activity_seq = ? WHERE id = ?", (seq + 1, cid))
    return cid


def migration_v1_to_v2(scratch: Path) -> None:
    """KI-035: schema v1 -> v2 on this image's SQLite. Same-millisecond timestamps and a clock that went
    backwards; the backfill must follow insertion order and keep each turn's user row first."""
    path = scratch / "v1.db"
    conn = connect(path)
    migrate(conn, path, MIGRATIONS[:1])
    same, earlier = "2026-12-15T10:00:01.000Z", "2026-12-15T10:00:00.000Z"
    for cid in ("A", "B"):
        conn.execute(
            "INSERT INTO conversations (id, created_at, updated_at) VALUES (?, ?, ?)", (cid, same, same)
        )
    v1_rows = [
        ("A", "a1", "user", same),
        ("B", "b1", "user", same),
        ("A", "a1", "assistant", same),
        ("A", "a2", "user", earlier),
        ("A", "a2", "assistant", earlier),
    ]
    for n, (cid, turn, role, ts) in enumerate(v1_rows):
        conn.execute(
            "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at)"
            " VALUES (?, ?, ?, ?, ?, 'complete', ?)",
            (f"m{n}", cid, turn, role, f"synthetic {CANARY} {n}", ts),
        )
    conn.commit()
    dump = list(conn.iterdump())
    conn.close()

    db = Database.open(path)
    assert (db.report.schema_version_before, db.report.schema_version) == (1, 2), db.report
    assert db.report.snapshot is not None
    seqs = db.conn.execute("SELECT id, seq FROM messages ORDER BY seq").fetchall()
    assert seqs == [("m0", 1), ("m1", 2), ("m2", 3), ("m3", 4), ("m4", 5)], seqs
    activity = dict(db.conn.execute("SELECT id, activity_seq FROM conversations").fetchall())
    assert activity == {"A": 5, "B": 2}, activity
    times = [r[0] for r in db.conn.execute("SELECT created_at FROM messages ORDER BY seq")]
    assert times == [same, same, same, earlier, earlier], times  # timestamps not rewritten
    refs = db.conn.execute("SELECT \"table\", on_delete FROM pragma_foreign_key_list('messages')").fetchall()
    assert refs == [("conversations", "CASCADE")], refs
    assert db.conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert db.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert db.conn.execute("PRAGMA freelist_count").fetchone()[0] == 0
    assert read_pragmas(db.conn) == {"journal_mode": "delete", "secure_delete": 1, "foreign_keys": 1}
    db.conn.rollback()
    assert [c.id for c in repository.list_conversations(db)] == ["A", "B"]
    found = repository.get_conversation(db, "A")
    assert found is not None
    assert [(m.turn_id, m.role) for m in found[1]] == [
        ("a1", "user"),
        ("a1", "assistant"),
        ("a2", "user"),
        ("a2", "assistant"),
    ]
    snapshot = Path(db.report.snapshot)
    db.close()
    assert stat.S_IMODE(snapshot.stat().st_mode) == 0o600
    with closing(sqlite3.connect(snapshot)) as snap:
        assert snap.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert list(snap.iterdump()) == dump, "snapshot differs from the pre-migration database"
    print("migration: v1 -> v2 backfill, FK rewrite, snapshot identical to v1, integrity ok")


def ordering_with_identical_timestamps(scratch: Path) -> None:
    """KI-035 regression (CI run 49667759542): writes within one millisecond keep their order."""
    db = Database.open(scratch / "order.db")
    original = repository.now_iso
    repository.now_iso = lambda: "2026-12-15T22:52:39.000Z"
    try:
        a = repository.create_conversation(db, "p").id
        b = repository.create_conversation(db, "p").id
        repository.add_message(db, a, "t1", "user", "synthetic a", "complete")
        repository.add_message(db, b, "t2", "user", "synthetic b", "complete")
        repository.add_message(db, b, "t2", "assistant", "synthetic b reply", "complete")
        assert [c.id for c in repository.list_conversations(db)] == [b, a]
        assert [m.role for m in repository.recent_messages(db, b, limit=2)] == ["user", "assistant"]
    finally:
        repository.now_iso = original
        db.close()
    print("ordering: identical timestamps ordered by persisted sequence")


scratch = Path(tempfile.mkdtemp(prefix="aura-storage-check-"))
path = scratch / "aura.db"
print("sqlite", sqlite3.sqlite_version)
migration_v1_to_v2(scratch)
ordering_with_identical_timestamps(scratch)

db = Database.open(path)
pragmas = read_pragmas(db.conn)
print("pragmas", pragmas)
assert pragmas == {"journal_mode": "delete", "secure_delete": 1, "foreign_keys": 1}, pragmas
assert db.report.schema_version == LATEST_VERSION
assert stat.S_IMODE(path.stat().st_mode) == 0o600

cid = insert(db, f"synthetic {CANARY} " * 20)
assert CANARY.encode() in path.read_bytes()
with db.transaction() as conn:
    conn.execute("DELETE FROM conversations WHERE id = ?", (cid,))
assert CANARY.encode() not in path.read_bytes(), "canary survived delete (secure_delete)"
assert not Path(f"{path}-journal").exists()
db.vacuum()
assert CANARY.encode() not in path.read_bytes(), "canary survived VACUUM"
print("delete: canary absent after delete and after VACUUM")

kept = insert(db, "synthetic text kept for backup")
backup = db.backup(scratch / "backups" / "copy.db")
db.close()
restored = Database.open(backup)
assert restored.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
with restored.transaction() as conn:
    assert conn.execute("SELECT id FROM conversations").fetchone()[0] == kept
restored.close()
print("backup: online backup restored, integrity_check ok")

db = Database.open(path)  # reopen: data survives, no migration, no snapshot
assert db.report.schema_version_before == LATEST_VERSION and db.report.snapshot is None
with db.transaction() as conn:
    conn.execute("UPDATE schema_version SET version = ?", (LATEST_VERSION + 1,))
db.close()
try:
    create_app(Settings(database_file=path))
except SchemaTooNewError:
    print("newer schema: start-up refused")
else:
    raise AssertionError("start-up accepted a newer schema")
with closing(sqlite3.connect(path)) as conn:
    assert conn.execute("SELECT version FROM schema_version").fetchone()[0] == LATEST_VERSION + 1

live = Path(os.environ["AURA_DATABASE_FILE"])
assert live.exists(), live
assert stat.S_IMODE(live.stat().st_mode) == 0o600
live_conn = sqlite3.connect(f"file:{live}?mode=ro", uri=True)
assert schema_version(live_conn) == LATEST_VERSION
live_conn.close()
print("live database present, mode 0600")
print("container storage check passed")
