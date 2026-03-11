# agent_tools/food

Food logging tools for ESO. Handles all FatSecret API communication — OAuth 1.0a signing, food search, food lookup, diary read/write/delete.

---

## Files

| File | Purpose |
|------|---------|
| `fatsecret.py` | FatSecret API wrapper — the main tool |
| `diary_check.py` | Check which days have entries (useful before bulk operations) |
| `clear_diary.py` | Delete all diary entries in a date range |

---

## fatsecret.py

### Standalone commands

```bash
# Search the food database
python agent_tools/food/fatsecret.py search "scrambled eggs"
python agent_tools/food/fatsecret.py search "oats"

# View diary for today
python agent_tools/food/fatsecret.py diary

# View diary for a specific date
python agent_tools/food/fatsecret.py diary 2026-02-20
```

### Key functions (for agents/scripts to import)

```python
from tools.food.fatsecret import search_foods, get_food, log_food_entry, get_diary, delete_food_entry

# Search food database — returns list of food result dicts
results = search_foods("chicken breast", max_results=8)

# Get detailed info for a specific food ID
food = get_food("12345")

# Log an entry to the diary
log_food_entry(
    food_id="12345",
    serving_id="67890",
    number_of_units=1.0,
    meal="Breakfast",   # must be "Breakfast", "Lunch", "Dinner", or "Other"
    date=date.today(),
)

# Read diary for a date
entries = get_diary(date.today())

# Delete an entry
delete_food_entry(entry_id="abc123")
```

### Meal names — important

FatSecret's API accepts these strings for the `meal` parameter:

| Display (UI) | API value |
|---|---|
| Breakfast | `"Breakfast"` |
| Lunch | `"Lunch"` |
| Dinner | `"Dinner"` |
| Snack | `"Other"` ← NOT "Snack" |

The food agent shows "Snack" to the user but sends `"Other"` to the API. Sending `"Snack"` causes error 108.

---

## diary_check.py

Prints the entry count for every day in a date range. Useful before bulk imports to confirm you have a clean slate.

```bash
# Run from ESO root — checks current month by default
python agent_tools/food/diary_check.py

# Optional: edit the date range at the top of the file
```

---

## clear_diary.py

Deletes all diary entries between two dates. Used for bulk cleanup.

```bash
# Delete all entries from Jan 5 to Jan 31
python agent_tools/food/clear_diary.py --from 2026-01-05 --to 2026-01-31 --yes
```

Omit `--yes` for a dry-run preview (shows what would be deleted without deleting).

---

## How It Fits Into ESO

```
Food Log Agent (agents/food_agent/agent.py)
    → calls fatsecret.py to search and log

Health Dashboard (PyQt6)
    ← reads from FatSecret via FitnessSyncer
    ← FitnessSyncer → OneDrive → Access DB → health_data.csv
```

You log food through the agent → FatSecret stores it → FitnessSyncer syncs it → the dashboard shows it. The dashboard never talks to FatSecret directly.

---

## OAuth Notes

FatSecret uses OAuth 1.0a (not 2.0) for all diary operations. The token is set up once via `agents/food_agent/setup/auth.py` and saved to `Creds/fatsecret_token.json`. It doesn't expire under normal use.

If you get authentication errors, re-run the auth setup:

```bash
python agents/food_agent/setup/auth.py
```

---

## Rate Limiting

The tool includes an adaptive rate limiter — FatSecret timestamps are integer seconds, so two calls in the same second cause error 6 (duplicate timestamp). The limiter ensures at least 1.1 seconds between calls. It also auto-retries on error 6 (1.5s wait) and error 12 "too many actions" (3s wait).

---

## Credentials

| File | Purpose |
|------|---------|
| `Creds/fatsecret.txt` | Consumer key and secret (from FatSecret developer portal) |
| `Creds/fatsecret_token.json` | OAuth access token (created by auth.py) |
