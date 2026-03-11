# Adhoc To-Do Agent

Quick interactive brain-dump agent for Microsoft To-Do.

Run:

```bash
python agents/adhoc_todo_agent/agent.py
```

Optional one-shot input:

```bash
python agents/adhoc_todo_agent/agent.py --text "I need to do x y and z today"
```

What it does:

1. Prompts for what you want to add
2. Loads current incomplete To-Do tasks
3. Uses Gemini to extract task candidates and list placement
4. Skips duplicates against incomplete tasks
5. Adds remaining tasks to the right MS To-Do lists

