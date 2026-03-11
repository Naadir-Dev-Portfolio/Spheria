"""
agent.py — ESO Food Log Agent
==============================
Natural language food logging powered by Gemini + FatSecret API.

You describe what you ate in plain English.
Gemini parses it into structured food items.
The agent searches FatSecret, you confirm or pick the best match.
Entries are logged to your FatSecret diary.

Run (today):
    python agents/food_agent/agent.py

Run (backfill a specific date):
    python agents/food_agent/agent.py --date 2026-01-15

Run (full interactive session):
    python agents/food_agent/agent.py --date 2026-01-15 --meal breakfast

Flags:
    --date YYYY-MM-DD    Log for a past date (backfill mode)
    --meal <name>        Force all items to a specific meal (breakfast/lunch/dinner/snack)
    --no-ai              Skip Gemini parsing — enter foods one at a time manually
"""

import os
import sys
import json
from pathlib import Path
from datetime import date, datetime, timedelta

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.food.fatsecret import (
    search_foods, get_food, log_food_entry, get_diary, delete_food_entry,
    MEAL_NAMES, meal_index,
)

# Display names for UI (API sends "Other" for meal 3, but we show "Snack" to the user)
_DISPLAY_MEAL = {0: "Breakfast", 1: "Lunch", 2: "Dinner", 3: "Snack"}

# ── Gemini setup ──────────────────────────────────────────────────────────────

from agent_tools.shared.eso_config import get_creds_dir
from agent_tools.shared.eso_models import FLASH
_CREDS_DIR   = get_creds_dir()
_GEMINI_PATH = _CREDS_DIR / "gemini.json"


def _load_gemini_key() -> str:
    with open(_GEMINI_PATH, encoding="utf-8") as f:
        return json.load(f).get("api_key", "")


def _parse_meal_with_gemini(user_text: str, forced_meal: str | None = None) -> list[dict]:
    """
    Use Gemini to parse a free-text food description into structured items.

    Returns list of:
        {"food": "scrambled eggs", "quantity": "2 eggs", "meal": "breakfast"}

    If Gemini is unavailable or fails, falls back to treating the whole text
    as a single food item.
    """
    try:
        import google.generativeai as genai
        api_key = _load_gemini_key()
        genai.configure(api_key=api_key)
    except Exception as e:
        print(f"  [WARN] Gemini not available: {e}")
        return [{"food": user_text, "quantity": "1 serving", "meal": forced_meal or "snack"}]

    meal_hint = f" The meal is {forced_meal}." if forced_meal else ""

    prompt = f"""You are a food diary assistant. Parse the following description of what someone ate into a JSON array.{meal_hint}

Rules:
- Return ONLY valid JSON — no markdown, no explanation, just the array.
- Each item must have: "food" (food name), "quantity" (best estimate), "meal" (breakfast/lunch/dinner/snack)
- If a meal isn't mentioned, infer from context or use "snack".
- Split combined descriptions into individual food items (e.g. "eggs and toast" → two items).
- Keep food names simple and searchable (e.g. "scrambled eggs" not "fluffy scrambled eggs cooked in butter").
- For quantity, use natural language like "2 eggs", "1 slice", "200ml", "1 cup", "handful".
- If quantity is truly unknown, use "1 serving".

Input: "{user_text}"

Return JSON array only:"""

    try:
        import time as _time
        model = genai.GenerativeModel(FLASH)
        # Retry up to 3 times for transient rate-limit errors (429) only
        last_exc = None
        for attempt in range(3):
            try:
                response = model.generate_content(prompt)
                break
            except Exception as e:
                last_exc = e
                err_str = str(e)
                # Don't retry on hard failures (quota exhausted, model not found, etc.)
                if any(x in err_str for x in ("per_day", "PerDay", "limit: 0", "404", "no longer available", "not found")):
                    raise
                wait = 5 * (attempt + 1)
                print(f"  [WARN] Gemini rate limit, retrying in {wait}s...")
                _time.sleep(wait)
        else:
            raise last_exc
        text = response.text.strip()

        # Strip markdown fences if Gemini adds them
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        text = text.strip()

        items = json.loads(text)
        if not isinstance(items, list):
            raise ValueError("Expected a list")

        # Normalise and apply forced meal if set
        result = []
        for item in items:
            result.append({
                "food":     str(item.get("food", "")).strip(),
                "quantity": str(item.get("quantity", "1 serving")).strip(),
                "meal":     forced_meal or str(item.get("meal", "snack")).strip().lower(),
            })
        return result

    except Exception as e:
        print(f"  [WARN] Gemini parsing failed ({e}) — treating as single item")
        return [{"food": user_text, "quantity": "1 serving", "meal": forced_meal or "snack"}]


# ══════════════════════════════════════════════════════════════════════════════
#  MULTI-DAY PARSING
# ══════════════════════════════════════════════════════════════════════════════

