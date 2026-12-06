"""What happens to each new email: analyze, notify, then record."""

from datetime import datetime

import database
from ai_summarizer import EmailAnalysis
from email_monitor import EmailInfo
from processing import process_emails


def email(uid, subject="Hello"):
    return EmailInfo(uid=uid, message_id=f"<{uid}@x>", subject=subject, sender="a@x.com",
                     sender_name="Ann", date=datetime(2026, 12, 6, 9, 0), body_text="Body",
                     body_html="", has_attachments=False)


class FakeSummarizer:
    def __init__(self, levels=None, fail_on=()):
        self.levels = levels or {}
        self.fail_on = set(fail_on)

    def analyze_email(self, subject, **kwargs):
        if subject in self.fail_on:
            raise RuntimeError("AI exploded")
        return EmailAnalysis(importance=self.levels.get(subject, "normal"), summary=f"about {subject}",
                             action_needed=True, action_description="Reply")


class FakeNotifier:
    def __init__(self, fail=False, fail_batch=False):
        self.sent, self.batches = [], []
        self.fail, self.fail_batch = fail, fail_batch

    def send_notification(self, **kw):
        if self.fail:
            raise RuntimeError("toast failed")
        self.sent.append(kw)

    def send_batch_summary(self, items):
        if self.fail_batch:
            raise RuntimeError("toast failed")
        self.batches.append(items)


def test_each_email_is_notified_and_recorded():
    notifier = FakeNotifier()
    result = process_emails([email("1", "A"), email("2", "B")], FakeSummarizer(), notifier)

    assert result.notified == 2 and not result.failed
    assert [n["subject"] for n in notifier.sent] == ["A", "B"]
    assert database.is_email_seen("1") and database.is_email_seen("2")


def test_low_priority_mail_goes_into_one_combined_notification():
    notifier = FakeNotifier()
    levels = {"Promo 1": "low", "Promo 2": "low", "Boss": "critical"}
    result = process_emails([email("1", "Promo 1"), email("2", "Promo 2"), email("3", "Boss")],
                            FakeSummarizer(levels), notifier)

    assert [n["subject"] for n in notifier.sent] == ["Boss"]
    assert [i["subject"] for i in notifier.batches[0]] == ["Promo 1", "Promo 2"]
    assert (result.notified, result.batched) == (1, 2)
    assert database.get_email_count() == 3


def test_action_required_only_shows_for_important_mail():
    notifier = FakeNotifier()
    process_emails([email("1", "Hi"), email("2", "Boss")], FakeSummarizer({"Boss": "important"}), notifier)
    assert {n["subject"]: n["action_needed"] for n in notifier.sent} == {"Hi": False, "Boss": True}


def test_a_failed_notification_leaves_the_email_unseen_for_the_next_check():
    # The old code recorded the email first, so a crash here lost it for good
    result = process_emails([email("1")], FakeSummarizer(), FakeNotifier(fail=True))

    assert result.failed == ["1"]
    assert not database.is_email_seen("1")


def test_a_failed_batch_leaves_all_its_emails_unseen():
    result = process_emails([email("1", "P1"), email("2", "P2")],
                            FakeSummarizer({"P1": "low", "P2": "low"}), FakeNotifier(fail_batch=True))

    assert sorted(result.failed) == ["1", "2"]
    assert database.get_email_count() == 0


def test_one_bad_email_does_not_stop_the_others():
    notifier = FakeNotifier()
    result = process_emails([email("1", "Broken"), email("2", "Fine")],
                            FakeSummarizer(fail_on={"Broken"}), notifier)

    assert result.failed == ["1"]
    assert [n["subject"] for n in notifier.sent] == ["Fine"]
    assert database.is_email_seen("2") and not database.is_email_seen("1")
