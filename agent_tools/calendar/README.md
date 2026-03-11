# agent_tools/calendar

Outlook calendar reader for ESO. Fetches upcoming events from all Outlook calendars via Microsoft Graph API.

---

## Files

| File | Purpose |
|------|---------|
| `outlook_calendar.py` | Calendar reader — main tool |

---

## outlook_calendar.py

### Standalone run

```bash
# Show next 7 days of events (test mode)
python agent_tools/calendar/outlook_calendar.py
```

Test mode prints events grouped into "kept" (sent to Gemini) and "would be filtered" (routine personal events like workouts and regimens). This is preview-only — `filter_events_for_agent()` in production passes everything.

### Key functions

```python
from tools.calendar.outlook_calendar import get_upcoming_events, filter_events_for_agent

# Fetch events for today (default — keeps Gemini payload lean)
events = get_upcoming_events(days=1)

# Fetch events for the next 7 days
events = get_upcoming_events(days=7)

# Filter out blank/untitled events before sending to Gemini
filtered = filter_events_for_agent(events)

# Each event dict:
# {
#     "title":        "Sprint planning",
#     "start":        "2026-02-23 09:00",
#     "end":          "2026-02-23 10:00",
#     "location":     "Teams",
#     "body_preview": "Agenda: ...",
#     "is_all_day":   False,
#     "organiser":    "someone@work.com",
#     "is_recurring": False,
#     "calendar":     "Personal Schedule",
# }
```

### Multiple calendars

The tool automatically fetches all calendars on the account and queries each one separately. Calendars with these names are skipped (they're noise for task generation):

- UK Holidays
- Holidays
- Birthdays
- Birthday Calendar

Add others to `_SKIP_CALENDAR_NAMES` if needed.

### Time zone

Events are returned in Europe/London time (`Prefer: outlook.timezone="Europe/London"` header). Adjust this if you're in a different timezone.

---

## How It Fits Into ESO

```
Todo Agent
    → get_upcoming_events(days=1) → today's calendar
    → sent to Gemini as context (e.g. "don't suggest a gym task — they already have a workout event")
```

The calendar context helps Gemini avoid creating redundant tasks for things that are already scheduled.

---

## Authentication

Uses the same MS Graph token as outlook_email.py and ms_todo.py. Run `agents/intel_agent/setup/auth.py` once — no separate calendar authentication needed.

---

## Credentials

| File | Purpose |
|------|---------|
| `Creds/ms_graph_token_cache.bin` | MS Graph token (shared with email + to-do) |
