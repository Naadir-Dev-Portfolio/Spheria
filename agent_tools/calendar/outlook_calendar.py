"""
outlook_calendar.py — Outlook Calendar reader for ESO Agent
============================================================
Reads upcoming calendar events via Microsoft Graph API.
Returns clean, structured event data ready to pass to the Gemini brain.

Main function:
    get_upcoming_events(days=7) -> list[dict]
"""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.tasks.ms_todo import get_token
import requests

# Calendars with these names are noise — skip them entirely
_SKIP_CALENDAR_NAMES = {"uk holidays", "holidays", "birthdays", "birthday calendar"}


def _get_all_calendar_ids() -> list[dict]:
    """Return list of {id, name} for all calendars worth querying."""
    token = get_token()
    headers = {"Authorization": f"Bearer {token}"}
    r = requests.get(
        "https://graph.microsoft.com/v1.0/me/calendars",
        headers=headers,
        params={"$select": "id,name,isDefaultCalendar"},
        timeout=10,
    )
    if not r.ok:
        print(f"  [WARN] Could not list calendars ({r.status_code}) — falling back to default")
        return []

    calendars = []
    for cal in r.json().get("value", []):
        if cal["name"].lower() in _SKIP_CALENDAR_NAMES:
            continue
        calendars.append({"id": cal["id"], "name": cal["name"]})

    return calendars


def get_upcoming_events(days: int = 1) -> list[dict]:
    """
    Fetch calendar events for today (default) or the next N days from ALL
    Outlook calendars (excluding holidays and birthdays).

    Default is days=1 — today only, from now until 23:59 tonight.
    This keeps the Gemini payload lean and focused on what's actually relevant today.

    Returns a list of cleaned event dicts:
    {
        "title":        "Sprint planning",
        "start":        "2026-02-23 09:00",
        "end":          "2026-02-23 10:00",
        "location":     "Teams",
        "body_preview": "Agenda: ...",
        "is_all_day":   False,
        "organiser":    "someone@work.com",
        "is_recurring": False,
        "calendar":     "Personal Schedule",
    }
    """
    token = get_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Prefer": 'outlook.timezone="Europe/London"',
    }

    now = datetime.now(timezone.utc)

    if days == 1:
        # End of today (midnight tonight) rather than "24 hours from now"
        end = now.replace(hour=23, minute=59, second=59, microsecond=0)
    else:
        end = now + timedelta(days=days)

    start_str = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    end_str   = end.strftime("%Y-%m-%dT%H:%M:%SZ")

    params = {
        "startDateTime": start_str,
        "endDateTime":   end_str,
        "$select":       "subject,start,end,location,bodyPreview,isAllDay,organizer,recurrence,importance",
        "$orderby":      "start/dateTime asc",
        "$top":          50,
    }

    # Get all calendars to query
    calendars = _get_all_calendar_ids()

    # Always include the default calendarView as a fallback
    calendar_urls = [(cal["name"], f"https://graph.microsoft.com/v1.0/me/calendars/{cal['id']}/calendarView")
                     for cal in calendars]
    if not calendar_urls:
        calendar_urls = [("Default", "https://graph.microsoft.com/v1.0/me/calendarView")]

    print(f"  Found {len(calendar_urls)} calendar(s) to query...")
    all_raw_events = []
    for cal_name, url in calendar_urls:
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        if not resp.ok:
            print(f"    ✗ {cal_name}: HTTP {resp.status_code}")
            continue
        raw = resp.json().get("value", [])
        for e in raw:
            e["_calendar_name"] = cal_name
        all_raw_events.extend(raw)
        print(f"    ✓ {cal_name:<30} {len(raw)} event(s)")

    raw_events = all_raw_events

    events = []
    for e in raw_events:
        # Parse start/end times
        start_raw = e.get("start", {}).get("dateTime", "")
        end_raw = e.get("end", {}).get("dateTime", "")

        start_fmt = _fmt_dt(start_raw)
        end_fmt = _fmt_dt(end_raw)

        # Location
        location = ""
        loc_obj = e.get("location", {})
        if loc_obj:
            location = loc_obj.get("displayName", "")

        # Organiser
        organiser = ""
        org_obj = e.get("organizer", {})
        if org_obj:
            organiser = org_obj.get("emailAddress", {}).get("address", "")

        events.append({
            "title":        e.get("subject", ""),
            "start":        start_fmt,
            "end":          end_fmt,
            "location":     location,
            "body_preview": e.get("bodyPreview", "")[:400],
            "is_all_day":   e.get("isAllDay", False),
            "organiser":    organiser,
            "is_recurring": bool(e.get("recurrence")),
            "calendar":     e.get("_calendar_name", ""),
        })

    return events


def _fmt_dt(raw: str) -> str:
    """Convert Graph API datetime string to readable format."""
    if not raw:
        return ""
    try:
        # Graph returns ISO 8601 — parse and reformat
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return raw[:16]


def filter_events_for_agent(events: list[dict]) -> list[dict]:
    """
    Passes all events to Gemini — including workouts, supplements, regimens.

    Gemini uses these to:
    - Morning run: skip adding tasks for things already scheduled
    - Evening run: generate check-in tasks ("Did you complete your workout?")

    We only strip events that are genuinely zero-signal for any purpose:
    - Blank/untitled events
    """
    return [e for e in events if e.get("title", "").strip()]