def _parse_multiday_with_gemini(user_text: str, today: date) -> list[dict]:
    """
    Parse a food description that may span multiple days into per-day groups.

    Always returns a list of {"date": date, "items": [...]} dicts.
    Single-day input returns a single-element list.

    Example input:  "Yesterday I had oats for breakfast, chicken for lunch.
                     Day before: eggs for breakfast, fish and chips for dinner."
    Example output: [
        {"date": date(2026,2,25), "items": [{"food": "oats", ...}, ...]},
        {"date": date(2026,2,24), "items": [{"food": "eggs", ...}, ...]},
    ]
    """
    yesterday   = (today - timedelta(days=1)).isoformat()
    day_before  = (today - timedelta(days=2)).isoformat()

    prompt = f"""Today is {today.isoformat()} ({today.strftime('%A')}).

Parse the following food description into per-day groups. The person may be logging food from multiple different days at once.

Input: "{user_text}"

Return ONLY valid JSON in this exact format — no markdown, no explanation:
[
  {{
    "date": "YYYY-MM-DD",
    "items": [
      {{"food": "food name", "quantity": "amount", "meal": "Breakfast|Lunch|Dinner|Snack"}}
    ]
  }}
]

Rules:
- Resolve relative dates: "yesterday" = {yesterday}, "day before yesterday" = {day_before}, "X days ago" = subtract X days from today.
- Named days (e.g. "Monday", "last Tuesday") = the most recent occurrence before today.
- If no date is mentioned, assume today ({today.isoformat()}).
- If all food is for one day, return a single-element array.
- Keep food names simple and searchable (e.g. "scrambled eggs" not "fluffy scrambled eggs with butter").
- Infer meal from context: morning/breakfast, midday/lunch, evening/dinner, other = Snack.
- Split compound descriptions into individual items ("eggs and toast" → two items).
- Return ONLY the JSON array."""

    try:
        reply = _gemini_call(prompt).strip()
        if reply.startswith("```"):
            reply = reply.split("```")[1]
            if reply.startswith("json"):
                reply = reply[4:]
        reply = reply.strip()

        groups = json.loads(reply)
        if not isinstance(groups, list) or not groups:
            raise ValueError("Empty response")

        result = []
        for g in groups:
            try:
                d = datetime.strptime(g["date"][:10], "%Y-%m-%d").date()
            except Exception:
                d = today
            items = []
            for item in g.get("items", []):
                items.append({
                    "food":     str(item.get("food", "")).strip(),
                    "quantity": str(item.get("quantity", "1 serving")).strip(),
                    "meal":     str(item.get("meal", "Snack")).strip(),
                })
            if items:
                result.append({"date": d, "items": items})

        return result if result else [{"date": today, "items": [{"food": user_text, "quantity": "1 serving", "meal": "Snack"}]}]

    except Exception as e:
        print(f"  {_dim(f'Multi-day parse fallback: {e}')}")
        # Fallback: treat as single item for today
        return [{"date": today, "items": [{"food": user_text, "quantity": "1 serving", "meal": "Snack"}]}]


# ══════════════════════════════════════════════════════════════════════════════
#  GEMINI AUTO-SELECTION HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _gemini_call(prompt: str) -> str:
    """Make a single Gemini call. Reuses same model/key setup."""
    import google.generativeai as genai
    import time as _time
    api_key = _load_gemini_key()
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(FLASH)
    for attempt in range(3):
        try:
            return model.generate_content(prompt).text.strip()
        except Exception as e:
            err = str(e)
            if any(x in err for x in ("per_day", "PerDay", "limit: 0", "404", "no longer available", "not found")):
                raise
            _time.sleep(5 * (attempt + 1))
    raise RuntimeError("Gemini failed after retries")


