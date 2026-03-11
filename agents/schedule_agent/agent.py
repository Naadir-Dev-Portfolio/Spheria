"""
agent.py — ESO Schedule Agent
==============================
Takes incomplete tasks from MS To-Do and intelligently slots them into
the Outlook calendar based on:
  - Task urgency and estimated duration
  - Theodore's existing calendar commitments
  - Working hour preferences (from profile.json)
  - Life priorities (from profile.json)

Tasks must have a duration estimate in the title — e.g. "(30min)" — to be
schedulable. Tasks without an estimate are skipped and reported at the end.

Run:
    python agents/schedule_agent/agent.py           # full run — creates events
    python agents/schedule_agent/agent.py --dry-run # preview only, no writes
"""

import json
import re
import sys
from datetime import datetime, timedelta, date
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.tasks.ms_todo import get_all_incomplete_tasks
from agent_tools.calendar.outlook_calendar import get_upcoming_events, create_event
from agent_tools.shared.gemini_client import get_model
from agent_tools.shared.eso_models import CAPABLE

# ─── CONFIG ───────────────────────────────────────────────────────────────────

SCHEDULE_DAYS    = 7   # how many days ahead to schedule into
DEFAULT_DURATION = 25  # minutes if no estimate found in task title
MIN_SLOT_MINUTES = 15  # smallest slot worth scheduling into
MAX_TASKS_PER_DAY = 4  # cap passed to Gemini — don't overload the calendar
MAX_TASKS_TO_GEMINI = 20  # cap schedulable task list sent to Gemini
MAX_SLOTS_TO_GEMINI = 30  # cap free-slot list sent to Gemini

PROFILE_PATH = ROOT / "agents" / "intel_agent" / "profile.json"


def _load_profile() -> dict:
    with open(PROFILE_PATH, encoding="utf-8") as f:
        return json.load(f)


# ─── 1. DURATION PARSER ───────────────────────────────────────────────────────

def parse_duration(title: str) -> int | None:
    """
    Extract duration in minutes from a task title.
    Returns None if no estimate is found.

    Examples:
        "Review property listing — check criteria (15min)" → 15
        "Read brief and check news (30 min)"               → 30
        "Deploy ESO to production"                         → None
    """
    match = re.search(r'\((\d+)\s*min\)', title, re.IGNORECASE)
    return int(match.group(1)) if match else None


# ─── 2. FREE-SLOT FINDER ─────────────────────────────────────────────────────

