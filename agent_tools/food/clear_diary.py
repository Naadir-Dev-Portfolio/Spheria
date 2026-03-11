"""
clear_diary.py — Delete all FatSecret diary entries for a date range.

Usage:
    python clear_diary.py                          # clears Jan 5 – Feb 25
    python clear_diary.py --from 2026-01-05 --to 2026-01-12
    python clear_diary.py --yes                    # skip per-day confirmation

Run from your ESO folder.
"""

import sys
import argparse
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from agent_tools.food.fatsecret import get_diary, delete_food_entry

# ── Args ──────────────────────────────────────────────────────────────────────

parser = argparse.ArgumentParser()
parser.add_argument("--from", dest="date_from", default="2026-01-05")
parser.add_argument("--to",   dest="date_to",   default="2026-02-25")
parser.add_argument("--yes",  action="store_true", help="Skip confirmation prompts")
args = parser.parse_args()

start = date.fromisoformat(args.date_from)
end   = date.fromisoformat(args.date_to)
total_days = (end - start).days + 1

print(f"Scanning {total_days} days from {start} to {end} for entries to delete...\n")

days_with_entries = []
current = start
while current <= end:
    entries = get_diary(current)
    if entries:
        days_with_entries.append((current, entries))
        print(f"  ⚠️  {current} — {len(entries)} entries")
    else:
        print(f"  ✅ {current} — empty")
    current += timedelta(days=1)

if not days_with_entries:
    print("\n🟢 Nothing to delete — all days are already empty.")
    sys.exit(0)

total_entries = sum(len(e) for _, e in days_with_entries)
print(f"\nFound {total_entries} entries across {len(days_with_entries)} days.")

if not args.yes:
    confirm = input("Delete all of these? [y/N] ").strip().lower()
    if confirm != "y":
        print("Aborted.")
        sys.exit(0)

print("\nDeleting...\n")
deleted = 0
for day, entries in days_with_entries:
    for entry in entries:
        entry_id = entry.get("food_entry_id")
        if isinstance(entry_id, dict):
            entry_id = entry_id.get("value", entry_id)
        name = entry.get("food_entry_name", "?")
        try:
            delete_food_entry(entry_id)
            print(f"  ✓ {day}  {name}")
            deleted += 1
        except Exception as e:
            print(f"  ✗ {day}  {name}  — ERROR: {e}")

print(f"\n{'='*50}")
print(f"Deleted {deleted}/{total_entries} entries.")
print("Safe to re-run the import.")
