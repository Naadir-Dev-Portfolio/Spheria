"""
test_connection.py — Verify MS Graph connections (To-Do + Calendar)
====================================================================
Run this after completing AZURE_SETUP.md and running auth.py.
Tests To-Do read/write AND Calendar read/write in one go.

Run: python agents/intel_agent/setup/test_connection.py
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

# Make sure imports work from project root
ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.tasks.ms_todo import (
    get_lists,
    get_tasks,
    add_task,
    complete_task,
    delete_task,
    ensure_lists_exist,
    print_all_lists_and_tasks,
)
from agent_tools.calendar.outlook_calendar import get_upcoming_events, create_event


def run_tests():
    print("\n🔌 ESO Agent — MS Graph Connection Test")
    print("=" * 45)

    # ── Test 1: Read To-Do lists ────────────────────
    print("\n[1/6] Reading your To-Do lists...")
    try:
        lists = get_lists()
        print(f"  ✓ Found {len(lists)} lists")
        for lst in lists:
            print(f"    • {lst['displayName']}")
    except Exception as e:
        print(f"  ✗ FAILED: {e}")
        print("\n  Make sure you've run auth.py first.")
        sys.exit(1)

    # ── Test 2: Print all tasks ─────────────────────
    print("\n[2/6] Reading your current tasks...")
    try:
        print_all_lists_and_tasks()
    except Exception as e:
        print(f"  ✗ FAILED: {e}")
        sys.exit(1)

    # ── Test 3: Create ESO lists ────────────────────
    print("[3/6] Creating ESO lists (if they don't exist)...")
    try:
        list_ids = ensure_lists_exist()
        print(f"  ✓ All ESO lists ready:")
        for key, list_id in list_ids.items():
            print(f"    • {key}: {list_id[:8]}...")
    except Exception as e:
        print(f"  ✗ FAILED: {e}")
        sys.exit(1)

    # ── Test 4: Add and delete a test task ──────────
    print("\n[4/6] Adding a test task (will delete it immediately)...")
    try:
        test_list_id = list_ids.get("look_into") or lists[0]["id"]
        task = add_task(
            list_id=test_list_id,
            title="ESO Agent — connection test task (will be deleted)",
            body="This was added automatically by test_connection.py to verify the connection works.",
        )
        task_id = task["id"]
        print(f"  ✓ Task created: {task['title'][:50]}")

        deleted = delete_task(test_list_id, task_id)
        if deleted:
            print(f"  ✓ Task deleted cleanly")
        else:
            print(f"  ⚠  Task created but deletion returned unexpected status.")
            print(f"     Check your To-Do list and delete it manually.")

    except Exception as e:
        print(f"  ✗ FAILED: {e}")
        sys.exit(1)

    # ── Test 5: Read calendar events ────────────────
    print("\n[5/6] Reading calendar (next 7 days)...")
    try:
        events = get_upcoming_events(days=7)
        print(f"  ✓ Found {len(events)} event(s) in the next 7 days")
        for e in events[:5]:   # show at most 5 to keep output tidy
            cal = f" [{e['calendar']}]" if e.get("calendar") else ""
            print(f"    • {e['start']}  {e['title']}{cal}")
        if len(events) > 5:
            print(f"    … and {len(events) - 5} more")
    except Exception as e:
        print(f"  ✗ FAILED: {e}")
        sys.exit(1)

    # ── Test 6: Create a calendar test event ────────
    print("\n[6/6] Testing calendar write (Calendars.ReadWrite)...")
    test_title = "ESO Connection Test — safe to delete"
    now = datetime.now()
    test_start = (now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")
    try:
        created = create_event(
            title=test_title,
            start=test_start,
            duration_minutes=30,
            body="Created by test_connection.py to verify Calendars.ReadWrite scope. Safe to delete.",
            importance="low",
        )
        print(f"  ✓ Event created: '{created['title']}'")
        print(f"    Start    : {created['start']}")
        print(f"    End      : {created['end']}")
        print(f"    Web link : {created['web_link']}")
        print(f"\n  ⚠  Delete this test event from your calendar when done.")
    except Exception as e:
        print(f"  ✗ FAILED: {e}")
        print("    → If you see a permissions error, re-run auth.py to refresh the token.")
        print("      The Calendars.ReadWrite scope was added in the last session.")
        sys.exit(1)

    # ── All passed ──────────────────────────────────
    print("\n" + "=" * 45)
    print("✅ All 6 tests passed.")
    print("   MS To-Do: read/write ✓")
    print("   Calendar: read/write ✓")
    print("\nNext step: run the agent")
    print("  python agents/intel_agent/agent.py")
    print()


if __name__ == "__main__":
    run_tests()
