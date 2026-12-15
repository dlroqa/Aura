"""Conversation repository on the authoritative SQLite store (ADR-0013 §2–§4).

Synchronous functions that run on the database worker thread (``AsyncDatabase.run``). Each function is
one transaction. Nothing here logs content.

Ordering (KI-035, ADR-0013 schema revision addendum): timestamps are wall-clock values for display only.
Authoritative order is the persisted ``messages.seq`` and ``conversations.activity_seq``, drawn from one
sequence (``next_sequence``) inside the same transaction as the write. Invariant: a conversation's
``activity_seq`` is at least the ``seq`` of each of its messages, so ``max(activity_seq) + 1`` is above
every surviving value. Values may be reused after deletion (only the order of surviving rows matters);
they are internal and are **not** a synchronization cursor or deletion log (M1B has its own).
"""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from ..storage import Database

TITLE_CHARS = 60
LIST_LIMIT = 200
CONTEXT_MESSAGE_LIMIT = 400


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def new_id() -> str:
    return uuid.uuid4().hex


@dataclass(frozen=True)
class ConversationRow:
    id: str
    title: str
    created_at: str
    updated_at: str
    profile_id: str | None
    message_count: int = 0


@dataclass(frozen=True)
class MessageRow:
    id: str
    conversation_id: str
    turn_id: str
    role: str
    content: str
    status: str
    created_at: str
    finish_reason: str | None = None
    error_code: str | None = None


def _conversation(row: tuple[object, ...]) -> ConversationRow:
    return ConversationRow(
        id=str(row[0]),
        title=str(row[1]),
        created_at=str(row[2]),
        updated_at=str(row[3]),
        profile_id=None if row[4] is None else str(row[4]),
        message_count=int(row[5]) if len(row) > 5 and row[5] is not None else 0,  # type: ignore[call-overload]
    )


def _message(row: tuple[object, ...]) -> MessageRow:
    return MessageRow(*(None if v is None else str(v) for v in row))  # type: ignore[arg-type]


_MESSAGE_COLUMNS = (
    "id, conversation_id, turn_id, role, content, status, created_at, finish_reason, error_code"
)


def next_sequence(conn: sqlite3.Connection) -> int:
    """Next ordering value for a conversation creation or a message insert. Call inside the write's
    own transaction (single connection, single worker thread: no concurrent allocator)."""
    row = conn.execute("SELECT coalesce(max(activity_seq), 0) + 1 FROM conversations").fetchone()
    return int(row[0])


def create_conversation(db: Database, profile_id: str | None, title: str = "") -> ConversationRow:
    stamp = now_iso()
    row = ConversationRow(new_id(), title[:TITLE_CHARS], stamp, stamp, profile_id)
    with db.transaction() as conn:
        conn.execute(
            "INSERT INTO conversations (id, created_at, updated_at, title, profile_id, activity_seq)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (row.id, row.created_at, row.updated_at, row.title, row.profile_id, next_sequence(conn)),
        )
    return row


def list_conversations(db: Database, limit: int = LIST_LIMIT) -> list[ConversationRow]:
    with db.transaction() as conn:
        rows = conn.execute(
            "SELECT c.id, c.title, c.created_at, c.updated_at, c.profile_id,"
            " (SELECT count(*) FROM messages m WHERE m.conversation_id = c.id)"
            " FROM conversations c ORDER BY c.activity_seq DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_conversation(r) for r in rows]


def get_conversation(db: Database, conversation_id: str) -> tuple[ConversationRow, list[MessageRow]] | None:
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT id, title, created_at, updated_at, profile_id FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        if row is None:
            return None
        messages = conn.execute(
            f"SELECT {_MESSAGE_COLUMNS} FROM messages WHERE conversation_id = ?"  # noqa: S608 (constant)
            " ORDER BY seq",
            (conversation_id,),
        ).fetchall()
    return _conversation(row), [_message(m) for m in messages]


def recent_messages(
    db: Database, conversation_id: str, limit: int = CONTEXT_MESSAGE_LIMIT
) -> list[MessageRow]:
    """Newest ``limit`` messages, returned oldest first (input for the context window)."""
    with db.transaction() as conn:
        rows = conn.execute(
            f"SELECT {_MESSAGE_COLUMNS} FROM messages WHERE conversation_id = ?"  # noqa: S608 (constant)
            " ORDER BY seq DESC LIMIT ?",
            (conversation_id, limit),
        ).fetchall()
    return [_message(r) for r in reversed(rows)]


def add_message(
    db: Database,
    conversation_id: str,
    turn_id: str,
    role: str,
    content: str,
    status: str,
    *,
    profile_id: str | None = None,
    model: str | None = None,
    finish_reason: str | None = None,
    error_code: str | None = None,
    device_id: str | None = None,
) -> MessageRow:
    stamp = now_iso()
    message_id = new_id()
    with db.transaction() as conn:
        seq = next_sequence(conn)
        conn.execute(
            "INSERT INTO messages (id, conversation_id, turn_id, role, content, status, created_at,"
            " profile_id, model, finish_reason, error_code, device_id, seq)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                message_id,
                conversation_id,
                turn_id,
                role,
                content,
                status,
                stamp,
                profile_id,
                model,
                finish_reason,
                error_code,
                device_id,
                seq,
            ),
        )
        if role == "user":
            conn.execute(
                "UPDATE conversations SET updated_at = ?, activity_seq = ?,"
                " title = CASE WHEN title = '' THEN ? ELSE title END WHERE id = ?",
                (stamp, seq, content[:TITLE_CHARS], conversation_id),
            )
        else:
            conn.execute(
                "UPDATE conversations SET updated_at = ?, activity_seq = ? WHERE id = ?",
                (stamp, seq, conversation_id),
            )
    return MessageRow(
        message_id, conversation_id, turn_id, role, content, status, stamp, finish_reason, error_code
    )


def conversation_exists(db: Database, conversation_id: str) -> bool:
    with db.transaction() as conn:
        return (
            conn.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
            is not None
        )


def delete_conversation(db: Database, conversation_id: str) -> bool:
    """Deletes the conversation and its messages (cascade) in one transaction (``secure_delete``)."""
    with db.transaction() as conn:
        cursor = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
    return cursor.rowcount > 0


def delete_all(db: Database) -> int:
    """Deletes every conversation, then ``VACUUM`` (ADR-0013 §4). Returns the number deleted."""
    with db.transaction() as conn:
        cursor = conn.execute("DELETE FROM conversations")
        count = cursor.rowcount
        conn.execute("DELETE FROM messages")  # nothing should remain; defensive against orphans
    db.vacuum()
    return count