def find_free_slots(
    events: list[dict],
    profile: dict,
    days: int = SCHEDULE_DAYS,
    min_minutes: int = MIN_SLOT_MINUTES,
) -> list[dict]:
    """
    Find free time blocks in the next N days that respect scheduling rules
    from profile.json.

    Returns a list of:
    {
        "start":            datetime,
        "end":              datetime,
        "duration_minutes": int,
        "window":           "morning" | "evening" | "weekend",
        "date_str":         "Mon 2026-03-02",
    }
    """
    schedule = profile.get("schedule", {})

    # Parse working hours from profile — default 08:00–16:00
    work_start_h, work_start_m = 8, 0
    work_end_h,   work_end_m   = 16, 0
    work_hours_str = schedule.get("work_hours", "08:00–16:00")
    wh_match = re.search(r'(\d{1,2}):(\d{2})\s*[–\-]\s*(\d{1,2}):(\d{2})', work_hours_str)
    if wh_match:
        work_start_h, work_start_m = int(wh_match.group(1)), int(wh_match.group(2))
        work_end_h,   work_end_m   = int(wh_match.group(3)), int(wh_match.group(4))

    # All times expressed as minutes from midnight for easy arithmetic
    work_start_min = work_start_h * 60 + work_start_m   # e.g. 480
    work_end_min   = work_end_h   * 60 + work_end_m     # e.g. 960

    # Workout block at 16:15 — protected on all weekdays.
    # Buffer: don't schedule anything 15min before or 75min after (1hr workout + cooldown).
    workout_guard_start = 16 * 60 + 0    # 16:00
    workout_guard_end   = 17 * 60 + 30   # 17:30

    # Day boundaries
    day_start_min = 6 * 60 + 30   # 06:30 wake
    day_end_min   = 22 * 60 + 30  # 22:30 wind-down

    # Build a map of existing event blocks per calendar date
    event_blocks: dict[date, list[tuple[int, int]]] = {}
    for e in events:
        if e.get("is_all_day"):
            continue
        start_str = e.get("start", "")
        end_str   = e.get("end",   "")
        if not start_str or not end_str:
            continue
        try:
            start_dt = datetime.strptime(start_str, "%Y-%m-%d %H:%M")
            end_dt   = datetime.strptime(end_str,   "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        d = start_dt.date()
        s = start_dt.hour * 60 + start_dt.minute
        ex = end_dt.hour   * 60 + end_dt.minute
        event_blocks.setdefault(d, []).append((s, ex))

    today = datetime.now().date()
    now_minutes = datetime.now().hour * 60 + datetime.now().minute

    free_slots = []

    for day_offset in range(days):
        current_date = today + timedelta(days=day_offset)
        is_today     = (current_date == today)
        is_weekend   = current_date.weekday() >= 5  # Sat=5, Sun=6

        if is_weekend:
            # Weekends — full day between day_start and day_end (no work block)
            available_windows = [
                (day_start_min, day_end_min, "weekend"),
            ]
        else:
            # Morning window: wake time → work start
            morning_start = day_start_min
            morning_end   = work_start_min

            # Evening window A: work end → workout guard start
            eve_a_start = work_end_min
            eve_a_end   = workout_guard_start

            # Evening window B: after workout cooldown → sleep
            eve_b_start = workout_guard_end
            eve_b_end   = day_end_min

            available_windows = []

            if morning_end - morning_start >= min_minutes:
                available_windows.append((morning_start, morning_end, "morning"))
            if eve_a_end - eve_a_start >= min_minutes:
                available_windows.append((eve_a_start, eve_a_end, "evening"))
            if eve_b_end - eve_b_start >= min_minutes:
                available_windows.append((eve_b_start, eve_b_end, "evening"))

        existing = sorted(event_blocks.get(current_date, []))

        for window_start, window_end, window_label in available_windows:
            # On today, don't suggest slots that have already passed
            effective_start = window_start
            if is_today and now_minutes > window_start:
                effective_start = now_minutes + 5  # small buffer

            if window_end - effective_start < min_minutes:
                continue

            cursor = effective_start

            for ev_start, ev_end in existing:
                if ev_end <= effective_start or ev_start >= window_end:
                    continue  # event is outside this window

                gap_end = min(ev_start, window_end)
                if gap_end - cursor >= min_minutes:
                    slot_base = datetime.combine(current_date, datetime.min.time())
                    free_slots.append({
                        "start":            slot_base + timedelta(minutes=cursor),
                        "end":              slot_base + timedelta(minutes=gap_end),
                        "duration_minutes": gap_end - cursor,
                        "window":           window_label,
                        "date_str":         current_date.strftime("%a %Y-%m-%d"),
                    })
                cursor = max(cursor, ev_end)

            # Remaining gap after last event in this window
            if window_end - cursor >= min_minutes:
                slot_base = datetime.combine(current_date, datetime.min.time())
                free_slots.append({
                    "start":            slot_base + timedelta(minutes=cursor),
                    "end":              slot_base + timedelta(minutes=window_end),
                    "duration_minutes": window_end - cursor,
                    "window":           window_label,
                    "date_str":         current_date.strftime("%a %Y-%m-%d"),
                })

    return free_slots


# ─── 3. GEMINI SCHEDULING BRAIN ───────────────────────────────────────────────

def build_schedule(
    tasks: list[dict],
    free_slots: list[dict],
    profile: dict,
) -> dict:
    """
    Ask Gemini to assign schedulable tasks to free calendar slots.

    Returns:
    {
        "schedule": [
            {
                "task_title":       "exact title from task list",
                "slot_start":       "2026-02-28T09:00:00",
                "duration_minutes": 25,
                "reason":           "why this slot suits this task"
            },
            ...
        ],
        "skipped": [
            {
                "task_title": "...",
                "reason": "why it was not scheduled"
            },
            ...
        ]
    }
    """
    # ── Format tasks ──────────────────────────────────────────────────────────
    tasks_lines = []
    for i, task in enumerate(tasks, 1):
        title      = task.get("title", "")
        duration   = parse_duration(title) or DEFAULT_DURATION
        list_name  = task.get("listName", "unknown list")
        importance = task.get("importance", "normal")
        due_part   = ""
        if task.get("dueDateTime"):
            due_dt = task["dueDateTime"].get("dateTime", "")[:10]
            if due_dt:
                due_part = f" [due {due_dt}]"
        tasks_lines.append(f"{i}. [{list_name}] {title}{due_part} — {duration}min — priority:{importance}")

    tasks_text = "\n".join(tasks_lines) if tasks_lines else "(none)"

    # ── Format slots ──────────────────────────────────────────────────────────
    slots_lines = []
    for i, slot in enumerate(free_slots, 1):
        start_str = slot["start"].strftime("%a %Y-%m-%d %H:%M")
        end_str   = slot["end"].strftime("%H:%M")
        slots_lines.append(f"{i}. {start_str}–{end_str} ({slot['duration_minutes']}min, {slot['window']})")

    slots_text = "\n".join(slots_lines) if slots_lines else "(none)"

    # ── Profile context ───────────────────────────────────────────────────────
    scheduling_rules = "\n".join(
        f"  - {r}" for r in profile.get("schedule", {}).get("scheduling_rules", [])
    )
    life_priorities = ", ".join(profile.get("life_priorities", {}).keys())
    today_str = datetime.now().strftime("%A %Y-%m-%d %H:%M")

    prompt = f"""You are ESO — the personal AI operating system for Theodore. Your job is to schedule his incomplete tasks into his available calendar slots.

═══ TODAY ═══
{today_str}

═══ INCOMPLETE TASKS (with duration estimates) ═══
{tasks_text}

═══ FREE CALENDAR SLOTS ═══
{slots_text}

═══ SCHEDULING RULES ═══
{scheduling_rules}
Life priorities in order: {life_priorities}

═══ INSTRUCTIONS ═══
Assign as many tasks as reasonable to free slots. Follow these rules strictly:

1. A task MUST fit within a single slot — its duration_minutes must be ≤ the slot duration_minutes
2. Do NOT assign multiple tasks to the same time window if they would overlap
3. Never exceed {MAX_TASKS_PER_DAY} tasks per day — leave breathing room
4. Priority order: 📥 Today list first → 🔮 This Week → 🛠️ Building & Projects → others
5. Prefer evening slots for building/project/research tasks
6. Prefer morning slots for planning and review tasks
7. If a task does not fit in any available slot, skip it with a clear reason
8. Do not invent slots that were not listed above

Return ONLY valid JSON — no markdown, no code fences, no explanation:
{{
  "schedule": [
    {{
      "task_title":       "exact task title copied from the list above",
      "slot_start":       "YYYY-MM-DDTHH:MM:SS",
      "duration_minutes": <integer minutes>,
      "reason":           "one sentence: why this slot fits this task"
    }}
  ],
  "skipped": [
    {{
      "task_title": "exact task title",
      "reason":     "why no slot was assigned"
    }}
  ]
}}"""

    model = get_model(model_name=CAPABLE)
    gen_config = {
        "temperature":       0.1,
        "max_output_tokens": 8192,
    }

    response = model.generate_content(prompt, generation_config=gen_config)
    raw = response.text.strip()

    # Strip markdown fences if Gemini wraps in them despite instructions
    if raw.startswith("```"):
        raw = re.sub(r'^```[a-z]*\n?', '', raw)
        raw = re.sub(r'\n?```$', '', raw)
        raw = raw.strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"  ⚠ Gemini JSON truncated — attempting partial recovery")

        # Extract all fully-formed schedule objects even if the JSON was cut off
        schedule_entries = []
        for m in re.finditer(
            r'\{\s*"task_title"\s*:\s*"([^"]+)"\s*,\s*'
            r'"slot_start"\s*:\s*"([^"]+)"\s*,\s*'
            r'"duration_minutes"\s*:\s*(\d+)\s*,\s*'
            r'"reason"\s*:\s*"([^"]+)"\s*\}',
            raw,
        ):
            schedule_entries.append({
                "task_title":       m.group(1),
                "slot_start":       m.group(2),
                "duration_minutes": int(m.group(3)),
                "reason":           m.group(4),
            })

        if schedule_entries:
            print(f"  ✓ Recovered {len(schedule_entries)} assignment(s) from partial response")
            return {"schedule": schedule_entries, "skipped": []}

        print(f"  ✗ Could not recover any assignments. Raw (first 500 chars): {raw[:500]}")
        return {"schedule": [], "skipped": []}


