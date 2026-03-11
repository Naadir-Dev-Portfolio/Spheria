# CLAUDE.md — ESO AI Continuity Briefing
> Read this first. Single source of truth for any AI picking up ESO development.
> Updated after every major session.

---

## What Is ESO?

**Echo Sphere One** — a personal AI operating system built by Theodore.

Not just an agent project. A complete personal platform:
- **Finance Dashboard** — PyQt6, bank/CC data via Excel Power Query → Access DB → charts
- **Health Dashboard** — weight, sleep, activity, nutrition, BP, ECG from Samsung Health
- **Market Ticker** — live prices
- **Spheria** — desktop AI chat widget (tool-calling architecture, working)

Agents layer on top of existing data pipelines. They ADD intelligence — they don't replace anything.

Full architecture: `docs/ARCHITECTURE.md`

---

## Current State (Last Updated: March 2026)

### ✅ Built and Working

| Component | Location | Notes |
|-----------|----------|-------|
| Intel Agent | `agents/intel_agent/` | Full run. Time-aware modes. Brief + tasks + alerts + summary in one Gemini call. |
| Brief tool | `agent_tools/brief/brief_writer.py` | CSV log only. `build_brief_html()` accepts optional `summary=` param. |
| Email send | `agent_tools/email/outlook_email.py → send_email()` | Reusable by any agent. Requires `Mail.Send` on Azure app. |
| Email read (Outlook) | `agent_tools/email/outlook_email.py → get_unread_emails()` | Noise-filtered. Rightmove/Zoopla property URL extraction built in. |
| Calendar read/write | `agent_tools/calendar/outlook_calendar.py` | `get_upcoming_events()` + `create_event()` both working. `Calendars.ReadWrite` scope. |
| MS To-Do | `agent_tools/tasks/ms_todo.py` | Read, write, delete, duplicate check. |
| Notifications | `agent_tools/notifications/windows_toast.py` | Windows toast + terminal fallback. |
| News feeds | `agent_tools/news/news_feeds.py` | 45 RSS feeds. Keyword scoring + Gemini summarisation + fallback queue. |
| YouTube | `agent_tools/video/youtube.py` | 23 channels. Transcript fetch + Gemini summary. Fallback queue. |
| Jobs | `agent_tools/jobs/jobs.py` | Indeed/CV-Library/Totaljobs. Keyword scoring, threshold filter. |
| Shared model config | `agent_tools/shared/eso_models.py` | `FLASH` + `CAPABLE` constants (both = `gemini-2.5-flash-lite`). Single source of truth. |
| Shared creds config | `agent_tools/shared/eso_config.py` | `get_creds_dir()` — env var → config.json → hardcoded fallback. |
| Food Agent | `agents/food_agent/agent.py` | Natural language food logging to FatSecret. `--quick` mode. |
| Schedule Agent | `agents/schedule_agent/agent.py` | Full implementation. Duration parser, free-slot finder, Gemini brain. `--dry-run` flag. |
| **Spheria chat widget** | `spheria/widget_spheria.py` | **PRIMARY ENTRY POINT.** Chat window. Auto-launches orb at startup. Logo TTS/clear, ServerDot, food agent subprocess. |
| Spheria orb window | `spheria/widget_spheria_orb.py` | **Sole orb implementation.** SpheriaOrbWindow, OrbBackend, TeeStdout. Sparkle canvas, static logo, tilted orbital rings, muted state colors. Launched by widget_spheria.py. |
| Spheria state | `spheria/spheria_state.py` | Singleton state bridge. Any code can set state/log — orb reacts. Fire-and-forget if no UI running. |
| Agent runner | `spheria/agent_runner.py` | Wraps agent runs with SpheriaState hooks. Async wrappers for background execution. |
| Spheria server | `spheria/server.py` | FastAPI local server stub. Off by default. Toggle via ServerDot. |
| Function calls | `spheria/function_calls/` | Health, finance, other functions. Wired into Spheria's Gemini prompt. |

### 🔲 Not Started (Priority Order)

1. **Health Agent** — weekly brief from `health_data.csv`
2. **Notion Agent** — research/learning plans to Notion
3. **GitHub Agent** — portfolio maintenance

---

## Credentials

