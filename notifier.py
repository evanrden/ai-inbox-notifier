"""
Notifier module — Windows toast notifications with importance-based styling.
"""

import logging
import threading
from typing import Optional

import config

logger = logging.getLogger("email_notifier.notifier")

# Try to import win11toast, fall back gracefully
try:
    from win11toast import toast
    HAS_WIN11TOAST = True
except ImportError:
    HAS_WIN11TOAST = False
    logger.warning("win11toast not available — notifications will be logged only")


class Notifier:
    """Sends Windows toast notifications for new emails."""

    # Importance-based notification config
    NOTIFICATION_STYLES = {
        "critical": {
            "title_prefix": "🔴 URGENT EMAIL",
            "duration": "long",
            "audio": "ms-winsoundevent:Notification.Looping.Alarm",
        },
        "important": {
            "title_prefix": "🟡 Important Email",
            "duration": "long",
            "audio": "ms-winsoundevent:Notification.Mail",
        },
        "normal": {
            "title_prefix": "🟢 New Email",
            "duration": "short",
            "audio": "ms-winsoundevent:Notification.Mail",
        },
        "low": {
            "title_prefix": "⚪ Email",
            "duration": "short",
            "audio": "ms-winsoundevent:Notification.Default",
        },
    }

    def __init__(self):
        self._enabled = True

    @property
    def is_available(self) -> bool:
        return HAS_WIN11TOAST

    def enable(self):
        self._enabled = True
        logger.info("Notifications enabled")

    def disable(self):
        self._enabled = False
        logger.info("Notifications disabled")

    def send_notification(
        self,
        subject: str,
        sender: str,
        summary: str,
        importance: str = "normal",
        action_needed: bool = False,
    ):
        """
        Send a Windows toast notification for an email.

        Args:
            subject: Email subject line
            sender: Sender email/name
            summary: AI-generated summary
            importance: One of 'critical', 'important', 'normal', 'low'
            action_needed: Whether the email requires action
        """
        if not self._enabled:
            logger.debug(f"Notifications disabled, skipping: {subject}")
            return

        style = self.NOTIFICATION_STYLES.get(importance, self.NOTIFICATION_STYLES["normal"])

        title = f"{style['title_prefix']}"
        body_lines = [
            f"📨 From: {sender}",
            f"📋 {subject}",
            "",
            f"💡 {summary}",
        ]
        if action_needed:
            body_lines.append("\n⚡ Action Required")

        body = "\n".join(body_lines)

        if HAS_WIN11TOAST:
            # Clicking the toast opens the inbox in the browser
            self._send_toast(title, body, style, on_click=config.WEBMAIL_URL)
        else:
            # Console fallback
            logger.info(f"[NOTIFICATION] {title}")
            logger.info(f"  {body}")

    def _send_toast(self, title: str, body: str, style: dict, on_click: Optional[str] = None):
        """Send the actual Windows toast notification in a thread."""
        def _do_toast():
            extra = {"on_click": on_click} if on_click else {}
            try:
                toast(
                    title,
                    body,
                    duration=style.get("duration", "short"),
                    audio={
                        "src": style.get("audio", "ms-winsoundevent:Notification.Default"),
                        "loop": "false",
                    },
                    app_id="Foxmail Email Notifier",
                    **extra,
                )
            except Exception as e:
                logger.error(f"Toast notification failed: {e}")
                # Attempt simpler notification
                try:
                    toast(title, body, app_id="Foxmail Email Notifier", **extra)
                except Exception:
                    logger.error("Simple toast also failed")

        # Run in thread to avoid blocking
        thread = threading.Thread(target=_do_toast, daemon=True)
        thread.start()

    def send_batch_summary(self, email_summaries: list[dict]):
        """
        Send a single notification summarizing multiple low-priority emails.

        Args:
            email_summaries: List of dicts with 'sender', 'subject', 'summary'
        """
        if not self._enabled or not email_summaries:
            return

        count = len(email_summaries)
        title = f"📬 {count} New Email{'s' if count > 1 else ''}"

        lines = []
        for i, email in enumerate(email_summaries[:5]):  # Max 5 in batch
            sender = email.get("sender", "Unknown")
            subject = email.get("subject", "No Subject")
            lines.append(f"  • {sender}: {subject}")

        if count > 5:
            lines.append(f"  ... and {count - 5} more")

        body = "\n".join(lines)

        if HAS_WIN11TOAST:
            self._send_toast(
                title,
                body,
                {"duration": "short", "audio": "ms-winsoundevent:Notification.Default"},
                on_click=config.WEBMAIL_URL,
            )
        else:
            logger.info(f"[BATCH NOTIFICATION] {title}\n{body}")

    def send_status_notification(self, title: str, message: str):
        """Send a status/system notification (not email-related)."""
        if not HAS_WIN11TOAST:
            logger.info(f"[STATUS] {title}: {message}")
            return

        def _do_toast():
            try:
                toast(
                    title,
                    message,
                    duration="short",
                    app_id="Foxmail Email Notifier",
                )
            except Exception as e:
                logger.error(f"Status notification failed: {e}")

        thread = threading.Thread(target=_do_toast, daemon=True)
        thread.start()
