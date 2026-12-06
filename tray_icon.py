"""
System Tray Icon module — runs the app silently in the Windows system tray.
"""

import logging
import threading
import tkinter as tk
from tkinter import scrolledtext
from typing import Callable, Optional
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont
import pystray
from pystray import MenuItem, Menu

import database

logger = logging.getLogger("email_notifier.tray")


def create_tray_icon_image() -> Image.Image:
    """
    Create a programmatic tray icon — a sleek envelope with a notification dot.
    """
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Envelope body — rounded rectangle
    envelope_color = (79, 140, 255)  # Vibrant blue
    draw.rounded_rectangle(
        [6, 16, 58, 48],
        radius=4,
        fill=envelope_color,
        outline=(60, 110, 220),
        width=1,
    )

    # Envelope flap — triangle on top
    flap_color = (100, 160, 255)
    draw.polygon(
        [(6, 16), (32, 36), (58, 16)],
        fill=flap_color,
        outline=(60, 110, 220),
    )

    # Inner V fold line
    draw.line([(6, 16), (32, 34), (58, 16)], fill=(50, 100, 200), width=1)

    # Notification dot — red circle at top-right
    dot_color = (255, 59, 48)  # iOS-style red
    draw.ellipse([44, 4, 60, 20], fill=dot_color, outline=(200, 40, 30), width=1)

    # "!" on the dot
    try:
        font = ImageFont.truetype("arial.ttf", 11)
    except (OSError, IOError):
        font = ImageFont.load_default()
    draw.text((49, 3), "!", fill="white", font=font)

    return img


