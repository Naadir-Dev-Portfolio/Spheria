"""
gmail.py — Gmail reader for ESO Agent
======================================
Reads emails from a configurable list of Gmail labels via the Gmail API.

── ADDING A NEW LABEL ───────────────────────────────────────────────────────
Set up a Gmail filter to apply a label to incoming emails, then add that
label name to WATCHED_LABELS below. The agent picks it up automatically.

Example:
    WATCHED_LABELS = [
        "INBOX",
        "Rightmove",        ← add your label name here
        "Crypto",
    ]
─────────────────────────────────────────────────────────────────────────────

Time window: yesterday 00:00 → now. Only unread emails.
Requires: gmail_credentials.json + gmail_token.json in your Creds folder.
Run setup/auth_gmail.py once to authenticate.
"""

import os
import base64
import sys
from datetime import datetime, timedelta
from pathlib import Path
from email import message_from_bytes

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.shared.eso_config import get_creds_dir
_CREDS_DIR       = get_creds_dir()
GMAIL_CREDS_PATH = _CREDS_DIR / "gmail_credentials.json"
GMAIL_TOKEN_PATH = _CREDS_DIR / "gmail_token.json"

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


# ─── CONFIGURE YOUR WATCHED LABELS HERE ──────────────────────────────────────
# Gmail uses labels instead of folders — same idea.
# "INBOX" is always included. Add custom labels below.
# Label names are case-sensitive and must match exactly as they appear in Gmail.

WATCHED_LABELS = [
    "INBOX",
    # "Rightmove",
    # "Zoopla",
    # "Crypto",
    # "HMRC",
]


# ─── NOISE FILTERS ───────────────────────────────────────────────────────────

_SKIP_SENDER_DOMAINS = {
    "linkedin.com", "twitter.com", "x.com", "facebook.com", "instagram.com",
    "youtube.com", "accounts.google.com", "googleplay.com",
    "notifications.microsoft.com",
    "mailer.ebay.co.uk",
    "digest.slack.com",
    "noreply.github.com",
}

_SKIP_SUBJECT_PATTERNS = [
    "unsubscribe", "newsletter", "weekly digest", "monthly digest",
    "your statement is ready", "confirm your email", "verify your email",
    "password reset", "sign-in attempt",
    "you have a new follower", "liked your",
    "sale ends", "% off", "limited time offer",
    "invitation to connect",
]

_HIGH_SIGNAL_DOMAINS = {
    "rightmove.co.uk", "zoopla.co.uk", "onthemarket.com",
    "hmrc.gov.uk", "gov.uk",
    "moneybox.com",
}


# ─── AUTH ─────────────────────────────────────────────────────────────────────

def _get_gmail_service():
    """Return an authenticated Gmail API service, refreshing token if needed."""
    try:
        from googleapiclient.discovery import build
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
    except ImportError:
        raise RuntimeError(
            "Gmail dependencies not installed.\n"
            "Run: pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib"
        )

    if not GMAIL_TOKEN_PATH.exists():
        raise RuntimeError(
            f"Gmail token not found at {GMAIL_TOKEN_PATH}\n"
            "Run: python agents/intel_agent/setup/auth_gmail.py"
        )

    creds = Credentials.from_authorized_user_file(str(GMAIL_TOKEN_PATH), SCOPES)

    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            with open(GMAIL_TOKEN_PATH, "w") as f:
                f.write(creds.to_json())
        except Exception as refresh_err:
            raise RuntimeError(
                f"Gmail token refresh failed ({refresh_err}).\n"
                "The token has likely expired or been revoked.\n"
                "Re-run: python agents/intel_agent/setup/auth_gmail.py"
            ) from refresh_err

    return build("gmail", "v1", credentials=creds)


# ── Standalone defaults (safe caps when running this tool directly) ───────────
_STANDALONE_DAYS      = 7   # days back to search for emails
_STANDALONE_MAX_EMAILS = 50  # max emails returned per standalone run


# ─── MAIN FUNCTION ────────────────────────────────────────────────────────────

