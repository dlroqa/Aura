"""Authoritative server SQLite store: connection manager, pragmas, migrations, backups (ADR-0013).

Decisions implemented here (ADR-0013 §1–§2, rev. 2):

- One database file, stdlib ``sqlite3``, **rollback journal** (``journal_mode=DELETE``, not WAL: the
  container's SQLite 3.40.1 predates the WAL-reset fix), ``secure_delete=ON`` and ``foreign_keys=ON``.
- Pragmas are set while the connection is in autocommit mode and **read back**; the connection is then
  switched to ``autocommit=False``. MEASURED (local preflight, Python 3.14.6 / SQLite 3.53.1):
  ``autocommit=False`` opens a transaction immediately and ``PRAGMA foreign_keys`` is a silent no-op
  inside a transaction, so the order matters. Opening fails if any pragma does not read back as
  required, or if ``quick_check`` reports damage.
- A single connection owned by one thread. ``AsyncDatabase`` runs every call on one dedicated worker
  thread so the event loop never blocks and the connection is never shared across threads.
- ``schema_version`` + ordered forward-only migrations, each in one transaction. Before migrating a
  database that already has a schema, an online-backup snapshot (``Connection.backup``, never a raw
  file copy) is written next to it. A database whose schema is newer than this code is refused (so a
  rolled-back image cannot corrupt newer data).
- Files are created with mode 0600 and backup directories with 0700. Nothing here logs content.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sqlite3
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from .migrations import LATEST_VERSION, MIGRATIONS, Migration, check_sequence

log = logging.getLogger("aura_server.storage")

T = TypeVar("T")

REQUIRED_PRAGMAS: dict[str, object] = {"journal_mode": "delete", "secure_delete": 1, "foreign_keys": 1}


class StorageError(RuntimeError):
    """The database cannot be used safely; start-up must stop."""


def is_storage_full(exc: BaseException) -> bool:
    """SQLite refused a write because the database reached its size limit or the disk is full
    (``SQLITE_FULL``). Mapped to ``storage_full`` (507): the write is rolled back and nothing is deleted
    to make room (ADR-0013 §12; `milestones/M1.md` §11)."""
    return isinstance(exc, sqlite3.Error) and getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL


class SchemaTooNewError(StorageError):
    """The database was written by a newer Aura version (ADR-0013 §2: refuse, never downgrade)."""


@dataclass(frozen=True)
class OpenReport:
    path: str
    sqlite_version: str
    schema_version_before: int
    schema_version: int
    snapshot: str | None
    pragmas: dict[str, object]


def _create_private_file(path: Path) -> None:
    """Create ``path`` with mode 0600 if it does not exist (SQLite would use the umask)."""
    if not path.exists():
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)


def read_pragmas(conn: sqlite3.Connection) -> dict[str, object]:
    return {name: conn.execute(f"PRAGMA {name}").fetchone()[0] for name in REQUIRED_PRAGMAS}


def verify_pragmas(conn: sqlite3.Connection) -> dict[str, object]:
    actual = read_pragmas(conn)
    if isinstance(actual["journal_mode"], str):
        actual["journal_mode"] = actual["journal_mode"].lower()
    wrong = {k: v for k, v in actual.items() if v != REQUIRED_PRAGMAS[k]}
    if wrong:
        raise StorageError(f"SQLite pragmas not as required {REQUIRED_PRAGMAS}: got {wrong}")
    return actual


def connect(path: Path) -> sqlite3.Connection:
    """Open ``path`` with the required pragmas, verified, and ``autocommit=False``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    _create_private_file(path)
    conn = sqlite3.connect(path, autocommit=True, check_same_thread=True)
    try:
        conn.execute("SELECT count(*) FROM sqlite_schema").fetchone()  # fails fast on a non-database file
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("PRAGMA secure_delete=ON")
        conn.execute("PRAGMA foreign_keys=ON")
        verify_pragmas(conn)
        result = conn.execute("PRAGMA quick_check").fetchone()[0]
        if result != "ok":
            raise StorageError("database failed quick_check")
        conn.autocommit = False
    except sqlite3.DatabaseError as exc:
        conn.close()
        raise StorageError(f"cannot open database: {exc}") from exc
    except BaseException:
        conn.close()
        raise
    return conn


def schema_version(conn: sqlite3.Connection) -> int:
    exists = conn.execute(
        "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'schema_version'"
    ).fetchone()
    if exists is None:
        conn.rollback()
        return 0
    row = conn.execute("SELECT version FROM schema_version").fetchone()
    conn.rollback()
    return int(row[0]) if row else 0


def backup_to(conn: sqlite3.Connection, destination: Path) -> Path:
    """Online backup (stdlib ``Connection.backup``) to a new private file; returns its path."""
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _create_private_file(destination)
    target = sqlite3.connect(destination, autocommit=True)
    try:
        conn.backup(target)
        if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise StorageError("backup failed integrity_check")
    finally:
        target.close()
    return destination


def end_failed_transaction(conn: sqlite3.Connection) -> None:
    """Roll back after an error. SQLite rolls back by itself on some errors (for example
    ``SQLITE_FULL``), which leaves an ``autocommit=False`` connection without the transaction it
    expects: ``rollback()`` would then raise and hide the original error, and every later commit
    would fail (KI-033). In that case re-open the implicit transaction so the connection stays usable."""
    if conn.in_transaction:
        conn.rollback()
    else:
        conn.autocommit = True
        conn.autocommit = False


