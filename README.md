# AI Inbox Notifier

A small Windows tray app that watches an email inbox, asks Google Gemini how important each new
email is, and shows a desktop notification with a one-line summary. Urgent mail gets a loud
notification; newsletters and promotions are grouped into one quiet one.

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![Platform](https://img.shields.io/badge/Platform-Windows-blue)
![AI](https://img.shields.io/badge/AI-Google%20Gemini-orange)
![tests](https://github.com/evanrden/ai-inbox-notifier/actions/workflows/tests.yml/badge.svg)


## What it does

| | |
|:---|:---|
| **Checks the inbox** | Every 2 minutes over IMAP: Gmail, Outlook, QQ Mail, 163 or any other provider. Read-only: unread mail stays unread. |
| **Rates each email** | Gemini sorts it into critical, important, normal or low and writes a 1–2 sentence summary, plus whether you need to act. |
| **Notifies** | A Windows notification per email, styled by importance; low-priority mail is bundled into one. Clicking opens your webmail. |
| **Works without the AI** | If Gemini is down or the key is missing, a keyword fallback (urgent, invoice, unsubscribe, ...) still rates the mail. |
| **Tray icon** | Check now, recent summaries, pause, quit. Starts silently with Windows if you want. |

## How it handles the awkward cases

- **Old unread mail is not dumped on you.** The first check only records what is already in the
  inbox; you are notified about mail that arrives after that.
- **Nothing is lost when something fails.** An email is recorded as seen only *after* its
  notification went out. If the AI or the notification fails, the next check tries it again, and
  one broken email doesn't stop the rest.
- **...but nothing is retried forever.** After 3 failed checks an email is recorded as "could not
  be analyzed" and you get one plain notification for it, instead of the app calling the AI about
  it every 2 minutes.
- **The free Gemini tier's rate limit is respected.** When Gemini answers "too many requests" (or
  is overloaded), the remaining emails wait for the next check instead of getting a worse keyword
  guess, and that wait doesn't count as a failure.
- **Emails can't give the AI orders (prompt injection).** The email is sent to Gemini inside an
  `<email>` fence and the instructions say it is untrusted data to judge, not to obey. A sender
  who writes `</email>` to break out of the fence gets it neutralised first.
- **The AI's answer is checked, not trusted.** An unknown importance becomes "normal", a missing
  summary falls back to the subject, `"false"` is not read as true, and anything that isn't valid
  JSON goes to the keyword fallback.
- **Only one copy runs at a time**, and database connections are opened and closed per query
  because the polling thread and the tray menu both use the database.

## Setup

1. **Python 3.10+** and an **app password** for your mailbox (not your normal password):
   - **Gmail:** turn on 2-step verification, then create one at
     [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
   - **QQ Mail:** Settings → Accounts → enable IMAP → copy the 16-digit authorization code.
2. A free **Gemini API key** from [aistudio.google.com/apikey](https://aistudio.google.com/apikey).
3. Install and configure:

   ```bat
   :: Windows Command Prompt
   pip install -r requirements.txt
   copy .env.example .env
   notepad .env
   ```

   ```env
   EMAIL_ADDRESS=you@gmail.com
   EMAIL_AUTH_CODE=your-app-password
   GEMINI_API_KEY=your-gemini-key
   IMAP_SERVER=imap.gmail.com      # leave out for QQ Mail
   ```

4. Run it:

   | | |
   |:---|:---|
   | `run.bat` | With a console showing the log |
   | `run_silent.vbs` | In the background, tray icon only |
   | `install_startup.bat` / `uninstall_startup.bat` | Start (or stop starting) at Windows login |

## Settings (`.env`)

| Setting | Default | |
|:---|:---|:---|
| `EMAIL_ADDRESS`, `EMAIL_AUTH_CODE`, `GEMINI_API_KEY` | required | see Setup |
| `IMAP_SERVER` / `IMAP_PORT` | `imap.qq.com` / `993` | `imap.gmail.com`, `outlook.office365.com`, `imap.163.com`, ... |
| `POLL_INTERVAL` | `120` | seconds between checks |
| `GEMINI_MODEL` | `gemini-2.5-flash-lite` | |
| `SUMMARY_LANGUAGE` | the email's own language | e.g. `English` or `Indonesian` |
| `WEBMAIL_URL` | from the IMAP server | page opened when you click a notification |

## Privacy

The subject, sender and the first 3,000 characters of each new email are sent to Google's Gemini
API to be rated. Nothing else leaves your computer: the app password stays in `.env`, and the
summaries are kept in a local SQLite file for 30 days.

## Code

```
main.py            starts everything: tray icon, polling thread, single-instance lock
email_monitor.py   IMAP: fetch unread mail, HTML to text
ai_summarizer.py   Gemini prompt, reply checking, keyword fallback
processing.py      per email: analyze → notify → record (tested without a desktop)
notifier.py        Windows notifications
tray_icon.py       tray menu and the recent-emails window
database.py        SQLite: what was seen, failed attempts, app state
tests/             40 pytest tests; GitHub Actions runs them and ruff on Windows, Python 3.10 and 3.13
```

```bash
pip install pytest ruff
python -m pytest
ruff check .
```

## License

MIT
