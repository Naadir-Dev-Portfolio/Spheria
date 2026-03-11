"""
agent.py - ESO Intel Agent - Main Orchestrator
===============================================
The entry point for the ESO personal intelligence agent.

What it does (in order):
  1. Determines run mode based on time of day (morning / midday / evening)
  2. Fetches calendar events, email, news, YouTube, and job feeds
  3. Loads existing MS To-Do tasks (for duplicate prevention)
  4. Sends everything to the Gemini brain for analysis
  5. Writes tasks to MS To-Do (morning + midday only - not after 5pm)
  6. Prints a clean run summary

- TIME-AWARE RUN MODES -
  Morning  (before 12:00) -> Full run. Adds tasks to MS To-Do.
  Midday   (12:00-16:59)  -> Full run. Adds tasks to MS To-Do.
  Evening  (17:00+)       -> Analysis only. Tasks are printed but NOT written.
                            Brief and alerts still run (when those tools exist).
-

Run (normal):
    python agents/intel_agent/agent.py

Run (preview - builds full Gemini payload, no API calls, opens file):
    python agents/intel_agent/agent.py --preview

GitHub Actions:
    Set ESO_CREDS_DIR in the GitHub Actions secrets to point to
    the folder containing credentials.json, gemini.json, token_cache.bin.
"""

import os
import re
import sys
import subprocess
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

# Force UTF-8 stdout/stderr - prevents UnicodeEncodeError when running via
# Windows Task Scheduler or any context where the default encoding is cp1252.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from agent_tools.calendar.outlook_calendar import get_upcoming_events, filter_events_for_agent
from agent_tools.email.outlook_email import get_unread_emails as get_outlook_emails
from agent_tools.email.gmail import get_unread_emails as get_gmail_emails
from agent_tools.news.news_feeds import get_news_items
from agent_tools.video.youtube import get_youtube_items
from agent_tools.jobs.jobs import get_job_items
from agents.intel_agent.gemini_brain import generate_intel, preview_payload
from agent_tools.tasks.ms_todo import (
    ensure_lists_exist,
    get_all_incomplete_tasks,
    add_task,
    task_exists,
)
from agent_tools.brief.brief_writer import write_brief, build_brief_html
from agent_tools.email.outlook_email import send_email
from agent_tools.notifications.windows_toast import show_alerts


# - CONFIG -

CALENDAR_DAYS     = 1     # Days ahead to fetch calendar events (today only keeps payload lean)
MAX_TASKS_PER_RUN = None  # Max tasks to write per run - None = no cap

PREVIEW_PATH  = Path(__file__).parent / "gemini_preview.txt"
_PROFILE_PATH = Path(__file__).parent / "profile.json"


# - TOOL TOGGLES -
# Set any to False to skip that source. Useful when debugging a specific tool
# or keeping the Gemini payload lean during testing.

USE_CALENDAR = True
USE_OUTLOOK  = True
USE_GMAIL    = True
USE_NEWS     = True
USE_YOUTUBE  = True
USE_JOBS     = True

# Hardcoded agent toggles (set True/False directly in code)
RUN_SCHEDULE_AGENT = True
RUN_CHROMECAST_AGENT = True
CHROMECAST_SPEAKER_NAME = "Studio speaker"


# - RUN OVERRIDES -
# --force-tasks   Write tasks to MS To-Do regardless of time of day.
#                 Useful when testing during evening hours.
#                 Normal scheduled runs (no flag) always respect the time-based mode.

FORCE_TASKS = "--force-tasks" in sys.argv


def _get_brief_email() -> str:
    """Read brief_email from this agent's profile.json. Returns '' if not set."""
    import json
    try:
        with open(_PROFILE_PATH, encoding="utf-8") as f:
            return json.load(f).get("communication", {}).get("brief_email", "").strip()
    except Exception:
        return ""


