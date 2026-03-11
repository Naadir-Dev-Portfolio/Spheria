# Echo Sphere One (ESO) — Architecture

> A personal AI platform built on top of a complete, battle-tested personal data suite.
> Three years of deterministic pipelines. Now with an AI brain.

---

## What ESO Actually Is

ESO is not just an agent project. It's a complete personal operating system:

```
┌─────────────────────────────────────────────────────────────────────┐
│                    ECHO SPHERE ONE  (desktop suite)                 │
│                                                                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────┐  ┌───────────┐  │
│  │   Finance    │  │    Health    │  │  Market  │  │  Spheria  │  │
│  │  Dashboard   │  │  Dashboard   │  │  Ticker  │  │  AI Chat  │  │
│  └──────────────┘  └──────────────┘  └──────────┘  └───────────┘  │
│                                                                     │
│            PyQt6 desktop app  ·  sidebar slides  ·  TTS            │
└─────────────────────────┬───────────────────────────────────────────┘
                          │
          ┌───────────────▼───────────────┐
          │         AI AGENTS LAYER       │   ← intelligence on top
          │  intel · food · schedule      │
          │  health · notion · github     │
          └───────────────┬───────────────┘
                          │
          ┌───────────────▼───────────────┐
          │          AGENT TOOLS          │   ← reusable, injectable
          │  email · calendar · tasks     │
          │  news · video · jobs          │
          │  brief · notifications        │
          │  health_data · finance_data   │
          └───────────────────────────────┘
```

---

## The Existing Data Pipelines

### Finance Pipeline
```
Bank / CC statements (CSV download)
    → placed in watched folder
    → button in ESO triggers VBScript
        → Excel Power Query refreshes (adds PKs, dedupes)
        → VBA macro exports → XLSX
        → VBA imports into Access database  (historic store)
    → Python takes over
        → SQL cleansing + grouping in Access
        → exports to cleansed_financial_data.csv
        → PyQt6 / PyQtCharts dashboard refreshes

Dashboard shows: cash flow, subscriptions, large expenses, fast food,
                 grocery breakdown, transaction types, portfolio tracking
```

### Health Pipeline
```
Physical devices → Samsung Health (central hub)
    Schwinn bike → Strava → Samsung Health   (workouts)
    Smart scales → Samsung Health             (body composition)
    Galaxy Watch → Samsung Health             (sleep, ECG, blood pressure)
    FatSecret    → FitnessSyncer              (nutrition)

Samsung Health → FitnessSyncer (Tasker scheduled sync on phone)
    → syncs: sleep, body composition, activity, nutrition
    → outputs to OneDrive (per data type)

ESO button triggers automation:
    → opens OneDrive to ensure sync
    → VBScript → Excel Power Query (per data type, adds PKs)
    → VBA imports into Access database
    → Python merges all tables → single health_data.csv
    → PyQt6 / PyQtCharts health dashboard refreshes

Dashboard shows: weight trend, fat ratio, BMI, fat-free mass,
                 body composition over time, activity, sleep
                 + 3D model that dynamically changes body shape based on weight
```

**The health CSV contains:** weight, fat %, BMI, fat-free mass, workout sessions,
calorie burn, sleep duration, sleep quality, blood pressure, ECG readings,
nutrition data (from FatSecret via FitnessSyncer).

---

## The AI Layer

Tools and agents sit on top of the existing pipelines. They don't replace anything.
They read the same data the dashboards use, then reason about it.

### Design Principles

**Agent Tools** = dumb, parameterised data connectors. No AI. One file per service.
```python
# Example signature — injectable paths, no hardcoded state
def get_health_data(
    date_from:  str | None = None,
    date_to:    str | None = None,
    data_types: list[str] | None = None,
    csv_path:   str | None = None,
) -> list[dict]:
```

**Agents** = AI orchestrators. Call tools, feed Gemini, take action.
One agent per purpose. Agents share tools but never call each other.

**profile.json** lives in `agents/intel_agent/` only. All agents that need it import from there — no copies.

