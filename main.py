"""
╔══════════════════════════════════════════════════════════╗
║       📧  Foxmail Email Notifier with AI Summaries      ║
║                                                          ║
║  Monitors your QQ Mail / Foxmail inbox via IMAP,         ║
║  classifies importance with Google Gemini AI,            ║
║  and sends Windows desktop notifications.                ║
╚══════════════════════════════════════════════════════════╝
"""

import ctypes
import logging
import os
import sys
import time
import threading
from datetime import datetime

# Under pythonw.exe there is no console: stdout/stderr are None and any
# print/StreamHandler write would crash. Point them at devnull instead.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")
# Emoji-safe output even when redirected to a non-UTF-8 console/file
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

import config
import database
from email_monitor import EmailMonitor
from ai_summarizer import AISummarizer
from notifier import Notifier
from tray_icon import TrayApp

# ── Logging Setup ─────────────────────────────────────────

LOG_FORMAT = "%(asctime)s │ %(levelname)-8s │ %(name)-28s │ %(message)s"
LOG_DATE_FORMAT = "%H:%M:%S"

logging.basicConfig(
    level=logging.INFO,
    format=LOG_FORMAT,
    datefmt=LOG_DATE_FORMAT,
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            config.APP_DIR / "email_notifier.log",
            encoding="utf-8",
        ),
    ],
)

logger = logging.getLogger("email_notifier.main")


