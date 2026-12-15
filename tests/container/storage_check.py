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
from aura_server.storage import LATEST_VERSION, Database, SchemaTooNewError
from aura_server.storage.database import read_pragmas

CANARY = "AURA-CONTAINER-CANARY-" + uuid.uuid4().hex


def insert(db: Database, content: str) -> str:
    cid = str(uuid.uuid4())
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO conversations (id, created_at, updated_at) VALUES (?, 'now', 'now')", (cid,)
        )
        conn.execute(
            "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at)"
            " VALUES (?, ?, 't', 'user', ?, 'complete', 'now')",
            (str(uuid.uuid4()), cid, content),
        )
    return cid


scratch = Path(tempfile.mkdtemp(prefix="aura-storage-check-"))
path = scratch / "aura.db"
print("sqlite", sqlite3.sqlite_version)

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
print("live database present, mode 0600")
print("container storage check passed")
