"""
Quick check — scans FatSecret diary from Jan 5 to Feb 25
and reports any days that already have entries.

Run from your ESO folder:
    python diary_check.py
"""

import sys
from agent_tools.food.fatsecret import get_diary
from datetime import date, timedelta
import time

start = date(2026, 1, 5)
end   = date(2026, 2, 25)

days_with_entries = []
days_clean        = []
days_error        = []

current = start
total   = (end - start).days + 1
checked = 0

print(f"Checking {total} days from {start} to {end}...\n")

while current <= end:
    ds = current.strftime("%Y-%m-%d")
    try:
        entries = get_diary(current)          # pass date object
        count   = len(entries) if entries else 0
        if count > 0:
            days_with_entries.append((ds, count))
            print(f"  ⚠️  {ds} — {count} entries found")
        else:
            days_clean.append(ds)
            print(f"  ✅ {ds} — 0 found")
    except Exception as e:
        days_error.append((ds, str(e)))
        print(f"  ❌ {ds} — ERROR: {e}")

    checked += 1

    current += timedelta(days=1)
    time.sleep(1.6)   # respect FatSecret rate limit

print(f"\n{'='*50}")
print(f"✅ Clean days  : {len(days_clean)}")
print(f"⚠️  Has entries : {len(days_with_entries)}")
print(f"❌ Errors      : {len(days_error)}")

if days_with_entries:
    print("\nDays that need cleaning before import:")
    for ds, count in days_with_entries:
        print(f"  {ds}: {count} entries")
elif not days_error:
    print("\n🟢 All clear — FatSecret is clean from Jan 5 to Feb 25!")
    print("   Safe to run: python agents/food_agent/import_resolved.py --file food_history_resolved.json --yes")
