"""
Configuration module — loads settings from .env file.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the project root
_env_path = Path(__file__).parent / ".env"
load_dotenv(_env_path)


# ── Email Server ──────────────────────────────────────────
IMAP_SERVER = os.getenv("IMAP_SERVER", "imap.qq.com")
IMAP_PORT = int(os.getenv("IMAP_PORT", "993"))

# ── Credentials ───────────────────────────────────────────
EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS", "")
EMAIL_AUTH_CODE = os.getenv("EMAIL_AUTH_CODE", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# ── Polling ───────────────────────────────────────────────
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "120"))  # seconds

# ── Paths ─────────────────────────────────────────────────
APP_DIR = Path(__file__).parent
DB_PATH = APP_DIR / "email_notifier.db"
ICON_PATH = APP_DIR / "assets" / "tray_icon.png"

# ── AI Settings ───────────────────────────────────────────
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
MAX_BODY_LENGTH = 3000  # Truncate email bodies before sending to AI
# Language for AI summaries; empty = match the email's own language
SUMMARY_LANGUAGE = os.getenv("SUMMARY_LANGUAGE", "").strip()


# ── Notification Settings ─────────────────────────────────
MAX_NOTIFICATION_LENGTH = 200  # Max chars in notification body

_WEBMAIL_URLS = {
    "imap.qq.com": "https://mail.qq.com",
    "imap.exmail.qq.com": "https://exmail.qq.com",
    "imap.gmail.com": "https://mail.google.com",
    "imap.163.com": "https://mail.163.com",
    "imap.126.com": "https://mail.126.com",
    "outlook.office365.com": "https://outlook.live.com/mail",
}


def _default_webmail_url(server: str) -> str:
    if server in _WEBMAIL_URLS:
        return _WEBMAIL_URLS[server]
    # imap.example.com → https://mail.example.com
    domain = server.split(".", 1)[-1] if "." in server else server
    return f"https://mail.{domain}"


# Opened when a notification is clicked
WEBMAIL_URL = os.getenv("WEBMAIL_URL", "").strip() or _default_webmail_url(IMAP_SERVER)


# Template placeholders from .env.example count as "not set"
_PLACEHOLDERS = {
    "your_email@qq.com",
    "your_16_digit_auth_code",
    "your_gemini_api_key",
}


def _is_unset(value: str) -> bool:
    return not value or value.strip() in _PLACEHOLDERS


def validate_config() -> list[str]:
    """Check for missing required configuration. Returns list of error messages."""
    errors = []
    if _is_unset(EMAIL_ADDRESS):
        errors.append("EMAIL_ADDRESS is not set in .env")
    if _is_unset(EMAIL_AUTH_CODE):
        errors.append("EMAIL_AUTH_CODE is not set in .env")
    if _is_unset(GEMINI_API_KEY):
        errors.append("GEMINI_API_KEY is not set in .env")
    return errors


def print_config_status():
    """Print configuration status for debugging."""
    print("─" * 50)
    print("  📧 Foxmail Email Notifier — Configuration")
    print("─" * 50)
    print(f"  IMAP Server:    {IMAP_SERVER}:{IMAP_PORT}")
    print(f"  Email Address:  {'⚠️  NOT SET' if _is_unset(EMAIL_ADDRESS) else EMAIL_ADDRESS}")
    print(f"  Auth Code:      {'⚠️  NOT SET' if _is_unset(EMAIL_AUTH_CODE) else '✅ Set'}")
    print(f"  Gemini API Key: {'⚠️  NOT SET' if _is_unset(GEMINI_API_KEY) else '✅ Set'}")
    print(f"  AI Model:       {GEMINI_MODEL}")
    print(f"  Poll Interval:  {POLL_INTERVAL}s")
    print(f"  Database:       {DB_PATH}")
    print("─" * 50)