All at: `C:\Users\Studio\Documents\Echo Sphere One\Main\gui\extensions\keys\spheria_credentials\` (or override via `ESO_CREDS_DIR` env var / `config.json`)

| File | Purpose |
|------|---------|
| `gemini.json` | `{"api_key": "..."}` |
| `ms_graph_token_cache.bin` | Outlook + Calendar + To-Do (created by `auth.py`) |
| `azure_app.json` | MS Graph app client ID + tenant |
| `gmail_token.json` | Gmail OAuth token (created by `auth_gmail.py`) |
| `gmail_credentials.json` | Gmail app credentials (from Google Cloud Console) |
| `fatsecret.txt` | FatSecret OAuth 1.0a consumer key/secret |
| `fatsecret_token.json` | FatSecret user access token (created by food agent `auth.py`) |

---

## Key Technical Decisions & Gotchas

### Gemini Models
- **FLASH** = `gemini-2.5-flash-lite` — fast, cheap, high rate limits. Default for all tasks.
- **CAPABLE** = `gemini-2.5-flash-lite` — currently an alias to FLASH for cost control. Upgrade to `gemini-2.5-flash` if a task genuinely needs stronger reasoning.
- Both confirmed working as of Feb 2026 with billing enabled.
- `gemini-2.0-flash` and `gemini-1.5-flash` both return 404 on this account — do not use.
- All model names centralised in `agent_tools/shared/eso_models.py`. Never hardcode a model string anywhere else.
- Check available models: `python agent_tools/shared/list_gemini_models.py`
- Intel brain uses `max_output_tokens: 8192` and `temperature: 0.2` for deterministic output.

### Intel Agent — Architecture
- **Agent tools are dumb.** `agent_tools/` = fetch, filter, format. No AI except lightweight pre-summaries.
- **Agents are smart.** Agents call tools, feed Gemini, take action. No agent calls another agent.
- `profile.json` lives in `agents/intel_agent/` only. Schedule agent imports from there — no copies.
- Tool toggles (`USE_CALENDAR`, `USE_NEWS`, etc.) at the top of `agent.py` — set False to skip a source.
- `--force-tasks` flag overrides evening mode suppression (useful for testing).
- `--preview` flag builds full Gemini payload without calling the API.

### Intel Agent — Time-Aware Modes
- Before 12:00 → **morning**: full run, tasks written to MS To-Do
- 12:00–16:59 → **midday**: full run, tasks written to MS To-Do
- 17:00+ → **evening**: Gemini runs, brief + alerts fire, tasks NOT written
- Override with `--force-tasks` when testing outside normal hours.

### Intel Agent — Gemini Output
Single JSON object:
```json
{
  "brief": "Full intelligence report in plain prose",
  "tasks": [{"title": ..., "body": ..., "list_key": ..., "due_date": ..., "importance": ...}],
  "alerts": [{"title": ..., "message": ...}]
}
```
`generate_tasks()` kept as deprecated alias for backward compat.

### Brief Email
- `brief_email` set in `agents/intel_agent/profile.json → communication.brief_email`
- `agent.py` reads it, builds HTML via `build_brief_html()`, calls `send_email()` separately
- `brief_writer.py` is CSV-only — no email logic. Email is the agent's concern, not the tool's.
- Sender display name shows as your account name (MS Graph limitation with delegated auth).
- Subject prefixed `[ESO Agent]` for easy inbox filtering.

### MS Graph Scopes (auth.py)
Current: `Tasks.ReadWrite`, `Mail.Read`, `Mail.Send`, `Calendars.ReadWrite`
Re-run `python agents/intel_agent/setup/auth.py` any time scopes change.

### Property Email URL Extraction
- `outlook_email.py` fetches full HTML body for emails from property domains.
- Domain matching uses `endswith()` to catch subdomains (e.g. `email.rightmove.co.uk`).
- HTML is URL-decoded before regex to catch tracking redirect links.
- Extracted URLs flow through to Gemini payload → mandatory property task rule fires.

### Spheria UI Layer
- **Primary entry point**: `spheria/widget_spheria.py` — chat window. Auto-launches the orb (`widget_spheria_orb.py`) at startup.
- **Two windows**: chat widget + orb open together, positioned relative to each other on first launch; each saves its own position for subsequent sessions.
- **SpheriaState** is the bridge between backend code and the orb. Import: `from spheria.spheria_state import spheria_state`.
- SpheriaState is **fire-and-forget** — if the orb isn't running, calls are no-ops. Agents/tools never depend on it.
- `TeeStdout` (in `widget_spheria_orb.py`) intercepts `sys.stdout/stderr` — anything printed while the widget is running appears in the orb terminal.
- **Function calls** (`spheria/function_calls/`) are the legacy Spheria functions (health, finance, other). These have Windows-specific dependencies (pycaw, Pillow). They're wired into the chat widget's Gemini prompt, not the agents.
- Gemini in `widget_spheria.py` uses `FLASH` model. Agent runs use whatever model they normally use.

### Spheria Widget — Key Design Details
- **Sleep/wake**: `SLEEP_TIMEOUT_MS = 2 * 60 * 1000` (2 min). On idle → `windowOpacity` animates to `SLEEP_OPACITY = 0.08`, orb → `sleeping`. Any interaction (hover, keypress, new response) → animate back to 1.0, orb → `idle`. Both constants at module top of `widget_spheria.py`.
- **Logo clicks**: Single click = read last response aloud (TTS). Double click = clear orb terminal + response area. Disambiguation via `DOUBLE_CLICK_MS = 250` QTimer.
- **ServerDot**: Tiny painted circle (10px) next to "SPHERIA AI". Dark red = off, green = on. Toggles FastAPI server via `spheria/server.py`. Tooltip shows state.
- **Interactive agents** (food agent): `run_food_agent()` spawns subprocess with `stdin=PIPE, stdout=PIPE`. Input box routes to subprocess stdin. `ProcReaderThread` streams stdout to orb terminal. `_on_interactive_done()` resets placeholder.
- **Thread safety**: `executing_signal` pattern — `AIProcessingThread` emits signal before calling `execute_fn`. Main thread slot `_on_executing_function()` handles orb state. `_execute_function()` is pure Python with zero Qt calls.
- **Terminal per-line fade**: Each orb terminal line is a separate `<div>` pill. Individual `setTimeout` fades after `LINE_LINGER_MS = 10000` ms. Max 80 lines (trimmed FIFO).
- **Server**: `spheria/server.py` — FastAPI stub. Off by default. Endpoints: `GET /api/status`, `POST /api/query`, `POST /api/trigger/{agent}`, `WS /api/stream`. Wire to mobile app in a future session. Requires `pip install fastapi uvicorn`.

### FatSecret API
- Use **OAuth 1.0a** for ALL diary operations. OAuth 2.0 only covers food database search.
- Auth endpoints: `authentication.fatsecret.com` (NOT `www.fatsecret.com`)
- `meal` param: pass `"Breakfast"` / `"Lunch"` / `"Dinner"` / `"Snack"` as strings — NOT integers.
- `date` param: integer days since Jan 1 1970.

---

## How To Run Things

### Spheria (Desktop Widget)
```bash
# ── PRIMARY: chat widget — also auto-launches the orb window ────────────
python spheria/widget_spheria.py

