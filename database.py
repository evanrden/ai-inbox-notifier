"""
Database module — SQLite storage for tracking seen emails and storing summaries.
"""

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

import config

# The tables are created once per database file, not on every query.
_ready: set[str] = set()
_ready_lock = threading.Lock()


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    """
    Open a connection, commit on success, and always close it.

    `with sqlite3.connect(...) as conn` only commits or rolls back; it does not
    close the connection, so every query used to leave one open. The polling
    thread and the tray menu both read the database, so each call gets its own
    short-lived connection instead of sharing one across threads.
    """
    path = str(config.DB_PATH)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        with _ready_lock:
            if path not in _ready:
                conn.execute("PRAGMA journal_mode=WAL")
                _create_tables(conn)
                _ready.add(path)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _create_tables(conn: sqlite3.Connection):
    """Create tables if they don't exist."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS seen_emails (
            uid           TEXT PRIMARY KEY,
            message_id    TEXT,
            subject       TEXT,
            sender        TEXT,
            date_received TEXT,
            importance    TEXT DEFAULT 'normal',
            summary       TEXT DEFAULT '',
            notified_at   TEXT,
            created_at    TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS app_state (
            key   TEXT PRIMARY KEY,
            value TEXT
        );

        -- Emails that failed to process, and how often (see processing.py)
        CREATE TABLE IF NOT EXISTS failures (
            uid        TEXT PRIMARY KEY,
            attempts   INTEGER NOT NULL DEFAULT 0,
            last_error TEXT,
            updated_at TEXT DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_seen_emails_date
            ON seen_emails(date_received DESC);

        CREATE INDEX IF NOT EXISTS idx_seen_emails_importance
            ON seen_emails(importance);
    """)


def is_email_seen(uid: str) -> bool:
    """Check if an email UID has already been processed."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM seen_emails WHERE uid = ?", (uid,)
        ).fetchone()
        return row is not None


def mark_email_seen(
    uid: str,
    message_id: str,
    subject: str,
    sender: str,
    date_received: str,
    importance: str = "normal",
    summary: str = "",
):
    """Record an email as seen with its summary."""
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO seen_emails
                (uid, message_id, subject, sender, date_received, importance, summary, notified_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                message_id,
                subject,
                sender,
                date_received,
                importance,
                summary,
                datetime.now().isoformat(),
            ),
        )


def record_failure(uid: str, error: str) -> int:
    """Count one more failed attempt for this email; returns the total so far."""
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO failures (uid, attempts, last_error, updated_at)
            VALUES (?, 1, ?, datetime('now'))
            ON CONFLICT(uid) DO UPDATE SET
                attempts = attempts + 1,
                last_error = excluded.last_error,
                updated_at = excluded.updated_at
            """,
            (uid, error[:500]),
        )
        row = conn.execute("SELECT attempts FROM failures WHERE uid = ?", (uid,)).fetchone()
        return row["attempts"]


def clear_failure(uid: str):
    """Forget the failed attempts of an email that has now been handled."""
    with _connect() as conn:
        conn.execute("DELETE FROM failures WHERE uid = ?", (uid,))


def get_recent_emails(limit: int = 15) -> list[dict]:
    """Get the most recent email summaries."""
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT uid, subject, sender, date_received, importance, summary, notified_at
            FROM seen_emails
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_email_count() -> int:
    """Get total number of tracked emails."""
    with _connect() as conn:
        row = conn.execute("SELECT COUNT(*) as cnt FROM seen_emails").fetchone()
        return row["cnt"]


def get_state(key: str, default: str = "") -> str:
    """Get a persistent app state value."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT value FROM app_state WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else default


def set_state(key: str, value: str):
    """Set a persistent app state value."""
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_state (key, value) VALUES (?, ?)",
            (key, value),
        )


def clear_old_emails(days: int = 30):
    """Remove emails (and stale failure counts) older than the specified number of days."""
    with _connect() as conn:
        conn.execute(
            """
            DELETE FROM seen_emails
            WHERE created_at < datetime('now', ? || ' days')
            """,
            (f"-{days}",),
        )
        conn.execute(
            "DELETE FROM failures WHERE updated_at < datetime('now', ? || ' days')",
            (f"-{days}",),
        )
