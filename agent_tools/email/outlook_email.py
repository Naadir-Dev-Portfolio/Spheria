"""
outlook_email.py — Outlook inbox reader for ESO Agent
======================================================
Reads emails from a configurable list of Outlook folders via Microsoft Graph API.

── ADDING A NEW FOLDER ──────────────────────────────────────────────────────
Set up your Outlook rule to route emails into the folder, then add the folder
name to WATCHED_FOLDERS below. That's it — the agent picks it up automatically.

Example:
    WATCHED_FOLDERS = [
        "Inbox",
        "Rightmove Alerts",     ← add your new folder name here
        "Crypto Alerts",
        "HMRC",
    ]
─────────────────────────────────────────────────────────────────────────────

Time window: yesterday 00:00 → now (today's emails + anything from yesterday
you haven't actioned yet). Only unread emails.
"""

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.tasks.ms_todo import get_token
import requests


# ─── CONFIGURE YOUR WATCHED FOLDERS HERE ─────────────────────────────────────
# Add any folder name exactly as it appears in Outlook.
# "Inbox" is always included. Add custom folders below it.

WATCHED_FOLDERS = [
    "Inbox",
    # "Rightmove Alerts",       # ← uncomment or add when you set up the rule
    # "Zoopla Alerts",
    # "Crypto Signals",
    # "HMRC",
]

# ─── SEND TEST CONFIG ─────────────────────────────────────────────────────────
# Used only when running this file directly: python tools/email/outlook_email.py --send-test
# Set to the address you want to receive the test email.

TEST_RECIPIENT = "naadir.duglas@live.com"   # ← set this before running --send-test

# ─── NOISE FILTERS ───────────────────────────────────────────────────────────
# Emails matching these are dropped before Gemini ever sees them.
# Add sender domains or subject patterns you never want to action.

_SKIP_SENDER_DOMAINS = {
    "linkedin.com", "twitter.com", "x.com", "facebook.com", "instagram.com",
    "youtube.com", "accounts.google.com",
    "notifications.microsoft.com", "email.microsoft.com",
    "mailer.ebay.co.uk",
    "digest.slack.com",
    "noreply.github.com",
}

_SKIP_SUBJECT_PATTERNS = [
    "unsubscribe", "newsletter", "weekly digest", "monthly digest",
    "your statement is ready", "your bill is ready",
    "confirm your email", "verify your email",
    "password reset", "sign-in attempt",
    "you have a new follower", "liked your",
    "sale ends", "% off", "limited time offer",
    "invitation to connect",
]

# ─── HIGH SIGNAL SENDERS ─────────────────────────────────────────────────────
# These always pass through regardless of other filters — never dropped.

_HIGH_SIGNAL_DOMAINS = {
    "rightmove.co.uk", "zoopla.co.uk", "onthemarket.com",
    "hmrc.gov.uk", "gov.uk",
    "moneybox.com",
}

# Property domains — emails from these get full body fetched so we can extract
# individual property listing URLs to include in the task body
_PROPERTY_EMAIL_DOMAINS = {
    "rightmove.co.uk",
    "zoopla.co.uk",
    "onthemarket.com",
    "purplebricks.co.uk",
    "primelocation.com",
}


# ─── PROPERTY URL EXTRACTOR ───────────────────────────────────────────────────

def _extract_property_urls(message_id: str, headers: dict) -> list[str]:
    """
    Fetch the full HTML body of a property alert email and extract individual
    listing URLs (Rightmove, Zoopla, OnTheMarket). Returns a deduped list.

    URL-decodes the HTML before searching so tracking redirect links
    (e.g. click.email.rightmove.co.uk?url=https%3A%2F%2F...) are also caught.
    """
    import urllib.parse
    try:
        resp = requests.get(
            f"https://graph.microsoft.com/v1.0/me/messages/{message_id}?$select=body",
            headers=headers,
            timeout=10,
        )
        if not resp.ok:
            return []
        html = resp.json().get("body", {}).get("content", "")

        # Decode once to expose URLs hidden inside tracking query parameters
        html_decoded = urllib.parse.unquote(html)

        raw_urls = re.findall(
            r'https?://(?:[\w.-]+\.)?'
            r'(?:'
            r'rightmove\.co\.uk/properties/\d+'
            r'|rightmove\.co\.uk/property-for-sale/property-\d+'
            r'|rightmove\.co\.uk/property-to-rent/property-\d+'
            r'|zoopla\.co\.uk/for-sale/details/\d+'
            r'|zoopla\.co\.uk/to-rent/details/\d+'
            r'|onthemarket\.com/details/[^"\'>\s&]+'
            r')',
            html_decoded,
        )
        # Deduplicate preserving order, strip tracking params
        seen, unique = set(), []
        for u in raw_urls:
            base = u.split("?")[0].rstrip("/")
            if base not in seen:
                seen.add(base)
                unique.append(base)
        return unique
    except Exception:
        return []