# ─── 4. MAIN RUN ──────────────────────────────────────────────────────────────

def run(dry_run: bool = False):
    """
    Main scheduling loop:
      1. Load profile
      2. Fetch all incomplete tasks from MS To-Do
      3. Identify schedulable tasks (those with a duration estimate)
      4. Fetch calendar events for the next 7 days
      5. Find free slots respecting working hours and protected blocks
      6. Ask Gemini to assign tasks to slots
      7. Write calendar events (or print in dry-run mode)
      8. Print summary
    """
    print("\n" + "═" * 60)
    print("  ESO Schedule Agent")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    if dry_run:
        print("  MODE: Dry run — no calendar events will be written")
    print("═" * 60 + "\n")

    # ── 1. Profile ────────────────────────────────────────────────────────────
    print("📋 Loading profile...")
    profile = _load_profile()
    print("  ✓ Profile loaded\n")

    # ── 2. Tasks ──────────────────────────────────────────────────────────────
    print("✅ Fetching incomplete tasks from MS To-Do...")
    all_tasks = get_all_incomplete_tasks()
    print(f"  ✓ {len(all_tasks)} total incomplete task(s)\n")

    # ── 3. Filter to schedulable ──────────────────────────────────────────────
    schedulable = [t for t in all_tasks if parse_duration(t.get("title", "")) is not None]
    unschedulable_count = len(all_tasks) - len(schedulable)

    print(f"  ✓ {len(schedulable)} have a duration estimate — schedulable")
    if unschedulable_count:
        print(f"  ℹ  {unschedulable_count} have no '(Nmin)' in title — skipped")
        print(f"      Add e.g. '(30min)' to a task title to include it\n")
    else:
        print()

    if not schedulable:
        print("  Nothing to schedule. Add '(Nmin)' to task titles in MS To-Do.\n")
        return

    # Cap to avoid huge Gemini prompts
    if len(schedulable) > MAX_TASKS_TO_GEMINI:
        print(f"  ℹ  Capping to first {MAX_TASKS_TO_GEMINI} schedulable tasks (sorted by list priority)\n")
        schedulable = schedulable[:MAX_TASKS_TO_GEMINI]

    # ── 4. Calendar ───────────────────────────────────────────────────────────
    print(f"📅 Fetching calendar for next {SCHEDULE_DAYS} days...")
    events = get_upcoming_events(days=SCHEDULE_DAYS)
    print(f"  ✓ {len(events)} existing event(s)\n")

    # ── 5. Free slots ─────────────────────────────────────────────────────────
    print("🔍 Finding free slots...")
    free_slots = find_free_slots(events, profile, days=SCHEDULE_DAYS)
    total_free_min = sum(s["duration_minutes"] for s in free_slots)
    print(f"  ✓ {len(free_slots)} free slot(s) — {total_free_min // 60}h {total_free_min % 60}min total capacity\n")

    if not free_slots:
        print("  No free slots found in the next 7 days. Nothing to schedule.\n")
        return

    if len(free_slots) > MAX_SLOTS_TO_GEMINI:
        free_slots = free_slots[:MAX_SLOTS_TO_GEMINI]

    # ── 6. Gemini ─────────────────────────────────────────────────────────────
    print("🧠 Asking Gemini to assign tasks to slots...")
    result = build_schedule(schedulable, free_slots, profile)

    schedule = result.get("schedule", [])
    skipped  = result.get("skipped", [])
    print(f"  ✓ {len(schedule)} task(s) assigned, {len(skipped)} skipped\n")

    if not schedule:
        print("  Gemini returned no assignments.\n")
        if skipped:
            print("  Skipped tasks:")
            for s in skipped:
                print(f"    • {s.get('task_title', '')} — {s.get('reason', '')}")
        return

    # ── 7. Write / dry-run ────────────────────────────────────────────────────
    print("─" * 60)
    if dry_run:
        print("  📋 PROPOSED SCHEDULE (dry run — nothing written)")
    else:
        print("  📅 WRITING TO CALENDAR")
    print("─" * 60 + "\n")

    created_count = 0
    failed_count  = 0

    for assignment in schedule:
        task_title = assignment.get("task_title", "")
        slot_start = assignment.get("slot_start", "")
        duration   = assignment.get("duration_minutes", DEFAULT_DURATION)
        reason     = assignment.get("reason", "")

        try:
            start_dt = datetime.fromisoformat(slot_start)
            end_dt   = start_dt + timedelta(minutes=duration)
        except ValueError:
            print(f"  ✗ Invalid slot_start '{slot_start}' for '{task_title}' — skipping")
            failed_count += 1
            continue

        print(f"  ● {start_dt.strftime('%a %d %b')}  {start_dt.strftime('%H:%M')}–{end_dt.strftime('%H:%M')}  ({duration}min)")
        print(f"    {task_title}")
        print(f"    {reason}")

        if not dry_run:
            try:
                created = create_event(
                    title=task_title,
                    start=start_dt,
                    duration_minutes=duration,
                    body=f"Scheduled by ESO Schedule Agent.\n\n{reason}",
                    importance="normal",
                )
                print(f"    ✓ Calendar event created")
                created_count += 1
            except Exception as exc:
                print(f"    ✗ Failed to create event: {exc}")
                failed_count += 1

        print()

    # ── Skipped ───────────────────────────────────────────────────────────────
    if skipped:
        print("─" * 60)
        print(f"  ⏭  Tasks not scheduled ({len(skipped)}):\n")
        for s in skipped:
            print(f"  • {s.get('task_title', '')} — {s.get('reason', '')}")
        print()

    # ── Summary ───────────────────────────────────────────────────────────────
    print("─" * 60)
    if dry_run:
        print(f"  Dry run complete.")
        print(f"  {len(schedule)} event(s) proposed. Run without --dry-run to write them.\n")
    else:
        print(f"  ✓ Done. {created_count}/{len(schedule)} event(s) written to Outlook.")
        if failed_count:
            print(f"  ✗ {failed_count} failed — check errors above.")
        print()


# ─── ENTRY POINT ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv
    try:
        run(dry_run=dry_run)
    except KeyboardInterrupt:
        print("\n[Interrupted]")
        sys.exit(0)
    except Exception as e:
        print(f"\n✗ Schedule agent failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
