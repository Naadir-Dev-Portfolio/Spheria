"""
ms_todo.py — Microsoft To-Do interface for ESO Agent
=====================================================
Handles everything to do with Microsoft To-Do via the Graph API.

Functions:
  get_token()               → Get a valid access token (auto-refreshes)
  get_lists()               → Return all To-Do lists
  get_tasks(list_id)        → Return all tasks in a list
  find_list(name)           → Find a list by name, return its ID
  add_task(list_id, ...)    → Add a new task
  complete_task(list_id, task_id)  → Mark a task complete
  delete_task(list_id, task_id)    → Delete a task
  update_task(list_id, task_id, ...)  → Update task title or due date
  task_exists(list_id, title)      → Check if a similar task already exists
  ensure_lists_exist()      → Create ESO lists if they don't exist yet
"""

import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from difflib import SequenceMatcher

import requests

import os

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.shared.eso_config import get_creds_dir

# Credentials live in a separate private folder outside the project.
# To change the location, edit config.json in the ESO root.
# Set ESO_CREDS_DIR environment variable to override (GitHub Actions, etc.).
_CREDS_DIR = get_creds_dir()
CREDS_PATH = _CREDS_DIR / "credentials.json"
CACHE_PATH = _CREDS_DIR / "token_cache.bin"

PROFILE_PATH = ROOT / "agents" / "intel_agent" / "profile.json"

GRAPH_BASE = "https://graph.microsoft.com/v1.0/me/todo"

# ─── LOAD PROFILE ────────────────────────────────────────────────────────────

def _load_profile():
    with open(PROFILE_PATH, encoding="utf-8") as f:
        return json.load(f)

PROFILE = _load_profile()
LIST_NAMES = PROFILE["ms_todo_lists"]

# ─── TOKEN MANAGEMENT ────────────────────────────────────────────────────────

def get_token() -> str:
    """
    Get a valid Microsoft Graph access token.
    Uses cached token if valid, refreshes automatically if expired.
    Raises RuntimeError if not authenticated — run auth.py first.
    """
    try:
        import msal
    except ImportError:
        raise RuntimeError("msal not installed. Run: pip install msal requests")

    if not CREDS_PATH.exists():
        raise RuntimeError(f"credentials.json not found at {CREDS_PATH}. See AZURE_SETUP.md")

    with open(CREDS_PATH) as f:
        creds = json.load(f)

    client_id = creds.get("client_id", "")
    if client_id == "PASTE_YOUR_CLIENT_ID_HERE" or not client_id:
        raise RuntimeError("Client ID not set. Open credentials.json and add your Azure Client ID.")

    tenant_id = creds.get("tenant_id", "consumers")
    authority = f"https://login.microsoftonline.com/{tenant_id}"

    scopes = ["Tasks.ReadWrite", "Mail.Read", "Calendars.Read"]

    cache = msal.SerializableTokenCache()
    if CACHE_PATH.exists():
        cache.deserialize(CACHE_PATH.read_text())
    else:
        raise RuntimeError(
            "No token cache found. Run auth.py first:\n"
            "  python agents/intel_agent/setup/auth.py"
        )

    app = msal.PublicClientApplication(client_id, authority=authority, token_cache=cache)
    accounts = app.get_accounts()

    if not accounts:
        raise RuntimeError(
            "No accounts in token cache. Run auth.py first:\n"
            "  python agents/intel_agent/setup/auth.py"
        )

    result = app.acquire_token_silent(scopes, account=accounts[0])

    if not result or "access_token" not in result:
        raise RuntimeError(
            f"Could not get token: {result.get('error_description', 'Unknown error')}\n"
            "Try running auth.py again."
        )

    # Save updated cache
    if cache.has_state_changed:
        CACHE_PATH.write_text(cache.serialize())

    return result["access_token"]


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {get_token()}",
        "Content-Type": "application/json",
    }


def _get(url: str) -> dict:
    resp = requests.get(url, headers=_headers(), timeout=15)
    resp.raise_for_status()
    return resp.json()


def _post(url: str, data: dict) -> dict:
    resp = requests.post(url, headers=_headers(), json=data, timeout=15)
    resp.raise_for_status()
    return resp.json()


def _patch(url: str, data: dict) -> dict:
    resp = requests.patch(url, headers=_headers(), json=data, timeout=15)
    resp.raise_for_status()
    return resp.json()


