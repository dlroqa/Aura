"""Forward-only schema migrations (ADR-0013 §2). Never edit a released migration; append a new one.

Each migration is a list of single SQL statements applied in one transaction together with the
``schema_version`` update. No full-text index: FTS shadow tables are outside ``secure_delete``.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    statements: tuple[str, ...]


MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        version=1,
        name="conversations and messages",
        statements=(
            """
            CREATE TABLE conversations (
                id          TEXT PRIMARY KEY,
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL,
                title       TEXT NOT NULL DEFAULT '',
                profile_id  TEXT
            ) STRICT
            """,
            """
            CREATE TABLE messages (
                id               TEXT PRIMARY KEY,
                conversation_id  TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                turn_id          TEXT NOT NULL,
                role             TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content          TEXT NOT NULL,
                status           TEXT NOT NULL
                                 CHECK (status IN ('complete', 'partial', 'cancelled', 'failed')),
                created_at       TEXT NOT NULL,
                profile_id       TEXT,
                model            TEXT,
                finish_reason    TEXT,
                error_code       TEXT,
                device_id        TEXT
            ) STRICT
            """,
            "CREATE INDEX messages_by_conversation ON messages (conversation_id, created_at, role)",
            "CREATE INDEX conversations_by_update ON conversations (updated_at)",
        ),
    ),
)

LATEST_VERSION: int = MIGRATIONS[-1].version


def check_sequence(migrations: tuple[Migration, ...] = MIGRATIONS) -> None:
    """Versions must be 1, 2, 3, … without gaps (checked by a unit test and at start-up)."""
    expected = list(range(1, len(migrations) + 1))
    actual = [m.version for m in migrations]
    if actual != expected:
        raise RuntimeError(f"migration versions must be {expected}, got {actual}")