# Standalone orb (visual testing only — normally launched automatically)
python spheria/widget_spheria_orb.py

# Support / testing
python spheria/spheria_state.py        # test SpheriaState bridge
python spheria/agent_runner.py         # test agent runner imports
python spheria/server.py               # run FastAPI server standalone (needs fastapi+uvicorn)
```

### Intel Agent
```bash
# Standard run (time-aware)
python agents/intel_agent/agent.py

# Force tasks to be written regardless of time (testing)
python agents/intel_agent/agent.py --force-tasks

# Preview — builds full Gemini payload, no API calls, opens file
python agents/intel_agent/agent.py --preview

# Preview with tasks forced (evening testing)
python agents/intel_agent/agent.py --preview --force-tasks
```

### Individual Tool Tests
```bash
python agent_tools/calendar/outlook_calendar.py          # read events + create test event
python agent_tools/email/outlook_email.py                # read emails (normal)
python agent_tools/email/outlook_email.py --preview      # kept vs dropped with reasons
python agent_tools/email/outlook_email.py --send-test    # send test email (set TEST_RECIPIENT first)
python agent_tools/email/gmail.py --preview
python agent_tools/news/news_feeds.py --preview
python agent_tools/video/youtube.py --preview
python agent_tools/jobs/jobs.py --preview
python agent_tools/brief/brief_writer.py                 # CSV log + HTML builder test
```

### Setup & Auth
```bash
python agents/intel_agent/setup/auth.py            # MS Graph auth (run once, or when scopes change)
python agents/intel_agent/setup/test_connection.py # 6-test suite: To-Do + Calendar read/write
python agents/intel_agent/setup/auth_gmail.py      # Gmail auth (run once)
```

### Food Agent
```bash
python agents/food_agent/agent.py --quick          # log today's food
python agents/food_agent/agent.py --quick --date 2026-02-24
python agent_tools/food/fatsecret.py diary 2026-02-24
python agent_tools/food/fatsecret.py search "scrambled eggs"
```

---

## Session Notes

**Feb 2026 — Session 1** — Food agent built from scratch.
Spent significant time debugging FatSecret OAuth (wrong endpoints, auth header vs body/query). Key: meal must be string "Breakfast" not integer 0.

**Feb 2026 — Session 2** — Intel agent + full tools layer built.
Renamed `todo_agent` → `intel_agent`. Central creds config (`config.json` + `eso_config.py`). All tools refactored. Time-aware run modes. Brief + tasks + alerts in single Gemini call. Windows toast notifications. Brief email via `Mail.Send`.

**Feb 2026 — Session 4** — Schedule agent built.
- `agents/schedule_agent/agent.py` — full implementation. Duration parser (`parse_duration()`), free-slot finder (`find_free_slots()`), Gemini brain (`build_schedule()`), full run loop. `--dry-run` flag for preview.
- Scheduling respects: work hours (08:00–16:00), workout block at 16:15 (guarded 16:00–17:30), morning window (06:30–work_start), evening window (work_end–16:00 + 17:30–22:30), weekends (full day).
- Tasks must have `(Nmin)` in the title to be schedulable — tasks without are reported but skipped.
- Uses CAPABLE model for scheduling decisions.
- `CLAUDE.md` updated. Schedule agent README rewritten.

**Feb 2026 — Session 3** — Major refactor + hardening.
- `eso_models.py` — centralised model config. FLASH for summaries, CAPABLE for main intel.
- `gemini_brain.py` — switched to CAPABLE. `max_output_tokens: 8192`. `temperature: 0.2`. Fixed JSON truncation bug (brief was being cut off mid-string). Partial recovery fallback added. Property listing task rule made mandatory.
- `agent.py` — tool toggles (`USE_CALENDAR` etc). `--force-tasks` flag. Email step separated from brief writing.
- `brief_writer.py` — stripped to CSV logger only. `build_brief_html()` and email step moved to agent.
- `outlook_email.py` — `send_email()` made reusable. `--send-test` flag added. Subdomain matching fixed (`endswith`). Rightmove URL regex expanded (more URL patterns, URL-decode for tracking links). `TEST_RECIPIENT` config var.
- `outlook_calendar.py` — `create_event()` implemented. `Calendars.ReadWrite` scope. `__main__` block tests read + write.
- `auth.py` — `Calendars.Read` → `Calendars.ReadWrite`.
- `test_connection.py` — expanded to 6 tests: To-Do read/write + Calendar read/write.
- `profile.json` — `brief_email` added to `communication` section.
- Schedule Agent unblocked: `create_event()` now exists, ready to implement the scheduling brain.

**Feb 2026 — Session 6** — Restored correct two-window architecture, quick wins, brief summary.
- `eso_models.py` — CAPABLE changed to `gemini-2.5-flash-lite` (matches FLASH). Both models now Flash Lite for cost control.
- `gemini_brain.py` — Added `"summary"` field to Gemini JSON output schema. 3–5 sentences, under 100 words. Extracted alongside brief with fallback (first 2 sentences). Returns `{"summary": ..., "brief": ..., "tasks": ..., "alerts": ...}`.
- `agents/intel_agent/profile.json` — Added `"agents": {"chain_schedule_agent": false}` section. `version` → `4.1`.
- `agents/intel_agent/agent.py` — Reads `chain_schedule_agent` flag via `_get_profile_agents_flag()`. If true and not evening, runs `schedule_agent.agent.run()` after intel run. Email subject includes `summary[:80]` preview. `build_brief_html` now called with `summary=summary`.
- `agent_tools/brief/brief_writer.py` — `build_brief_html()` gets new `summary: str = ""` parameter. Renders a blue "TL;DR" box above the full brief when summary is non-empty.
- `spheria/spheria_orb.py` — Embeddable orb module. Exports: `OrbWidget`, `TeeStdout`, `OrbBackend`, `TransparentPage`, `TransparentWebView`, `ORB_HTML`. Per-line terminal divs with pill backgrounds (17px font, `border-radius: 24px`). `min(vw,vh)` scene keeps sphere circular. `LINE_LINGER_MS = 10000` per-line fade. No window management — imported by `widget_spheria_orb.py`.
- `spheria/widget_spheria_orb.py` — Standalone orb window (`SpheriaOrbWindow`). Wraps `OrbWidget`. Default 500×500. Position saved per session. `init_stdout()` sets up `TeeStdout` redirect. Launched automatically by `widget_spheria.py`.
- `spheria/widget_spheria.py` — **NEW PRIMARY ENTRY POINT.** Chat widget (original layout). Auto-launches orb at startup. Logo single/double click disambiguation (250ms). Food agent subprocess fix (`text=True`, `PYTHONUNBUFFERED=1`, `cwd=_PROJECT_ROOT`). `ProcReaderThread` streams subprocess output to orb. ServerDot for mobile server toggle. Key constants: `SLEEP_TIMEOUT_MS`, `SLEEP_OPACITY`, `WAKE_OPACITY`, `DOUBLE_CLICK_MS`.
- `spheria/server.py` — FastAPI server stub. `start_server()` / `stop_server()` called by `ServerDot`. Endpoints: status, query, trigger/{agent}, WebSocket stream. Requires `pip install fastapi uvicorn`. Off by default.
- `spheria/__init__.py` — Updated to reflect new module structure.

**Feb 2026 — Session 5** — Spheria UI layer built. Project relocated.
- Project moved to final location: `C:\Users\Studio\Documents\Echo Sphere One\Main\gui\extensions\SPHERIA 2.0`
- Credentials moved to: `C:\Users\Studio\Documents\Echo Sphere One\Main\gui\extensions\keys\spheria_credentials`
- `config.json` + `eso_config.py` updated to point to new creds location.
- `spheria/spheria_state.py` — singleton state bridge. Any code can `spheria_state.set("thinking")` and the orb reacts. Fire-and-forget if no UI running.
- `spheria/widget_spheria_orb.py` — 800px 3D frosted-glass sphere with wobbly fluid dynamics. Reactive state-driven colour changes (idle/thinking/searching/success/error/etc). Floating centred terminal shows agent stdout/stderr. Built from Theodore's concept design. *(Refactored in Session 6 into standalone `SpheriaOrbWindow`.)*
- `spheria/widget_spheria_ai.py` — chat widget built in Session 5. Replaced `credentials.ini` with shared `gemini_client.py`. Fixed function_calls import path. Logo clickable to toggle orb. *(Renamed and refactored in Session 6 → `widget_spheria.py`. File deleted.)*
- `spheria/agent_runner.py` — wraps agent.run() with SpheriaState hooks. Agents don't know about the UI. `run_intel_agent()` and `run_schedule_agent()` with async variants for background threads.
- `spheria/__init__.py` — package init.
- Old `spheria_functions/` import path updated to `spheria/function_calls/`.
- Architecture rules maintained: tools don't depend on agents, SpheriaState is fire-and-forget, profile.json stays single source in intel_agent.

**Mar 2026 — Session 7** — Subprocess piping hardening, food agent fix, full housekeeping sweep.

*Subprocess / orb terminal fixes (all in `spheria/widget_spheria.py`):*
- **ProcReaderThread rewritten** — switched from `readline()` (blocks on newlines) to `read1(4096)` on the binary buffer. This captures `input()` prompts which have no trailing newline. UTF-8 decode with incomplete-sequence trim loop handles multi-byte chars split across chunks. Partial text (prompts) emitted immediately; complete lines emitted on `\n`.
- **Unicode encoding fix for schedule agent** — `_start_background_agent` Popen now passes `encoding="utf-8"` and `-u` flag. Root cause: schedule agent's first print `"═" * 60` (U+2550) is valid UTF-8 but undefined in Windows cp1252; mismatch caused silent `UnicodeDecodeError` and thread exit before any output appeared.
- **Same encoding fix for food agent** — `_start_food_agent` Popen also updated with `encoding="utf-8"` and `-u`.
- **ANSI escape stripping** — Added `_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[mGKHF]")` module constant. Food agent uses colour codes (`\033[1m`, `\033[36m` etc.) that render as garbage in the orb HTML terminal. Stripped in `_push_to_orb` before display.
- **`_bg_agent_active` flag** — Tracks whether a background agent is currently running. Error keyword detection in `_push_to_orb` now resets orb to `"searching"` (not `"idle"`) when agent is still active. `_on_background_done` sets flag False and transitions to `"idle"`. Prevents premature green→idle flash when intel agent hits a non-fatal error mid-run.

