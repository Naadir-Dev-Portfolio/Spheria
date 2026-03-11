"""
brief_writer.py — ESO Morning Brief CSV logger
===============================================
Logs the brief produced by the intel agent's Gemini brain to a CSV file
so Spheria and other tools can surface past briefs.

This module is WRITE-ONLY for briefs — it has no email logic.
Email delivery is handled separately by the caller (e.g. agent.py)
via tools/email/outlook_email.send_email.

Public API
──────────
    write_brief(brief, tasks, alerts, mode)              → log brief to CSV
    build_brief_html(date, mode, brief, tasks, alerts)   → HTML email body string
    read_recent_briefs(n)                                → last N brief rows from CSV

Email delivery is handled by the caller (e.g. an agent) using
tools/email/outlook_email.send_email — this module has no knowledge of
which agent is calling it or where the recipient address comes from.

CSV log location:
    data/intel_briefs.csv  (ESO root)

Columns:
    date, time, mode, brief
"""

import csv
from datetime import datetime
from pathlib import Path
import sys

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

_CSV_PATH    = ROOT / "data" / "intel_briefs.csv"
_CSV_HEADERS = ["date", "time", "mode", "brief"]


# ─── MAIN FUNCTION ────────────────────────────────────────────────────────────

def write_brief(
    brief:   str,
    tasks:   list[dict] | None = None,
    alerts:  list[dict] | None = None,
    mode:    str = "morning",
) -> None:
    """
    Log the brief to CSV only.

    Email delivery is NOT handled here — call send_email() separately
    from the agent or whichever tool needs it.

    Args:
        brief:   The brief text from Gemini.
        tasks:   Optional task list (stored alongside brief in CSV future use).
        alerts:  Optional alert list.
        mode:    Run mode — "morning", "midday", or "evening".
    """
    if not brief or not brief.strip():
        print("  ℹ Brief is empty — nothing to log")
        return

    now  = datetime.now()
    date = now.strftime("%Y-%m-%d")
    time = now.strftime("%H:%M")

    _log_to_csv(date, time, mode, brief)


# ─── CSV LOGGING ──────────────────────────────────────────────────────────────

