# Food Agent

Natural language food logging powered by Gemini + FatSecret.

You describe what you ate in plain English — single items, full meals, or multiple days at once. Gemini parses it, searches FatSecret, picks the best matches, and logs everything to your diary.

---

## Quick Start

```bash
# Log today's food (interactive)
python agents/food_agent/agent.py --quick

# Log a specific past date
python agents/food_agent/agent.py --quick --date 2026-02-20

# First-time setup (run once to get OAuth token)
python agents/food_agent/setup/auth.py
```

---

## How It Works

```
You type: "had oats and honey for breakfast, chicken salad for lunch"
         ↓
Gemini   → parses into structured items with meal + quantity
         ↓
FatSecret → searched for each item (8 results per item)
         ↓
Gemini   → picks best match + serving size (2 API calls total for all items)
         ↓
         → shows you a summary table
         ↓
You confirm → entries logged to FatSecret diary
```

The whole thing uses **2 Gemini calls per session** regardless of how many items you log — one call to pick foods, one to pick servings. Cost is negligible (~£0.00002 per day).

---

## Logging Food

### Basic usage (quick mode — recommended)

```
python agents/food_agent/agent.py --quick
```

Type what you ate at the prompt. Examples:

```
What did you eat? › oats with honey and a banana for breakfast, chicken salad for lunch, pasta bolognese for dinner

What did you eat? › had a protein shake and some crisps as a snack

What did you eat? › scrambled eggs on toast this morning
```

Gemini handles natural language — no need to be precise. It will show you a summary table before logging anything. You confirm with Y or skip with N.

### Logging a past date

```
python agents/food_agent/agent.py --quick --date 2026-02-20
```

Or just mention the date naturally at the prompt:

```
What did you eat? › yesterday I had oats for breakfast and chicken for dinner
What did you eat? › last Tuesday: eggs for breakfast, fish for lunch
What did you eat? › 3 days ago I had pasta bolognese for dinner
```

The agent detects the date reference, switches to that date, and logs there. **Multiple days in one input are supported** — it will process each day's items separately.

### Multi-day catch-up

You can log several days at once in a single prompt:

```
What did you eat? › Yesterday I had oats for breakfast, chicken for lunch, salmon for dinner.
                    Day before: eggs on toast for breakfast, tuna salad for lunch.
```

The agent groups items by day and logs each group in sequence, showing a separate summary table per day.

### Forcing a specific meal

```
python agents/food_agent/agent.py --quick --meal breakfast
```

All items will be tagged as Breakfast regardless of what you type.

---

## Viewing Your Diary

Type `d` at the prompt to see today's diary:

```
What did you eat? › d
```

Or run the FatSecret tool directly:

```bash
python agent_tools/food/fatsecret.py diary
python agent_tools/food/fatsecret.py diary 2026-02-20
```

---

## Removing Entries

Type `r` at the prompt:

```
What did you eat? › r
```

You'll be shown a numbered list of today's entries. Type numbers to remove specific items (e.g. `1,3`) or `A` to delete the entire day.

To remove entries from a different date, type the date when prompted.

---

## Undo Last Entry

Type `u` at the prompt to undo the last item you logged in the current session:

```
What did you eat? › u
```

---

## Command Reference

```bash
# Interactive quick mode (recommended)
python agents/food_agent/agent.py --quick

# Quick mode for a specific date
python agents/food_agent/agent.py --quick --date 2026-02-20

# Force all items to one meal
python agents/food_agent/agent.py --quick --meal breakfast

# Manual mode (no AI — enter foods one at a time)
python agents/food_agent/agent.py --no-ai

# Non-interactive mode (for Spheria / programmatic use)
python agents/food_agent/agent.py --input "oats and banana for breakfast"
```

Prompt commands:

| Command | Action |
|---------|--------|
| `q` | Quit |
| `d` | View today's diary |
| `u` | Undo last logged item |
| `r` | Remove entries |

---

## Maintenance Utilities

These live in `agent_tools/food/` — run from the ESO root:

```bash
# Check which days have entries (useful before bulk operations)
python agent_tools/food/diary_check.py

# Delete all entries in a date range
python agent_tools/food/clear_diary.py --from 2026-01-05 --to 2026-01-31 --yes
```

---

## Spheria Integration

The agent exposes a programmatic function for Spheria to call without going interactive:

```python
from agents.food_agent.agent import log_food_programmatic

result = log_food_programmatic(
    "had scrambled eggs and toast for breakfast, chicken salad for lunch",
    target_date=None   # infer from description, or pass a date object
)

# Returns:
# {
#   "logged":  3,
#   "failed":  0,
#   "skipped": 0,
#   "entries": [
#       {"name": "Scrambled Eggs", "meal": "Breakfast", "date": "2026-02-26", "calories": "182 cal"},
#       ...
#   ]
# }
```

Or via subprocess (for isolation):

```bash
python agents/food_agent/agent.py --input "oats and honey for breakfast" --quick
# Prints JSON result to stdout
```

---

## Re-authentication

FatSecret OAuth tokens don't expire under normal use, but if you ever get auth errors:

```bash
python agents/food_agent/setup/auth.py
```

This opens the FatSecret authorisation page in your browser. Paste the code when prompted. The new token is saved to `C:\Users\Studio\Desktop\Creds\fatsecret_token.json`.

---

## How Scheduling Could Work

The food agent is designed to be triggered in multiple ways:

**Manual (current)** — run `agent.py --quick` whenever you want to log. Takes 30 seconds.

**Windows Task Scheduler** — set a daily reminder at e.g. 9pm that opens a terminal and runs the agent. You type what you ate for the day and you're done.

**Spheria (future)** — Spheria prompts you at meal times: *"What did you have for lunch?"* You reply naturally, Spheria calls `log_food_programmatic()` and confirms what was logged.

**Scheduled prompt (future)** — an evening agent that sends a Windows notification asking you to log your food, with a quick-entry text field.

---

## Credentials

All credentials at `C:\Users\Studio\Desktop\Creds\` (override with `ESO_CREDS_DIR` env var):

| File | Purpose |
|------|---------|
| `fatsecret.txt` | Consumer key and secret |
| `fatsecret_token.json` | OAuth access token (created by setup/auth.py) |
| `gemini.json` | Gemini API key |
