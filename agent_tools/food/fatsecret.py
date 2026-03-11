"""
fatsecret.py — FatSecret API wrapper for ESO
=============================================
Handles OAuth 1.0a signing, food search, food detail lookup,
and diary entry creation/reading.

All OAuth signing is done in pure stdlib (hmac, hashlib, base64) —
no extra dependencies beyond `requests`.

Credentials:
    C:\\Users\\Studio\\Desktop\\Creds\\fatsecret.txt       ← Consumer Key/Secret
    C:\\Users\\Studio\\Desktop\\Creds\\fatsecret_token.json ← OAuth access token (created by auth.py)

Standalone test:
    python tools/food/fatsecret.py search "scrambled eggs"
    python tools/food/fatsecret.py diary
    python tools/food/fatsecret.py diary 2026-02-20
"""

import os
import sys
import json
import hmac
import hashlib
import base64
import time
import uuid
import webbrowser
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote, parse_qs

import requests

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

# ── Credential paths ──────────────────────────────────────────────────────────

from agent_tools.shared.eso_config import get_creds_dir
_CREDS_DIR  = get_creds_dir()
_CREDS_FILE = _CREDS_DIR / "fatsecret.txt"
_TOKEN_FILE = _CREDS_DIR / "fatsecret_token.json"

# ── FatSecret OAuth endpoints ─────────────────────────────────────────────────

_REQUEST_TOKEN_URL = "https://authentication.fatsecret.com/oauth/request_token"
_AUTHORIZE_URL     = "https://authentication.fatsecret.com/oauth/authorize"
_ACCESS_TOKEN_URL  = "https://authentication.fatsecret.com/oauth/access_token"
_API_URL           = "https://platform.fatsecret.com/rest/server.api"

# ── Meal index ────────────────────────────────────────────────────────────────

MEAL_NAMES = {0: "Breakfast", 1: "Lunch", 2: "Dinner", 3: "Other"}

# ── Adaptive rate limiter ─────────────────────────────────────────────────────
# FatSecret OAuth uses integer-second timestamps — two calls in the same second
# produce error 6 (duplicate timestamp). We track the last call time and sleep
# only the remaining gap needed to reach 1.1s. If enough time has naturally
# passed, no sleep at all.
_last_api_call_time: float = time.time()  # initialise to now so first call also waits 1.1s

def meal_index(name: str) -> int:
    """Convert a meal name string to a FatSecret meal index (0–3)."""
    n = name.strip().lower()
    if n in ("breakfast", "morning", "brunch"):    return 0
    if n in ("lunch", "midday", "noon"):            return 1
    if n in ("dinner", "tea", "supper", "evening"): return 2
    return 3  # snack / other


# ══════════════════════════════════════════════════════════════════════════════
#  CREDENTIAL LOADING
# ══════════════════════════════════════════════════════════════════════════════

def _load_app_creds() -> tuple[str, str]:
    """
    Load Consumer Key and Consumer Secret from fatsecret.txt.
    Expects lines like:
        Client ID: abc123...
        Client Secret: xyz456...
    """
    if not _CREDS_FILE.exists():
        raise RuntimeError(
            f"fatsecret.txt not found at {_CREDS_FILE}\n"
            f"Create it with:\n  Client ID: <your consumer key>\n  Client Secret: <your consumer secret>"
        )
    cid = csec = ""
    for line in _CREDS_FILE.read_text(encoding="utf-8").splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip().lower()
        v = v.strip()
        if "client id" in k or "consumer key" in k:
            cid = v
        elif "client secret" in k or "consumer secret" in k:
            csec = v
    if not cid or not csec:
        raise RuntimeError(
            "Could not parse Client ID/Secret from fatsecret.txt.\n"
            "Expected format:\n  Client ID: abc123\n  Client Secret: xyz456"
        )
    return cid, csec


def _load_token() -> tuple[str, str]:
    """Load OAuth access token and secret from fatsecret_token.json."""
    if not _TOKEN_FILE.exists():
        raise RuntimeError(
            f"fatsecret_token.json not found at {_TOKEN_FILE}\n"
            f"Run first:  python agents/food_agent/setup/auth.py"
        )
    data = json.loads(_TOKEN_FILE.read_text(encoding="utf-8"))
    return data["oauth_token"], data["oauth_token_secret"]


