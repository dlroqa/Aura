"""Database administration on the server host (ADR-0013).

    python -m aura_server.storage status          # schema version, pragmas, SQLite version
    python -m aura_server.storage backup <file>   # online backup (safe while the server runs)

Uses ``AURA_DATABASE_FILE``. Prints no content.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from ..config import Settings
from .database import StorageError, backup_to, connect, schema_version, verify_pragmas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m aura_server.storage")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="print schema version, pragmas and SQLite version")
    backup = sub.add_parser("backup", help="write an online backup to a new file")
    backup.add_argument("destination", type=Path)
    args = parser.parse_args(argv)

    path = Settings.from_env().database_file
    if path is None:
        print("AURA_DATABASE_FILE is not set.", file=sys.stderr)
        return 2
    if not path.exists():
        print(f"No database at {path}.", file=sys.stderr)
        return 1
    try:
        conn = connect(path)
    except StorageError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 1
    try:
        if args.command == "status":
            print(f"sqlite {sqlite3.sqlite_version}")
            print(f"schema_version {schema_version(conn)}")
            for name, value in verify_pragmas(conn).items():
                print(f"{name} {value}")
            return 0
        if args.destination.exists():
            print(f"Refusing to overwrite {args.destination}.", file=sys.stderr)
            return 1
        conn.rollback()
        print(f"Backup written: {backup_to(conn, args.destination)}")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
