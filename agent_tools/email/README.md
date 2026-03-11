# agent_tools/email

Email readers for ESO. Two separate tools — one for Outlook (Microsoft Graph), one for Gmail — both returning data in the same shape so the todo agent can treat them identically.

---

## Files

| File | Purpose |
|------|---------|
| `outlook_email.py` | Outlook inbox reader via Microsoft Graph API |
| `gmail.py` | Gmail reader via Gmail API |

---

## outlook_email.py

Reads unread emails from configured Outlook folders. Applies noise filters before anything reaches Gemini.

### Standalone run

```bash
# Print kept emails to terminal (last 7 days)
python agent_tools/email/outlook_email.py

# Preview mode — shows kept AND dropped emails with filter reasons, saves to file
python agent_tools/email/outlook_email.py --preview
```

### Configuring watched folders

Edit `WATCHED_FOLDERS` at the top of the file:

```python
WATCHED_FOLDERS = [
    "Inbox",
    "Rightmove Alerts",   # ← add any folder name exactly as it appears in Outlook
    "HMRC",
]
```

The default is just `"Inbox"`. Add custom folders that you've set up via Outlook rules. The tool handles both well-known folder names (`Inbox`, `Sent Items`, etc.) and custom folder names.

### Noise filtering

Emails are dropped before Gemini sees them if:
- Sender domain is in `_SKIP_SENDER_DOMAINS` (LinkedIn, Twitter, YouTube notifications, etc.)
- Subject matches a pattern in `_SKIP_SUBJECT_PATTERNS` (newsletters, promotions, etc.)
- Sender address starts with `noreply`, `no-reply`, or `donotreply`

High-signal senders in `_HIGH_SIGNAL_DOMAINS` always pass through regardless.

### Key function

```python
from tools.email.outlook_email import get_unread_emails

emails = get_unread_emails(days_back=1, max_emails=30)
# Returns list of dicts:
# {
#     "sender":       "alerts@rightmove.co.uk",
#     "sender_name":  "Rightmove",
#     "subject":      "New properties matching your alert",
#     "body_preview": "3 new properties...",
#     "received":     "2026-02-23 08:45",
#     "folder":       "Inbox",
#     "is_reply":     False,
#     "importance":   "normal",
#     "signal":       "high",   # "high" = always sent to Gemini
# }
```

### Authentication

Uses the same MS Graph token as ms_todo.py and outlook_calendar.py — no separate auth needed. Run `agents/intel_agent/setup/auth.py` once.

---

## gmail.py

Reads unread emails from configured Gmail labels. Same interface and same return shape as outlook_email.py.

### Standalone run

```bash
# Print kept emails to terminal
python agent_tools/email/gmail.py

# Preview mode — shows kept and dropped emails
python agent_tools/email/gmail.py --preview
```

### Configuring watched labels

Edit `WATCHED_LABELS` at the top of the file:

```python
WATCHED_LABELS = [
    "INBOX",
    "Rightmove",   # ← Gmail label name (case-sensitive)
    "HMRC",
]
```

### Key function

```python
from tools.email.gmail import get_unread_emails

emails = get_unread_emails(days_back=1, max_emails=30)
# Same return shape as outlook_email.py
```

### Authentication

Requires `gmail_credentials.json` in your Creds folder (obtained from Google Cloud Console). Run `agents/intel_agent/setup/auth_gmail.py` once to generate `gmail_token.json`. Tokens refresh automatically.

Gmail is optional — if `gmail_token.json` doesn't exist, the tool logs a warning and returns an empty list rather than crashing.

---

## How They Fit Into ESO

```
Todo Agent
    → outlook_email.py → unread Outlook emails
    → gmail.py         → unread Gmail emails
    → combined list sent to gemini_brain.py
```

Both tools share the same noise filter logic and return identical data shapes, so `gemini_brain.py` treats both email sources the same way.

---

## Credentials

| File | Purpose |
|------|---------|
| `Creds/ms_graph_token_cache.bin` | MS Graph token (shared with calendar + to-do) |
| `Creds/gmail_credentials.json` | Gmail app credentials (from Google Cloud Console) |
| `Creds/gmail_token.json` | Gmail OAuth token (created by auth_gmail.py) |