**Spheria** = the live interface. Chat widget + reactive orb on the desktop.
Has a function registry (`spheria/function_calls/`) — Spheria calls these directly, not agent tools.
Agents run as subprocesses; their stdout streams into the orb terminal in real time.

---

## Folder Structure

```
SPHERIA 2.0/
│
├── config.json                          ← Central creds path config (ESO root)
│
├── agent_tools/                         ← Reusable data connectors (no AI, agents only)
│   ├── shared/
│   │   ├── eso_config.py                ← get_creds_dir() — reads config.json / env var
│   │   ├── eso_models.py                ← FLASH + CAPABLE model constants (single source)
│   │   ├── gemini_client.py             ← Gemini init helper
│   │   └── list_gemini_models.py        ← Debug: test which models are available
│   ├── email/
│   │   ├── outlook_email.py             ← read (get_unread_emails) + write (send_email) ✅
│   │   └── gmail.py                     ← read only ✅
│   ├── calendar/
│   │   └── outlook_calendar.py          ← read + write (create_event) ✅
│   ├── tasks/
│   │   └── ms_todo.py                   ← read/write via MS Graph ✅
│   ├── news/
│   │   └── news_feeds.py                ← RSS + HackerNews + Gemini summaries ✅
│   ├── video/
│   │   └── youtube.py                   ← YouTube RSS + transcript summaries ✅
│   ├── jobs/
│   │   └── jobs.py                      ← UK job board RSS scanner ✅
│   ├── brief/
│   │   └── brief_writer.py              ← CSV log + HTML email builder ✅
│   ├── notifications/
│   │   └── windows_toast.py             ← Windows toast notifications via winotify ✅
│   ├── food/
│   │   ├── fatsecret.py                 ← FatSecret OAuth 1.0a full wrapper ✅
│   │   ├── diary_check.py               ← Check today's diary entries ✅
│   │   └── clear_diary.py               ← Clear diary entries (dev tool) ✅
│   ├── health/
│   │   └── health_data.py               ← reads health_data.csv 🔲 NOT YET BUILT
│   └── finance/
│       └── finance_data.py              ← reads finance CSV 🔲 NOT YET BUILT
│
├── agents/
│   ├── intel_agent/                     ← BUILT ✅
│   │   ├── agent.py                     ← time-aware orchestrator (morning/midday/evening)
│   │   ├── gemini_brain.py              ← returns {summary, brief, tasks, alerts} in single call
│   │   ├── evening_review.py            ← lighter end-of-day review script
│   │   ├── profile.json                 ← shared profile (used by schedule_agent too)
│   │   ├── README.md
│   │   └── setup/                       ← MS Graph auth, Gmail auth, Azure setup guide
│   │
│   ├── food_agent/                      ← BUILT ✅
│   │   ├── agent.py                     ← --quick mode, Gemini batch selection, clean exit on log
│   │   ├── README.md
│   │   └── setup/
│   │
│   ├── schedule_agent/                  ← BUILT ✅
│   │   ├── agent.py                     ← duration parser, free-slot finder, Gemini brain, --dry-run
│   │   └── README.md
│   │
│   ├── health_agent/                    ← NOT STARTED 🔲
│   ├── notion_agent/                    ← NOT STARTED 🔲
│   └── github_agent/                    ← NOT STARTED 🔲
│
├── spheria/                             ← UI layer + Spheria-specific functions
│   ├── widget_spheria.py                ← PRIMARY ENTRY POINT. Chat widget + orb launcher.
│   ├── widget_spheria_orb.py            ← Standalone orb window (SpheriaOrbWindow)
│   ├── spheria_orb.py                   ← Embeddable OrbWidget + TeeStdout + OrbBackend
│   ├── spheria_state.py                 ← Singleton state bridge (fire-and-forget)
│   ├── agent_runner.py                  ← Wraps agent runs with SpheriaState hooks
│   ├── server.py                        ← FastAPI local server stub (off by default)
│   ├── __init__.py
│   └── function_calls/                  ← Spheria's own callable functions (not agent tools)
│       ├── __init__.py
│       ├── health_functions.py
│       ├── finance_functions.py
│       └── other_functions.py
│
├── data/
│   └── intel_briefs.csv                 ← auto-created on first intel agent run
│
└── docs/
    └── ARCHITECTURE.md                  ← this file
```