def _batch_auto_pick(items: list[dict]) -> list[dict | None]:
    """
    Auto-pick food + serving for ALL items in just 2 Gemini calls.

    Phase 1: Search FatSecret for every item, then ONE Gemini call picks
             the best food result for each item simultaneously.
    Phase 2: Load servings for every picked food, then ONE Gemini call picks
             the best serving + units for each item simultaneously.

    Returns a list (same length as items) of picked dicts or None if failed.
    """
    # ── Phase 1: Search all items ─────────────────────────────────────────────
    print(f"  {_dim('Searching FatSecret...')}")
    searches = []
    for item in items:
        try:
            results = search_foods(item["food"], max_results=8, page=0)
        except Exception:
            results = []
        searches.append(results)

    # Build one big prompt for food selection
    blocks = []
    for i, (item, results) in enumerate(zip(items, searches)):
        if not results:
            blocks.append(f"Item {i+1}: \"{item['food']}\" ({item['quantity']})\n  NO RESULTS — reply 0")
            continue
        opts = "\n".join(
            f"  {j+1}. {r['food_name']}"
            + (f" ({r['brand']})" if r["brand"] else "")
            + (f" — {r['calories_snippet']}" if r["calories_snippet"] else "")
            for j, r in enumerate(results)
        )
        blocks.append(f"Item {i+1}: \"{item['food']}\" ({item['quantity']})\n{opts}")

    food_prompt = f"""You are a food diary assistant. For each item below, pick the best matching food from its search results.

{chr(10).join(blocks)}

Rules:
- Prefer generic/homemade entries unless a brand was specifically mentioned.
- Match cooking method precisely (fried ≠ scrambled, boiled ≠ poached).
- If no result matches well, pick the closest one anyway.
- Reply with ONLY a comma-separated list of result numbers, one per item.
- Example for 3 items: 2,1,3
- If an item has NO RESULTS reply 0 for that position."""

    print(f"  {_dim('Selecting best matches...')}")
    food_indices = [0] * len(items)
    try:
        reply = _gemini_call(food_prompt).strip()
        # Strip any markdown or extra text — just grab first line of digits/commas
        first_line = reply.splitlines()[0]
        parts = [p.strip() for p in first_line.split(",")]
        for i, p in enumerate(parts):
            if i >= len(items):
                break
            try:
                idx = int(p) - 1
                if 0 <= idx < len(searches[i]):
                    food_indices[i] = idx
            except ValueError:
                pass
    except Exception as e:
        print(f"  {_dim(f'Food selection fallback: {e}')}")

    # ── Phase 2: Load servings for all picked foods ───────────────────────────
    print(f"  {_dim('Loading serving sizes...')}")
    food_details = []
    for i, item in enumerate(items):
        results = searches[i]
        if not results:
            food_details.append(None)
            continue
        selected = results[food_indices[i]]
        try:
            detail = get_food(selected["food_id"])
            food_details.append((selected, detail))
        except Exception:
            food_details.append(None)

    # Build one big prompt for serving selection
    srv_blocks = []
    for i, (item, fd) in enumerate(zip(items, food_details)):
        if fd is None:
            srv_blocks.append(f"Item {i+1}: \"{item['food']}\" ({item['quantity']})\n  NO FOOD — reply 1,1.0")
            continue
        selected, detail = fd
        servings = detail["servings"]
        opts = "\n".join(
            f"  {j+1}. {s['description']}"
            + (f" ({s['amount']}{s['unit']})" if s["amount"] else "")
            + f" — {s['calories']} cal"
            for j, s in enumerate(servings)
        )
        srv_blocks.append(f"Item {i+1}: \"{item['food']}\" ({item['quantity']})\n  Food: {detail['food_name']}\n{opts}")

    srv_prompt = f"""You are a food diary assistant. For each item below, pick the best serving size and estimate units.

{chr(10).join(srv_blocks)}

Rules:
- Pick the serving that best matches how the food is described.
- Estimate units from the quantity hint (e.g. "2 eggs" with a "1 egg" serving → units=2.0).
- Reply with ONLY a comma-separated list of "serving,units" pairs, one per item.
- Example for 3 items: 1,2.0|3,1.5|2,1.0
- Use pipe | to separate items, comma to separate serving number from units."""

    print(f"  {_dim('Selecting serving sizes...')}")
    srv_selections = [(0, 1.0)] * len(items)
    try:
        reply = _gemini_call(srv_prompt).strip()
        first_line = reply.splitlines()[0]
        pairs = [p.strip() for p in first_line.split("|")]
        for i, pair in enumerate(pairs):
            if i >= len(items):
                break
            try:
                srv_s, units_s = pair.split(",")
                srv_idx = int(srv_s.strip()) - 1
                units   = float(units_s.strip())
                if food_details[i] and 0 <= srv_idx < len(food_details[i][1]["servings"]):
                    srv_selections[i] = (srv_idx, units)
            except Exception:
                pass
    except Exception as e:
        print(f"  {_dim(f'Serving selection fallback: {e}')}")

    # ── Assemble results ──────────────────────────────────────────────────────
    picks = []
    for i, (item, fd) in enumerate(zip(items, food_details)):
        if fd is None:
            picks.append(None)
            continue
        selected, detail = fd
        srv_idx, units = srv_selections[i]
        serving = detail["servings"][srv_idx]
        try:
            cal_str = f"{round(float(serving['calories']) * units)} cal"
        except Exception:
            cal_str = "? cal"
        picks.append({
            "food_id":             selected["food_id"],
            "food_name":           detail["food_name"],
            "serving_id":          serving["serving_id"],
            "serving_description": serving["description"],
            "number_of_units":     units,
            "calories":            cal_str,
        })
    return picks


# ══════════════════════════════════════════════════════════════════════════════
#  ANSI colours
# ══════════════════════════════════════════════════════════════════════════════

def _c(code, text):  return f"\033[{code}m{text}\033[0m"
def _bold(t):        return _c("1",  t)
def _dim(t):         return _c("2",  t)
def _green(t):       return _c("32", t)
def _yellow(t):      return _c("33", t)
def _cyan(t):        return _c("36", t)
def _red(t):         return _c("31", t)


