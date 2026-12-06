"""
Database module — SQLite storage for tracking seen emails and storing summaries.
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path
from config import DB_PATH


def get_connection() -> sqlite3.Connection:
    """Get a database connection, creating tables if needed."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    _create_tables(conn)
    return conn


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

        CREATE INDEX IF NOT EXISTS idx_seen_emails_date
            ON seen_emails(date_received DESC);

        CREATE INDEX IF NOT EXISTS idx_seen_emails_importance
            ON seen_emails(importance);
    """)
    conn.commit()


def is_email_seen(uid: str) -> bool:
    """Check if an email UID has already been processed."""
    with get_connection() as conn:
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
    with get_connection() as conn:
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
        conn.commit()


def get_recent_emails(limit: int = 15) -> list[dict]:
    """Get the most recent email summaries."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT uid, subject, sender, date_received, importance, summary, notified_at
            FROM seen_emails
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_email_count() -> int:
    """Get total number of tracked emails."""
    with get_connection() as conn:
        row = conn.execute("SELECT COUNT(*) as cnt FROM seen_emails").fetchone()
        return row["cnt"]


def get_state(key: str, default: str = "") -> str:
    """Get a persistent app state value."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT value FROM app_state WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else default


def set_state(key: str, value: str):
    """Set a persistent app state value."""
    with get_connection() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_state (key, value) VALUES (?, ?)",
            (key, value),
        )
        conn.commit()


def clear_old_emails(days: int = 30):
    """Remove emails older than the specified number of days."""
    with get_connection() as conn:
        conn.execute(
            """
            DELETE FROM seen_emails
            WHERE created_at < datetime('now', ? || ' days')
            """,
            (f"-{days}",),
        )
        conn.commit()