# ══════════════════════════════════════════════════════════════════════════════
#  OAUTH 1.0a SIGNING  (pure stdlib — no requests-oauthlib needed)
# ══════════════════════════════════════════════════════════════════════════════

def _pct(s) -> str:
    """Percent-encode a string per RFC 3986 (OAuth 1.0a requirement)."""
    return quote(str(s), safe="")


def _sign(method: str, url: str, all_params: dict,
          consumer_secret: str, token_secret: str = "") -> str:
    """
    Generate an OAuth 1.0a HMAC-SHA1 signature.
    all_params: combined dict of oauth_* params + body params (no oauth_signature).
    """
    # 1. Sort and encode all params
    sorted_params = sorted(all_params.items())
    param_str = "&".join(f"{_pct(k)}={_pct(v)}" for k, v in sorted_params)

    # 2. Signature base string
    base = "&".join([method.upper(), _pct(url), _pct(param_str)])

    # 3. Signing key
    key = f"{_pct(consumer_secret)}&{_pct(token_secret)}"

    # 4. HMAC-SHA1
    raw_sig = hmac.new(key.encode("ascii"), base.encode("ascii"), hashlib.sha1)
    return base64.b64encode(raw_sig.digest()).decode("ascii")


def _oauth_header(method: str, url: str, body_params: dict,
                  consumer_key: str, consumer_secret: str,
                  token: str = "", token_secret: str = "",
                  callback: str = "", verifier: str = "") -> str:
    """
    Build a complete OAuth 1.0a Authorization header string.
    body_params: the POST body fields (included in signature, NOT in header).
    """
    oauth = {
        "oauth_consumer_key":     consumer_key,
        "oauth_nonce":            uuid.uuid4().hex,
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp":        str(int(time.time())),
        "oauth_version":          "1.0",
    }
    if token:    oauth["oauth_token"]    = token
    if callback: oauth["oauth_callback"] = callback
    if verifier: oauth["oauth_verifier"] = verifier

    # Signature covers oauth params + body params together
    all_params = {**body_params, **oauth}
    oauth["oauth_signature"] = _sign(method, url, all_params, consumer_secret, token_secret)

    # Authorization header: only oauth_* params, percent-encoded values in quotes
    parts = ", ".join(
        f'{_pct(k)}="{_pct(v)}"'
        for k, v in sorted(oauth.items())
    )
    return f"OAuth {parts}"


# ══════════════════════════════════════════════════════════════════════════════
#  AUTH FLOW  (run once via agents/food_agent/setup/auth.py)
# ══════════════════════════════════════════════════════════════════════════════

