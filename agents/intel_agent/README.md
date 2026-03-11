# Intel Agent

Personal AI morning briefing. Scans calendar, email, news, YouTube, and job boards — sends everything to Gemini in one call — writes tasks to Microsoft To-Do, fires Windows toast alerts, and emails you a clean HTML brief.

---

## Quick Start

```bash
# Standard run (time-aware)
python agents/intel_agent/agent.py

# Force task writing regardless of time — useful for evening testing
python agents/intel_agent/agent.py --force-tasks

# Preview mode — builds full Gemini payload, no API calls, opens file
python agents/intel_agent/agent.py --preview
```

---

## Time-Aware Modes

Runs at any hour. Behaviour changes automatically based on the clock.

| Time | Mode | Tasks written? |
|------|------|---------------|
| Before 12:00 | 🌅 Morning | Yes |
| 12:00–16:59 | ☀️ Midday | Yes |
| 17:00+ | 🌙 Evening | No — shown on screen only |

Evening mode still runs Gemini and emails the brief. Tasks are identified but not written — they print to screen so you can see what would have been added.

Use `--force-tasks` to override this during testing.

---

## Tool Toggles

At the top of `agent.py`, each source can be toggled independently:

```python
USE_CALENDAR = True
USE_OUTLOOK  = True
USE_GMAIL    = True
USE_NEWS     = True
USE_YOUTUBE  = True
USE_JOBS     = True
```

Set any to `False` to skip that source. Useful for debugging a single tool or keeping the Gemini payload lean when testing a specific section.

---

## What Gemini Returns

One JSON object per run:

```json
{
  "brief":  "Full intelligence report in plain prose",
  "tasks":  [{ "title": "...", "body": "...", "list_key": "...", "due_date": "...", "importance": "..." }],
  "alerts": [{ "title": "...", "message": "..." }]
}
```

- **brief** — logged to `data/intel_briefs.csv` and emailed as HTML
- **tasks** — written to MS To-Do (morning/midday), printed only (evening)
- **alerts** — fired as Windows toast notifications immediately

---

## Sources

| Source | Window | Pre-filter |
|--------|--------|-----------|
| Outlook Calendar | Today | Blank/untitled events stripped |
| Outlook Email | Last 24h unread | Noise filter: newsletters, marketing, auto-replies dropped |
| Gmail | Last 24h unread | Same noise filter |
| News / RSS | Last 2 days | Keyword scored; score ≥ 8 gets Gemini summary |
| YouTube | Last 3 days | Keyword scored; score ≥ 7 gets transcript + Gemini summary |
| Jobs | Last 7 days | Keyword scored across 3 boards; score ≥ 10 passes |

Rightmove/Zoopla/OnTheMarket alert emails automatically have their property listing URLs extracted and passed to Gemini, which always creates a task in the `property` list when URLs are present.

---

## MS To-Do Lists

Seven lists, created automatically if they don't exist. Gemini picks the best fit per task.

| Key | List name | What goes there |
|-----|-----------|-----------------|
| `today` | 📥 Today | Time-sensitive, must happen today |
| `this_week` | 🔮 This Week | Next few days |
| `health_performance` | 🏃 Health & Performance | Fitness, health, biohacking |
| `building_projects` | 🛠️ Building & Projects | Coding, building, ESO development |
| `look_into` | 💡 Look Into This | Research, tools, ideas |
| `property` | 🏠 Property | House search, LISA, mortgage, viewings |
| `money_opportunities` | 💰 Money & Opportunities | Investments, crypto signals, income ideas |

---

## Payload Redactions

Defined in `PAYLOAD_REDACTIONS` at the top of `agent.py`. Any listed word or phrase is replaced across all source data before it reaches Gemini or the preview file.

```python
PAYLOAD_REDACTIONS: dict[str, str] = {
    "Naadir": "[PERSON]",
}
```

Matching is case-insensitive. Add entries and re-run — no other changes needed.

---

## Brief Email

Set `brief_email` in `agents/intel_agent/profile.json → communication`:

```json
"communication": {
    "brief_email": "your@email.com"
}
```

If missing, the email step is silently skipped. The CSV log always runs regardless.
Subject line: `[ESO Agent] Morning Brief — 2026-02-27`

---

## Individual Tool Tests

```bash
python agent_tools/calendar/outlook_calendar.py          # reads events + creates test event
python agent_tools/email/outlook_email.py                # reads emails, prints to terminal
python agent_tools/email/outlook_email.py --preview      # kept vs dropped with filter reasons
python agent_tools/email/outlook_email.py --send-test    # sends test email (set TEST_RECIPIENT first)
python agent_tools/email/gmail.py --preview
python agent_tools/news/news_feeds.py --preview
python agent_tools/video/youtube.py --preview
python agent_tools/jobs/jobs.py --preview
python agent_tools/brief/brief_writer.py                 # CSV log + HTML builder test (no email sent)
```

Preview files open automatically on Windows and land in `agents/intel_agent/`.

---

## Setup

```bash
# MS Graph auth (run once, or after adding new permission scopes)
python agents/intel_agent/setup/auth.py

# Full connection test — 6 tests: To-Do read/write + Calendar read/write
python agents/intel_agent/setup/test_connection.py

# Gmail auth (optional — run once)
python agents/intel_agent/setup/auth_gmail.py
```

**Azure app permissions required** (all delegated):
`Tasks.ReadWrite`, `Mail.Read`, `Mail.Send`, `Calendars.ReadWrite`

See `agents/intel_agent/setup/AZURE_SETUP.md` for the full walkthrough.

---

## Scheduling (Windows Task Scheduler)

```
Program:   python
Arguments: agents/intel_agent/agent.py
Start in:  C:\path\to\ESO
Trigger:   Daily at 08:00
```

Safe to run manually at any time — the time-aware mode handles it correctly.

---

## Troubleshooting

**"No token cache found"** → Run `python agents/intel_agent/setup/auth.py`

**Emails not appearing** → Run `python agent_tools/email/outlook_email.py --preview` and check the DROPPED section for filter reasons.

**Property URLs not extracted** → Rightmove must be in `_HIGH_SIGNAL_DOMAINS` and `_PROPERTY_EMAIL_DOMAINS` in `outlook_email.py`. The sender domain is matched including subdomains (e.g. `email.rightmove.co.uk`). Check the agent console for "N property URL(s) extracted".

**Brief email not arriving** → Check `brief_email` is set in `profile.json`. Check `Mail.Send` is in Azure app permissions and re-run `auth.py`.

**JSON truncation / invalid JSON from Gemini** → `max_output_tokens` in `gemini_brain.py` is set to 8192. If it still truncates, reduce the number of news summaries (`max_summaries` in `agent.py`).

**404 error from Gemini** → Check `agent_tools/shared/eso_models.py`. Only `gemini-2.5-flash-lite` (FLASH) and `gemini-2.5-flash` (CAPABLE) work on this account.

**Evening mode writing tasks unexpectedly** → Check the system clock. Cutoff is 17:00 local time. Use `--force-tasks` intentionally if you want to override.