---

## The Agents

### Agent 1 — Intel Agent ✅ Built

**What it does:**
- Fetches calendar, Outlook email, Gmail, news/RSS, YouTube, job boards
- Sends combined payload to Gemini in a single call
- Gemini returns: `{"summary": "...", "brief": "...", "tasks": [...], "alerts": [...]}`
- Brief → logged to `data/intel_briefs.csv` + emailed as `[ESO Agent]` with summary preview in subject
- Tasks → written to MS To-Do (lists: action, look_into, apply, watch)
- Alerts → Windows toast notifications via winotify
- Optional: chains schedule agent after intel run (controlled by `profile.json → agents.chain_schedule_agent`)

**Time-aware run modes:**
```
Before 12:00  →  morning   — full run, tasks written to MS To-Do
12:00–16:59   →  midday    — full run, tasks written to MS To-Do
17:00+        →  evening   — Gemini still runs, brief + alerts fire, tasks NOT written
```

**Key files:** `agents/intel_agent/agent.py`, `agents/intel_agent/gemini_brain.py`, `agents/intel_agent/profile.json`

---

### Agent 2 — Food Log Agent ✅ Built

**What it does:**
- Natural language food logging to FatSecret via OAuth 1.0a
- `--quick` mode: Gemini parses description → batch auto-selects food + serving → single Y/n confirm → exits cleanly after logging
- `--date YYYY-MM-DD`: backdate entries
- Pipeline: FatSecret → FitnessSyncer → OneDrive → Access DB → health_data.csv → Health Dashboard

**Key files:** `agents/food_agent/agent.py`

---

### Agent 3 — Schedule Agent ✅ Built

**What it does:**
- Reads incomplete tasks from MS To-Do (tasks must have `(Nmin)` duration tag to be schedulable)
- Reads calendar free slots
- Gemini slots tasks into calendar respecting work hours, focus blocks, priorities (from profile.json)
- Writes calendar events via `create_event()` in `agent_tools/calendar/outlook_calendar.py`
- `--dry-run` flag: shows proposed schedule without writing to calendar

**Scheduling rules:**
- Work hours: 08:00–16:00
- Workout block: guarded 16:00–17:30
- Morning window: 06:30–work_start
- Evening window: work_end–16:00 + 17:30–22:30
- Weekends: full day available

**Profile sharing:** reads `agents/intel_agent/profile.json` — no copy.

**Key files:** `agents/schedule_agent/agent.py`

---

### Agent 4 — Health Agent 🔲 Not Started

**What it will do:**
- Read health_data.csv (weight, sleep, activity, nutrition, BP, ECG)
- Gemini analyses patterns and correlations across all data types
- Weekly briefing: what's improving, what's declining, what's correlated
- Actionable tasks → MS To-Do, insights → Notion (when notion tool exists)

**Needs:** `agent_tools/health/health_data.py` (to build)

---

### Agent 5 — Notion Agent 🔲 Not Started

**What it will do:**
- Reads news + YouTube for a given topic or skill
- Generates structured Notion content: learning plans, project roadmaps, research summaries
- Long-horizon goals — things that develop over weeks/months

**Needs:** Notion API tool (to build)

---

### Agent 6 — GitHub Agent 🔲 Not Started

**What it will do:**
- Scans ESO repos, generates meaningful daily activity
- Creates project skeletons when new agents/tools are started
- Keeps portfolio maintained and documented

**Needs:** GitHub API tool (to build)

---

## Spheria — Architecture

Spheria is the live desktop interface. It has two windows that open together:

1. **Chat widget** (`widget_spheria.py`) — the primary entry point. Handles conversation, agent triggers, TTS, sleep/wake, ServerDot.
2. **Orb window** (`widget_spheria_orb.py`) — auto-launched by the chat widget. Reactive 3D sphere that visualises agent state and streams terminal output.

### Subprocess Piping Design

Agents run as subprocesses. `ProcReaderThread` in `widget_spheria.py` streams their stdout into the orb terminal in real time:

