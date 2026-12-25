"""SQLite persistence for the watchlist, per-topic "already sent" papers and feedback.

Tables live in the same database file as the chat history (`chat_store`), and the
schema is created lazily, so no change to the API startup code is needed.
"""

import sqlite3
import uuid
from datetime import datetime

from papertrail import chat_store

MAX_TOPICS = 50

_SCHEMA = """
CREATE TABLE IF NOT EXISTS watch_topics (
    id TEXT PRIMARY KEY,
    query TEXT NOT NULL,
    label TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    last_digest_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS watch_topics_query_unique
    ON watch_topics(lower(query));

CREATE TABLE IF NOT EXISTS watch_seen (
    topic_id TEXT NOT NULL,
    paper_id TEXT NOT NULL,
    seen_at TEXT NOT NULL,
    PRIMARY KEY (topic_id, paper_id),
    FOREIGN KEY (topic_id) REFERENCES watch_topics(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    message_id INTEGER NOT NULL,
    rating TEXT NOT NULL CHECK (rating IN ('up', 'down')),
    comment TEXT,
    created_at TEXT NOT NULL
);
"""


class DuplicateTopicError(Exception):
    pass


class TopicLimitError(Exception):
    pass


def _connect():
    # chat_store._connect reads chat_store.DATABASE_PATH on every call, so tests that
    # monkeypatch that path are honoured here too.
    return chat_store._connect()


def _ensure_schema() -> None:
    with _connect() as connection:
        connection.executescript(_SCHEMA)


def _now() -> str:
    return chat_store._now()


def _topic_row(row: sqlite3.Row) -> dict:
    topic = dict(row)
    topic["active"] = bool(topic["active"])
    return topic


# ---------------------------------------------------------------- watchlist


def add_topic(query: str, label: str | None = None) -> dict:
    _ensure_schema()
    topic = {
        "id": str(uuid.uuid4()),
        "query": query.strip(),
        "label": (label or "").strip() or None,
        "active": 1,
        "created_at": _now(),
        "last_digest_at": None,
    }
    with _connect() as connection:
        count = connection.execute("SELECT COUNT(*) FROM watch_topics").fetchone()[0]
        if count >= MAX_TOPICS:
            raise TopicLimitError(f"At most {MAX_TOPICS} topics can be watched.")
        try:
            connection.execute(
                """
                INSERT INTO watch_topics (id, query, label, active, created_at, last_digest_at)
                VALUES (:id, :query, :label, :active, :created_at, :last_digest_at)
                """,
                topic,
            )
        except sqlite3.IntegrityError as error:
            raise DuplicateTopicError(topic["query"]) from error
    topic["active"] = True
    return topic


def list_topics(active_only: bool = False) -> list[dict]:
    _ensure_schema()
    sql = "SELECT * FROM watch_topics"
    if active_only:
        sql += " WHERE active = 1"
    sql += " ORDER BY created_at, id"
    with _connect() as connection:
        return [_topic_row(row) for row in connection.execute(sql).fetchall()]


def get_topic(topic_id: str) -> dict | None:
    _ensure_schema()
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM watch_topics WHERE id = ?", (topic_id,)
        ).fetchone()
    return _topic_row(row) if row else None


def delete_topic(topic_id: str) -> bool:
    _ensure_schema()
    with _connect() as connection:
        cursor = connection.execute("DELETE FROM watch_topics WHERE id = ?", (topic_id,))
    return cursor.rowcount > 0


def topic_created_epoch(topic: dict) -> int:
    """Unix seconds of topic creation, used to find papers ingested since then."""
    return int(datetime.fromisoformat(topic["created_at"]).timestamp())


def seen_ids(topic_id: str, paper_ids: list[str]) -> set[str]:
    _ensure_schema()
    if not paper_ids:
        return set()
    placeholders = ",".join("?" for _ in paper_ids)
    with _connect() as connection:
        rows = connection.execute(
            f"SELECT paper_id FROM watch_seen WHERE topic_id = ? AND paper_id IN ({placeholders})",
            [topic_id, *paper_ids],
        ).fetchall()
    return {row["paper_id"] for row in rows}


def mark_seen(topic_id: str, paper_ids: list[str]) -> None:
    _ensure_schema()
    now = _now()
    with _connect() as connection:
        connection.executemany(
            "INSERT OR IGNORE INTO watch_seen (topic_id, paper_id, seen_at) VALUES (?, ?, ?)",
            [(topic_id, paper_id, now) for paper_id in paper_ids],
        )
        connection.execute(
            "UPDATE watch_topics SET last_digest_at = ? WHERE id = ?", (now, topic_id)
        )


# ----------------------------------------------------------------- feedback


def add_feedback(
    conversation_id: str, message_id: int, rating: str, comment: str | None
) -> dict:
    _ensure_schema()
    record = {
        "conversation_id": conversation_id,
        "message_id": message_id,
        "rating": rating,
        "comment": (comment or "").strip() or None,
        "created_at": _now(),
    }
    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO feedback (conversation_id, message_id, rating, comment, created_at)
            VALUES (:conversation_id, :message_id, :rating, :comment, :created_at)
            """,
            record,
        )
        record["id"] = cursor.lastrowid
    return record
