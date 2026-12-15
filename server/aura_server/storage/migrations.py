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
    # KI-035 / ADR-0013 schema revision addendum: persisted ordering. Timestamps stay wall-clock values
    # for display; ordering uses one sequence shared by both tables (``repository.next_sequence``).
    # The tables are rebuilt because SQLite cannot add a NOT NULL / UNIQUE column in place. The child
    # table is dropped before the parent, so no ON DELETE CASCADE fires with foreign_keys=ON, and the
    # rename rewrites the new child's REFERENCES clause (SQLite >= 3.26, legacy_alter_table off).
    # Backfill (best-effort where history is ambiguous; ADR-0013 addendum §B): messages in rowid order
    # (the single writer's insertion order) with each turn's assistant row kept after its user row;
    # empty conversations placed after the last message whose running-maximum timestamp is not later
    # than their creation; a conversation with messages takes its newest message's sequence. The temp
    # tables hold ids, rowids and timestamps only, never content.
    Migration(
        version=2,
        name="persisted message and conversation activity sequences (KI-035)",
        statements=(
            """
            CREATE TEMP TABLE m2_msg AS
            SELECT m.rowid AS rid, m.id AS id, m.conversation_id AS cid, m.created_at AS ts,
                   CASE WHEN m.role = 'user' THEN m.rowid
                        ELSE max(m.rowid, coalesce((SELECT max(u.rowid) FROM messages u
                                                    WHERE u.conversation_id = m.conversation_id
                                                      AND u.turn_id = m.turn_id
                                                      AND u.role = 'user'), 0))
                   END AS k,
                   CASE WHEN m.role = 'user' THEN 0 ELSE 1 END AS r
            FROM messages m
            """,
            """
            CREATE TEMP TABLE m2_pos AS
            SELECT id, cid, rid,
                   ROW_NUMBER() OVER (ORDER BY k, r, rid) AS pos,
                   max(ts) OVER (ORDER BY k, r, rid ROWS UNBOUNDED PRECEDING) AS pmax
            FROM m2_msg
            """,
            "CREATE INDEX temp.m2_pos_pmax ON m2_pos (pmax)",
            """
            CREATE TEMP TABLE m2_empty AS
            SELECT c.rowid AS rid, c.id AS id, c.created_at AS ts,
                   (SELECT count(*) FROM m2_pos p WHERE p.pmax <= c.created_at) AS pos
            FROM conversations c
            WHERE NOT EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id)
            """,
            """
            CREATE TEMP TABLE m2_seq AS
            SELECT kind, id, ROW_NUMBER() OVER (ORDER BY pos, kind, ts, rid) AS seq
            FROM (SELECT 0 AS kind, id, pos, '' AS ts, rid FROM m2_pos
                  UNION ALL
                  SELECT 1 AS kind, id, pos, ts, rid FROM m2_empty)
            """,
            "CREATE UNIQUE INDEX temp.m2_seq_by_id ON m2_seq (kind, id)",
            "CREATE INDEX temp.m2_pos_by_conversation ON m2_pos (cid)",
            """
            CREATE TABLE conversations_v2 (
                id            TEXT PRIMARY KEY,
                created_at    TEXT NOT NULL,
                updated_at    TEXT NOT NULL,
                title         TEXT NOT NULL DEFAULT '',
                profile_id    TEXT,
                activity_seq  INTEGER NOT NULL CHECK (activity_seq > 0)
            ) STRICT
            """,
            """
            CREATE TABLE messages_v2 (
                id               TEXT PRIMARY KEY,
                conversation_id  TEXT NOT NULL REFERENCES conversations_v2(id) ON DELETE CASCADE,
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
                device_id        TEXT,
                seq              INTEGER NOT NULL CHECK (seq > 0)
            ) STRICT
            """,
            """
            INSERT INTO conversations_v2 (id, created_at, updated_at, title, profile_id, activity_seq)
            SELECT c.id, c.created_at, c.updated_at, c.title, c.profile_id,
                   coalesce((SELECT s.seq FROM m2_seq s WHERE s.kind = 1 AND s.id = c.id),
                            (SELECT max(s.seq) FROM m2_pos p
                             JOIN m2_seq s ON s.kind = 0 AND s.id = p.id
                             WHERE p.cid = c.id))
            FROM conversations c ORDER BY c.rowid
            """,
            """
            INSERT INTO messages_v2 (id, conversation_id, turn_id, role, content, status, created_at,
                                     profile_id, model, finish_reason, error_code, device_id, seq)
            SELECT m.id, m.conversation_id, m.turn_id, m.role, m.content, m.status, m.created_at,
                   m.profile_id, m.model, m.finish_reason, m.error_code, m.device_id, s.seq
            FROM messages m JOIN m2_seq s ON s.kind = 0 AND s.id = m.id
            ORDER BY m.rowid
            """,
            "DROP TABLE messages",
            "DROP TABLE conversations",
            "ALTER TABLE conversations_v2 RENAME TO conversations",
            "ALTER TABLE messages_v2 RENAME TO messages",
            "CREATE UNIQUE INDEX conversations_by_activity ON conversations (activity_seq)",
            "CREATE UNIQUE INDEX messages_by_conversation_seq ON messages (conversation_id, seq)",
            "DROP TABLE temp.m2_seq",
            "DROP TABLE temp.m2_empty",
            "DROP TABLE temp.m2_pos",
            "DROP TABLE temp.m2_msg",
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