```
agent.py subprocess (stdout=PIPE, stderr=STDOUT, encoding="utf-8", -u flag)
    → ProcReaderThread.read1(4096) on binary buffer
        → UTF-8 decode (handles incomplete multi-byte sequences across chunks)
        → ANSI escape codes stripped
        → lines emitted via Qt signal → orb terminal HTML pills
```

Key details:
- `read1()` (not `readline()`) — returns bytes immediately, captures `input()` prompts that have no trailing newline.
- `encoding="utf-8"` on Popen is mandatory — Windows default (cp1252) chokes on Unicode characters used by agents (═, ✅, 📋 etc.).
- `-u` flag on the Python interpreter disables output buffering.

### Function Calls

`spheria/function_calls/` contains Spheria's own callable functions — health queries, finance lookups, system functions. These are NOT agent tools. They're wired into the chat widget's Gemini function-calling prompt. They have Windows-specific dependencies (pycaw, Pillow) and are called inline, not as subprocesses.

### SpheriaState

`spheria/spheria_state.py` — singleton state bridge. Any code (agents, tools, background threads) can call `spheria_state.set("thinking")` and the orb reacts. Fire-and-forget: if no UI is running, all calls are no-ops. Agents/tools never depend on it.

---

## Credentials

All credentials: `C:\Users\Studio\Documents\Echo Sphere One\Main\gui\extensions\keys\spheria_credentials\`
(configurable via `config.json` or `ESO_CREDS_DIR` env var)

| File | Used by |
|------|---------|
| `gemini.json` | All Gemini calls |
| `ms_graph_token_cache.bin` | Outlook read, email send, Calendar, To-Do |
| `gmail_token.json` | Gmail |
| `azure_app.json` | MS Graph app registration |
| `fatsecret.txt` | Food agent — OAuth 1.0a consumer key/secret |
| `fatsecret_token.json` | Food agent — user access token |
| `notion.json` | Notion agent (to add when built) |
| `github_token.json` | GitHub agent (to add when built) |

### Azure App Permissions (current)
- `Tasks.ReadWrite` — MS To-Do
- `Mail.Read` — Outlook inbox
- `Mail.Send` — send email as user
- `Calendars.ReadWrite` — Outlook calendar (read + create events)

---

## Gemini Models

All model names centralised in `agent_tools/shared/eso_models.py`. Never hardcode a model string anywhere else.

| Constant | Model | Use |
|----------|-------|-----|
| `FLASH` | `gemini-2.5-flash-lite` | All tasks — fast, cheap, high rate limits |
| `CAPABLE` | `gemini-2.5-flash-lite` | Currently aliased to FLASH for cost control. Upgrade to `gemini-2.5-flash` if stronger reasoning is needed. |

- `gemini-2.0-flash` and `gemini-1.5-flash` return 404 on this account — do not use.
- Intel brain: `max_output_tokens: 8192`, `temperature: 0.2` for deterministic JSON output.
- Check available models: `python agent_tools/shared/list_gemini_models.py`

---

## Build Roadmap

### ✅ Phase 1 — Foundation (Complete)
- All agent tools built: email, calendar, tasks, news, video, jobs, brief, notifications, food, shared
- Central creds config: `config.json` + `eso_config.py`
- Intel agent: full pipeline, time-aware modes, brief + tasks + alerts + summary output
- Food agent: natural language logging, clean exit after log
- Schedule agent: full implementation with Gemini brain, duration parser, free-slot finder
- Spheria UI: chat widget + orb window, subprocess piping, ANSI stripping, state bridge

### 🔲 Phase 2 — Health
- `agent_tools/health/health_data.py` — read health_data.csv
- `agents/health_agent/` — weekly health briefing

### 🔲 Phase 3 — Expand
- Notion API tool → `agents/notion_agent/`
- GitHub API tool → `agents/github_agent/`

### 🔲 Phase 4 — Spheria Mobile
- Wire `spheria/server.py` FastAPI endpoints to a mobile app
- `GET /api/status`, `POST /api/query`, `POST /api/trigger/{agent}`, `WS /api/stream`
