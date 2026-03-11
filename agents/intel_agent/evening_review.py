"""
evening_review.py — ESO Evening Review
=======================================
An interactive end-of-day walkthrough of all your incomplete ESO tasks.

For each task it asks:
    [D] Done    — marks the task complete in MS To-Do
    [L] Later   — pushes the due date to tomorrow (leaves task open)
    [S] Skip    — leaves the task exactly as it is, move on
    [Q] Quit    — stop reviewing and exit

Run:
    python agents/intel_agent/core/evening_review.py

Optional flags:
    --list <list_key>   Only review tasks from one list (e.g. --list health_performance)
    --no-colour         Disable ANSI colour output (for terminals that don't support it)
    --summary-only      Just print what's open — no interactive prompts

Available list keys:
    look_into, learn, do, buy, health_performance, money_finance, projects
"""

import sys
import os
from pathlib import Path
from datetime import datetime, timedelta

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.tasks.ms_todo import (
    get_token,
    get_all_incomplete_tasks,
    complete_task,
    update_task,
    get_lists,
)
import requests


# ── ANSI colours ─────────────────────────────────────────────────────────────

USE_COLOUR = "--no-colour" not in sys.argv

def _c(code: str, text: str) -> str:
    if not USE_COLOUR:
        return text
    return f"\033[{code}m{text}\033[0m"

def _green(t):   return _c("32", t)
def _yellow(t):  return _c("33", t)
def _cyan(t):    return _c("36", t)
def _bold(t):    return _c("1",  t)
def _dim(t):     return _c("2",  t)
def _red(t):     return _c("31", t)


# ── LIST DISPLAY NAMES ────────────────────────────────────────────────────────

_LIST_LABELS = {
    "look_into":         "👀 Look Into",
    "learn":             "📚 Learn",
    "do":                "✅ Do",
    "buy":               "🛒 Buy",
    "health_performance":"💪 Health & Performance",
    "money_finance":     "💰 Money & Finance",
    "projects":          "🛠️  Projects",
}


# ──────────────────────────────────────────────────────────────────────────────
#  HELPERS
# ──────────────────────────────────────────────────────────────────────────────

def _mark_done(list_id: str, task_id: str) -> bool:
    """Mark a task as complete via Graph API."""
    try:
        token   = get_token()
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        url     = f"https://graph.microsoft.com/v1.0/me/todo/lists/{list_id}/tasks/{task_id}"
        resp    = requests.patch(url, headers=headers, json={"status": "completed"}, timeout=10)
        return resp.ok
    except Exception as e:
        print(f"  {_red(f'API error marking done: {e}')}")
        return False


def _push_to_tomorrow(list_id: str, task_id: str) -> bool:
    """Set due date to tomorrow (or next business day)."""
    try:
        token   = get_token()
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        url      = f"https://graph.microsoft.com/v1.0/me/todo/lists/{list_id}/tasks/{task_id}"
        resp     = requests.patch(url, headers=headers, json={
            "dueDateTime": {
                "dateTime":  f"{tomorrow}T00:00:00.000000",
                "timeZone":  "UTC",
            }
        }, timeout=10)
        return resp.ok
    except Exception as e:
        print(f"  {_red(f'API error pushing to tomorrow: {e}')}")
        return False


def _get_list_id_for_task(task: dict, lists_by_key: dict) -> str | None:
    """Resolve a task's list_key to its live list ID."""
    list_key = task.get("list_key", "")
    return lists_by_key.get(list_key)


# ──────────────────────────────────────────────────────────────────────────────
#  SUMMARY ONLY (no prompts)
# ──────────────────────────────────────────────────────────────────────────────

def run_summary(filter_list_key: str | None = None):
    """Print all open tasks grouped by list — no interactive prompts."""
    print(f"\n{_bold('═' * 55)}")
    print(f"  {_bold('ESO Evening Summary')}  {_dim(datetime.now().strftime('%A, %d %B %Y  %H:%M'))}")
    print(f"{_bold('═' * 55)}\n")

    tasks = get_all_incomplete_tasks()
    if filter_list_key:
        tasks = [t for t in tasks if t.get("list_key") == filter_list_key]

    if not tasks:
        print(f"  {_green('✓ Nothing open. Clean slate.')}\n")
        return

    # Group by list
    by_list: dict[str, list] = {}
    for t in tasks:
        key = t.get("list_key", "unknown")
        by_list.setdefault(key, []).append(t)

    total = len(tasks)
    print(f"  {_bold(str(total))} open task(s):\n")

    for key, task_list in by_list.items():
        label = _LIST_LABELS.get(key, key)
        print(f"  {_cyan(_bold(label))}  ({len(task_list)})")
        for t in task_list:
            due = ""
            if t.get("due_date"):
                due = _dim(f"  due {t['due_date']}")
            print(f"    • {t['title']}{due}")
        print()


# ──────────────────────────────────────────────────────────────────────────────
#  INTERACTIVE REVIEW
# ──────────────────────────────────────────────────────────────────────────────