def _log_to_csv(date: str, time: str, mode: str, brief: str) -> None:
    """
    Write one row to the brief CSV log, always at the true last populated row.

    Uses read-then-rewrite (not append mode) so that blank lines left behind
    by Excel or other editors never push the next entry out of position.
    Creates the file and headers if they don't exist yet.
    """
    _CSV_PATH.parent.mkdir(parents=True, exist_ok=True)

    new_row = {
        "date":  date,
        "time":  time,
        "mode":  mode,
        "brief": brief.replace("\n", " "),  # flatten multi-line for CSV
    }

    try:
        # Read existing rows, ignoring any that are completely blank
        existing_rows: list[dict] = []
        if _CSV_PATH.exists():
            with open(_CSV_PATH, newline="", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # Keep the row only if at least one field has real content
                    if any(v.strip() for v in row.values()):
                        existing_rows.append(row)

        # Rewrite the whole file: headers + cleaned existing rows + new row
        with open(_CSV_PATH, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=_CSV_HEADERS)
            writer.writeheader()
            writer.writerows(existing_rows)
            writer.writerow(new_row)

        print(f"  ✓ Brief logged → {_CSV_PATH.relative_to(ROOT)}")

    except Exception as e:
        print(f"  ⚠ Could not write to CSV: {e}")


# ─── EMAIL HTML BUILDER ───────────────────────────────────────────────────────

def build_brief_html(
    date:    str,
    mode:    str,
    brief:   str,
    tasks:   list[dict],
    alerts:  list[dict],
    summary: str = "",
) -> str:
    """
    Build and return the HTML body for a brief email.

    Args:
        date:    ISO date string, e.g. "2026-02-27"
        mode:    "morning" | "midday" | "evening"
        brief:   The full Gemini brief text.
        tasks:   List of task dicts (keys: list_key, title).
        alerts:  List of alert dicts (keys: title, message).
        summary: Optional 3–5 sentence executive summary shown at the top
                 of the email above the full brief. Omitted if empty.

    Returns:
        HTML string ready to pass to send_email(body=...).
    """

    mode_label = {"morning": "🌅 Morning", "midday": "☀️ Midday", "evening": "🌙 Evening"}.get(mode, mode.title())
    brief_html = brief.replace("\n", "<br>")

    alerts_html = ""
    if alerts:
        items = "".join(
            f"<li><strong>{a.get('title','')}</strong>"
            + (f"<br><span style='color:#555'>{a.get('message','')}</span>" if a.get("message") else "")
            + "</li>"
            for a in alerts
        )
        alerts_html = f"""
        <h3 style="color:#c0392b; margin-top:24px;">🔔 Alerts</h3>
        <ul style="line-height:1.8">{items}</ul>
        """

    tasks_html = ""
    if tasks:
        items = "".join(
            f"<li>[{t.get('list_key','?')}] {t.get('title','')}</li>"
            for t in tasks
        )
        tasks_html = f"""
        <h3 style="color:#2c3e50; margin-top:24px;">✅ Tasks Added</h3>
        <ul style="line-height:1.8; font-size:14px; color:#333">{items}</ul>
        """

    summary_html = ""
    if summary and summary.strip():
        summary_html = f"""
      <div style="background:#eef4fb; border-left:4px solid #2980b9; border-radius:6px;
                  padding:14px 16px; margin-bottom:20px; font-size:14px; color:#1a3a5c; line-height:1.6">
        <strong style="font-size:13px; color:#2980b9; display:block; margin-bottom:6px">
          TL;DR — Executive Summary
        </strong>
        {summary.strip()}
      </div>"""

    return f"""
    <html><body style="font-family: -apple-system, Arial, sans-serif; max-width:600px; padding:24px; color:#1a1a1a">

      <p style="font-size:13px; color:#888; margin-bottom:4px">
        {mode_label} brief &nbsp;·&nbsp; {date}
      </p>

      <h2 style="margin-top:0; margin-bottom:16px; font-size:20px">ESO Daily Brief</h2>

      {summary_html}

      <p style="font-size:15px; line-height:1.7; background:#f7f7f7; padding:16px; border-radius:6px; border-left:4px solid #2c3e50">
        {brief_html}
      </p>

      {alerts_html}
      {tasks_html}

      <hr style="border:none; border-top:1px solid #eee; margin-top:32px">
      <p style="font-size:12px; color:#aaa; margin-bottom:0">
        Echo Sphere One &nbsp;·&nbsp; ESO Intel Agent
      </p>

    </body></html>
    """


# ─── HELPERS ──────────────────────────────────────────────────────────────────

def read_recent_briefs(n: int = 7) -> list[dict]:
    """
    Read the last N briefs from the CSV log.
    Useful for Spheria to surface recent context.

    Returns:
        List of dicts with keys: date, time, mode, brief
    """
    if not _CSV_PATH.exists():
        return []

    try:
        with open(_CSV_PATH, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        return rows[-n:] if len(rows) >= n else rows

    except Exception as e:
        print(f"  ⚠ Could not read briefs CSV: {e}")
        return []


# ─── QUICK TEST ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    from datetime import datetime as _dt

    print("\n📋 brief_writer.py — Quick Test")
    print("=" * 45)
    print("Tests: CSV log + HTML builder + profile.json email address read")
    print("(No email is sent here — email delivery is tested via outlook_email.py)\n")

    _brief = (
        "Quiet morning — no urgent emails. Bitcoin showing early accumulation "
        "signals on the daily. Property search: one new listing in Nuneaton worth "
        "a look. Calendar is clear until 2pm."
    )
    _tasks = [
        {"list_key": "look_into",          "title": "Review new Nuneaton listing — 3-bed semi, asking £185k (10min)"},
        {"list_key": "money_opportunities", "title": "Check BTC MVRV Z-Score — approaching historical entry zone (5min)"},
    ]

    # 1. Log to CSV
    print("[1/3] Writing brief to CSV...")
    write_brief(brief=_brief, tasks=_tasks, alerts=[], mode="morning")

    # 2. Read back
    print("\n[2/3] Reading back recent briefs:")
    for row in read_recent_briefs(3):
        print(f"  [{row['date']} {row['time']}] ({row['mode']}) {row['brief'][:80]}...")

    # 3. Build HTML and confirm it looks sane
    print("\n[3/3] Building HTML email body (not sent):")
    html = build_brief_html(
        date   = _dt.now().strftime("%Y-%m-%d"),
        mode   = "morning",
        brief  = _brief,
        tasks  = _tasks,
        alerts = [],
    )
    print(f"  ✓ HTML body generated — {len(html)} chars")

    print("  ✓ To test actual email delivery, set TEST_RECIPIENT in outlook_email.py")
    print("    then run: python tools/email/outlook_email.py --send-test")

    print("\nDone.")