class EmailNotifierApp:
    """Main application controller — orchestrates all components."""

    def __init__(self):
        self.monitor = EmailMonitor()
        self.summarizer = AISummarizer()
        self.notifier = Notifier()
        self.tray: TrayApp | None = None

        self._running = False
        self._paused = False
        self._poll_thread: threading.Thread | None = None
        self._check_count = 0
        self._check_lock = threading.Lock()

    # ── Initialization ────────────────────────────────────

    def start(self):
        """Start the email notifier application."""
        self._print_banner()
        config.print_config_status()

        # Validate configuration
        errors = config.validate_config()
        if errors:
            logger.error("Configuration errors found:")
            for err in errors:
                logger.error(f"  ✗ {err}")
            logger.error("")
            logger.error("Please open .env and fill in your real credentials.")
            logger.error("See README.md for how to get them.")
            sys.exit(1)

        # Initialize AI Summarizer
        logger.info("Initializing Gemini AI...")
        ai_ok, ai_msg = self.summarizer.initialize()
        if ai_ok:
            logger.info(f"  ✓ {ai_msg}")
        else:
            logger.warning(f"  ⚠ {ai_msg}")
            logger.warning("  Will use keyword-based analysis as fallback")

        # Test IMAP connection
        logger.info("Testing IMAP connection...")
        imap_ok, imap_msg = self.monitor.test_connection()
        if imap_ok:
            logger.info(f"  ✓ {imap_msg}")
        else:
            logger.error(f"  ✗ {imap_msg}")
            logger.error("Please check your email address and authorization code.")
            sys.exit(1)

        # Start background polling
        self._running = True
        self._poll_thread = threading.Thread(
            target=self._poll_loop, daemon=True, name="email-poll"
        )
        self._poll_thread.start()
        logger.info(f"📡 Polling started (every {config.POLL_INTERVAL}s)")

        # Start system tray (blocks main thread)
        logger.info("🖥️  Starting system tray icon...")
        self.tray = TrayApp(
            on_check_now=self._do_manual_check,
            on_quit=self._shutdown,
            on_toggle_pause=self._toggle_pause,
        )
        self.tray.start()  # Blocks here until quit

    # ── Polling Loop ──────────────────────────────────────

    def _poll_loop(self):
        """Background loop that periodically checks for new emails."""
        # Initial delay to let the tray icon set up
        time.sleep(3)

        # Do an initial check immediately
        self._do_check()

        while self._running:
            # Sleep in small increments so we can exit quickly
            for _ in range(config.POLL_INTERVAL):
                if not self._running:
                    return
                time.sleep(1)

            if not self._paused:
                self._do_check()

    def _do_manual_check(self):
        """Tray-menu 'Check Now' — runs even while monitoring is paused."""
        self._do_check(manual=True)

    def _do_check(self, manual: bool = False):
        """Perform a single email check cycle."""
        if self._paused and not manual:
            logger.debug("Monitoring is paused, skipping check")
            return

        # Skip if a check is already running (poll + manual overlap)
        if not self._check_lock.acquire(blocking=False):
            logger.debug("Check already in progress, skipping")
            return
        try:
            self._run_check()
        finally:
            self._check_lock.release()

    def _run_check(self):
        self._check_count += 1
        now = datetime.now().strftime("%H:%M:%S")
        logger.info(f"─── Check #{self._check_count} at {now} ───")

        if self.tray:
            self.tray.update_status(f"Checking... ({now})")

        try:
            # Fetch new emails
            new_emails = self.monitor.fetch_new_emails()

            # First successful check: don't flood notifications (and the AI
            # quota) with mail that was already sitting unread in the inbox
            if database.get_state("baseline_done") != "1":
                self._record_baseline(new_emails)
                if self.tray:
                    self.tray.update_status(f"✅ Monitoring ({now})")
                return

            if not new_emails:
                if self.tray:
                    self.tray.update_status(f"✅ No new emails ({now})")
                return

            logger.info(f"Processing {len(new_emails)} new email(s)...")

            # Analyze and notify for each email
            low_priority_batch = []

            for email in new_emails:
                # AI analysis
                analysis = self.summarizer.analyze_email(
                    subject=email.subject,
                    sender=email.sender,
                    sender_name=email.sender_name,
                    body=email.get_truncated_body(),
                    has_attachments=email.has_attachments,
                )

                # Log the analysis
                logger.info(
                    f"  {analysis.emoji} [{analysis.label}] "
                    f"{email.sender}: {email.subject}"
                )
                logger.info(f"    Summary: {analysis.summary}")
                if analysis.action_needed:
                    logger.info(f"    Action: {analysis.action_description}")

                # Save to database
                database.mark_email_seen(
                    uid=email.uid,
                    message_id=email.message_id,
                    subject=email.subject,
                    sender=email.sender,
                    date_received=email.date.isoformat() if email.date else "",
                    importance=analysis.importance,
                    summary=analysis.summary,
                )

                # Send notification based on importance
                if analysis.importance in ("critical", "important"):
                    self.notifier.send_notification(
                        subject=email.subject,
                        sender=email.sender_name or email.sender,
                        summary=analysis.summary,
                        importance=analysis.importance,
                        action_needed=analysis.action_needed,
                    )
                elif analysis.importance == "normal":
                    self.notifier.send_notification(
                        subject=email.subject,
                        sender=email.sender_name or email.sender,
                        summary=analysis.summary,
                        importance="normal",
                        action_needed=False,
                    )
                else:
                    # Low priority — batch
                    low_priority_batch.append({
                        "sender": email.sender_name or email.sender,
                        "subject": email.subject,
                        "summary": analysis.summary,
                    })

            # Send batch notification for low-priority emails
            if low_priority_batch:
                self.notifier.send_batch_summary(low_priority_batch)

            if self.tray:
                self.tray.update_status(
                    f"📬 {len(new_emails)} new ({now})"
                )

        except Exception as e:
            logger.error(f"Check failed: {e}")
            if self.tray:
                self.tray.update_status(f"⚠️ Error ({now})")

    def _record_baseline(self, emails):
        """Record pre-existing unread mail as seen without analyzing or notifying."""
        for email in emails:
            database.mark_email_seen(
                uid=email.uid,
                message_id=email.message_id,
                subject=email.subject,
                sender=email.sender,
                date_received=email.date.isoformat() if email.date else "",
                importance="low",
                summary="(already unread in inbox when monitoring started — not analyzed)",
            )
        database.set_state("baseline_done", "1")

        count = len(emails)
        logger.info(
            f"Baseline recorded: {count} existing unread email(s). "
            "Notifying only for mail that arrives from now on."
        )
        if count:
            message = (
                f"{count} existing unread email(s) noted. "
                "You'll be notified about mail that arrives from now on."
            )
        else:
            message = "You'll be notified when new mail arrives."
        self.notifier.send_status_notification(
            "📧 Email Notifier is watching your inbox", message
        )

    # ── Controls ──────────────────────────────────────────

    def _toggle_pause(self, paused: bool):
        """Toggle the polling pause state."""
        self._paused = paused
        state = "paused ⏸️" if paused else "resumed ▶️"
        logger.info(f"Monitoring {state}")
        if self.tray:
            self.tray.update_status(f"{'⏸️ Paused' if paused else '✅ Monitoring'}")
            self.tray.set_paused(paused)

    def _shutdown(self):
        """Clean shutdown."""
        logger.info("Shutting down...")
        self._running = False

        # Clean old data
        try:
            database.clear_old_emails(days=30)
        except Exception:
            pass

        logger.info("Goodbye! 👋")

    # ── Banner ────────────────────────────────────────────

    @staticmethod
    def _print_banner():
        banner = """
╔══════════════════════════════════════════════════════════╗
║                                                          ║
║   📧  Foxmail Email Notifier                             ║
║       with AI-Powered Summaries                          ║
║                                                          ║
║   • Monitors QQ Mail / Foxmail via IMAP                  ║
║   • Classifies email importance with Gemini AI           ║
║   • Sends Windows desktop notifications                  ║
║   • Runs silently in system tray                         ║
║                                                          ║
╚══════════════════════════════════════════════════════════╝
"""
        print(banner)


# ── Entry Point ───────────────────────────────────────────

_instance_mutex = None  # keep the handle alive for the process lifetime


def acquire_single_instance() -> bool:
    """
    Claim a per-session named mutex so only one copy of the notifier runs
    (e.g. run.bat double-clicked twice). Fails open if the check itself errors.
    """
    global _instance_mutex
    ERROR_ALREADY_EXISTS = 183
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _instance_mutex = kernel32.CreateMutexW(
            None, False, "EmailNotifier_SingleInstance"
        )
        return ctypes.get_last_error() != ERROR_ALREADY_EXISTS
    except Exception:
        return True


def main():
    if not acquire_single_instance():
        logger.warning("Email Notifier is already running — exiting this copy.")
        try:
            Notifier().send_status_notification(
                "📧 Email Notifier",
                "Already running — look for the envelope icon in the system tray.",
            )
            time.sleep(2)  # let the toast thread fire before exiting
        except Exception:
            pass
        sys.exit(0)

    try:
        app = EmailNotifierApp()
        app.start()
    except KeyboardInterrupt:
        logger.info("\nInterrupted by user. Goodbye! 👋")
        sys.exit(0)
    except Exception as e:
        logger.critical(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