def _write_gmail_reauth_task(list_ids: dict, error_msg: str):
    """
    Write a Gmail re-authentication task directly to MS To-Do.
    Called immediately when a Gmail auth failure is detected - does NOT go
    through Gemini, so it is guaranteed to appear regardless of run mode.
    """
    from datetime import date as _date
    try:
        ids = list_ids
        if not ids:
            # Evening mode skips ensure_lists_exist - fetch on demand
            ids = ensure_lists_exist()
        list_id = ids.get("today") or ids.get("look_into")
        if not list_id:
            print("  [WARN] Could not resolve a To-Do list for the Gmail re-auth task\n")
            return
        add_task(
            list_id   = list_id,
            title     = "Re-authenticate Gmail - token expired",
            body      = (
                "Run from the SPHERIA 2.0 project root:\n"
                "  python agents/intel_agent/setup/auth_gmail.py\n\n"
                f"Error: {str(error_msg)[:400]}"
            ),
            due_date  = _date.today().strftime("%Y-%m-%d"),
            importance= "high",
        )
        print("   Gmail re-auth task written to MS To-Do\n")
    except Exception as _task_err:
        print(f"  [WARN] Could not write Gmail re-auth task: {_task_err}\n")


# - PAYLOAD REDACTIONS -
# Words/phrases replaced in ALL source data before it reaches Gemini or appears
# in any preview file. Use this to strip personal names from emails, calendar
# entries, etc. so they never leave your machine.
#
# Format:  "word or phrase to find"  ->  "what to replace it with"
# Matching is CASE-INSENSITIVE - "Friedrich", "FRIEDRICH", "friedrich" all match.
#
# Examples:
#   "Friedrich": "[PERSON]",
#   "Hi Theodore": "Hi [ME]",

PAYLOAD_REDACTIONS: dict[str, str] = {
    # Add entries here, one per line:
    "Naadir": "[PERSON]",
}


def _redact(text: str) -> str:
    """Replace all PAYLOAD_REDACTIONS entries in a string. Case-insensitive."""
    for word, replacement in PAYLOAD_REDACTIONS.items():
        text = re.sub(re.escape(word), replacement, text, flags=re.IGNORECASE)
    return text


