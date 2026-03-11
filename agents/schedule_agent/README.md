# Schedule Agent

Reads incomplete tasks from MS To-Do and intelligently slots them into the Outlook calendar based on task urgency, estimated duration, existing calendar commitments, and the working-hour preferences in `profile.json`.

---

## Quick Start

```bash
# Dry run — shows proposed schedule, writes nothing
python agents/schedule_agent/agent.py --dry-run

# Full run — creates calendar events
python agents/schedule_agent/agent.py
```

---

## How It Works

```
1. Load profile (working hours, protected blocks, priorities)
2. Fetch all incomplete tasks from MS To-Do
3. Filter to tasks with a duration estimate — "(Nmin)" in title
4. Fetch calendar for next 7 days
5. Find free slots that fit each task's estimated duration
6. Ask Gemini to rank and assign tasks to free slots
7. Write calendar events via create_event()
8. Print a schedule summary
```

---

## Task Duration Format

Tasks must have a duration estimate in the title to be schedulable:

```
Review Rightmove listings — check against criteria (15min)
Read and action intel brief (20min)
Build food agent auth module (30min)
```

Tasks without `(Nmin)` are skipped and reported at the end of each run.

---

## Scheduling Rules

All rules come from `profile.json → schedule`. Summary:

- **Work hours blocked** — 08:00–16:00 weekdays (occasionally 07:00–15:00)
- **Workout block protected** — 16:00–17:30 guarded around the 16:15 daily workout
- **Morning window** — 06:30 to work start. Used for planning, review, awareness tasks.
- **Evening window** — work end to 16:00, then 17:30 to 22:30. Used for building, projects, research.
- **Weekends** — full day available (06:30–22:30)
- **Max 4 tasks/day** — Gemini won't overload a single day

---

## Dependencies (all built)

| What | Where |
|------|-------|
| Read tasks | `agent_tools/tasks/ms_todo.get_all_incomplete_tasks()` |
| Read calendar | `agent_tools/calendar/outlook_calendar.get_upcoming_events()` |
| Create events | `agent_tools/calendar/outlook_calendar.create_event()` |
| Profile | `agents/intel_agent/profile.json` |
| Gemini (CAPABLE) | `agent_tools/shared/gemini_client.py` |

The schedule agent reads `profile.json` from `agents/intel_agent/` — no separate copy.

---

## Credentials

Inherits the MS Graph token from the intel agent. Run `python agents/intel_agent/setup/auth.py` if it has expired.

---

## Scheduling (Windows Task Scheduler)

```
Program:   python
Arguments: agents/schedule_agent/agent.py
Start in:  C:\path\to\ESO
Trigger:   Daily at 17:30 (after workout, before evening projects)
```