*Food agent fix (`agents/food_agent/agent.py`):*
- **Infinite loop in `--quick` mode fixed** — After successfully logging food, agent looped back to "What did you eat?" due to unconditional `continue`. Fix: snapshot `_logged_before = len(logged_this_session)` before processing; `break` if something was logged, `continue` if nothing logged (parse fail / no match / user cancelled).

*Housekeeping sweep:*
- **`tools/` → `agent_tools/`** — Entire directory renamed. 20 Python files updated (`from tools.` → `from agent_tools.`) via global replace. All README and markdown files updated. Prose in CLAUDE.md updated. Purpose: `agent_tools/` makes clear these tools are exclusively for agents; Spheria calls agents, not tools directly.
- **`function_calls` relocated** — Moved from `tools/function_calls/` → `spheria/function_calls/`. These are Spheria-specific callable functions (health, finance, other), not agent tools. `widget_spheria.py` path string updated accordingly.
- **Files deleted** — `ESO_ARCHITECTURE_MAP.html` (root, stale snapshot), 5 preview `.txt` files (`*_preview_*.txt`), `run.log`, `spheria_widget.json` (stale position), `widget_spheria_ai.json` (stale position for deleted file), `agents/github_agent/` (empty stub dir), `agents/notion_agent/` (empty stub dir).
- All README files reviewed and path references updated to reflect `agent_tools/`.