def _redact_sources(obj):
    """Recursively walk sources (dict / list / str) and redact all strings."""
    if isinstance(obj, str):
        return _redact(obj)
    if isinstance(obj, dict):
        return {k: _redact_sources(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_sources(item) for item in obj]
    return obj  # int, float, bool, None - pass through unchanged


# - PREVIEW MODE -

def run_preview():
    """
    Builds all source data and writes the FULL Gemini payload to a text file.
    Does NOT call Gemini. Does NOT touch MS To-Do.
    Opens the file so you can review for sensitive content before running for real.
    """
    print("\n" + "-" * 50)
    print("  ESO Agent - PREVIEW MODE")
    print("  (Nothing will be sent to Gemini or MS To-Do)")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("-" * 50 + "\n")

    # - Fetch all enabled sources -
    calendar_events = []
    if USE_CALENDAR:
        print(" aa Fetching Outlook calendar (today only)...")
        all_events = get_upcoming_events(days=CALENDAR_DAYS)
        calendar_events = filter_events_for_agent(all_events)
        print(f"   {len(all_events)} events found, {len(calendar_events)} after filtering\n")

    outlook_emails = []
    if USE_OUTLOOK:
        print(" aA Fetching Outlook emails...")
        outlook_emails = get_outlook_emails(days_back=1, max_emails=30)
        print(f"   {len(outlook_emails)} Outlook email(s) after filtering\n")

    gmail_emails = []
    _gmail_auth_error = None
    if USE_GMAIL:
        print(" aA Fetching Gmail emails...")
        try:
            gmail_emails = get_gmail_emails(days_back=1, max_emails=30)
            print(f"   {len(gmail_emails)} Gmail email(s) after filtering\n")
        except Exception as _gmail_err:
            _gmail_auth_error = str(_gmail_err)
            print(f"  [WARN] Gmail skipped - {_gmail_auth_error}\n")

    news_items = []
    if USE_NEWS:
        print(" aA Fetching news feeds...")
        news_items = get_news_items(days_back=2, max_items=60, max_summaries=20)
        print(f"   {len(news_items)} news item(s) scored and enriched\n")

    youtube_items = []
    if USE_YOUTUBE:
        print(" aAo Fetching YouTube channels...")
        youtube_items = get_youtube_items(days_back=3, max_items=25, max_summaries=10)
        print(f"   {len(youtube_items)} YouTube video(s) scored and enriched\n")

    job_items = []
    if USE_JOBS:
        print(" aTMA14 Scanning job boards...")
        job_items = get_job_items(days_back=7, max_items=10)
        if job_items:
            print(f"   {len(job_items)} job(s) above threshold\n")
        else:
            print(f"   Nothing above the bar this run (expected)\n")

    sources = {
        "calendar": calendar_events,
        "outlook":  outlook_emails,
        "gmail":    gmail_emails,
        "news":     news_items,
        "youtube":  youtube_items,
        "jobs":     job_items,
    }

    # - System notices (auth failures, service outages) -
    # These go into the Gemini payload so the brief can mention them,
    # AND we write a To-Do task directly (no Gemini dependency).
    if _gmail_auth_error:
        sources["system_notes"] = [
            "[WARN] Gmail authentication failed this run - Gmail emails were NOT fetched. "
            "Theodore must re-run: python agents/intel_agent/setup/auth_gmail.py"
        ]
        _write_gmail_reauth_task(list_ids, _gmail_auth_error)
    # - Apply redactions before anything leaves this machine -
    if PAYLOAD_REDACTIONS:
        print(f"Applying {len(PAYLOAD_REDACTIONS)} redaction(s) to payload...")
        sources = _redact_sources(sources)
        print()

    # - Load existing tasks -
    print(" aA Loading existing tasks...")
    existing_tasks = get_all_incomplete_tasks()
    print(f"   {len(existing_tasks)} existing tasks loaded\n")

    # - Build the Gemini payload without calling the API -
    print(" aA Building Gemini payload (no API call)...")
    payload = preview_payload(sources, existing_tasks)

    # - Write to file -
    divider = "-" * 70

    lines = [
        f"ESO AGENT - GEMINI PAYLOAD PREVIEW",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Review this file for any sensitive content before running the agent.",
        f"If happy, run:  python agents/intel_agent/agent.py",
        "",
        divider,
        "PART 1 OF 2 - SYSTEM PROMPT",
        "(This is the standing instruction that tells Gemini who you are.",
        " It is sent on every run. It contains your profile.json data.)",
        divider,
        "",
        payload["system_prompt"],
        "",
        divider,
        "PART 2 OF 2 - USER MESSAGE",
        "(This is the live data from your calendar, email, news, etc.",
        " It is different on every run.)",
        divider,
        "",
        payload["user_message"],
        "",
        divider,
        "END OF PREVIEW",
        divider,
    ]

    with open(PREVIEW_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"   Preview written to:\n    {PREVIEW_PATH}\n")

    # - Open the file -
    try:
        if sys.platform == "win32":
            os.startfile(PREVIEW_PATH)
        elif sys.platform == "darwin":
            subprocess.run(["open", str(PREVIEW_PATH)])
        else:
            subprocess.run(["xdg-open", str(PREVIEW_PATH)])
        print("  AA aas Opening preview file...\n")
    except Exception as e:
        print(f"  [WARN]  Could not auto-open file: {e}")
        print(f"  Open it manually at: {PREVIEW_PATH}\n")

    print("-" * 50)
    print("  Preview complete. Nothing was sent or changed.")
    print("  When you're happy, run:")
    print("    python agents/intel_agent/agent.py")
    print("-" * 50 + "\n")


# - RUN MODE -

def _get_run_mode() -> tuple[str, str, bool]:
    """
    Determine the current run mode based on time of day.

    Returns:
        (run_mode, run_context, should_add_tasks)
        - run_mode:        "morning" | "midday" | "evening"
        - run_context:     human-readable string passed to Gemini
        - should_add_tasks: whether to write tasks to MS To-Do this run
    """
    hour = datetime.now().hour

    if hour < 12:
        return "morning", "morning (pre-work)", True
    elif hour < 17:
        return "midday", "midday", True
    else:
        return "evening", "evening (end of day)", False


# - NORMAL RUN -

def run():
    # - Determine run mode -
    run_mode, run_context, should_add_tasks = _get_run_mode()
    if FORCE_TASKS:
        should_add_tasks = True

    mode_labels = {
        "morning": "Morning - tasks WILL be written",
        "midday":  "Midday - tasks WILL be written",
        "evening": "Evening - analysis only, tasks will NOT be written",
    }
    force_note = "  [WARN] --force-tasks active\n" if FORCE_TASKS else ""
    active_tools = [t for t, on in [
        ("calendar", USE_CALENDAR), ("outlook", USE_OUTLOOK), ("gmail", USE_GMAIL),
        ("news", USE_NEWS), ("youtube", USE_YOUTUBE), ("jobs", USE_JOBS),
    ] if on]
    skipped_tools = [t for t, on in [
        ("calendar", USE_CALENDAR), ("outlook", USE_OUTLOOK), ("gmail", USE_GMAIL),
        ("news", USE_NEWS), ("youtube", USE_YOUTUBE), ("jobs", USE_JOBS),
    ] if not on]

    print("\n" + "-" * 55)
    print("  ESO Intel Agent")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M')}  |  {mode_labels[run_mode]}")
    if force_note:
        print(f"  [WARN]   --force-tasks active - evening suppression overridden")
    if skipped_tools:
        print(f"    Tools skipped: {', '.join(skipped_tools)}")
    print("-" * 55 + "\n")

    # - Step 1: Ensure MS To-Do lists exist (only if we'll write tasks) -
    list_ids = {}
    if should_add_tasks:
        print(" aa1 Ensuring MS To-Do lists exist...")
        list_ids = ensure_lists_exist()
        print(f"   {len(list_ids)} lists confirmed\n")

    # - Step 2: Fetch all enabled sources -
    calendar_events = []
    if USE_CALENDAR:
        print(" aa Fetching Outlook calendar...")
        all_events = get_upcoming_events(days=CALENDAR_DAYS)
        calendar_events = filter_events_for_agent(all_events)
        print(f"   {len(all_events)} events found, {len(calendar_events)} after filtering\n")

    outlook_emails = []
    if USE_OUTLOOK:
        print(" aA Fetching Outlook emails...")
        outlook_emails = get_outlook_emails(days_back=1, max_emails=30)
        print(f"   {len(outlook_emails)} Outlook email(s) after filtering\n")

    gmail_emails = []
    _gmail_auth_error = None
    if USE_GMAIL:
        print(" aA Fetching Gmail emails...")
        try:
            gmail_emails = get_gmail_emails(days_back=1, max_emails=30)
            print(f"   {len(gmail_emails)} Gmail email(s) after filtering\n")
        except Exception as _gmail_err:
            _gmail_auth_error = str(_gmail_err)
            print(f"  [WARN] Gmail skipped - {_gmail_auth_error}\n")

    news_items = []
    if USE_NEWS:
        print(" aA Fetching news feeds...")
        news_items = get_news_items(days_back=2, max_items=60, max_summaries=20)
        print(f"   {len(news_items)} news item(s) scored and enriched\n")

    youtube_items = []
    if USE_YOUTUBE:
        print(" aAo Fetching YouTube channels...")
        youtube_items = get_youtube_items(days_back=3, max_items=25, max_summaries=10)
        print(f"   {len(youtube_items)} YouTube video(s) scored and enriched\n")

    job_items = []
    if USE_JOBS:
        print(" aTMA14 Scanning job boards...")
        job_items = get_job_items(days_back=7, max_items=10)
        if job_items:
            print(f"   {len(job_items)} job(s) above threshold\n")
        else:
            print(f"   Nothing above the bar this run (expected)\n")

    sources = {
        "run_mode":    run_mode,
        "run_context": run_context,
        "calendar":    calendar_events,
        "outlook":     outlook_emails,
        "gmail":       gmail_emails,
        "news":        news_items,
        "youtube":     youtube_items,
        "jobs":        job_items,
    }

    # - System notices (auth failures, service outages) -
    if _gmail_auth_error:
        sources["system_notes"] = [
            "[WARN] Gmail authentication failed this run - Gmail emails were NOT fetched. "
            "Theodore must re-run: python agents/intel_agent/setup/auth_gmail.py"
        ]
        _write_gmail_reauth_task(list_ids, _gmail_auth_error)
    # - Apply redactions before anything leaves this machine -
    if PAYLOAD_REDACTIONS:
        print(f"Applying {len(PAYLOAD_REDACTIONS)} redaction(s) to payload...")
        sources = _redact_sources(sources)
        print()

    # Check we have something worth sending to Gemini
    data_sources = [k for k in ("calendar", "outlook", "gmail", "news", "youtube", "jobs")
                    if sources.get(k)]
    if not data_sources:
        print("[INFO]A A A  No source data found in any feed. Exiting.\n")
        return

    # - Step 4: Load existing tasks (duplicate prevention) -
    print(" aA Loading existing tasks (duplicate check)...")
    existing_tasks = get_all_incomplete_tasks()
    print(f"   {len(existing_tasks)} existing incomplete tasks loaded\n")

    # - Step 5: Send to Gemini brain -
    print(" AA  Sending to Gemini brain...")
    intel = generate_intel(sources, existing_tasks)
    print()

    summary         = intel.get("summary", "")
    brief           = intel.get("brief",  "")
    task_candidates = intel.get("tasks",  [])
    alerts          = intel.get("alerts", [])

    # - Step 6: Log brief to CSV -
    if brief:
        print("-" * 55)
        if summary:
            print(" aa1 SUMMARY")
            print(f"   {summary}")
            print()
        print(" aa1 BRIEF (full)")
        print(f"   {brief[:500]}{'...' if len(brief) > 500 else ''}")
        print()

        print(" aa1 Logging brief to CSV...")
        write_brief(brief=brief, tasks=task_candidates, alerts=alerts, mode=run_mode)

        # - Step 6b: Email brief (if brief_email is set in profile.json) -
        to_address = _get_brief_email()
        if to_address:
            now        = datetime.now()
            mode_label = {"morning": "Morning", "midday": "Midday", "evening": "Evening"}.get(run_mode, run_mode.title())
            # Summary in the subject line so you see it in email preview
            subject_summary = f" - {summary[:80]}..." if summary else ""
            subject    = f"[ESO Agent] {mode_label} Brief - {now.strftime('%Y-%m-%d')}{subject_summary}"
            html_body  = build_brief_html(
                date    = now.strftime("%Y-%m-%d"),
                mode    = run_mode,
                summary = summary,
                brief   = brief,
                tasks   = task_candidates,
                alerts  = alerts,
            )
            try:
                send_email(
                    to        = to_address,
                    subject   = subject,
                    body      = html_body,
                    from_name = "ESO Agent",
                )
                print(f"   Brief emailed -> {to_address}")
            except Exception as _email_err:
                print(f"  [WARN]  Could not send brief email: {_email_err}")
        else:
            print("  [INFO] No brief_email in profile.json - email skipped")

        print()

    # - Step 7: Alerts - fire toast notifications (all modes) -
    if alerts:
        print(f"Firing {len(alerts)} alert(s)...")
        show_alerts(alerts)

    # - Step 8: Write tasks to MS To-Do (morning + midday only) -
    added        = 0
    skipped_dupe = 0
    skipped_cap  = 0

    if not task_candidates:
        print("a Gemini found no tasks worth adding.\n")

    elif not should_add_tasks:
        # Evening mode - show what Gemini found but don't write
        print("-" * 55)
        print(f"  AA A'a Evening mode - {len(task_candidates)} task(s) identified but NOT written")
        print("  Run before 17:00 to add these to MS To-Do.\n")
        for task in task_candidates:
            print(f"  - [{task.get('list_key','?')}] {task.get('title','')[:75]}")
        print()

    else:
        # Morning / midday - write tasks to MS To-Do
        cap_str = str(MAX_TASKS_PER_RUN) if MAX_TASKS_PER_RUN else "unlimited"
        print(f"Writing tasks to MS To-Do ({cap_str})...\n")

        for task in task_candidates:
            if MAX_TASKS_PER_RUN is not None and added >= MAX_TASKS_PER_RUN:
                skipped_cap += 1
                continue

            title    = task.get("title", "")
            list_key = task.get("list_key", "look_into")

            if task_exists(existing_tasks, title):
                print(f"  Aa A SKIP (duplicate): {title[:70]}")
                skipped_dupe += 1
                continue

            list_id = list_ids.get(list_key)
            if not list_id:
                print(f"  [WARN]  Unknown list key '{list_key}' - defaulting to look_into")
                list_id = list_ids.get("look_into")

            if not list_id:
                print(f"  [ERR] Could not find list for task: {title[:60]}")
                continue

            try:
                add_task(
                    list_id    = list_id,
                    title      = title,
                    body       = task.get("body", ""),
                    due_date   = task.get("due_date"),
                    importance = task.get("importance", "normal"),
                )
                print(f"   [{list_key}] {title[:70]}")
                added += 1

            except Exception as e:
                print(f"  [ERR] Failed to add task '{title[:50]}': {e}")

    # - Step 9: Summary -
    print("\n" + "-" * 55)
    if should_add_tasks:
        print(f"  Run complete  ({run_mode}): "
              f"{added} added | {skipped_dupe} dupes | {skipped_cap} capped | "
              f"{len(alerts)} alert(s)")
    else:
        print(f"  Run complete  ({run_mode}): "
              f"{len(task_candidates)} identified - none written (evening mode) | "
              f"{len(alerts)} alert(s)")
    print("-" * 55 + "\n")

    # Step 10: Chain to Schedule Agent (hardcoded toggle)
    # Only fires in morning / midday - never after 17:00.
    if RUN_SCHEDULE_AGENT and run_mode != "evening":
        print("RUN_SCHEDULE_AGENT = true -> launching Schedule Agent...")
        try:
            from agents.schedule_agent import agent as _sched_agent
            _sched_agent.run(dry_run=False)
        except Exception as _chain_err:
            print(f"  [WARN] Schedule agent chain failed: {_chain_err}")
        print()

    # Step 11: Optional Chromecast readout (hardcoded toggle)
    if RUN_CHROMECAST_AGENT:
        cast_intro = {
            "morning": "This is your morning daily briefing from Echo Sphere One.",
            "midday": "This is your afternoon daily briefing from Echo Sphere One.",
            "evening": "This is your evening round up from Echo Sphere One.",
        }.get(run_mode, "This is your daily briefing from Echo Sphere One.")

        core_cast_text = (f"Executive summary. {summary.strip()}\n\nFull brief. {brief.strip()}").strip()
        chromecast_text = f"{cast_intro}\n\n{core_cast_text}".strip()

        if not summary.strip() and not brief.strip():
            print("Chromecast readout skipped - no brief text to read.\n")
        else:
            print(f"RUN_CHROMECAST_AGENT = true -> casting brief to '{CHROMECAST_SPEAKER_NAME}'...")
            try:
                from agent_tools.chromecast.google_home_tts import speak_text
                cast_result = speak_text(
                    text=chromecast_text,
                    speaker_name=CHROMECAST_SPEAKER_NAME,
                    save_mp3_name="briefing",
                )
                if cast_result.get("ok"):
                    print("  Chromecast readout complete\n")
                else:
                    print(f"  [WARN] Chromecast readout failed: {cast_result.get('error')}\n")
            except Exception as _cast_err:
                print(f"  [WARN] Chromecast tool error: {_cast_err}\n")

# - ENTRY POINT -

if __name__ == "__main__":
    try:
        if "--preview" in sys.argv:
            run_preview()
        else:
            run()
    except KeyboardInterrupt:
        print("\n[Interrupted]")
        sys.exit(0)
    except Exception as e:
        print(f"\n[ERR] Agent failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)



