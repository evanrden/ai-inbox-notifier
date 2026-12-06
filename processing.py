"""
Processing module — what happens to each new email: analyze, notify, record.

Kept apart from main.py (which owns the tray icon and the polling thread) so the
logic can be tested without a desktop, an inbox or an API key.
"""

import logging
from dataclasses import dataclass, field

import database

logger = logging.getLogger("email_notifier.processing")


@dataclass
class CheckResult:
    """What one check did, for the tray status and the log."""
    notified: int = 0
    batched: int = 0
    failed: list[str] = field(default_factory=list)


def process_emails(emails, summarizer, notifier) -> CheckResult:
    """
    Analyze each email, notify about it, and only then record it as seen.

    Recording comes last on purpose: if the analysis or the notification throws,
    the email is not marked seen and the next check tries it again, instead of
    it disappearing silently. One bad email doesn't stop the others.
    """
    result = CheckResult()
    low_priority = []

    for email in emails:
        try:
            analysis = summarizer.analyze_email(
                subject=email.subject,
                sender=email.sender,
                sender_name=email.sender_name,
                body=email.get_truncated_body(),
                has_attachments=email.has_attachments,
            )

            logger.info(f"  {analysis.emoji} [{analysis.label}] {email.sender}: {email.subject}")
            logger.info(f"    Summary: {analysis.summary}")
            if analysis.action_needed:
                logger.info(f"    Action: {analysis.action_description}")

            if analysis.importance == "low":
                # Low priority: one combined notification after the loop
                low_priority.append((email, analysis))
                continue

            notifier.send_notification(
                subject=email.subject,
                sender=email.sender_name or email.sender,
                summary=analysis.summary,
                importance=analysis.importance,
                action_needed=analysis.action_needed and analysis.is_important,
            )
            _record(email, analysis)
            result.notified += 1

        except Exception as e:
            logger.error(f"Could not process '{email.subject}': {e} (will retry next check)")
            result.failed.append(email.uid)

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
                _record(email, analysis)
            result.batched = len(low_priority)
        except Exception as e:
            logger.error(f"Batch notification failed: {e} (will retry next check)")
            result.failed.extend(email.uid for email, _ in low_priority)

    return result


def _record(email, analysis):
    database.mark_email_seen(
        uid=email.uid,
        message_id=email.message_id,
        subject=email.subject,
        sender=email.sender,
        date_received=email.date.isoformat() if email.date else "",
        importance=analysis.importance,
        summary=analysis.summary,
    )