# ─── FOLDER RESOLUTION ───────────────────────────────────────────────────────

def _get_folder_id(folder_name: str, headers: dict) -> str | None:
    """
    Resolve a folder display name to its Graph API ID.
    Handles 'Inbox' as a well-known folder name directly.
    For custom folders, searches the top-level mailFolders list.
    """
    # Well-known folders don't need ID lookup
    well_known = {
        "inbox": "inbox",
        "sent items": "sentitems",
        "drafts": "drafts",
        "deleted items": "deleteditems",
        "junk email": "junkemail",
    }
    if folder_name.lower() in well_known:
        return well_known[folder_name.lower()]

    # Search mailFolders for custom folder name
    resp = requests.get(
        "https://graph.microsoft.com/v1.0/me/mailFolders",
        headers=headers,
        params={
            "$select": "id,displayName",
            "$top": 50,
        },
        timeout=10,
    )
    if not resp.ok:
        return None

    for folder in resp.json().get("value", []):
        if folder.get("displayName", "").lower() == folder_name.lower():
            return folder["id"]

    # Also check child folders of inbox (common place for rules to put things)
    resp2 = requests.get(
        "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/childFolders",
        headers=headers,
        params={"$select": "id,displayName", "$top": 50},
        timeout=10,
    )
    if resp2.ok:
        for folder in resp2.json().get("value", []):
            if folder.get("displayName", "").lower() == folder_name.lower():
                return folder["id"]

    return None


# ── Standalone defaults (safe caps when running this tool directly) ───────────
_STANDALONE_DAYS       = 7   # days back to search for emails
_STANDALONE_MAX_EMAILS = 50  # max emails returned per standalone run


# ─── MAIN FUNCTION ────────────────────────────────────────────────────────────

def get_unread_emails(days_back: int | None = None, max_emails: int | None = None) -> list[dict]:
    """
    Fetch unread emails from all WATCHED_FOLDERS.
    Time window: yesterday 00:00 → now.

    Returns list of dicts:
    {
        "sender":       "alerts@rightmove.co.uk",
        "sender_name":  "Rightmove",
        "subject":      "New properties in Nuneaton matching your alert",
        "body_preview": "3 new properties found...",
        "received":     "2026-02-23 08:45",
        "folder":       "Inbox",
        "is_reply":     False,
        "importance":   "normal",
        "signal":       "high" | "normal",
    }
    """
    token = get_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type":  "application/json",
    }

    days_back  = days_back  if days_back  is not None else _STANDALONE_DAYS
    max_emails = max_emails if max_emails is not None else _STANDALONE_MAX_EMAILS

    today     = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    since     = today - timedelta(days=days_back)
    since_utc = since.astimezone(timezone.utc)
    since_str = since_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    all_emails = []

    print(f"  Checking {len(WATCHED_FOLDERS)} folder(s): {', '.join(WATCHED_FOLDERS)}")

    for folder_name in WATCHED_FOLDERS:
        print(f"    Fetching {folder_name}...")
        folder_id = _get_folder_id(folder_name, headers)
        if not folder_id:
            print(f"    ✗ {folder_name}: folder not found in Outlook")
            continue

        url = f"https://graph.microsoft.com/v1.0/me/mailFolders/{folder_id}/messages"
        params = {
            "$select":  "id,sender,subject,bodyPreview,receivedDateTime,importance",
            "$filter":  f"isRead eq false and receivedDateTime ge {since_str}",
            "$orderby": "receivedDateTime desc",
            "$top":     50,
        }

        resp = requests.get(url, headers=headers, params=params, timeout=15)
        if not resp.ok:
            print(f"    ✗ {folder_name}: HTTP {resp.status_code}")
            continue

        raw_emails = resp.json().get("value", [])
        print(f"    ✓ {folder_name}: {len(raw_emails)} unread email(s) in window")

        for e in raw_emails:
            sender_obj  = e.get("sender", {}).get("emailAddress", {})
            sender_addr = sender_obj.get("address", "").lower()
            sender_name = sender_obj.get("name", "")
            subject     = e.get("subject", "")
            preview     = e.get("bodyPreview", "")
            received    = e.get("receivedDateTime", "")
            importance  = e.get("importance", "normal")
            domain      = sender_addr.split("@")[-1] if "@" in sender_addr else ""

            # Match exact domain OR any subdomain (e.g. email.rightmove.co.uk)
            is_high_signal    = any(domain == d or domain.endswith("." + d) for d in _HIGH_SIGNAL_DOMAINS)
            is_property_email = any(domain == d or domain.endswith("." + d) for d in _PROPERTY_EMAIL_DOMAINS)

            if not is_high_signal:
                if domain in _SKIP_SENDER_DOMAINS:
                    continue
                subject_lower = subject.lower()
                if any(pat in subject_lower for pat in _SKIP_SUBJECT_PATTERNS):
                    continue
                if sender_addr.startswith(("noreply", "no-reply", "donotreply")):
                    continue

            # Extract property listing URLs for Rightmove/Zoopla/OnTheMarket emails
            property_urls = []
            if is_property_email:
                msg_id = e.get("id", "")
                if msg_id:
                    property_urls = _extract_property_urls(msg_id, headers)
                    if property_urls:
                        print(f"      → {len(property_urls)} property URL(s) extracted")

            all_emails.append({
                "sender":         sender_addr,
                "sender_name":    sender_name,
                "subject":        subject,
                "body_preview":   preview[:400],
                "received":       _fmt_dt(received),
                "folder":         folder_name,
                "is_reply":       subject.lower().startswith("re:"),
                "importance":     importance,
                "signal":         "high" if is_high_signal else "normal",
                "property_urls":  property_urls,  # non-empty for property alert emails
            })

    all_emails.sort(key=lambda e: e["received"], reverse=True)
    high_sig = sum(1 for e in all_emails if e["signal"] == "high")
    print(f"\n  ✓ {len(all_emails)} email(s) kept"
          + (f"  ({high_sig} ⚡ high-signal)" if high_sig else "") + "\n")
    return all_emails[:max_emails]