def run_review(filter_list_key: str | None = None):
    """Interactive walkthrough — Done / Later / Skip / Quit for each task."""

    print(f"\n{_bold('═' * 55)}")
    print(f"  {_bold('ESO Evening Review')}  {_dim(datetime.now().strftime('%A, %d %B %Y  %H:%M'))}")
    print(f"{_bold('═' * 55)}\n")
    print(f"  For each task:")
    print(f"    {_green('[D]')} Done     — mark it complete")
    print(f"    {_yellow('[L]')} Later    — push to tomorrow")
    print(f"    {_dim('[S]')} Skip     — leave as is, move on")
    print(f"    {_red('[Q]')} Quit     — stop reviewing\n")

    # ── Load tasks ────────────────────────────────────────────────────────────
    tasks = get_all_incomplete_tasks()
    if filter_list_key:
        tasks = [t for t in tasks if t.get("list_key") == filter_list_key]

    if not tasks:
        print(f"  {_green('✓ Nothing open. Good work.')}\n")
        return

    # ── Load list IDs for API calls ───────────────────────────────────────────
    try:
        raw_lists = get_lists()
        # Build key → id map from the tasks themselves (they carry list_key)
        # We need the actual MS To-Do list IDs — fetch from ensure_lists_exist
        from agent_tools.tasks.ms_todo import ensure_lists_exist
        lists_by_key = ensure_lists_exist()
    except Exception as e:
        print(f"  {_red(f'Could not load MS To-Do lists: {e}')}")
        return

    # ── Group by list for display ─────────────────────────────────────────────
    by_list: dict[str, list] = {}
    for t in tasks:
        key = t.get("list_key", "unknown")
        by_list.setdefault(key, []).append(t)

    total = len(tasks)
    print(f"  {_bold(str(total))} task(s) to review\n")
    print(f"  {_dim('─' * 50)}\n")

    # ── Walk through each list ────────────────────────────────────────────────
    done_count    = 0
    later_count   = 0
    skip_count    = 0
    quit_early    = False

    for list_key, task_list in by_list.items():
        label     = _LIST_LABELS.get(list_key, list_key)
        list_id   = lists_by_key.get(list_key)

        print(f"  {_cyan(_bold(label))}  ({len(task_list)} task(s))")
        print(f"  {_dim('─' * 50)}\n")

        for i, task in enumerate(task_list, 1):
            title   = task.get("title", "(untitled)")
            task_id = task.get("id", "")
            due     = task.get("due_date", "")
            body    = task.get("body", "")

            print(f"  {_bold(f'[{i}/{len(task_list)}]')}  {title}")
            if due:
                print(f"         {_dim(f'Due: {due}')}")
            if body:
                print(f"         {_dim(body[:120])}")

            while True:
                try:
                    raw = input(f"\n         {_green('D')} done  {_yellow('L')} later  {_dim('S')} skip  {_red('Q')} quit  → ").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    raw = "q"

                if raw in ("d", "done"):
                    if list_id and task_id:
                        ok = _mark_done(list_id, task_id)
                        if ok:
                            print(f"         {_green('✓ Marked complete')}")
                            done_count += 1
                        else:
                            print(f"         {_red('✗ API call failed — task left unchanged')}")
                    else:
                        print(f"         {_red('✗ Could not resolve list ID — skipping')}")
                    break

                elif raw in ("l", "later"):
                    if list_id and task_id:
                        ok = _push_to_tomorrow(list_id, task_id)
                        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%d %b")
                        if ok:
                            print(f"         {_yellow(f'→ Pushed to {tomorrow}')}")
                            later_count += 1
                        else:
                            print(f"         {_red('✗ API call failed — task left unchanged')}")
                    else:
                        print(f"         {_red('✗ Could not resolve list ID — skipping')}")
                    break

                elif raw in ("s", "skip", ""):
                    print(f"         {_dim('— Skipped')}")
                    skip_count += 1
                    break

                elif raw in ("q", "quit"):
                    quit_early = True
                    break

                else:
                    print(f"         {_dim('Enter D, L, S, or Q')}")

            if quit_early:
                break

        if quit_early:
            break

        print()

    # ── Summary ───────────────────────────────────────────────────────────────
    print(f"\n  {_bold('─' * 50)}")
    print(f"  {_bold('Review complete')}")
    print(f"  {_green(f'✓ Done   : {done_count}')}")
    print(f"  {_yellow(f'→ Later  : {later_count}')}")
    print(f"  {_dim(f'  Skipped : {skip_count}')}")
    if quit_early:
        remaining = total - done_count - later_count - skip_count
        print(f"  {_red(f'  Quit early ({remaining} not reviewed)')}")
    print(f"  {_bold('─' * 50)}\n")


# ──────────────────────────────────────────────────────────────────────────────
#  ENTRY POINT
# ──────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":

    # Parse --list flag
    filter_key = None
    if "--list" in sys.argv:
        idx = sys.argv.index("--list")
        if idx + 1 < len(sys.argv):
            filter_key = sys.argv[idx + 1]

    try:
        if "--summary-only" in sys.argv:
            run_summary(filter_list_key=filter_key)
        else:
            run_review(filter_list_key=filter_key)
    except KeyboardInterrupt:
        print("\n\n  [Interrupted]")
        sys.exit(0)
    except Exception as e:
        print(f"\n  ✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
