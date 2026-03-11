"""
Adhoc To-Do Agent
-----------------
Interactive helper for quickly brain-dumping tasks into Microsoft To-Do.

Flow:
1) Ask what to add
2) Load current incomplete tasks
3) Ask Gemini to extract atomic tasks + best list placement
4) Skip duplicates
5) Add new tasks to MS To-Do
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.shared.gemini_client import get_model
from agent_tools.tasks.ms_todo import (
    add_task,
    ensure_lists_exist,
    get_all_incomplete_tasks,
    task_exists,
)

_PROFILE_PATH = ROOT / "agents" / "intel_agent" / "profile.json"


def _load_list_names() -> dict[str, str]:
    with open(_PROFILE_PATH, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("ms_todo_lists", {})


def _strip_fences(text: str) -> str:
    out = text.strip()
    if out.startswith("```"):
        lines = out.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        out = "\n".join(lines).strip()
    return out


def _build_prompt(
    raw_input: str,
    list_names: dict[str, str],
    existing_tasks: list[dict],
) -> str:
    existing_titles = [t.get("title", "").strip() for t in existing_tasks if t.get("title")]
    existing_lines = "\n".join(f"- {t}" for t in existing_titles[:150]) or "- (none)"
    list_lines = "\n".join(f'- "{k}": "{v}"' for k, v in list_names.items())

    return f"""You convert a user's brain dump into Microsoft To-Do tasks.

Today: {date.today().isoformat()}

Allowed To-Do list keys:
{list_lines}

Current INCOMPLETE task titles (avoid duplicates):
{existing_lines}

User input:
{raw_input}

Return ONLY valid JSON with this schema:
{{
  "should_stop": true/false,
  "reason": "short reason",
  "tasks": [
    {{
      "title": "task title",
      "body": "optional note",
      "list_key": "one allowed key",
      "due_date": "YYYY-MM-DD or null",
      "importance": "low|normal|high"
    }}
  ]
}}

Rules:
- Set should_stop=true ONLY when the user explicitly says they want to stop or add nothing
  (examples: "nothing", "nothing to add", "skip", "never mind", "done", "exit").
- If the user writes an imperative like "check", "clean", "finish", "update", "renew", treat it as a task.
- Task titles must be specific and actionable.
- Split combined statements into separate tasks.
- Do not produce tasks that duplicate or closely match existing incomplete tasks.
- Use "look_into" if unsure about list placement.
- Do not output any markdown or commentary.
"""


def _parse_candidates(raw_input: str, list_names: dict[str, str], existing_tasks: list[dict]) -> dict:
    model = get_model()
    prompt = _build_prompt(raw_input, list_names, existing_tasks)
    response = model.generate_content(
        prompt,
        generation_config={
            "temperature": 0.1,
            "max_output_tokens": 2048,
        },
    )
    raw = _strip_fences((response.text or "").strip())
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("Gemini did not return a JSON object.")
    return parsed


def _validate_tasks(raw_tasks: list, allowed_keys: set[str]) -> list[dict]:
    validated: list[dict] = []
    for item in raw_tasks:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        if not title:
            continue

        list_key = str(item.get("list_key", "look_into")).strip()
        if list_key not in allowed_keys:
            list_key = "look_into"
        if list_key not in allowed_keys and allowed_keys:
            list_key = next(iter(allowed_keys))

        body = str(item.get("body", "")).strip()
        importance = str(item.get("importance", "normal")).strip().lower()
        if importance not in {"low", "normal", "high"}:
            importance = "normal"

        due_date = item.get("due_date")
        if due_date is not None:
            due_date = str(due_date).strip()
            if not due_date:
                due_date = None
        if due_date is not None and not re.match(r"^\d{4}-\d{2}-\d{2}$", due_date):
            due_date = None

        validated.append(
            {
                "title": title,
                "body": body,
                "list_key": list_key,
                "importance": importance,
                "due_date": due_date,
            }
        )
    return validated


def run(user_text: str | None = None) -> int:
    print("\n" + "=" * 58)
    print("  Adhoc To-Do Agent")
    print("=" * 58)

    print("\nLoading To-Do lists and incomplete tasks...")
    list_ids = ensure_lists_exist()
    existing_tasks = get_all_incomplete_tasks()
    list_names = _load_list_names()
    allowed_keys = set(list_names.keys()) or set(list_ids.keys())

    print(f"  - Incomplete tasks loaded: {len(existing_tasks)}")
    print(f"  - Lists available: {len(list_ids)}")

    total_added = 0
    total_skipped_dupe = 0
    total_failed = 0

    text = (user_text or "").strip()
    first_prompt = True

    while True:
        if not text:
            prompt = "What should I add to your To-Do list?\n> " if first_prompt else "Anything else to add? (press Enter to finish)\n> "
            try:
                text = input(prompt).strip()
            except (EOFError, KeyboardInterrupt):
                print("\n[Adhoc To-Do] Cancelled.")
                return 130
        first_prompt = False

        if not text:
            break

        print("\nParsing your input with Gemini...")
        try:
            parsed = _parse_candidates(text, list_names, existing_tasks)
        except Exception as exc:
            print(f"Could not parse task candidates from Gemini: {exc}")
            total_failed += 1
            text = ""
            continue

        should_stop = bool(parsed.get("should_stop", False))
        reason = str(parsed.get("reason", "")).strip()
        raw_tasks = parsed.get("tasks", [])
        validated_tasks = _validate_tasks(raw_tasks if isinstance(raw_tasks, list) else [], allowed_keys)

        if should_stop:
            print(reason or "Nothing to add.")
            break

        if not validated_tasks:
            print("No valid tasks were extracted from that entry.")
            text = ""
            continue

        added = 0
        skipped_dupe = 0
        failed = 0

        print("\nAdding tasks...")
        for task in validated_tasks:
            title = task["title"]
            if task_exists(existing_tasks, title):
                print(f"  - SKIP duplicate: {title}")
                skipped_dupe += 1
                continue

            list_key = task["list_key"]
            list_id = list_ids.get(list_key) or list_ids.get("look_into")
            if not list_id:
                print(f"  - FAIL no list id available for: {title}")
                failed += 1
                continue

            try:
                add_task(
                    list_id=list_id,
                    title=title,
                    body=task["body"],
                    due_date=task["due_date"],
                    importance=task["importance"],
                )
                existing_tasks.append({"title": title})
                print(f"  - ADD [{list_key}] {title}")
                added += 1
            except Exception as exc:
                print(f"  - FAIL {title}: {exc}")
                failed += 1

        total_added += added
        total_skipped_dupe += skipped_dupe
        total_failed += failed

        print("\n" + "-" * 58)
        print(f"Added: {added} | Skipped duplicates: {skipped_dupe} | Failed: {failed}")
        print("-" * 58)
        text = ""

    print("\n" + "=" * 58)
    print(f"Session totals -> Added: {total_added} | Skipped duplicates: {total_skipped_dupe} | Failed: {total_failed}")
    print("=" * 58 + "\n")
    return 1 if total_failed else 0


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Interactive ad-hoc Microsoft To-Do task entry.")
    parser.add_argument(
        "--text",
        type=str,
        default="",
        help="Optional single-shot input instead of interactive prompt.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    try:
        raise SystemExit(run(user_text=args.text or None))
    except KeyboardInterrupt:
        print("\n[Adhoc To-Do] Cancelled.")
        raise SystemExit(130)