class TrayApp:
    """System tray application using pystray."""

    def __init__(
        self,
        on_check_now: Optional[Callable] = None,
        on_quit: Optional[Callable] = None,
        on_toggle_pause: Optional[Callable] = None,
    ):
        self._on_check_now = on_check_now
        self._on_quit = on_quit
        self._on_toggle_pause = on_toggle_pause
        self._paused = False
        self._icon: Optional[pystray.Icon] = None
        self._status = "Starting..."
        self._recent_window_open = threading.Event()

    def _get_pause_text(self, _=None) -> str:
        return "▶️ Resume Monitoring" if self._paused else "⏸️ Pause Monitoring"

    def _get_status_text(self, _=None) -> str:
        return f"Status: {self._status}"

    def _build_menu(self) -> Menu:
        return Menu(
            MenuItem(self._get_status_text, enabled=False),
            Menu.SEPARATOR,
            MenuItem("🔄 Check Now", self._handle_check_now),
            MenuItem("📋 Recent Emails", self._handle_show_recent),
            Menu.SEPARATOR,
            MenuItem(self._get_pause_text, self._handle_toggle_pause),
            Menu.SEPARATOR,
            MenuItem("❌ Quit", self._handle_quit),
        )

    def start(self):
        """Start the system tray icon. This blocks the calling thread."""
        icon_image = create_tray_icon_image()
        self._icon = pystray.Icon(
            name="foxmail_notifier",
            icon=icon_image,
            title="Foxmail Email Notifier",
            menu=self._build_menu(),
        )
        logger.info("System tray icon started")
        self._icon.run()

    def stop(self):
        """Stop the system tray icon."""
        if self._icon:
            self._icon.stop()

    def update_status(self, status: str):
        """Update the status text shown in the tray menu."""
        self._status = status
        if self._icon:
            self._icon.update_menu()

    def set_paused(self, paused: bool):
        """Update the paused state (for menu display)."""
        self._paused = paused
        if self._icon:
            self._icon.update_menu()

    # ── Menu Handlers ──────────────────────────────────────

    def _handle_check_now(self, icon, item):
        """Trigger an immediate email check."""
        logger.info("Manual check requested from tray menu")
        if self._on_check_now:
            thread = threading.Thread(target=self._on_check_now, daemon=True)
            thread.start()

    def _handle_show_recent(self, icon, item):
        """Show recent emails in a popup window."""
        thread = threading.Thread(target=self._show_recent_window, daemon=True)
        thread.start()

    def _handle_toggle_pause(self, icon, item):
        """Toggle monitoring pause/resume."""
        self._paused = not self._paused
        if self._on_toggle_pause:
            self._on_toggle_pause(self._paused)
        self._icon.update_menu()

    def _handle_quit(self, icon, item):
        """Quit the application."""
        logger.info("Quit requested from tray menu")
        if self._on_quit:
            self._on_quit()
        self.stop()

    # ── Recent Emails Window ──────────────────────────────

    def _show_recent_window(self):
        """Show a Tkinter window with recent email summaries."""
        # Tk gets unstable with several roots across threads — allow one window
        if self._recent_window_open.is_set():
            logger.debug("Recent emails window already open")
            return
        self._recent_window_open.set()
        try:
            self._build_recent_window()
        finally:
            self._recent_window_open.clear()

    def _build_recent_window(self):
        try:
            recent = database.get_recent_emails(limit=15)

            root = tk.Tk()
            root.title("📬 Recent Emails — Foxmail Notifier")
            root.geometry("700x500")
            root.configure(bg="#1a1a2e")

            # Try to set icon
            try:
                root.iconphoto(False, tk.PhotoImage(data=""))
            except Exception:
                pass

            # Title bar
            title_frame = tk.Frame(root, bg="#16213e", pady=10)
            title_frame.pack(fill=tk.X)
            tk.Label(
                title_frame,
                text="📬 Recent Email Summaries",
                font=("Segoe UI", 14, "bold"),
                bg="#16213e",
                fg="#e0e0ff",
            ).pack()

            # Email count
            count = database.get_email_count()
            tk.Label(
                title_frame,
                text=f"Total tracked: {count} emails",
                font=("Segoe UI", 9),
                bg="#16213e",
                fg="#8888aa",
            ).pack()

            # Scrollable text area
            text_area = scrolledtext.ScrolledText(
                root,
                wrap=tk.WORD,
                font=("Consolas", 10),
                bg="#0f0f23",
                fg="#ccccdd",
                insertbackground="white",
                selectbackground="#3344aa",
                padx=12,
                pady=8,
                relief=tk.FLAT,
                borderwidth=0,
            )
            text_area.pack(fill=tk.BOTH, expand=True, padx=8, pady=(4, 8))

            # Configure text tags for styling
            text_area.tag_configure("header", foreground="#79b8ff", font=("Segoe UI", 10, "bold"))
            text_area.tag_configure("critical", foreground="#ff6b6b")
            text_area.tag_configure("important", foreground="#ffd93d")
            text_area.tag_configure("normal", foreground="#6bcb77")
            text_area.tag_configure("low", foreground="#888899")
            text_area.tag_configure("separator", foreground="#333355")
            text_area.tag_configure("time", foreground="#666688", font=("Consolas", 8))

            if not recent:
                text_area.insert(tk.END, "\n  No emails tracked yet.\n\n")
                text_area.insert(
                    tk.END,
                    "  Emails will appear here after the first check.\n",
                )
            else:
                for i, email in enumerate(recent):
                    importance = email.get("importance", "normal")
                    emoji_map = {
                        "critical": "🔴",
                        "important": "🟡",
                        "normal": "🟢",
                        "low": "⚪",
                    }
                    emoji = emoji_map.get(importance, "📧")
                    tag = importance if importance in ("critical", "important", "normal", "low") else "normal"

                    # Format date
                    date_str = email.get("date_received", "")
                    try:
                        dt = datetime.fromisoformat(str(date_str))
                        date_str = dt.strftime("%m/%d %H:%M")
                    except (ValueError, TypeError):
                        date_str = str(date_str)[:16]

                    text_area.insert(tk.END, f"  {emoji} ", tag)
                    text_area.insert(
                        tk.END,
                        f"{email.get('subject', 'No Subject')}\n",
                        "header",
                    )
                    text_area.insert(
                        tk.END,
                        f"     From: {email.get('sender', 'Unknown')}",
                        tag,
                    )
                    text_area.insert(tk.END, f"  ({date_str})\n", "time")

                    summary = email.get("summary", "")
                    if summary:
                        text_area.insert(tk.END, f"     💡 {summary}\n", tag)

                    text_area.insert(
                        tk.END, "  " + "─" * 65 + "\n", "separator"
                    )

            text_area.configure(state=tk.DISABLED)

            # Close button
            btn_frame = tk.Frame(root, bg="#1a1a2e", pady=6)
            btn_frame.pack(fill=tk.X)
            close_btn = tk.Button(
                btn_frame,
                text="Close",
                command=root.destroy,
                font=("Segoe UI", 10),
                bg="#2a2a4a",
                fg="#ccccdd",
                activebackground="#3a3a5a",
                activeforeground="white",
                relief=tk.FLAT,
                padx=20,
                pady=4,
                cursor="hand2",
            )
            close_btn.pack()

            root.mainloop()

        except Exception as e:
            logger.error(f"Error showing recent emails window: {e}")