**Mar 2026 — Session 8** — Windows Task Scheduler automation, orb scheduled-run detection, orb visual redesign.

*Windows Task Scheduler setup:*
- `agents/intel_agent/run_agent.bat` — rewritten: correct Python path (`C:\Program Files\Python313\python.exe`), `PYTHONUTF8=1`, `-u` flag, date-stamped log files (`logs/intel_agent_YYYY-MM-DD.log`), 7-day log rotation via `forfiles /d -7`. All 3 daily runs (09:00, 14:30, 19:30) append to same day's file.
- `agents/intel_agent/run_hidden.vbs` — NEW. Runs bat with window style 0 (hidden). Task Scheduler points at VBScript, not bat directly. Prevents CMD flash.
- `agents/intel_agent/agent.py` — Added `sys.stdout/stderr.reconfigure(encoding="utf-8", errors="replace")` at startup for Unicode safety in scheduled/piped contexts.
- Task Scheduler commands: `schtasks /create /tn "ESO\Intel Agent - Morning" /sc DAILY /st 09:00 /tr "...run_hidden.vbs"` (+ Midday 14:30, Evening 19:30).

*Orb scheduled-run auto-detection (`spheria/widget_spheria.py`):*
- `LogTailThread` — QThread that tails today's intel agent log file from a given byte offset. Emits `line_ready` per line. Breaks on `"END "` marker (bat completion signal). 60s idle safety fallback.
- `_check_scheduled_run()` — 5s QTimer polling `logs/intel_agent_YYYY-MM-DD.log` size. If file grew since last check (and no manual run is active), attaches `LogTailThread` and sets orb to `"searching"`. `_last_log_size` initialised to current file size at startup — prevents replaying past runs.
- `_on_scheduled_run_done()` — resets orb to `idle` after log tail completes.
- `_push_to_orb` updated: detects `^c`/`keyboardinterrupt` keywords in log stream → stops tail thread, flashes error, resets to idle cleanly.

