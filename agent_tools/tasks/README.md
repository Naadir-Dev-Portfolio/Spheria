# agent_tools/tasks

Microsoft To-Do interface for ESO. Handles all task operations via the Microsoft Graph API — token management, list operations, task CRUD, and duplicate detection.

---

## Files

| File | Purpose |
|------|---------|
| `ms_todo.py` | MS To-Do wrapper — the main tool |

---

## ms_todo.py

### Standalone run

```bash
# Print all lists and their incomplete tasks (debug/inspection)
python agent_tools/tasks/ms_todo.py
```

### Key functions

```python
from tools.tasks.ms_todo import (
    get_token,
    get_lists,
    find_list,
    get_tasks,
    get_all_incomplete_tasks,
    add_task,
    complete_task,
    delete_task,
    update_task,
    task_exists,
    ensure_lists_exist,
)

# Get all To-Do lists
lists = get_lists()
# → [{"id": "abc...", "displayName": "⚡ Action"}, ...]

# Find a list by name, get its ID
list_id = find_list("⚡ Action")

# Ensure ESO lists exist (creates them if missing)
list_ids = ensure_lists_exist()
# → {"action": "abc...", "look_into": "def...", "apply": "ghi...", "watch": "jkl..."}

# Get incomplete tasks from a list
tasks = get_tasks(list_id)

# Get ALL incomplete tasks across ALL lists (used for duplicate checking)
all_tasks = get_all_incomplete_tasks()

# Add a task
task = add_task(
    list_id=list_id,
    title="Review the Rightmove alert for Nuneaton",
    body="Source: email from Rightmove on 2026-02-23",
    due_date="2026-02-24",    # YYYY-MM-DD, optional
    importance="high",         # "low", "normal", or "high"
)

# Mark complete
complete_task(list_id, task_id)

# Delete
delete_task(list_id, task_id)

# Update fields
update_task(list_id, task_id, title="New title", due_date="2026-02-25")

# Duplicate check — fuzzy match against existing tasks
already_exists = task_exists(all_tasks, "Review Rightmove alert Nuneaton")
# Uses 82% similarity threshold — catches near-duplicates
```

### Token management

`get_token()` is the auth entry point used by ALL Graph API tools (email, calendar, tasks). It loads the cached token from `Creds/ms_graph_token_cache.bin` and refreshes automatically when it expires. Tokens last about 1 hour; the cache is updated on each refresh.

---

## How It Fits Into ESO

```
Todo Agent
    → ensure_lists_exist()        (creates lists on first run)
    → get_all_incomplete_tasks()  (load existing tasks for duplicate check)
    → add_task(...)               (write Gemini's task candidates)

Outlook Email Tool
    → get_token()  (shared auth)

Outlook Calendar Tool
    → get_token()  (shared auth)
```

`ms_todo.py` is the auth backbone for all three Microsoft tools. They all call `get_token()` from this file.

---

## List Configuration

The list names are defined in `agents/intel_agent/profile.json`:

```json
{
    "ms_todo_lists": {
        "action":    "⚡ Action",
        "look_into": "🔍 Look Into",
        "apply":     "💼 Apply",
        "watch":     "📺 Watch"
    }
}
```

Change the display names here if you want different names in the MS To-Do app. The `key` (left side) is what the Gemini brain uses internally.

---

## Setup (First Time)

```bash
python agents/intel_agent/setup/auth.py
```

This opens a browser for Microsoft login. The token cache is saved to `Creds/ms_graph_token_cache.bin`. Run this once per machine. The token auto-refreshes indefinitely unless you revoke app access.

See `agents/intel_agent/setup/AZURE_SETUP.md` for the one-time Azure app registration.

---

## Troubleshooting

**"credentials.json not found"** — Make sure `Creds/credentials.json` exists with your Azure `client_id` and `tenant_id`.

**"No token cache found"** — Run `python agents/intel_agent/setup/auth.py`.

**"No accounts in token cache"** — Token cache is empty or corrupted. Delete `Creds/ms_graph_token_cache.bin` and re-run auth.

**"Could not get token: interaction_required"** — Token refresh requires user interaction. Re-run auth.

---

## Credentials

| File | Purpose |
|------|---------|
| `Creds/credentials.json` | `{"client_id": "...", "tenant_id": "consumers"}` — Azure app registration |
| `Creds/ms_graph_token_cache.bin` | MSAL token cache — auto-managed |