# ══════════════════════════════════════════════════════════════════════════════
#  INTERACTIVE FOOD MATCHING
# ══════════════════════════════════════════════════════════════════════════════

def _pick_food(food_name: str, quantity_hint: str, quick: bool = False) -> dict | None:
    """
    Search FatSecret for food_name, present results, and let user pick.
    In quick mode, Gemini auto-selects the best match and serving — user just confirms.
    Returns selected {food_id, food_name, serving_id, serving_description,
                       number_of_units, calories} or None if skipped.
    """
    query = food_name
    page  = 0

    while True:
        print(f"\n  {_cyan('🔍')} Searching '{query}'...")
        results = search_foods(query, max_results=5, page=page)

        if not results:
            print(f"  {_dim('No results.')}")
            alt = input(f"  Try different search term (or Enter to skip): ").strip()
            if not alt:
                return None
            query = alt
            page  = 0
            continue

        # ── QUICK MODE: Gemini picks the best match ───────────────────────────
        if quick:
            print(f"  {_dim('🤖 Auto-selecting...')}")
            try:
                food_idx = _gemini_pick_food(food_name, quantity_hint, results)
            except Exception:
                food_idx = 0
            selected_food = results[food_idx]

            try:
                food_detail = get_food(selected_food["food_id"])
            except Exception as e:
                print(f"  {_red(f'Could not load servings: {e}')}")
                return None

            servings = food_detail["servings"]
            if not servings:
                return None

            try:
                srv_idx, units = _gemini_pick_serving(food_name, quantity_hint, servings)
            except Exception:
                srv_idx, units = 0, 1.0

            serving = servings[srv_idx]
            try:
                cal_str = f"{round(float(serving['calories']) * units)} cal"
            except Exception:
                cal_str = "? cal"

            # Return silently — batch confirmation happens in run_session
            return {
                "food_id":             selected_food["food_id"],
                "food_name":           food_detail["food_name"],
                "serving_id":          serving["serving_id"],
                "serving_description": serving["description"],
                "number_of_units":     units,
                "calories":            cal_str,
            }

        # ── MANUAL MODE: user picks ───────────────────────────────────────────
        print()
        for i, r in enumerate(results, 1):
            brand = f"  {_dim('(' + r['brand'] + ')')}" if r["brand"] else ""
            cal   = f"  {_yellow(r['calories_snippet'])}" if r["calories_snippet"] else ""
            print(f"    {_bold(f'[{i}]')} {r['food_name']}{brand}{cal}")

        print(f"    {_dim('[M] More results   [S] Skip   [T] New search term')}")
        choice = input(f"\n  Pick [1-{len(results)}]: ").strip().upper()

        if choice == "S":
            return None
        if choice == "M":
            page += 1
            continue
        if choice == "T":
            query = input("  Search term: ").strip()
            page  = 0
            continue

        try:
            idx = int(choice) - 1
            if not (0 <= idx < len(results)):
                raise ValueError
        except ValueError:
            print(f"  {_red('Invalid choice, try again.')}")
            continue

        selected_food = results[idx]

        # ── Get full servings for selected food ───────────────────────────────
        print(f"\n  {_cyan('📋')} Getting serving sizes...")
        try:
            food_detail = get_food(selected_food["food_id"])
        except Exception as e:
            print(f"  {_red(f'Could not load servings: {e}')}")
            continue

        servings = food_detail["servings"]
        if not servings:
            print(f"  {_red('No servings found for this food.')}")
            continue

        print(f"\n  {_bold(food_detail['food_name'])} — choose a serving:\n")
        for i, s in enumerate(servings, 1):
            amount = f" ({s['amount']}{s['unit']})" if s["amount"] else ""
            print(f"    {_bold(f'[{i}]')} {s['description']}{_dim(amount)}"
                  f"  —  {_yellow(s['calories'] + ' cal')}"
                  f"  P:{s['protein']}g  F:{s['fat']}g  C:{s['carbs']}g")

        print(f"    {_dim('[B] Back to search')}")
        srv_choice = input(f"\n  Pick serving [1-{len(servings)}]: ").strip().upper()

        if srv_choice == "B":
            continue

        try:
            srv_idx = int(srv_choice) - 1
            if not (0 <= srv_idx < len(servings)):
                raise ValueError
        except ValueError:
            print(f"  {_red('Invalid, try again.')}")
            continue

        serving = servings[srv_idx]

        # ── Number of units ───────────────────────────────────────────────────
        print(f"\n  Quantity hint from your description: {_dim(quantity_hint)}")
        units_input = input(f"  How many × '{serving['description']}'? [1.0]: ").strip()
        try:
            units = float(units_input) if units_input else 1.0
        except ValueError:
            units = 1.0

        try:
            cal_per = float(serving["calories"])
            total_cal = round(cal_per * units)
            cal_str = f"{total_cal} cal"
        except Exception:
            cal_str = "? cal"

        return {
            "food_id":            selected_food["food_id"],
            "food_name":          food_detail["food_name"],
            "serving_id":         serving["serving_id"],
            "serving_description": serving["description"],
            "number_of_units":    units,
            "calories":           cal_str,
        }