*Orb visual redesign (`spheria/widget_spheria_orb.py`):*
- **`spheria_orb.py` deleted** — was entirely unused. `widget_spheria.py` imports `SpheriaOrbWindow` from `widget_spheria_orb.py` directly; `spheria_orb.py`'s `OrbWidget` was never imported by anything.
- **Logo now completely static** — removed all JS animation from logoImg. No hue-rotate, no drift, no scale, no rotation. Logo is a pure CSS static element. Only the rings and orb itself animate.
- **Sparkle particle system (canvas)** — 72 particles in two zones: inner (0.25–0.75 R) and atmospheric (0.82–1.18 R). Each orbits at its own speed/direction, twinkles via sine wave, rendered as radial-gradient glow dots. Intensity scales with energy but never fully disappears at idle.
- **Tilted orbital rings** — ring-a: `rotateX(72deg)` (horizontal tilt, 18s CW), ring-b: `rotateY(68deg)` (vertical tilt, 28s CCW), ring-c: flat dashed (40s CW), ring-outer: large outer glow ring (55s CCW). All always visible with base opacity `calc(0.12–0.22 + energy * 0.20–0.28)` — not gated to near-zero at idle.
- **Muted state colors & energy values** — idle:0.12, listening:0.28, thinking:0.42, searching:0.52, speaking:0.65, success:0.45, error:0.72, sleeping:0.02. Prevents jarring color changes.
- **Gentler wobble** — `fluidWobble` animation stretched to 16s (was 9s), border-radius deltas reduced.
- **Response text** — bumped from 15pt → 18pt in `widget_spheria.py`.
- `spheria/__init__.py` — updated to remove `spheria_orb.py` reference.

