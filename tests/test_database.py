"""SQLite storage."""

import sqlite3

import database


def mark(uid, **kw):
    database.mark_email_seen(uid=uid, message_id=f"<{uid}@x>", subject=kw.get("subject", uid),
                             sender="a@x.com", date_received="2026-12-06T09:00:00",
                             importance=kw.get("importance", "normal"), summary="s")


def test_an_email_is_seen_once_marked():
    assert not database.is_email_seen("1")
    mark("1")
    assert database.is_email_seen("1")
    assert database.get_email_count() == 1


def test_marking_twice_keeps_one_row():
    mark("1", importance="low")
    mark("1", importance="critical")
    assert database.get_email_count() == 1
    assert database.get_recent_emails()[0]["importance"] == "critical"


def test_recent_emails_newest_first_and_limited():
    for i in range(5):
        mark(str(i))
    recent = database.get_recent_emails(limit=3)
    assert [r["uid"] for r in recent] == ["4", "3", "2"]


def test_state_is_stored_and_overwritten():
    assert database.get_state("baseline_done", "no") == "no"
    database.set_state("baseline_done", "1")
    database.set_state("baseline_done", "2")
    assert database.get_state("baseline_done") == "2"


def test_old_emails_are_cleared(temp_db):
    mark("old")
    mark("new")
    conn = sqlite3.connect(temp_db)
    conn.execute("UPDATE seen_emails SET created_at = datetime('now', '-40 days') WHERE uid = 'old'")
    conn.commit()
    conn.close()

    database.clear_old_emails(days=30)

    assert not database.is_email_seen("old")
    assert database.is_email_seen("new")


def test_connections_are_closed(monkeypatch):
    # sqlite3's own "with conn:" never closes; ours must, or every query leaks one
    opened = []
    real_connect = sqlite3.connect

    def tracking_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        opened.append(conn)
        return conn

    monkeypatch.setattr(database.sqlite3, "connect", tracking_connect)
    mark("1")
    database.is_email_seen("1")
    database.get_recent_emails()

    assert len(opened) == 3
    for conn in opened:
        try:
            conn.execute("SELECT 1")
            raise AssertionError("connection was left open")
        except sqlite3.ProgrammingError:
            pass   # "Cannot operate on a closed database."


def test_a_failed_write_is_rolled_back():
    try:
        with database._connect() as conn:
            conn.execute("INSERT INTO app_state (key, value) VALUES ('k', 'v')")
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert database.get_state("k", "missing") == "missing"
