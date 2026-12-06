"""
Processing module — what happens to each new email: analyze, notify, record.

Kept apart from main.py (which owns the tray icon and the polling thread) so the
logic can be tested without a desktop, an inbox or an API key.
"""

import logging
from dataclasses import dataclass, field

import database
from ai_summarizer import AIBusy

logger = logging.getLogger("email_notifier.processing")

# After this many failed checks an email is recorded as "could not be analyzed" and dropped,
# so one email the app can't handle doesn't call the AI every 2 minutes forever.
MAX_ATTEMPTS = 3


@dataclass
class CheckResult:
    """What one check did, for the tray status and the log."""
    notified: int = 0
    batched: int = 0
    failed: list[str] = field(default_factory=list)      # will be tried again
    given_up: list[str] = field(default_factory=list)    # failed MAX_ATTEMPTS times
    deferred: list[str] = field(default_factory=list)    # AI busy: next check, no attempt used


def process_emails(emails, summarizer, notifier) -> CheckResult:
    """
    Analyze each email, notify about it, and only then record it as seen.

    Recording comes last on purpose: if the analysis or the notification throws,
    the email is not marked seen and the next check tries it again, instead of
    it disappearing silently. One bad email doesn't stop the others, and after
    MAX_ATTEMPTS failures it is recorded anyway. When Gemini says it is busy
    (rate limit), the remaining emails simply wait for the next check.
    """
    result = CheckResult()
    low_priority = []

    for i, email in enumerate(emails):
        try:
            analysis = summarizer.analyze_email(
                subject=email.subject,
                sender=email.sender,
                sender_name=email.sender_name,
                body=email.get_truncated_body(),
                has_attachments=email.has_attachments,
            )
        except AIBusy:
            result.deferred = [e.uid for e in emails[i:]]
            logger.info(f"AI busy: {len(result.deferred)} email(s) left for the next check")
            break
        except Exception as e:
            _failed(email, e, notifier, result)
            continue

        logger.info(f"  {analysis.emoji} [{analysis.label}] {email.sender}: {email.subject}")
        logger.info(f"    Summary: {analysis.summary}")
        if analysis.action_needed:
            logger.info(f"    Action: {analysis.action_description}")

        if analysis.importance == "low":
            # Low priority: one combined notification after the loop
            low_priority.append((email, analysis))
            continue

        try:
            notifier.send_notification(
                subject=email.subject,
                sender=email.sender_name or email.sender,
                summary=analysis.summary,
                importance=analysis.importance,
                action_needed=analysis.action_needed and analysis.is_important,
            )
            _record(email, analysis.importance, analysis.summary)
            result.notified += 1
        except Exception as e:
            _failed(email, e, notifier, result)

    if low_priority:
        try:
            notifier.send_batch_summary([
                {
                    "sender": email.sender_name or email.sender,
                    "subject": email.subject,
                    "summary": analysis.summary,
                }
                for email, analysis in low_priority
            ])
            for email, analysis in low_priority:
                _record(email, analysis.importance, analysis.summary)
            result.batched = len(low_priority)
        except Exception as e:
            for email, _ in low_priority:
                _failed(email, e, notifier, result)

    return result


def _failed(email, error, notifier, result: CheckResult):
    """Count the failure; retry next check, or give up after MAX_ATTEMPTS."""
    attempts = database.record_failure(email.uid, str(error))
    if attempts < MAX_ATTEMPTS:
        logger.error(f"Could not process '{email.subject}' (try {attempts}/{MAX_ATTEMPTS}): {error}")
        result.failed.append(email.uid)
        return

    logger.error(f"Giving up on '{email.subject}' after {attempts} tries: {error}")
    summary = f"Could not be analyzed after {attempts} tries"
    _record(email, "normal", summary)
    result.given_up.append(email.uid)
    try:
        # One plain notification, so the email isn't silently skipped
        notifier.send_notification(subject=email.subject, sender=email.sender_name or email.sender,
                                   summary=summary, importance="normal", action_needed=False)
    except Exception as e:
        logger.error(f"  ...and the notification for it failed too: {e}")


def _record(email, importance: str, summary: str):
    database.mark_email_seen(
        uid=email.uid,
        message_id=email.message_id,
        subject=email.subject,
        sender=email.sender,
        date_received=email.date.isoformat() if email.date else "",
        importance=importance,
        summary=summary,
    )
    database.clear_failure(email.uid)