def create_event(
    title: str,
    start: "datetime | str",
    end: "datetime | str | None" = None,
    duration_minutes: int | None = None,
    body: str = "",
    location: str = "",
    calendar_id: str | None = None,
    is_all_day: bool = False,
    importance: str = "normal",
) -> dict:
    """
    Create a new Outlook calendar event via MS Graph API.

    Requires Calendars.ReadWrite scope in auth.py — already granted in Azure portal.

    Args:
        title:            Event subject / display name.
        start:            Start time — datetime object or ISO 8601 string
                          (e.g. "2026-03-01T09:00:00").
        end:              End time — datetime object or ISO 8601 string.
                          Provide either `end` or `duration_minutes`, not both.
        duration_minutes: Duration in minutes (used to compute end if `end` not given).
        body:             Optional description / notes for the event body.
        location:         Optional location string (room name, URL, address, etc.).
        calendar_id:      Specific Outlook calendar ID to write to.
                          None = writes to the primary/default calendar.
        is_all_day:       If True, creates an all-day event. Pass date-only strings
                          for start/end (e.g. "2026-03-01").
        importance:       "low" | "normal" | "high"

    Returns:
        Dict with the newly created event:
        {
            "id":       "<graph event id>",
            "title":    "...",
            "start":    "2026-03-01 09:00",
            "end":      "2026-03-01 09:30",
            "web_link": "https://outlook.office365.com/...",
        }

    Raises:
        ValueError:    if neither end nor duration_minutes is provided.
        RuntimeError:  if the Graph API returns an error response.
    """
    _TZ = "Europe/London"

    token = get_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type":  "application/json",
    }

    # ── Normalise start to a plain ISO string (no Z, no offset) ──────────────
    if isinstance(start, datetime):
        start_str = start.strftime("%Y-%m-%dT%H:%M:%S")
    else:
        start_str = start.replace("Z", "").split("+")[0]  # strip tz if present

    # ── Normalise end ─────────────────────────────────────────────────────────
    if end is not None:
        if isinstance(end, datetime):
            end_str = end.strftime("%Y-%m-%dT%H:%M:%S")
        else:
            end_str = end.replace("Z", "").split("+")[0]
    elif duration_minutes is not None:
        start_dt = datetime.fromisoformat(start_str)
        end_str  = (start_dt + timedelta(minutes=duration_minutes)).strftime("%Y-%m-%dT%H:%M:%S")
    else:
        raise ValueError("Provide either `end` or `duration_minutes`.")

    # ── Build Graph API payload ───────────────────────────────────────────────
    payload: dict = {
        "subject":   title,
        "importance": importance,
        "isAllDay":  is_all_day,
        "start": {"dateTime": start_str, "timeZone": _TZ},
        "end":   {"dateTime": end_str,   "timeZone": _TZ},
    }
    if body:
        payload["body"] = {"contentType": "Text", "content": body}
    if location:
        payload["location"] = {"displayName": location}

    # ── POST to Graph API ─────────────────────────────────────────────────────
    if calendar_id:
        url = f"https://graph.microsoft.com/v1.0/me/calendars/{calendar_id}/events"
    else:
        url = "https://graph.microsoft.com/v1.0/me/events"

    resp = requests.post(url, headers=headers, json=payload, timeout=15)

    if not resp.ok:
        raise RuntimeError(
            f"create_event failed for '{title}': "
            f"HTTP {resp.status_code} — {resp.text[:400]}"
        )

    created = resp.json()
    return {
        "id":       created.get("id", ""),
        "title":    created.get("subject", title),
        "start":    _fmt_dt(created.get("start", {}).get("dateTime", "")),
        "end":      _fmt_dt(created.get("end",   {}).get("dateTime", "")),
        "web_link": created.get("webLink", ""),
    }


if __name__ == "__main__":
    from datetime import datetime, timedelta

    print("\n📅 ESO Calendar — Read/Write Test")
    print("=" * 45)

    # ── Test 1: Read upcoming events (next 7 days) ──────────────────────────
    print("\n[1/2] Reading next 7 days of events...")
    events = get_upcoming_events(days=7)
    print(f"  Found {len(events)} event(s):\n")
    if events:
        for e in events:
            cal = f" [{e['calendar']}]" if e.get("calendar") else ""
            all_day = " (all day)" if e.get("is_all_day") else ""
            print(f"  ✓ {e['start']} → {e['end']}{all_day}  |  {e['title']}{cal}")
    else:
        print("  (no events in the next 7 days)")

    # ── Test 2: Create a test event, then confirm it exists ─────────────────
    print("\n[2/2] Testing calendar write (create_event)...")
    test_title = "ESO Calendar Test — safe to delete"
    # Schedule it 1 hour from now for 30 minutes
    now = datetime.now()
    test_start = (now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")

    try:
        created = create_event(
            title=test_title,
            start=test_start,
            duration_minutes=30,
            body="Created automatically by outlook_calendar.py to verify Calendars.ReadWrite is working. Safe to delete.",
            importance="low",
        )
        print(f"  ✓ Event created:")
        print(f"    Title    : {created['title']}")
        print(f"    Start    : {created['start']}")
        print(f"    End      : {created['end']}")
        print(f"    Web link : {created['web_link']}")
        print(f"\n  ⚠  Delete this event from your calendar when done testing.")
    except Exception as exc:
        print(f"  ✗ create_event FAILED: {exc}")
        print("    → Make sure you've re-run auth.py after Calendars.ReadWrite was added.")

    print("\n" + "=" * 45)
    print("Done.")