def _delete(url: str) -> bool:
    resp = requests.delete(url, headers=_headers(), timeout=15)
    return resp.status_code == 204

# ─── LISTS ───────────────────────────────────────────────────────────────────

def get_lists() -> list[dict]:
    """Return all To-Do lists for the account."""
    data = _get(f"{GRAPH_BASE}/lists")
    return data.get("value", [])


def _normalize_list_name_for_match(name: str) -> str:
    """
    Build a stable match key from a list display name.
    Keeps only ASCII word-ish tokens so emoji and mojibake prefixes don't
    break matching (e.g. "💡 Look Into This" vs "ðŸ’¡ Look Into This").
    """
    text = (name or "").lower().strip()
    tokens = re.findall(r"[a-z0-9&]+", text)
    return " ".join(tokens)


def find_list(name: str) -> str | None:
    """
    Find a list by display name. Returns list ID or None.
    Case-insensitive match.
    """
    lists = get_lists()
    name_lower = name.lower().strip()
    target_key = _normalize_list_name_for_match(name)

    # First try exact-insensitive displayName match.
    for lst in lists:
        if lst.get("displayName", "").lower().strip() == name_lower:
            return lst["id"]

    # Fallback: semantic match to survive Unicode corruption in prefixes.
    if target_key:
        for lst in lists:
            if _normalize_list_name_for_match(lst.get("displayName", "")) == target_key:
                return lst["id"]
    return None


def create_list(name: str) -> str:
    """Create a new To-Do list. Returns the new list ID."""
    data = _post(f"{GRAPH_BASE}/lists", {"displayName": name})
    return data["id"]


def ensure_lists_exist() -> dict[str, str]:
    """
    Make sure all ESO lists exist in Microsoft To-Do.
    Creates any that are missing. Returns a dict of {key: list_id}.

    Call this once during setup, or at the start of each agent run.
    """
    lists = get_lists()
    existing_exact = {}
    existing_normalized = {}
    for lst in lists:
        display_name = (lst.get("displayName") or "").strip()
        list_id = lst.get("id")
        if not display_name or not list_id:
            continue
        existing_exact[display_name.lower()] = list_id
        norm = _normalize_list_name_for_match(display_name)
        if norm and norm not in existing_normalized:
            existing_normalized[norm] = list_id

    list_ids = {}

    for key, display_name in LIST_NAMES.items():
        name_lower = (display_name or "").lower().strip()
        desired_norm = _normalize_list_name_for_match(display_name)

        if name_lower in existing_exact:
            list_ids[key] = existing_exact[name_lower]
            continue

        if desired_norm and desired_norm in existing_normalized:
            list_ids[key] = existing_normalized[desired_norm]
            continue

        print(f"  Creating list: {display_name}")
        list_ids[key] = create_list(display_name)

    return list_ids

# ─── TASKS ───────────────────────────────────────────────────────────────────

def get_tasks(list_id: str, include_completed: bool = False) -> list[dict]:
    """
    Return tasks from a list.
    By default only returns incomplete tasks.
    """
    url = f"{GRAPH_BASE}/lists/{list_id}/tasks"
    if not include_completed:
        url += "?$filter=status ne 'completed'"

    all_tasks = []
    while url:
        data = _get(url)
        all_tasks.extend(data.get("value", []))
        url = data.get("@odata.nextLink")  # handle pagination

    return all_tasks


def get_all_incomplete_tasks() -> list[dict]:
    """
    Return ALL incomplete tasks across ALL lists.
    Used for duplicate checking before adding anything.
    Each task dict includes a 'listId' field.
    """
    all_tasks = []
    for lst in get_lists():
        tasks = get_tasks(lst["id"])
        for task in tasks:
            task["listId"] = lst["id"]
            task["listName"] = lst.get("displayName", "")
        all_tasks.extend(tasks)
    return all_tasks


def add_task(
    list_id: str,
    title: str,
    body: str = "",
    due_date: str = None,
    importance: str = "normal",
) -> dict:
    """
    Add a task to a list.

    Args:
        list_id:    Target list ID
        title:      Task title (the main text shown in To-Do)
        body:       Optional note — shown in task detail view. Use for source/why info.
        due_date:   Optional date string in YYYY-MM-DD format
        importance: 'low', 'normal', or 'high'

    Returns the created task dict.
    """
    payload = {
        "title": title,
        "importance": importance,
        "status": "notStarted",
    }

    if body:
        payload["body"] = {
            "content": body,
            "contentType": "text",
        }

    if due_date:
        # Graph API expects ISO 8601 with timezone
        payload["dueDateTime"] = {
            "dateTime": f"{due_date}T00:00:00.000Z",
            "timeZone": "UTC",
        }

    return _post(f"{GRAPH_BASE}/lists/{list_id}/tasks", payload)