def run_auth() -> tuple[str, str]:
    """
    Interactive 3-legged OAuth 1.0a flow.
    Opens FatSecret's authorization page in the browser, you approve,
    get a PIN, enter it here — access token is saved to fatsecret_token.json.
    """
    consumer_key, consumer_secret = _load_app_creds()

    print("\n" + "═" * 55)
    print("  FatSecret OAuth Setup")
    print("═" * 55)
    print(f"\n  Loaded key : {consumer_key[:6]}...{consumer_key[-4:]} ({len(consumer_key)} chars)")
    print(f"  Loaded secret: {consumer_secret[:4]}...{consumer_secret[-4:]} ({len(consumer_secret)} chars)")

    if not consumer_key or not consumer_secret:
        raise RuntimeError("Consumer key or secret is empty — check fatsecret.txt")

    # ── Step 1: Get a request token ───────────────────────────────────────────
    # Send OAuth params in the POST body (form-encoded) — more compatible than
    # Authorization header alone with some FatSecret server configurations.
    print("\n[1/3] Requesting OAuth token from FatSecret...")

    import time as _time
    oauth_body = {
        "oauth_consumer_key":     consumer_key,
        "oauth_nonce":            uuid.uuid4().hex,
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp":        str(int(_time.time())),
        "oauth_version":          "1.0",
        "oauth_callback":         "oob",
    }
    oauth_body["oauth_signature"] = _sign("POST", _REQUEST_TOKEN_URL, oauth_body, consumer_secret)

    r1 = requests.post(
        _REQUEST_TOKEN_URL,
        data=oauth_body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=15,
    )
    if not r1.ok:
        raise RuntimeError(f"Request token failed: HTTP {r1.status_code}\n{r1.text}")

    p1 = parse_qs(r1.text)
    req_token        = p1["oauth_token"][0]
    req_token_secret = p1["oauth_token_secret"][0]
    print(f"  ✓ Request token received")

    # ── Step 2: User authorizes ───────────────────────────────────────────────
    auth_url = f"{_AUTHORIZE_URL}?oauth_token={req_token}"
    print(f"\n[2/3] Opening your browser to FatSecret's authorization page...")
    print(f"  URL: {auth_url}\n")
    print("  → Log in with your FatSecret account")
    print("  → Click 'Allow' when asked to grant access")
    print("  → You will be shown a PIN / verification code\n")
    webbrowser.open(auth_url)

    verifier = input("  Enter the PIN shown on screen: ").strip()
    if not verifier:
        raise RuntimeError("No PIN entered — auth cancelled.")

    # ── Step 3: Exchange for access token ────────────────────────────────────
    # Send OAuth params as query-string (same pattern that worked for step 1).
    # FatSecret rejects Authorization header for these auth endpoints.
    print("\n[3/3] Exchanging PIN for access token...")
    oauth_qs = {
        "oauth_consumer_key":     consumer_key,
        "oauth_token":            req_token,
        "oauth_verifier":         verifier,
        "oauth_nonce":            uuid.uuid4().hex,
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp":        str(int(_time.time())),
        "oauth_version":          "1.0",
    }
    oauth_qs["oauth_signature"] = _sign(
        "GET", _ACCESS_TOKEN_URL, oauth_qs, consumer_secret, req_token_secret
    )
    r3 = requests.get(_ACCESS_TOKEN_URL, params=oauth_qs, timeout=15)
    if not r3.ok:
        raise RuntimeError(f"Access token exchange failed: HTTP {r3.status_code}\n{r3.text}")

    p3 = parse_qs(r3.text)
    access_token        = p3["oauth_token"][0]
    access_token_secret = p3["oauth_token_secret"][0]

    # ── Save ──────────────────────────────────────────────────────────────────
    _CREDS_DIR.mkdir(parents=True, exist_ok=True)
    _TOKEN_FILE.write_text(
        json.dumps({"oauth_token": access_token, "oauth_token_secret": access_token_secret}, indent=2),
        encoding="utf-8",
    )

    print(f"\n  ✓ Access token saved to: {_TOKEN_FILE}")
    print("\n  ✓ Auth complete! You can now run the food log agent.")
    print("═" * 55 + "\n")
    return access_token, access_token_secret


# ══════════════════════════════════════════════════════════════════════════════
#  CORE API CALL
# ══════════════════════════════════════════════════════════════════════════════

