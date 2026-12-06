"""Retries: Gemini being busy, and emails that keep failing."""

from datetime import datetime

import pytest
from google.genai import errors

import database
from ai_summarizer import AIBusy, AISummarizer, EmailAnalysis
from email_monitor import EmailInfo
from processing import MAX_ATTEMPTS, process_emails


def email(uid, subject="Hello"):
    return EmailInfo(uid=uid, message_id=f"<{uid}@x>", subject=subject, sender="a@x.com",
                     sender_name="Ann", date=datetime(2026, 12, 6, 9, 0), body_text="Body",
                     body_html="", has_attachments=False)


class Notifier:
    def __init__(self):
        self.sent, self.batches = [], []

    def send_notification(self, **kw):
        self.sent.append(kw)

    def send_batch_summary(self, items):
        self.batches.append(items)


class BusyAfter:
    """Answers the first n emails, then says Gemini is rate limited."""
    def __init__(self, n):
        self.n, self.calls = n, 0

    def analyze_email(self, subject, **kwargs):
        self.calls += 1
        if self.calls > self.n:
            raise AIBusy("429 RESOURCE_EXHAUSTED")
        return EmailAnalysis("normal", f"about {subject}", False, "")


class AlwaysBroken:
    def analyze_email(self, **kwargs):
        raise ValueError("cannot read this email")


# ── Gemini busy ─────────────────────────────────────────────

def test_when_gemini_is_busy_the_rest_waits_for_the_next_check():
    notifier = Notifier()
    result = process_emails([email("1", "A"), email("2", "B"), email("3", "C")], BusyAfter(1), notifier)

    assert [n["subject"] for n in notifier.sent] == ["A"]
    assert result.deferred == ["2", "3"]
    assert database.is_email_seen("1")
    assert not database.is_email_seen("2") and not database.is_email_seen("3")


def test_busy_does_not_use_up_an_attempt():
    for _ in range(MAX_ATTEMPTS + 2):
        process_emails([email("1")], BusyAfter(0), Notifier())

    assert not database.is_email_seen("1")      # still waiting, never given up on
    assert database.record_failure("1", "x") == 1   # no failures were counted before


class FakeModels:
    def __init__(self, error):
        self.error = error

    def generate_content(self, **kwargs):
        raise self.error


def summarizer_raising(error):
    s = AISummarizer()
    s._initialized = True
    s._client = type("Client", (), {"models": FakeModels(error)})()
    return s


@pytest.mark.parametrize("code", [429, 503])
def test_a_rate_limit_or_overload_from_gemini_raises_busy(code):
    with pytest.raises(AIBusy):
        summarizer_raising(errors.APIError(code, {"error": {"message": "slow down"}})).analyze_email(
            subject="Invoice", sender="a@x.com", sender_name="A", body="Pay")


def test_other_gemini_errors_still_use_the_keyword_fallback():
    analysis = summarizer_raising(errors.APIError(400, {"error": {"message": "bad request"}})).analyze_email(
        subject="URGENT: payment failed", sender="a@x.com", sender_name="A", body="")
    assert analysis.importance == "critical"


# ── Emails that keep failing ────────────────────────────────

def test_a_failing_email_is_retried_then_given_up_after_the_last_attempt():
    notifier = Notifier()
    for attempt in range(1, MAX_ATTEMPTS):
        result = process_emails([email("1", "Weird")], AlwaysBroken(), notifier)
        assert result.failed == ["1"], f"attempt {attempt}"
        assert not database.is_email_seen("1")

    result = process_emails([email("1", "Weird")], AlwaysBroken(), notifier)

    assert result.given_up == ["1"] and not result.failed
    assert database.is_email_seen("1")
    assert "Could not be analyzed" in database.get_recent_emails()[0]["summary"]
    assert notifier.sent[-1]["subject"] == "Weird"   # told once, not silently skipped


def test_a_success_after_a_failure_resets_the_count():
    process_emails([email("1")], AlwaysBroken(), Notifier())
    process_emails([email("1")], BusyAfter(99), Notifier())   # works this time

    assert database.is_email_seen("1")
    assert database.record_failure("1", "x") == 1


def test_failure_counts_are_per_email():
    assert database.record_failure("a", "x") == 1
    assert database.record_failure("a", "x") == 2
    assert database.record_failure("b", "x") == 1