def _fmt_dt(raw: str) -> str:
    if not raw:
        return ""
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return raw[:16]


# ─── RAW FETCH (for preview/test only) ───────────────────────────────────────

def _fetch_raw_with_filter_info() -> tuple[list, list]:
    """
    Returns (kept, dropped) — fetches all emails and applies filters
    with a reason attached to each dropped email. Used by the test preview only.
    """
    token = get_token()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    today     = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday = today - timedelta(days=1)
    since_utc = yesterday.astimezone(timezone.utc)
    since_str = since_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    kept    = []
    dropped = []

    for folder_name in WATCHED_FOLDERS:
        folder_id = _get_folder_id(folder_name, headers)
        if not folder_id:
            dropped.append({"folder": folder_name, "subject": "(folder not found)", "sender": "", "reason": "Folder not found in Outlook"})
            continue

        url = f"https://graph.microsoft.com/v1.0/me/mailFolders/{folder_id}/messages"
        params = {
            "$select":  "sender,subject,bodyPreview,receivedDateTime,importance",
            "$filter":  f"isRead eq false and receivedDateTime ge {since_str}",
            "$orderby": "receivedDateTime desc",
            "$top":     50,
        }
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        if not resp.ok:
            continue

        for e in resp.json().get("value", []):
            sender_obj  = e.get("sender", {}).get("emailAddress", {})
            sender_addr = sender_obj.get("address", "").lower()
            sender_name = sender_obj.get("name", "")
            subject     = e.get("subject", "")
            domain      = sender_addr.split("@")[-1] if "@" in sender_addr else ""

            row = {
                "folder":       folder_name,
                "received":     _fmt_dt(e.get("receivedDateTime", "")),
                "sender":       sender_addr,
                "sender_name":  sender_name,
                "subject":      subject,
                "body_preview": e.get("bodyPreview", "")[:300],
                "signal":       "high" if domain in _HIGH_SIGNAL_DOMAINS else "normal",
            }

            if any(domain == d or domain.endswith("." + d) for d in _HIGH_SIGNAL_DOMAINS):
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


# ─── SEND ─────────────────────────────────────────────────────────────────────