def _api(method_name: str, params: dict | None = None) -> dict:
    """Make an authenticated FatSecret API call."""
    import time as _time
    global _last_api_call_time
    consumer_key, consumer_secret = _load_app_creds()
    token, token_secret = _load_token()

    body = {"method": method_name, "format": "json", **(params or {})}
    # Adaptive rate limit: sleep only the remaining gap needed to ensure
    # >= 1.1s since the last call. If enough time has naturally passed, no
    # sleep at all. Prevents FatSecret error 6 (duplicate OAuth timestamp).
    elapsed = _time.time() - _last_api_call_time
    if elapsed < 1.1:
        _time.sleep(1.1 - elapsed)
    _last_api_call_time = _time.time()
    auth = _oauth_header(
        "POST", _API_URL, body,
        consumer_key, consumer_secret,
        token=token, token_secret=token_secret,
    )

    resp = requests.post(_API_URL, data=body, headers={"Authorization": auth}, timeout=15)
    resp.raise_for_status()

    data = resp.json()
    if "error" in data:
        code = data['error'].get('code', '?')
        msg  = data['error'].get('message', str(data['error']))
        # Error 6  = timestamp collision — retry after 1.5s with a fresh timestamp
        # Error 12 = rate limit ("too many actions") — retry after 3s
        retry_wait = None
        if code == 6:  retry_wait = 1.5
        if code == 12: retry_wait = 3.0
        if retry_wait is not None:
            _time.sleep(retry_wait)
            _last_api_call_time = _time.time()
            auth = _oauth_header(
                "POST", _API_URL, body,
                consumer_key, consumer_secret,
                token=token, token_secret=token_secret,
            )
            resp = requests.post(_API_URL, data=body, headers={"Authorization": auth}, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            if "error" not in data:
                return data
            code = data['error'].get('code', '?')
            msg  = data['error'].get('message', str(data['error']))
        raise RuntimeError(f"FatSecret API error {code}: {msg}")
    return data


# ══════════════════════════════════════════════════════════════════════════════
#  PUBLIC API FUNCTIONS
# ══════════════════════════════════════════════════════════════════════════════

def search_foods(query: str, max_results: int = 5, page: int = 0) -> list[dict]:
    """
    Search the FatSecret food database.

    Returns list of dicts:
        food_id, food_name, food_type, brand, description, calories_snippet
    """
    data = _api("foods.search", {
        "search_expression": query,
        "max_results":       str(max_results),
        "page_number":       str(page),
    })

    wrapper = data.get("foods", {})
    if not wrapper:
        return []

    raw = wrapper.get("food", [])
    if isinstance(raw, dict):
        raw = [raw]  # single result comes as dict, not list

    results = []
    for f in raw:
        desc = f.get("food_description", "")
        # Extract calorie snippet from "Per 100g - Calories: 149kcal | Fat: 6.00g | ..."
        cal_snippet = ""
        if "Calories:" in desc:
            try:
                cal_snippet = desc.split("Calories:")[1].split("|")[0].strip()
            except Exception:
                pass

        results.append({
            "food_id":         f.get("food_id", ""),
            "food_name":       f.get("food_name", ""),
            "food_type":       f.get("food_type", "Generic"),
            "brand":           f.get("brand_name", ""),
            "description":     desc,
            "calories_snippet": cal_snippet,
        })

    return results


def get_food(food_id: str | int) -> dict:
    """
    Get full food details including all available servings.

    Returns:
        food_id, food_name, food_type, brand,
        servings: list of {serving_id, description, amount, unit,
                           calories, protein, fat, carbs}
    """
    data = _api("food.get", {"food_id": str(food_id)})
    food = data.get("food", {})

    raw_servings = food.get("servings", {}).get("serving", [])
    if isinstance(raw_servings, dict):
        raw_servings = [raw_servings]

    servings = []
    for s in raw_servings:
        servings.append({
            "serving_id":  s.get("serving_id", ""),
            "description": s.get("serving_description", ""),
            "amount":      s.get("metric_serving_amount", ""),
            "unit":        s.get("metric_serving_unit", ""),
            "calories":    s.get("calories", "?"),
            "protein":     s.get("protein", "?"),
            "fat":         s.get("fat", "?"),
            "carbs":       s.get("carbohydrate", "?"),
        })

    return {
        "food_id":   food.get("food_id", ""),
        "food_name": food.get("food_name", ""),
        "food_type": food.get("food_type", ""),
        "brand":     food.get("brand_name", ""),
        "servings":  servings,
    }


def log_food_entry(food_id: str | int, serving_id: str | int,
                   number_of_units: float, meal: int,
                   entry_date: date | None = None,
                   food_entry_name: str = "") -> dict:
    """
    Log a food entry to the FatSecret diary.

    Args:
        food_id:         FatSecret food ID
        serving_id:      FatSecret serving ID
        number_of_units: Quantity (e.g. 1.5 for 1.5 servings)
        meal:            0=Breakfast, 1=Lunch, 2=Dinner, 3=Snack
        entry_date:      Date to log (defaults to today)
        food_entry_name: Display name override (defaults to food name)

    Returns the created food_entry dict from FatSecret.
    """
    if entry_date is None:
        entry_date = date.today()

    days_since_epoch = (entry_date - date(1970, 1, 1)).days

    # Pass meal as a string name ("Breakfast" etc.) not an integer.
    # FatSecret stores string names for app-entered entries — passing an
    # integer stores it as "0"/"1" which breaks the app's meal grouping.
    meal_name = MEAL_NAMES.get(meal, "Snack")

    params = {
        "food_id":         str(food_id),
        "serving_id":      str(serving_id),
        "number_of_units": str(number_of_units),
        "meal":            meal_name,
        "date":            str(days_since_epoch),
    }
    if food_entry_name:
        params["food_entry_name"] = food_entry_name

    data = _api("food_entry.create", params)
    return data.get("food_entry", data)


def get_diary(entry_date: date | None = None) -> list[dict]:
    """
    Get all food diary entries for a given date (defaults to today).

    Returns list of food_entry dicts from FatSecret.
    """
    if entry_date is None:
        entry_date = date.today()

    days_since_epoch = (entry_date - date(1970, 1, 1)).days
    data = _api("food_entries.get", {"date": str(days_since_epoch)})

    wrapper = data.get("food_entries", {})
    if not wrapper:
        return []

    raw = wrapper.get("food_entry", [])
    if isinstance(raw, dict):
        raw = [raw]

    return raw


def delete_food_entry(food_entry_id: str | int) -> bool:
    """Delete a food diary entry by its ID."""
    _api("food_entry.delete", {"food_entry_id": str(food_entry_id)})
    return True


# ══════════════════════════════════════════════════════════════════════════════
#  STANDALONE TEST
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys
    from datetime import datetime as _dt

    if len(sys.argv) < 2:
        print("Usage:")
        print("  python tools/food/fatsecret.py search <query>")
        print("  python tools/food/fatsecret.py diary [YYYY-MM-DD]")
        print("  python tools/food/fatsecret.py food <food_id>")
        sys.exit(0)

    cmd = sys.argv[1].lower()

    if cmd == "search":
        if len(sys.argv) < 3:
            print("Usage: fatsecret.py search <query>")
            sys.exit(1)
        query = " ".join(sys.argv[2:])
        print(f"\n🔍 Searching '{query}'...\n")
        results = search_foods(query, max_results=8)
        if not results:
            print("  No results found.")
        for r in results:
            brand = f" ({r['brand']})" if r["brand"] else ""
            cal   = f" — {r['calories_snippet']}" if r["calories_snippet"] else ""
            print(f"  [{r['food_id']}] {r['food_name']}{brand}{cal}")

    elif cmd == "food":
        if len(sys.argv) < 3:
            print("Usage: fatsecret.py food <food_id>")
            sys.exit(1)
        food_id = sys.argv[2]
        print(f"\n🍽️  Food details for ID {food_id}...\n")
        food = get_food(food_id)
        print(f"  {food['food_name']}" + (f" ({food['brand']})" if food["brand"] else ""))
        print(f"  Type: {food['food_type']}\n")
        print(f"  Servings:")
        for s in food["servings"]:
            amount = f"{s['amount']}{s['unit']}" if s["amount"] else ""
            print(f"    [{s['serving_id']}] {s['description']}"
                  + (f"  ({amount})" if amount else "")
                  + f"  — {s['calories']} cal  |  P:{s['protein']}g  F:{s['fat']}g  C:{s['carbs']}g")

    elif cmd == "diary":
        d = date.today()
        if len(sys.argv) > 2:
            d = _dt.strptime(sys.argv[2], "%Y-%m-%d").date()
        print(f"\n📅 Diary for {d.strftime('%A %d %B %Y')}\n")
        entries = get_diary(d)
        if not entries:
            print("  No entries yet.")
        else:
            by_meal: dict[str, list] = {}
            for e in entries:
                meal_name = MEAL_NAMES.get(int(e.get("meal", 3)), "Snack")
                by_meal.setdefault(meal_name, []).append(e)
            for meal_name in ["Breakfast", "Lunch", "Dinner", "Snack"]:
                if meal_name not in by_meal:
                    continue
                print(f"  {meal_name}:")
                for e in by_meal[meal_name]:
                    print(f"    • {e.get('food_entry_name', '?')}  × {e.get('number_of_units', '?')}")
            print()

    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)