def get_unread_emails(days_back: int | None = None, max_emails: int | None = None) -> list[dict]:
    """
    Fetch unread emails from all WATCHED_LABELS.
    Time window: yesterday 00:00 → now.

    Returns list of dicts matching the same shape as outlook_email.py:
    {
        "sender":       "alerts@rightmove.co.uk",
        "sender_name":  "Rightmove",
        "subject":      "3 new properties matching your alert",
        "body_preview": "New listings in Nuneaton...",
        "received":     "2026-02-23 08:45",
        "folder":       "INBOX",       ← called 'folder' to match Outlook shape
        "is_reply":     False,
        "importance":   "normal",
        "signal":       "high" | "normal",
    }
    """
    try:
        service = _get_gmail_service()
    except Exception as e:
        print(f"  [WARN] Gmail not available: {e}")
        return []

    days_back  = days_back  if days_back  is not None else _STANDALONE_DAYS
    max_emails = max_emails if max_emails is not None else _STANDALONE_MAX_EMAILS

    today       = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    since       = today - timedelta(days=days_back)
    since_epoch = int(since.timestamp())

    all_emails = []

    print(f"  Checking {len(WATCHED_LABELS)} label(s): {', '.join(WATCHED_LABELS)}")

    for label in WATCHED_LABELS:
        print(f"    Fetching {label}...")
        query = f"is:unread after:{since_epoch} label:{label}"

        try:
            result = service.users().messages().list(
                userId="me",
                q=query,
                maxResults=50,
            ).execute()
        except Exception as e:
            print(f"    ✗ {label}: {e}")
            continue

        messages = result.get("messages", [])
        print(f"    ✓ {label}: {len(messages)} unread message(s) in window")

        for msg_ref in messages:
            try:
                msg = service.users().messages().get(
                    userId="me",
                    id=msg_ref["id"],
                    format="metadata",
                    metadataHeaders=["From", "Subject", "Date"],
                ).execute()
            except Exception:
                continue

            headers  = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            subject  = headers.get("Subject", "(no subject)")
            from_raw = headers.get("From", "")
            date_raw = headers.get("Date", "")

            # Parse sender
            sender_name, sender_addr = _parse_from(from_raw)
            domain = sender_addr.split("@")[-1] if "@" in sender_addr else ""

            is_high_signal = domain in _HIGH_SIGNAL_DOMAINS

            if not is_high_signal:
                if domain in _SKIP_SENDER_DOMAINS:
                    continue
                if any(pat in subject.lower() for pat in _SKIP_SUBJECT_PATTERNS):
                    continue
                if sender_addr.startswith(("noreply", "no-reply", "donotreply")):
                    continue

            # Use snippet as body preview (Gmail provides this for free)
            preview = msg.get("snippet", "")[:400]

            all_emails.append({
                "sender":       sender_addr,
                "sender_name":  sender_name,
                "subject":      subject,
                "body_preview": preview,
                "received":     _fmt_date(date_raw),
                "folder":       label,
                "is_reply":     subject.lower().startswith("re:"),
                "importance":   "normal",
                "signal":       "high" if is_high_signal else "normal",
            })

            if len(all_emails) >= max_emails:
                break

        if len(all_emails) >= max_emails:
            break

    all_emails.sort(key=lambda e: e["received"], reverse=True)
    high_sig = sum(1 for e in all_emails if e["signal"] == "high")
    print(f"\n  ✓ {len(all_emails)} email(s) kept"
          + (f"  ({high_sig} ⚡ high-signal)" if high_sig else "") + "\n")
    return all_emails[:max_emails]


def _parse_from(raw: str) -> tuple[str, str]:
    """Parse 'Name <email>' or plain 'email' into (name, address)."""
    raw = raw.strip()
    if "<" in raw and ">" in raw:
        name  = raw[:raw.index("<")].strip().strip('"')
        addr  = raw[raw.index("<") + 1: raw.index(">")].strip().lower()
        return name, addr
    return "", raw.lower()


def _fmt_date(raw: str) -> str:
    """Convert RFC 2822 email date to YYYY-MM-DD HH:MM."""
    if not raw:
        return ""
    try:
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(raw)
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return raw[:16]


# ─── RAW FETCH (for preview/test only) ───────────────────────────────────────

