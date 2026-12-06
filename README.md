# 📧 Foxmail Email Notifier with AI Summaries

A lightweight Python desktop app that monitors your **QQ Mail / Foxmail** inbox and sends **Windows desktop notifications** with AI-powered importance classification and summaries.

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![Platform](https://img.shields.io/badge/Platform-Windows-blue)
![AI](https://img.shields.io/badge/AI-Google%20Gemini-orange)

---

## ✨ Features

| Feature | Description |
|:---|:---|
| 📬 **Real-time Monitoring** | Polls your QQ Mail/Foxmail inbox every 2 minutes via IMAP |
| 🤖 **AI Classification** | Google Gemini classifies emails: 🔴 Critical, 🟡 Important, 🟢 Normal, ⚪ Low |
| 💡 **Smart Summaries** | 1-2 sentence AI summaries for each email |
| 🔔 **Windows Notifications** | Toast notifications with importance-based styling and sounds — click one to open your webmail |
| 🖥️ **System Tray** | Runs silently, right-click for menu (Check Now, Recent Emails, Pause, Quit) |
| 📊 **Email History** | Browse recent email summaries in a styled popup window |
| 🔒 **Secure** | Uses authorization codes (not passwords), credentials in local `.env` |

---

## 🚀 Quick Start

### 1. Prerequisites

- **Python 3.10+** installed
- **QQ Mail account** with IMAP enabled
- **Google Gemini API key** (free tier)

### 2. Get Your Credentials

#### QQ Mail Authorization Code
1. Go to [mail.qq.com](https://mail.qq.com) → **Settings** → **Accounts**
2. Find **POP3/IMAP/SMTP/Exchange/CardDAV/CalDAV Service**
3. **Enable** IMAP/SMTP service (may require SMS verification)
4. Copy the **16-digit Authorization Code** generated

#### Google Gemini API Key
1. Go to [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
2. Click **Create API Key**
3. Copy the key

### 3. Install & Configure

```bash
# Clone or download this project
cd "PROJECT - EMAIL NOTIFIER"

# Install dependencies
pip install -r requirements.txt

# Create your .env file from the template
copy .env.example .env

# Edit .env with your credentials
notepad .env
```

Fill in your `.env` file:
```env
EMAIL_ADDRESS=your_email@qq.com
EMAIL_AUTH_CODE=your_16_digit_auth_code
GEMINI_API_KEY=your_gemini_api_key
```

### 4. Run

| How | What it does |
|:---|:---|
| `run.bat` (or `python main.py`) | Runs with a visible console showing live logs |
| `run_silent.vbs` | Runs silently in the background — tray icon only, no console |
| `install_startup.bat` | Auto-starts the notifier (silently) every time you log in to Windows |
| `uninstall_startup.bat` | Removes it from Windows startup |

The app will:
1. ✅ Connect to your QQ Mail inbox
2. ✅ Initialize Google Gemini AI
3. ✅ Show a 📧 icon in your system tray
4. ✅ Start checking for new emails every 2 minutes

> **Note:** on the very first check, mail already sitting unread in your inbox is
> recorded silently as a baseline — you only get notified about mail that arrives
> *after* the notifier starts. Only one copy can run at a time; launching a second
> one just shows an "already running" notice.

---

## 🖱️ System Tray Menu

Right-click the tray icon to access:

| Option | Action |
|:---|:---|
| 🔄 **Check Now** | Force an immediate email check |
| 📋 **Recent Emails** | View recent email summaries in a popup |
| ⏸️ **Pause / Resume** | Toggle email monitoring |
| ❌ **Quit** | Exit the application |

---

## ⚙️ Configuration

All settings are in `.env`:

| Setting | Default | Description |
|:---|:---|:---|
| `EMAIL_ADDRESS` | *(required)* | Your QQ Mail / Foxmail email |
| `EMAIL_AUTH_CODE` | *(required)* | 16-digit authorization code |
| `GEMINI_API_KEY` | *(required)* | Google Gemini API key |
| `POLL_INTERVAL` | `120` | Check interval in seconds |
| `IMAP_SERVER` | `imap.qq.com` | IMAP server address (any IMAP provider works) |
| `IMAP_PORT` | `993` | IMAP server port |
| `GEMINI_MODEL` | `gemini-2.5-flash-lite` | Gemini model used for classification |
| `SUMMARY_LANGUAGE` | *(email's language)* | Force summaries into one language, e.g. `English` or `中文` |
| `WEBMAIL_URL` | *(derived from server)* | Page opened when you click a notification |

---

## 📁 Project Structure

```
PROJECT - EMAIL NOTIFIER/
├── main.py                # Entry point — starts everything
├── config.py              # Configuration from .env
├── email_monitor.py       # IMAP email fetcher
├── ai_summarizer.py       # Gemini AI classification & summaries
├── notifier.py            # Windows toast notifications
├── tray_icon.py           # System tray icon & menus
├── database.py            # SQLite email tracking
├── run.bat                # Run with visible console
├── run_silent.vbs         # Run silently (background)
├── install_startup.bat    # Auto-start at Windows login
├── uninstall_startup.bat  # Remove from startup
├── requirements.txt       # Python dependencies
├── .env.example           # Credential template
├── .env                   # Your credentials (gitignored)
└── README.md              # This file
```

---

## 🔧 Troubleshooting

| Problem | Solution |
|:---|:---|
| **Authentication failed** | Make sure you're using the 16-digit Authorization Code, NOT your login password |
| **"Unsafe Login" error** | The app sends the IMAP ID command automatically — if it still appears, re-enable IMAP in QQ Mail settings to get a fresh auth code |
| **No notifications** | Check Windows notification settings — allow notifications from Python |
| **Connection timeout** | Ensure IMAP service is enabled in QQ Mail web settings |
| **Gemini API error** | Verify your API key at [aistudio.google.com](https://aistudio.google.com) |
| **No emails showing** | The app only checks emails from the last 3 days. Send yourself a test email |

---

## 📄 License

MIT License — feel free to modify and share.