**Mar 2026 — Session 9** — Orb inner-sphere enhancement, UI polish pass.

*Orb visual enhancements (`spheria/widget_spheria_orb.py`):*
- **Logo opacity** reduced `0.07` → `0.03` (barely visible watermark, lets inner sphere effects dominate).
- **Inner sphere layer** added — `.sphere-inner` (inset 6%, `overflow: hidden`) clips two new sub-elements:
  - `.inner-light` — 60% wide blurred radial-gradient white blob, drifts around the interior via `innerLightDrift` (22s alternate). Creates the moving internal glow the user wanted.
  - `.inner-glow` — energy-reactive colour bloom (`calc(0.10 + energy * 0.22)` opacity), pulsing via `innerGlowPulse` (9s). Tints the inside of the orb with the current state colour.
- **Spherical shine enhanced** — `.spherical-shine` now uses dual radial-gradients: primary top-left highlight (62% peak → 0% at 42%) + secondary bottom-right edge shimmer. `box-shadow` inner glow strengthened. Creates a much more convincing glass-sphere surface.
- **Glass orb inner glow boosted** — `inset box-shadow` opacity raised: `0.06 + energy*0.14` → `0.12 + energy*0.24`. Added secondary white inset glow. Outer glow also increased.
- **Ring shine dot tightened** — `dotRadius` changed from `scene_half * 0.97` → `0.93`, placing the shine dot right on/inside the outer ring edge (ring-outer-wrap inset 3% puts its edge at ~94% of scene half).
- **z-index ordering maintained** — sphere-inner (5), logo-clip (6), spherical-shine (7), console (10). Shine stays above logo, below terminal text.

*Widget UI polish (`spheria/widget_spheria.py`):*
- **Logo PNG size** `44×44` → `64×64` — more prominent logo at top of chat widget.
- **Input font** `16pt` → `17pt` (CSS also updated: `16px` → `17px`).
- **Response font** `18pt` → `16pt` (slightly smaller for visual balance).
- **Response scroll area height** `100px` → `160px` (taller text area).
- **Scrollbar removed** — `SCROLLBAR_QSS` sets `QScrollBar:vertical { width: 0; }`. `Qt.ScrollBarPolicy.ScrollBarAlwaysOff` policy set. Mouse-wheel scrolling still works.
- **ServerDot text removed** — `self._server_label` widget and its `"offline"/"online"` text completely removed. Just the painted dot remains, centred.
- **Space above server dot** — `main.addSpacing(8)` added above the dot row for breathing room.
- **Window default height** `220` → `280` to accommodate the taller response area.
- `_on_server_toggled` — text update line removed (label gone).

**Mar 2026 — Session 10** — Gmail fix, orb audio visualiser, shine wander, music/speech detection, beat sync overhaul.

*Gmail credentials fix (`agents/intel_agent/setup/auth_gmail.py`):*
- `auth_gmail.py` had stale hardcoded path `C:\Users\Studio\Desktop\Creds`. Fixed to use `get_creds_dir()` from `eso_config.py`. Now both `auth_gmail.py` and `gmail.py` resolve the same directory.
- Added `RefreshError` handling: if token is fully revoked, catches `google.auth.exceptions.RefreshError` during `creds.refresh()` and falls through to full browser OAuth flow instead of crashing.