def _apply(conn: sqlite3.Connection, migration: Migration) -> None:
    """One migration and its ``schema_version`` update in one transaction. Foreign keys are checked
    before the commit (a table rebuild must not leave orphans); any failure rolls everything back."""
    try:
        for statement in migration.statements:
            conn.execute(statement)
        if migration.version == 1:
            conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL) STRICT")
            conn.execute("INSERT INTO schema_version (version) VALUES (1)")
        else:
            conn.execute("UPDATE schema_version SET version = ?", (migration.version,))
        if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise StorageError(f"migration {migration.version} left foreign-key violations")
        conn.commit()
    except BaseException:
        end_failed_transaction(conn)
        raise


def migrate(
    conn: sqlite3.Connection,
    db_path: Path,
    migrations: tuple[Migration, ...] = MIGRATIONS,
    clock: Callable[[], float] = time.time,
) -> tuple[int, int, Path | None]:
    """Bring the schema to the latest version. Returns (before, after, snapshot path or None)."""
    check_sequence(migrations)
    latest = migrations[-1].version
    before = schema_version(conn)
    if before > latest:
        raise SchemaTooNewError(
            f"database schema version {before} is newer than this Aura build supports ({latest}); "
            "refusing to start (restore the newer image or its pre-migration snapshot)"
        )
    snapshot: Path | None = None
    if 0 < before < latest:
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(clock()))
        snapshot = backup_to(conn, db_path.parent / "backups" / f"{db_path.stem}.v{before}.{stamp}.db")
        log.info("pre-migration snapshot written (schema %d -> %d)", before, latest)
    for migration in migrations:
        if migration.version > before:
            _apply(conn, migration)
            log.info("applied migration %d (%s)", migration.version, migration.name)
    if before < latest:
        _reclaim_after_migration(conn)
    return before, latest, snapshot


def _reclaim_after_migration(conn: sqlite3.Connection) -> None:
    """A table rebuild (migration 2) leaves free pages; ``secure_delete`` has already zeroed them.
    ``VACUUM`` returns them so the file does not keep the doubled size. The migration is committed at
    this point, so a full disk here (``SQLITE_FULL``) only leaves the free pages in place: logged, not
    fatal. Any other error stops start-up as usual."""
    if conn.execute("PRAGMA freelist_count").fetchone()[0] == 0:
        conn.rollback()
        return
    conn.commit()
    conn.autocommit = True
    try:
        conn.execute("VACUUM")
    except sqlite3.Error as exc:
        if not is_storage_full(exc):
            raise
        log.warning("VACUUM after migration skipped: storage full (free pages kept, already zeroed)")
    finally:
        conn.autocommit = False


class Database:
    """Synchronous owner of the single connection. Use from one thread only (``AsyncDatabase``)."""

    def __init__(self, conn: sqlite3.Connection, path: Path, report: OpenReport) -> None:
        self.conn = conn
        self.path = path
        self.report = report

    @classmethod
    def open(cls, path: Path, migrations: tuple[Migration, ...] = MIGRATIONS) -> Database:
        conn = connect(path)
        try:
            before, after, snapshot = migrate(conn, path, migrations)
            pragmas = verify_pragmas(conn)
            conn.rollback()
        except BaseException:
            conn.close()
            raise
        report = OpenReport(
            path=str(path),
            sqlite_version=sqlite3.sqlite_version,
            schema_version_before=before,
            schema_version=after,
            snapshot=str(snapshot) if snapshot else None,
            pragmas=pragmas,
        )
        return cls(conn, path, report)

    @contextlib.contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Commit on success, roll back on any exception (also ends read transactions)."""
        try:
            yield self.conn
            self.conn.commit()
        except BaseException:
            self._end_failed_transaction()
            raise

    def _end_failed_transaction(self) -> None:
        end_failed_transaction(self.conn)

    def vacuum(self) -> None:
        """``VACUUM`` cannot run inside a transaction: switch to autocommit for that statement."""
        self.conn.commit()
        self.conn.autocommit = True
        try:
            self.conn.execute("VACUUM")
        finally:
            self.conn.autocommit = False

    def backup(self, destination: Path) -> Path:
        self.conn.rollback()
        return backup_to(self.conn, destination)

    def close(self) -> None:
        self.conn.close()


class AsyncDatabase:
    """Runs every database call on one dedicated worker thread (ADR-0013 §1: single owner)."""

    def __init__(self, path: Path, migrations: tuple[Migration, ...] = MIGRATIONS) -> None:
        self.path = path
        self._migrations = migrations
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="aura-db")
        self._db: Database | None = None

    @property
    def report(self) -> OpenReport:
        if self._db is None:
            raise StorageError("database is not open")
        return self._db.report

    def open_sync(self) -> OpenReport:
        """Open (and migrate) on the worker thread, blocking the caller. Used at start-up."""
        self._db = self._executor.submit(Database.open, self.path, self._migrations).result()
        return self._db.report

    async def run(self, fn: Callable[[Database], T]) -> T:
        """Run ``fn(db)`` on the worker thread. If the awaiting task is cancelled, ``fn`` still runs to
        completion on the worker (database work is never torn half-way)."""
        db = self._db
        if db is None:
            raise StorageError("database is not open")
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, fn, db)

    def call(self, fn: Callable[[Database], T]) -> T:
        """Blocking variant of ``run`` for start-up, CLI and tests."""
        db = self._db
        if db is None:
            raise StorageError("database is not open")
        return self._executor.submit(fn, db).result()

    def close(self) -> None:
        db, self._db = self._db, None
        if db is not None:
            self._executor.submit(db.close).result()
        self._executor.shutdown(wait=True)


__all__ = [
    "LATEST_VERSION",
    "AsyncDatabase",
    "Database",
    "OpenReport",
    "SchemaTooNewError",
    "StorageError",
    "backup_to",
    "connect",
    "end_failed_transaction",
    "migrate",
    "read_pragmas",
    "schema_version",
    "verify_pragmas",
]