def send_email(
    to: str | list[str],
    subject: str,
    body: str,
    body_type: str = "HTML",
    from_name: str | None = None,
    save_to_sent: bool = False,
) -> None:
    """
    Send an email from the authenticated Outlook account via MS Graph.

    Requires the Mail.Send delegated permission on the Azure app registration
    (in addition to the existing Mail.Read permission).
    Re-run agents/intel_agent/setup/auth.py after adding the permission.

    Args:
        to:           Recipient address (str) or list of addresses.
        subject:      Email subject line.
        body:         Email body — HTML by default, pass body_type="Text" for plain text.
        body_type:    "HTML" or "Text". Defaults to "HTML".
        from_name:    Optional display name override, e.g. "ESO Intel Agent".
                      The sending address remains your account — only the name shown
                      in the recipient's inbox changes. No extra Azure permissions needed.
        save_to_sent: Whether to save a copy in Sent Items. Defaults to False.

    Raises:
        RuntimeError: If the Graph API call fails (non-202 response).
    """
    if isinstance(to, str):
        to = [to]

    recipients = [{"emailAddress": {"address": addr}} for addr in to]

    message: dict = {
        "subject": subject,
        "body": {
            "contentType": body_type,
            "content":     body,
        },
        "toRecipients": recipients,
    }

    # Set a custom sender display name if provided.
    # The address is resolved at send time by Graph (always your account).
    if from_name:
        message["from"] = {"emailAddress": {"name": from_name}}

    payload = {
        "message":        message,
        "saveToSentItems": str(save_to_sent).lower(),
    }

    token   = get_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type":  "application/json",
    }

    r = requests.post(
        "https://graph.microsoft.com/v1.0/me/sendMail",
        headers = headers,
        json    = payload,
        timeout = 15,
    )

    if r.status_code != 202:
        raise RuntimeError(
            f"send_email failed: HTTP {r.status_code}\n{r.text[:300]}"
        )


# ─── TEST ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import os
    import subprocess

    PREVIEW_FILE = ROOT / "agents" / "intel_agent" / "outlook_email_preview.txt"

    # ── --send-test: verify Mail.Send is working ─────────────────────────────
    if "--send-test" in sys.argv:
        _to = TEST_RECIPIENT.strip()

        if not _to or _to == "your@email.com":
            print("\n⚠  TEST_RECIPIENT is not set in outlook_email.py")
            print("   Edit the TEST_RECIPIENT variable at the top of this file.")
            sys.exit(1)

        print(f"\n📧 ESO Outlook Email — Send Test")
        print("=" * 45)
        print(f"Sending test email to: {_to}\n")

        _test_html = """
        <html><body style="font-family:Arial,sans-serif; max-width:560px; padding:24px; color:#1a1a1a">
          <p style="font-size:13px; color:#888; margin-bottom:4px">ESO Send Test</p>
          <h2 style="margin-top:0; font-size:20px">📧 Mail.Send is working</h2>
          <p style="font-size:15px; line-height:1.7; background:#f7f7f7; padding:16px;
             border-radius:6px; border-left:4px solid #2c3e50">
            This is a test email sent by <strong>outlook_email.py --send-test</strong>
            to verify that the <code>Mail.Send</code> Graph permission is active and
            the ESO email tool can deliver messages from other agents.
          </p>
          <hr style="border:none;border-top:1px solid #eee;margin-top:32px">
          <p style="font-size:12px; color:#aaa">Echo Sphere One · ESO Email Tool</p>
        </body></html>
        """

        try:
            send_email(
                to        = _to,
                subject   = "[ESO Agent] Email Test — safe to delete",
                body      = _test_html,
                from_name = "ESO Agent",
            )
            print(f"  ✓ Email sent to {_to}")
            print("  Check your inbox — subject: 'ESO Email Test — safe to delete'")
        except Exception as _err:
            print(f"  ✗ FAILED: {_err}")
            print("  → Make sure Mail.Send is added in Azure and you've re-run auth.py")
        sys.exit(0)

    if "--preview" not in sys.argv:
        # Normal run — just print kept emails to terminal
        print("\n📧 ESO Outlook Email Reader")
        print("=" * 40)
        print(f"Folders : {', '.join(WATCHED_FOLDERS)}")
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
    print("\n📧 ESO Outlook Email Reader — Preview")
    print("=" * 40)
    print(f"Folders : {', '.join(WATCHED_FOLDERS)}")
    print(f"Window  : yesterday 00:00 → now")
    print("Fetching...\n")

    kept, dropped = _fetch_raw_with_filter_info()

    divider = "═" * 70
    lines = [
        "OUTLOOK EMAIL PREVIEW",
        f"Generated : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Folders   : {', '.join(WATCHED_FOLDERS)}",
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