*Audio visualiser — final architecture (`spheria/widget_spheria_orb.py`):*
- **`AudioCaptureThread`** — `QThread` using `pyaudiowpatch` WASAPI loopback. 3-method device detection: `get_default_wasapi_loopback()` helper → WASAPI enum → first loopback fallback. Emits `(rms_n, bass_n, hi_ratio)` at ~86 fps (CHUNK=512 @ 44100 Hz).
- **`AUDIO_ENABLED = True`** — module-level flag. Set `False` to skip the audio thread and save CPU.
- **Stereo → mono mixdown** — WASAPI loopback is almost always stereo. `samples = (samples[0::2] + samples[1::2]) * 0.5` done *before* FFT. Without this, the FFT runs on interleaved [L,R,L,R,...] samples at 2× the real sample rate — bass bin positions are completely wrong.
- **n² FFT normalisation** — `numpy.fft.rfft` is unnormalised (magnitude ∝ N/2 per bin, energy ∝ N²). `bass_energy = mean(fft[:bass_bins]²) / (n*n)`. Without this, all values clip to 1.0 and ratio detection can't work.
- **`AUDIO_BASS_SCALE = 4.0`** — after n² normalisation and mono mixdown, typical music sits in 0.02–0.80 range. 4.0 is the correct scale — 25.0 (earlier value) still caused clipping.
- **Music vs speech detection** — `hi_ratio = energy(4kHz+) / total_energy`. Speech tops out at ~3 kHz; music (cymbals, reverb) extends above 4 kHz. JS: `musicScale = max(0.5, min(1.0, hi_ratio * 6.0))`. 50% floor so bass-heavy music still reacts.
- **JS-side beat detection** — `_checkBeat(now)` runs in the same animation frame as new data arrives. Uses `_audioSeq` counter so history accumulates at the real Python emission rate (~86 Hz), not the 60 fps animation rate. Rolling average over 60 points (~0.7s). Fires when `_audioBass / avg > 1.6`.
- **Tuning constants block** (lines 55–80) — `AUDIO_CHUNK`, `AUDIO_RMS_SCALE`, `AUDIO_BASS_SCALE`, `BEAT_THRESHOLD`, `BEAT_COOLDOWN_MS`, `MUSIC_CONF_SCALE`, `VOLUME_FULL_SCALE`, `VOLUME_MIN_GATE`, `BEAT_PULSE_SCALE`, `BEAT_PULSE_DECAY`, `BASS_SWELL_SCALE`, `SPARKLE_BEAT_BURST`, lerp speeds, terminal insets. All injected into JS as `CFG_*` constants.
- **Orb beat pulsing** — `breath = 1 + ambient_sine + _smoothBass * 0.025 + _beatPulse * 0.22`. Up to 22% scale on a hard kick. Sparkle burst: `_beatPulse * 6.0` speed multiplier.
- **Terminal panel** — carved ghost-glass inset: `border-radius: 80px`, `background: rgba(6,10,22,0.14)`, inset shadows.

*Specular shine wander (`spheria/widget_spheria_orb.py`):*
- **CSS `@keyframes shineOrbit` removed** — was a fixed elliptical orbit cycling the same path every ~20 s.
- **JS `updateShineWander(t)`** — three slow sines per axis with mutually-irrational periods (38.7 s, 61.3 s, 89.1 s for X; 42.9 s, 71.3 s, 97.7 s for Y). Path never exactly repeats. Stays in upper-front hemisphere.
- **Shine gradient** — peak opacity `0.50`, blur `6px`. Does not react to beats.

*Key audio gotchas for future sessions:*
- Always do stereo → mono mixdown BEFORE FFT when CHANS == 2.
- `AUDIO_BASS_SCALE` must be low enough that `bass_n` doesn't clip to 1.0 for normal music — if it clips, rolling average stays at 1.0 and ratio never exceeds threshold. Use 4.0; raise cautiously.
- JS `_smoothBass` visual multiplier (`* 20.0`) is separate from beat detection — adjust if ambient breathing looks too strong/weak without touching beat sensitivity.
- Beat detection is intentionally JS-side: Python adds latency via Qt signals; JS fires in the same rAF as the data arrives.

**Mar 2026 — Session 11** — Intel agent prompt hardening (global macro escalation rule).

*Problem:* Agent was returning a brief with no mention of an active Iran conflict despite it dominating news feeds, because the `universal_noise_filters` rule ("skip world politics/geopolitics unless direct UK finance impact") was being applied too broadly. The model wasn't making the causal chain: Iran war → oil spike → UK inflation → BoE rate path → mortgage rates.

*Fixes (`agents/intel_agent/gemini_brain.py` + `agents/intel_agent/profile.json`):*
- **New `═══ GLOBAL MACRO ESCALATION RULE ═══` section in system prompt** — injected before BRIEF RULES. Explicitly lists the four triggers that force geopolitical coverage regardless of personal interest filters: oil/energy price moves, gold/XAUT moves, global risk sentiment, inflation/central bank rate path. Mandates the causal chain be spelled out in numbers. Notes that Theodore holds XAUT directly so any gold-moving event is a direct portfolio signal.
- **`universal_noise_filters[0]` rewritten in `profile.json`** — added explicit carve-outs (a)–(e) covering oil, BoE/Fed policy shift, crypto regulation, LISA/housing, gold/risk assets. Added explicit note: "A major military conflict involving oil-producing nations is ALWAYS relevant if energy markets are reacting."
- **`crypto_and_markets.flag_these` extended** — added geopolitical crises visibly moving oil/XAUT/risk assets, with instruction to connect the dots explicitly including the property channel.