def complete_task(list_id: str, task_id: str) -> dict:
    """Mark a task as completed."""
    return _patch(
        f"{GRAPH_BASE}/lists/{list_id}/tasks/{task_id}",
        {
            "status": "completed",
            "completedDateTime": {
                "dateTime": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "timeZone": "UTC",
            },
        },
    )


def delete_task(list_id: str, task_id: str) -> bool:
    """Delete a task permanently."""
    return _delete(f"{GRAPH_BASE}/lists/{list_id}/tasks/{task_id}")


def update_task(
    list_id: str,
    task_id: str,
    title: str = None,
    due_date: str = None,
    body: str = None,
    importance: str = None,
) -> dict:
    """Update one or more fields on an existing task."""
    payload = {}

    if title:
        payload["title"] = title
    if importance:
        payload["importance"] = importance
    if body:
        payload["body"] = {"content": body, "contentType": "text"}
    if due_date:
        payload["dueDateTime"] = {
            "dateTime": f"{due_date}T00:00:00.000Z",
            "timeZone": "UTC",
        }

    if not payload:
        raise ValueError("No fields to update provided.")

    return _patch(f"{GRAPH_BASE}/lists/{list_id}/tasks/{task_id}", payload)


def move_task_to_list(
    source_list_id: str,
    task_id: str,
    target_list_id: str,
) -> dict:
    """
    Move a task to a different list.
    MS Graph doesn't have a direct move — we copy then delete.
    """
    # Get the task
    task = _get(f"{GRAPH_BASE}/lists/{source_list_id}/tasks/{task_id}")

    # Create in new list
    new_task = add_task(
        list_id=target_list_id,
        title=task.get("title", ""),
        body=task.get("body", {}).get("content", ""),
        due_date=task.get("dueDateTime", {}).get("dateTime", "")[:10] if task.get("dueDateTime") else None,
        importance=task.get("importance", "normal"),
    )

    # Delete from old list
    delete_task(source_list_id, task_id)

    return new_task

# ─── DUPLICATE DETECTION ─────────────────────────────────────────────────────

def task_exists(existing_tasks: list[dict], title: str, threshold: float = 0.82) -> bool:
    """
    Check if a task with a similar title already exists.
    Uses fuzzy matching to catch near-duplicates.

    Args:
        existing_tasks: List of task dicts (from get_all_incomplete_tasks())
        title:          The title of the task you want to add
        threshold:      Similarity threshold 0–1. 0.82 = 82% similar = duplicate

    Returns True if a similar task exists, False if it's safe to add.
    """
    title_lower = title.lower().strip()
    for task in existing_tasks:
        existing_title = task.get("title", "").lower().strip()
        similarity = SequenceMatcher(None, title_lower, existing_title).ratio()
        if similarity >= threshold:
            return True
    return False

# ─── HELPERS ─────────────────────────────────────────────────────────────────

def format_task_for_display(task: dict) -> str:
    """Format a task dict into a readable one-line string."""
    title = task.get("title", "No title")
    due = ""
    if task.get("dueDateTime"):
        due_dt = task["dueDateTime"].get("dateTime", "")[:10]
        if due_dt:
            due = f" [due {due_dt}]"
    importance = task.get("importance", "normal")
    flag = " ⚡" if importance == "high" else ""
    return f"{title}{due}{flag}"


def print_all_lists_and_tasks():
    """Debug helper — print everything in your To-Do account."""
    lists = get_lists()
    print(f"\n📋 Microsoft To-Do — {len(lists)} lists found\n")
    for lst in lists:
        tasks = get_tasks(lst["id"])
        incomplete = [t for t in tasks if t.get("status") != "completed"]
        print(f"  📁 {lst['displayName']} ({len(incomplete)} tasks)")
        for task in incomplete[:10]:  # show first 10
            print(f"     • {format_task_for_display(task)}")
        if len(incomplete) > 10:
            print(f"     ... and {len(incomplete) - 10} more")
    print()
