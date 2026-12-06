"""
Email Monitor module — connects to QQ Mail/Foxmail via IMAP and fetches new emails.
"""

import logging
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from bs4 import BeautifulSoup
from imap_tools import MailBox, AND, MailMessage

import config
import database

logger = logging.getLogger("email_notifier.monitor")


@dataclass
class EmailInfo:
    """Parsed email data."""
    uid: str
    message_id: str
    subject: str
    sender: str
    sender_name: str
    date: datetime
    body_text: str
    body_html: str
    has_attachments: bool
    attachment_names: list[str] = field(default_factory=list)

    @property
    def clean_body(self) -> str:
        """Get clean text body, stripping HTML if needed."""
        if self.body_text and self.body_text.strip():
            return self._clean_text(self.body_text)

        if self.body_html:
            return self._html_to_text(self.body_html)

        return ""

    @staticmethod
    def _clean_text(text: str) -> str:
        """Clean up plain text email body."""
        import re
        # Collapse excessive whitespace
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r'[ \t]{2,}', ' ', text)
        # Remove common email artifacts
        text = re.sub(r'-{3,}', '', text)
        text = re.sub(r'_{3,}', '', text)
        return text.strip()

    @staticmethod
    def _html_to_text(html: str) -> str:
        """Convert HTML email body to clean plain text."""
        soup = BeautifulSoup(html, "html.parser")

        # Remove script/style elements
        for tag in soup(["script", "style", "head", "meta", "link"]):
            tag.decompose()

        # Get text
        text = soup.get_text(separator="\n", strip=True)

        # Clean up
        import re
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r'[ \t]{2,}', ' ', text)
        return text.strip()

    def get_truncated_body(self, max_length: int = None) -> str:
        """Get body text truncated to max length."""
        if max_length is None:
            max_length = config.MAX_BODY_LENGTH
        body = self.clean_body
        if len(body) > max_length:
            return body[:max_length] + "..."
        return body


class EmailMonitor:
    """Monitors a QQ Mail / Foxmail inbox for new emails via IMAP."""

    def __init__(self):
        self.server = config.IMAP_SERVER
        self.port = config.IMAP_PORT
        self.email = config.EMAIL_ADDRESS
        self.auth_code = config.EMAIL_AUTH_CODE
        self._last_check: Optional[datetime] = None

    def _open_mailbox(self, readonly: bool = True) -> MailBox:
        """
        Connect, authenticate, and select INBOX.

        The IMAP ID command is sent between LOGIN and SELECT because
        QQ/NetEase servers reject folder selection from clients that
        don't identify themselves ("Unsafe Login" error).
        """
        mailbox = MailBox(self.server, self.port)
        try:
            mailbox.login(self.email, self.auth_code, initial_folder=None)
            self._send_client_id(mailbox)
            mailbox.folder.set("INBOX", readonly=readonly)
            return mailbox
        except Exception:
            try:
                mailbox.logout()
            except Exception:
                pass
            raise

    def _send_client_id(self, mailbox: MailBox):
        """Send the IMAP ID command (RFC 2971). Required by QQ/NetEase, harmless elsewhere."""
        try:
            mailbox.client.xatom(
                "ID",
                '("name" "EmailNotifier" "version" "1.0" "vendor" "python" '
                f'"contact" "{self.email}")',
            )
        except Exception as e:
            logger.debug(f"IMAP ID command not accepted (usually harmless): {e}")

    def test_connection(self) -> tuple[bool, str]:
        """Test IMAP connection. Returns (success, message)."""
        try:
            with self._open_mailbox() as mb:
                folder_count = len(mb.folder.list())
                return True, f"Connected! Found {folder_count} folders."
        except Exception as e:
            logger.error(f"Connection test failed: {e}")
            return False, f"Connection failed: {str(e)}"

    def fetch_new_emails(self) -> list[EmailInfo]:
        """
        Fetch unread emails that haven't been seen before.
        Returns a list of EmailInfo objects for new, unseen emails.
        """
        new_emails = []

        try:
            with self._open_mailbox() as mb:
                # Fetch unseen emails from the last 3 days to limit scope
                date_since = datetime.now() - timedelta(days=3)

                criteria = AND(
                    seen=False,
                    date_gte=date_since.date()
                )

                # mark_seen=False → BODY.PEEK, so unread mail stays unread
                for msg in mb.fetch(criteria, limit=50, reverse=True, mark_seen=False):
                    uid = msg.uid
                    if not uid:
                        continue

                    # Skip if already processed
                    if database.is_email_seen(uid):
                        continue

                    email_info = self._parse_message(msg)
                    if email_info:
                        new_emails.append(email_info)
                        logger.info(
                            f"New email: [{email_info.sender}] {email_info.subject}"
                        )

            self._last_check = datetime.now()
            database.set_state("last_check", self._last_check.isoformat())

            if new_emails:
                logger.info(f"Found {len(new_emails)} new email(s)")
            else:
                logger.debug("No new emails")

        except Exception as e:
            logger.error(f"Error fetching emails: {e}")
            logger.debug(traceback.format_exc())

        return new_emails

    def _parse_message(self, msg: MailMessage) -> Optional[EmailInfo]:
        """Parse an IMAP message into an EmailInfo object."""
        try:
            # Extract sender name
            sender_name = ""
            if msg.from_values:
                sender_name = msg.from_values.name or ""

            # Attachment info
            attachments = list(msg.attachments)
            attachment_names = [att.filename for att in attachments if att.filename]

            return EmailInfo(
                uid=msg.uid or "",
                message_id=msg.headers.get("message-id", [""])[0] if msg.headers else "",
                subject=msg.subject or "(No Subject)",
                sender=msg.from_ or "unknown",
                sender_name=sender_name,
                date=msg.date or datetime.now(),
                body_text=msg.text or "",
                body_html=msg.html or "",
                has_attachments=len(attachments) > 0,
                attachment_names=attachment_names,
            )
        except Exception as e:
            logger.error(f"Error parsing message: {e}")
            return None

    @property
    def last_check(self) -> Optional[datetime]:
        """Get the timestamp of the last successful check."""
        if self._last_check:
            return self._last_check
        stored = database.get_state("last_check")
        if stored:
            try:
                self._last_check = datetime.fromisoformat(stored)
                return self._last_check
            except ValueError:
                pass
        return None
