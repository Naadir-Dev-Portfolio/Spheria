"""
debug_calendar.py — Calendar diagnostics for ESO Agent
=======================================================
Run this to diagnose why calendar events aren't coming through.
Shows: all available calendars, raw API response, and any errors.

Run:
    python agents/intel_agent/setup/debug_calendar.py
"""

import sys
import json
from pathlib import Path
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.tasks.ms_todo import get_token
import requests

token = get_token()
headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type":  "application/json",
}

print("\n" + "═" * 60)
print("  ESO — Calendar Diagnostics")
print("═" * 60)


# ── 1. Who am I? ──────────────────────────────────────────────
print("\n[1] Checking account identity...")
r = requests.get("https://graph.microsoft.com/v1.0/me", headers=headers, timeout=10)
if r.ok:
    me = r.json()
    print(f"    Display name : {me.get('displayName')}")
    print(f"    Email        : {me.get('mail') or me.get('userPrincipalName')}")
else:
    print(f"    ERROR {r.status_code}: {r.text[:200]}")


# ── 2. List all calendars ──────────────────────────────────────
print("\n[2] Listing all calendars on this account...")
r = requests.get("https://graph.microsoft.com/v1.0/me/calendars", headers=headers, timeout=10)
if r.ok:
    calendars = r.json().get("value", [])
    print(f"    Found {len(calendars)} calendar(s):\n")
    for cal in calendars:
        default_flag = " ← DEFAULT" if cal.get("isDefaultCalendar") else ""
        print(f"    [{cal['id'][:12]}...]  {cal['name']}{default_flag}")
        print(f"      Owner    : {cal.get('owner', {}).get('address', 'unknown')}")
        print(f"      Can edit : {cal.get('canEdit')}")
        print()
else:
    print(f"    ERROR {r.status_code}: {r.text[:200]}")
    calendars = []


# ── 3. Try calendarView on the default calendar ────────────────
print("[3] Querying calendarView (next 7 days) on DEFAULT calendar...")
now     = datetime.now(timezone.utc)
end     = now + timedelta(days=7)
start_s = now.strftime("%Y-%m-%dT%H:%M:%SZ")
end_s   = end.strftime("%Y-%m-%dT%H:%M:%SZ")

params = {
    "startDateTime": start_s,
    "endDateTime":   end_s,
    "$select":       "subject,start,end,isAllDay",
    "$top":          10,
}
r = requests.get(
    "https://graph.microsoft.com/v1.0/me/calendarView",
    headers=headers, params=params, timeout=15
)
print(f"    Status: {r.status_code}")
if r.ok:
    events = r.json().get("value", [])
    print(f"    Events returned: {len(events)}")
    for e in events:
        print(f"      - {e.get('start', {}).get('dateTime', '')[:16]}  {e.get('subject', '')}")
    if not events:
        print("    (no events in the next 7 days on this calendar)")
else:
    print(f"    ERROR: {r.text[:300]}")


# ── 4. Try each non-default calendar individually ─────────────
if calendars:
    others = [c for c in calendars if not c.get("isDefaultCalendar")]
    if others:
        print(f"\n[4] Querying calendarView on each non-default calendar...")
        for cal in others:
            url = f"https://graph.microsoft.com/v1.0/me/calendars/{cal['id']}/calendarView"
            r = requests.get(url, headers=headers, params=params, timeout=15)
            print(f"\n    Calendar: {cal['name']}")
            print(f"    Status  : {r.status_code}")
            if r.ok:
                events = r.json().get("value", [])
                print(f"    Events  : {len(events)}")
                for e in events:
                    print(f"      - {e.get('start', {}).get('dateTime', '')[:16]}  {e.get('subject', '')}")
            else:
                print(f"    ERROR: {r.text[:200]}")
    else:
        print("\n[4] No non-default calendars to check.")


# ── 5. Check token scopes ──────────────────────────────────────
print("\n[5] Checking granted token scopes...")
r = requests.get(
    "https://graph.microsoft.com/v1.0/me/onenote/notebooks",  # arbitrary read endpoint
    headers=headers, timeout=10
)
# The Calendars.Read scope should be present — if not, re-run auth.py
r2 = requests.get(
    "https://graph.microsoft.com/v1.0/me/events?$top=1",
    headers=headers, timeout=10
)
print(f"    /me/events (legacy) → status {r2.status_code}")
if r2.ok:
    events = r2.json().get("value", [])
    print(f"    Events via legacy endpoint: {len(events)}")
    for e in events:
        print(f"      - {e.get('subject', '')}")
else:
    print(f"    {r2.text[:200]}")

print("\n" + "═" * 60)
print("  Diagnostics complete.")
print("═" * 60 + "\n")