# ══════════════════════════════════════════════════════════════════════════════
#  NATURAL LANGUAGE DATE PARSING
# ══════════════════════════════════════════════════════════════════════════════

def _parse_date_from_text(text: str, today: date) -> date | None:
    """
    Use Gemini to extract a date reference from natural language.
    Returns a date object, or None if no date reference found.

    Examples:
        "yesterday I had oats"        → yesterday's date
        "on the 24th"                 → 24th of current/most recent month
        "last Tuesday"                → most recent Tuesday
        "3 days ago"                  → today - 3
        "this morning" / "today"      → today (returns None so caller keeps current date)
    """
    prompt = f"""Today's date is {today.isoformat()} ({today.strftime('%A')}).

Does this text contain a reference to a DIFFERENT date (not today)?
Text: "{text}"

If yes, reply with ONLY the date in YYYY-MM-DD format.
If the text refers to today, or contains no date reference, reply with ONLY the word "today".

Examples:
- "yesterday I had eggs" → {(today.replace(day=today.day-1) if today.day > 1 else today).isoformat()}  (yesterday)
- "had this on the 20th" → {today.strftime('%Y-%m')}-20
- "last Tuesday"         → most recent Tuesday before today
- "3 days ago"           → {today.isoformat()} minus 3 days
- "this morning"         → today"""

    try:
        reply = _gemini_call(prompt).strip()
        if reply.lower() == "today" or not reply:
            return None
        return datetime.strptime(reply[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def _detect_remove_intent(text: str) -> bool:
    """Return True if the user's input looks like a removal/delete request.
    Only checked on short inputs — long descriptions are never remove commands.
    Note: 'clear' deliberately excluded — too common in food names ('clear honey',
    'clear broth', etc.) and nobody uses it to mean delete.
    """
    if len(text) > 60:
        return False
    lower = text.lower()
    return any(w in lower for w in ("remove", "delete", "undo", "cancel"))


def _handle_removal(log_date: date):
    """
    Interactive entry removal. Shows diary, lets user pick entries to delete.
    """
    print(f"\n  {_bold('Remove entries')}")

    # Ask which date if not obvious
    date_input = input(f"  Remove from which date? [{log_date}]: ").strip()
    if date_input:
        try:
            target_date = datetime.strptime(date_input, "%Y-%m-%d").date()
        except ValueError:
            # Try natural language
            parsed = _parse_date_from_text(date_input, date.today())
            target_date = parsed if parsed else log_date
    else:
        target_date = log_date

    try:
        entries = get_diary(target_date)
    except Exception as e:
        print(f"  {_red(f'Could not load diary: {e}')}")
        return

    if not entries:
        print(f"  {_dim('No entries on ' + target_date.isoformat())}")
        return

    print(f"\n  {_cyan(target_date.strftime('%A %d %B %Y'))} — select entries to remove:\n")

    # Group by meal for display, track index → entry
    indexed = []
    by_meal: dict[str, list] = {}
    for e in entries:
        meal_raw = e.get("meal", "Snack")
        if isinstance(meal_raw, str) and meal_raw.isdigit():
            mname = MEAL_NAMES.get(int(meal_raw), "Snack")
        elif isinstance(meal_raw, int):
            mname = MEAL_NAMES.get(meal_raw, "Snack")
        else:
            mname = str(meal_raw).title() if meal_raw else "Snack"
        by_meal.setdefault(mname, []).append(e)

    idx = 1
    for mname in ["Breakfast", "Lunch", "Dinner", "Snack"]:
        if mname not in by_meal:
            continue
        print(f"  {_cyan(mname)}:")
        for e in by_meal[mname]:
            entry_id = e.get("food_entry_id", "?")
            if isinstance(entry_id, dict):
                entry_id = entry_id.get("value", "?")
            name  = e.get("food_entry_name", "?")
            units = e.get("number_of_units", "?")
            cals  = e.get("calories", "?")
            print(f"    {_bold(f'[{idx}]')} {name}  ×{units}  {_dim(cals + ' cal')}")
            indexed.append({"idx": idx, "entry_id": entry_id, "name": name})
            idx += 1

    print(f"\n  {_dim('Enter numbers to remove (e.g. 1,3), A to delete all, or Enter to cancel:')}")
    selection = input("  › ").strip()
    if not selection:
        print(f"  {_yellow('Cancelled.')}")
        return

    if selection.upper() == "A":
        to_remove = indexed
    else:
        to_remove = []
        for part in selection.split(","):
            try:
                n = int(part.strip())
                match = next((e for e in indexed if e["idx"] == n), None)
                if match:
                    to_remove.append(match)
            except ValueError:
                pass

    if not to_remove:
        print(f"  {_yellow('No valid entries selected.')}")
        return

    print(f"\n  About to remove:")
    for e in to_remove:
        print(f"    • {e['name']}  (ID: {e['entry_id']})")
    confirm = input(f"\n  Confirm removal? [Y/n]: ").strip().lower()
    if confirm in ("n", "no"):
        print(f"  {_yellow('Cancelled.')}")
        return

    import time as _time
    for e in to_remove:
        try:
            delete_food_entry(e["entry_id"])
            print(f"  {_green('✓ Removed:')} {e['name']}")
        except Exception as exc:
            ename = e["name"]
            print(f"  {_red(f'Failed to remove {ename}: {exc}')}")
        _time.sleep(1.1)  # avoid FatSecret timestamp collision on rapid deletions


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN SESSION
# ══════════════════════════════════════════════════════════════════════════════

def run_session(log_date: date, forced_meal: str | None = None, use_ai: bool = True, quick: bool = False):
    """Run an interactive food logging session for the given date."""

    print("\n" + "═" * 55)
    print(f"  {_bold('ESO Food Logger')}")
    print(f"  Date  : {_cyan(log_date.strftime('%A %d %B %Y'))}")
    if forced_meal:
        print(f"  Meal  : {_cyan(forced_meal.title())}")
    print(f"  AI    : {'Gemini quick mode' if quick else 'Gemini parsing on' if use_ai else 'Manual mode'}")
    print("═" * 55)

    # Show today's diary so far
    try:
        existing = get_diary(log_date)
        if existing:
            print(f"\n  {_dim('Diary so far this day:')}")
            for e in existing:
                mname = _DISPLAY_MEAL.get(int(e.get("meal", 3)), "?")
                print(f"    {_dim('•')} [{mname}] {e.get('food_entry_name', '?')} × {e.get('number_of_units', '?')}")
    except Exception:
        pass

    logged_this_session = []

    print(f"\n  {_dim('Type what you ate (or q to quit, d to view diary, u to undo, r to remove)')}")
    print(f"  {_dim('You can mention a date naturally: \"yesterday I had...\", \"on the 24th...\"')}")

    while True:
        print()
        try:
            user_input = input(f"  {_bold('What did you eat?')} › ").strip()
        except (KeyboardInterrupt, EOFError):
            break

        if not user_input:
            continue
        if user_input.lower() in ("q", "quit", "exit"):
            break
        if user_input.lower() in ("d", "diary"):
            _print_diary(log_date)
            continue
        if user_input.lower() in ("u", "undo"):
            _undo_last(logged_this_session)
            continue
        if user_input.lower() in ("r", "remove", "delete") or _detect_remove_intent(user_input):
            _handle_removal(log_date)
            continue

        # ── QUICK MODE: multi-day aware auto-logging ──────────────────────────
        if quick and use_ai:
            print(f"\n  {_dim('🧠 Parsing...')}")
            day_groups = _parse_multiday_with_gemini(user_input, date.today())
            _logged_before = len(logged_this_session)

            for group in day_groups:
                group_date = group["date"]
                items      = group["items"]

                # Apply forced meal override if set
                if forced_meal:
                    for it in items:
                        it["meal"] = forced_meal

                # Banner when logging to a different day
                if group_date != date.today():
                    print(f"\n  {_cyan('📅')} Logging to: {_bold(group_date.strftime('%A %d %B %Y'))}")

                print(f"\n  Found {len(items)} item(s) for {group_date.strftime('%d %b')}:")
                for it in items:
                    print(f"    {_dim('•')} {it['food']}  {_dim(it['quantity'])}  [{it['meal']}]")

                print(f"\n  {_dim('🤖 Auto-selecting all items...')}")
                picks = _batch_auto_pick(items)
                batch = []
                for item, picked in zip(items, picks):
                    if picked is None:
                        no_match_name = item["food"]
                        print(f"  {_yellow(f'No match for {no_match_name}, skipping')}")
                        continue
                    meal_idx = meal_index(item["meal"])
                    batch.append({"item": item, "picked": picked, "meal_idx": meal_idx, "date": group_date})

                if not batch:
                    print(f"  {_red('Nothing matched.')}")
                    continue

                # Show summary table
                date_label = group_date.strftime('%a %d %b')
                print(f"\n  {_bold(date_label + ' ─' * 20)}")
                print(f"  {'#':<3}  {'Food':<28}  {'Serving':<16}  {'Cal':>6}  Meal")
                print(f"  {'─'*3}  {'─'*28}  {'─'*16}  {'─'*6}  {'─'*9}")
                total_cal = 0
                for i, b in enumerate(batch, 1):
                    p    = b["picked"]
                    name    = p["food_name"][:28]
                    serving = f"{p['serving_description'][:12]} ×{p['number_of_units']}"
                    cal     = p["calories"]
                    meal    = _DISPLAY_MEAL[b["meal_idx"]]
                    print(f"  {i:<3}  {name:<28}  {serving:<16}  {cal:>6}  {meal}")
                    try:
                        total_cal += round(float(cal.replace(" cal", "")))
                    except Exception:
                        pass
                print(f"  {'─' * 60}")
                print(f"  {'Total calories:':<52} ~{total_cal} cal")
                print(f"  {_bold('─' * 60)}\n")

                confirm = input(f"  Log all {len(batch)} items to {date_label}? [Y/n]: ").strip().lower()
                if confirm in ("n", "no"):
                    print(f"  {_yellow('Nothing logged.')}")
                    continue

                for b in batch:
                    p = b["picked"]
                    try:
                        entry = log_food_entry(
                            food_id         = p["food_id"],
                            serving_id      = p["serving_id"],
                            number_of_units = p["number_of_units"],
                            meal            = b["meal_idx"],
                            entry_date      = b["date"],
                            food_entry_name = p["food_name"],
                        )
                        raw_id   = entry.get("food_entry_id", "?")
                        entry_id = raw_id.get("value", raw_id) if isinstance(raw_id, dict) else raw_id
                        print(f"  {_green('✓')} {p['food_name']}  (ID: {entry_id})")
                        logged_this_session.append({
                            "food_entry_id": entry_id,
                            "food_name":     p["food_name"],
                        })
                    except Exception as e:
                        fname = p["food_name"]
                        print(f"  {_red(f'Failed to log {fname}: {e}')}")

            # In quick mode, exit as soon as something was successfully logged.
            # If nothing was logged (parse failed, no match, user cancelled),
            # loop back and ask again.
            if len(logged_this_session) > _logged_before:
                break
            continue

        # ── Check for natural language date reference (manual / non-quick mode) ─
        if use_ai:
            parsed_date = _parse_date_from_text(user_input, date.today())
            if parsed_date and parsed_date != log_date:
                print(f"\n  {_cyan('📅')} Date detected: {_bold(parsed_date.strftime('%A %d %B %Y'))}")
                confirm_date = input(f"  Log to this date? [Y/n]: ").strip().lower()
                if confirm_date not in ("n", "no"):
                    log_date = parsed_date
                    print(f"  {_dim('Switched to ' + log_date.isoformat())}")

        # ── Parse with Gemini (manual mode) ──────────────────────────────────
        if use_ai:
            print(f"\n  {_dim('🧠 Parsing...')}")
            items = _parse_meal_with_gemini(user_input, forced_meal)
        else:
            if forced_meal:
                meal_name = forced_meal
            else:
                meal_name = input("  Meal (breakfast/lunch/dinner/snack): ").strip().lower() or "snack"
            items = [{"food": user_input, "quantity": "1 serving", "meal": meal_name}]

        if not items:
            print(f"  {_red('Could not parse — try again.')}")
            continue

        print(f"\n  Found {len(items)} item(s):")
        for it in items:
            print(f"    {_dim('•')} {it['food']}  {_dim(it['quantity'])}  [{it['meal']}]")

        # ── MANUAL MODE: user confirms each item individually ─────────────────
        for item in items:
            print(f"\n  {_bold('─' * 45)}")
            print(f"  Item: {_cyan(item['food'])}  |  {_dim(item['quantity'])}  |  {item['meal'].title()}")

            picked = _pick_food(item["food"], item["quantity"], quick=False)
            if picked is None:
                print(f"  {_yellow('Skipped.')} ")
                continue

            meal_idx = meal_index(item["meal"])

            print(f"\n  {_green('✓ Ready to log:')}")
            print(f"    Food    : {picked['food_name']}")
            print(f"    Serving : {picked['serving_description']} × {picked['number_of_units']}")
            print(f"    Calories: {picked['calories']}")
            print(f"    Meal    : {MEAL_NAMES[meal_idx]}")
            print(f"    Date    : {log_date}")

            confirm = input(f"\n  Log this? [Y/n]: ").strip().lower()
            if confirm in ("n", "no"):
                print(f"  {_yellow('Not logged.')}")
                continue

            try:
                entry = log_food_entry(
                    food_id         = picked["food_id"],
                    serving_id      = picked["serving_id"],
                    number_of_units = picked["number_of_units"],
                    meal            = meal_idx,
                    entry_date      = log_date,
                    food_entry_name = picked["food_name"],
                )
                entry_id = entry.get("food_entry_id", "?")
                print(f"  {_green('✓ Logged!')}  (entry ID: {entry_id})")
                logged_this_session.append({
                    "food_entry_id": entry_id,
                    "food_name":     picked["food_name"],
                })
            except Exception as e:
                print(f"  {_red(f'Failed to log: {e}')}")

    # ── Session summary ───────────────────────────────────────────────────────
    print(f"\n{'═' * 55}")
    print(f"  Session complete — {len(logged_this_session)} item(s) logged")
    if logged_this_session:
        _print_diary(log_date)
    print("═" * 55 + "\n")


def _print_diary(d: date):
    """Print the full diary for a date."""
    print(f"\n  {_bold('📅 Diary for ' + d.strftime('%A %d %B %Y'))}\n")
    try:
        entries = get_diary(d)
    except Exception as e:
        print(f"  {_red(f'Could not load diary: {e}')}")
        return

    if not entries:
        print(f"  {_dim('No entries.')}")
        return

    by_meal: dict[str, list] = {}
    for e in entries:
        mname = _DISPLAY_MEAL.get(int(e.get("meal", 3)), "Snack")
        by_meal.setdefault(mname, []).append(e)

    for mname in ["Breakfast", "Lunch", "Dinner", "Snack"]:
        if mname not in by_meal:
            continue
        print(f"  {_cyan(_bold(mname))}:")
        for e in by_meal[mname]:
            print(f"    • {e.get('food_entry_name', '?')}  × {e.get('number_of_units', '?')}")
    print()


def _undo_last(session_log: list):
    """Delete the last logged entry from this session."""
    if not session_log:
        print(f"  {_yellow('Nothing logged this session to undo.')}")
        return

    last = session_log[-1]
    confirm = input(f"  Undo '{last['food_name']}'? [Y/n]: ").strip().lower()
    if confirm in ("n", "no"):
        return

    try:
        delete_food_entry(last["food_entry_id"])
        session_log.pop()
        print(f"  {_green('✓ Entry deleted.')}")
    except Exception as e:
        print(f"  {_red(f'Could not delete: {e}')}")


# ══════════════════════════════════════════════════════════════════════════════
#  SPHERIA / PROGRAMMATIC INTERFACE
# ══════════════════════════════════════════════════════════════════════════════

def log_food_programmatic(description: str, target_date: date | None = None) -> dict:
    """
    Non-interactive food logging for use by Spheria or other master agents.

    Parses a natural language description (may span multiple days),
    auto-selects best FatSecret matches, and logs everything silently.

    Args:
        description:  Natural language food description.
                      e.g. "Had oats and banana for breakfast, chicken salad for lunch"
                      e.g. "Yesterday: eggs for breakfast. Today: porridge for breakfast"
        target_date:  Override all dates to this specific date (optional).
                      If None, dates are inferred from the description.

    Returns:
        {
          "logged":  int,         # items successfully logged
          "failed":  int,         # items that errored
          "skipped": int,         # items with no FatSecret match
          "entries": [            # details of logged entries
              {"name": str, "meal": str, "date": str, "calories": str}
          ]
        }
    """
    today  = date.today()
    result = {"logged": 0, "failed": 0, "skipped": 0, "entries": []}

    day_groups = _parse_multiday_with_gemini(description, today)

    for group in day_groups:
        group_date = target_date if target_date else group["date"]
        items      = group["items"]

        picks = _batch_auto_pick(items)

        for item, picked in zip(items, picks):
            if picked is None:
                result["skipped"] += 1
                continue

            meal_idx = meal_index(item["meal"])
            try:
                log_food_entry(
                    food_id         = picked["food_id"],
                    serving_id      = picked["serving_id"],
                    number_of_units = picked["number_of_units"],
                    meal            = meal_idx,
                    entry_date      = group_date,
                    food_entry_name = picked["food_name"],
                )
                result["logged"] += 1
                result["entries"].append({
                    "name":     picked["food_name"],
                    "meal":     _DISPLAY_MEAL[meal_idx],
                    "date":     group_date.isoformat(),
                    "calories": picked["calories"],
                })
            except Exception as e:
                result["failed"] += 1

    return result


# ══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Parse flags
    log_date    = date.today()
    forced_meal = None
    use_ai      = True
    quick       = False

    # Parse flags
    inline_input = None   # --input "had eggs for breakfast"

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--date" and i + 1 < len(args):
            try:
                log_date = datetime.strptime(args[i + 1], "%Y-%m-%d").date()
            except ValueError:
                print(f"Invalid date format: {args[i + 1]}  (use YYYY-MM-DD)")
                sys.exit(1)
            i += 2
        elif args[i] == "--meal" and i + 1 < len(args):
            forced_meal = args[i + 1].lower()
            i += 2
        elif args[i] == "--no-ai":
            use_ai = False
            i += 1
        elif args[i] == "--quick":
            quick  = True
            use_ai = True
            i += 1
        elif args[i] == "--input" and i + 1 < len(args):
            # Non-interactive mode: Spheria passes the food description directly
            inline_input = args[i + 1]
            quick = True
            use_ai = True
            i += 2
        else:
            i += 1

    if inline_input:
        # Non-interactive: log programmatically and print JSON result
        import json as _json
        result = log_food_programmatic(inline_input, target_date=log_date if log_date != date.today() else None)
        print(_json.dumps(result, indent=2))
    else:
        run_session(log_date, forced_meal=forced_meal, use_ai=use_ai, quick=quick)