def _fetch_raw_with_filter_info() -> tuple[list, list]:
    """
    Returns (kept, dropped) with filter reasons attached to dropped emails.
    Used by the test preview only — not called during normal agent runs.
    """
    try:
        service = _get_gmail_service()
    except RuntimeError as e:
        print(f"  [ERROR] {e}")
        return [], []

    today     = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday = today - timedelta(days=1)
    since_epoch = int(yesterday.timestamp())

    kept    = []
    dropped = []

    for label in WATCHED_LABELS:
        query = f"is:unread after:{since_epoch} label:{label}"
        try:
            result = service.users().messages().list(userId="me", q=query, maxResults=50).execute()
        except Exception as e:
            print(f"  [WARN] Label '{label}': {e}")
            continue

        for msg_ref in result.get("messages", []):
            try:
                msg = service.users().messages().get(
                    userId="me", id=msg_ref["id"], format="metadata",
                    metadataHeaders=["From", "Subject", "Date"],
                ).execute()
            except Exception:
                continue

            headers     = {h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])}
            subject     = headers.get("Subject", "(no subject)")
            from_raw    = headers.get("From", "")
            date_raw    = headers.get("Date", "")
            sender_name, sender_addr = _parse_from(from_raw)
            domain      = sender_addr.split("@")[-1] if "@" in sender_addr else ""

            row = {
                "folder":       label,
                "received":     _fmt_date(date_raw),
                "sender":       sender_addr,
                "sender_name":  sender_name,
                "subject":      subject,
                "body_preview": msg.get("snippet", "")[:300],
                "signal":       "high" if domain in _HIGH_SIGNAL_DOMAINS else "normal",
            }

            if domain in _HIGH_SIGNAL_DOMAINS:
                kept.append(row)
            elif domain in _SKIP_SENDER_DOMAINS:
                row["reason"] = f"Noise domain ({domain})"
                dropped.append(row)
            elif any(p in subject.lower() for p in _SKIP_SUBJECT_PATTERNS):
                matched = next(p for p in _SKIP_SUBJECT_PATTERNS if p in subject.lower())
                row["reason"] = f"Noise subject pattern: '{matched}'"
                dropped.append(row)
            elif sender_addr.startswith(("noreply", "no-reply", "donotreply")):
                row["reason"] = "No-reply sender"
                dropped.append(row)
            else:
                kept.append(row)

    return kept, dropped


# ─── TEST ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import os
    import subprocess

    PREVIEW_FILE = ROOT / "agents" / "intel_agent" / "gmail_preview.txt"

    if "--preview" not in sys.argv:
        # Normal run — just print kept emails to terminal
        print("\n📧 ESO Gmail Reader")
        print("=" * 40)
        print(f"Labels  : {', '.join(WATCHED_LABELS)}")
        print(f"Window  : yesterday 00:00 → now\n")
        emails = get_unread_emails(max_emails=20)
        if not emails:
            print("No emails to pass to Gemini.\n")
        else:
            print(f"{len(emails)} email(s) kept for Gemini:\n")
            for e in emails:
                sig = " ⚡" if e["signal"] == "high" else ""
                print(f"  {e['received']}{sig}  {e['sender_name']} <{e['sender']}>")
                print(f"  Subject : {e['subject']}\n")
        sys.exit(0)

    # --preview mode
    print("\n📧 ESO Gmail Reader — Preview")
    print("=" * 40)
    print(f"Labels  : {', '.join(WATCHED_LABELS)}")
    print(f"Window  : yesterday 00:00 → now")
    print("Fetching...\n")

    kept, dropped = _fetch_raw_with_filter_info()

    divider = "═" * 70
    lines = [
        "GMAIL PREVIEW",
        f"Generated : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Labels    : {', '.join(WATCHED_LABELS)}",
        f"Window    : yesterday 00:00 → now (unread only)",
        "",
        divider,
        f"KEPT — {len(kept)} email(s) — these will be sent to Gemini",
        divider,
        "",
    ]

    if kept:
        for e in kept:
            sig = " ⚡ HIGH SIGNAL" if e.get("signal") == "high" else ""
            lines.append(f"  ✓ [{e['folder']}]{sig}  {e['received']}")
            lines.append(f"    From    : {e['sender_name']} <{e['sender']}>")
            lines.append(f"    Subject : {e['subject']}")
            lines.append(f"    Preview : {e['body_preview'][:200]}")
            lines.append("")
    else:
        lines.append("  (none)\n")

    lines += [
        divider,
        f"DROPPED — {len(dropped)} email(s) — filtered before Gemini sees them",
        divider,
        "",
    ]

    if dropped:
        for e in dropped:
            lines.append(f"  ✗ [{e['folder']}]  {e.get('received', '')}")
            lines.append(f"    From    : {e['sender_name']} <{e['sender']}>")
            lines.append(f"    Subject : {e['subject']}")
            lines.append(f"    Reason  : {e.get('reason', 'filtered')}")
            lines.append("")
    else:
        lines.append("  (none dropped)\n")

    lines += [divider, "END OF PREVIEW", divider]

    with open(PREVIEW_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"  ✓ {len(kept)} kept  |  {len(dropped)} dropped")
    print(f"  Opening preview file...\n")

    try:
        if sys.platform == "win32":
            os.startfile(PREVIEW_FILE)
        elif sys.platform == "darwin":
            subprocess.run(["open", str(PREVIEW_FILE)])
        else:
            subprocess.run(["xdg-open", str(PREVIEW_FILE)])
    except Exception as ex:
        print(f"  Could not auto-open: {ex}")
        print(f"  File saved at: {PREVIEW_FILE}")
