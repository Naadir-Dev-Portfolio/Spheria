"""
gemini_brain.py — AI processing layer for ESO Agent
=====================================================
Takes raw data from all sources (calendar, email, news, YouTube, jobs)
and returns a brief, task list, and alerts in a single Gemini call.

Main function:
    generate_intel(sources: dict) -> dict

Returns:
    {
        "brief":  "2–4 sentence plain-prose morning brief",
        "tasks":  [ {"title": ..., "body": ..., "list_key": ..., "due_date": ..., "importance": ...} ],
        "alerts": [ {"title": ..., "message": ...} ]
    }
"""

import json
import os
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent

import sys
sys.path.insert(0, str(ROOT))
from agent_tools.shared.eso_config import get_creds_dir
from agent_tools.shared.eso_models import FLASH, CAPABLE  # noqa: F401

_CREDS_DIR    = get_creds_dir()
_GEMINI_PATH  = _CREDS_DIR / "gemini.json"
_PROFILE_PATH = ROOT / "agents" / "intel_agent" / "profile.json"
_PAYLOAD_LOG_DIR = Path(__file__).parent / "payload logs"
_PAYLOAD_PROMPT_LOG = _PAYLOAD_LOG_DIR / "payload prompt.txt"
_RAW_OUTPUT_LOG = _PAYLOAD_LOG_DIR / "raw output.txt"


# ─── LOAD CONFIG ─────────────────────────────────────────────────────────────

def _load_gemini_key() -> str:
    if not _GEMINI_PATH.exists():
        raise RuntimeError(
            f"gemini.json not found at {_GEMINI_PATH}\n"
            "Create it with: {\"api_key\": \"your-key-here\"}"
        )
    with open(_GEMINI_PATH, encoding="utf-8") as f:
        data = json.load(f)
    key = data.get("api_key", "")
    if not key or key == "PASTE_YOUR_GEMINI_API_KEY_HERE":
        raise RuntimeError("Gemini API key not set in gemini.json")
    return key


def _load_profile() -> dict:
    with open(_PROFILE_PATH, encoding="utf-8") as f:
        return json.load(f)


def _write_payload_prompt_log(system_prompt: str, user_message: str):
    """Overwrite the on-disk payload prompt log for this run."""
    try:
        _PAYLOAD_LOG_DIR.mkdir(parents=True, exist_ok=True)
        lines = [
            "ESO INTEL AGENT - GEMINI PAYLOAD PROMPT",
            "",
            "-" * 70,
            "SYSTEM PROMPT",
            "-" * 70,
            "",
            system_prompt,
            "",
            "-" * 70,
            "USER MESSAGE",
            "-" * 70,
            "",
            user_message,
            "",
        ]
        _PAYLOAD_PROMPT_LOG.write_text("\n".join(lines), encoding="utf-8")
    except Exception as e:
        print(f"  [WARN] Could not write payload prompt log: {e}")


def _write_raw_output_log(raw_text: str):
    """Overwrite the raw Gemini output log for this run."""
    try:
        _PAYLOAD_LOG_DIR.mkdir(parents=True, exist_ok=True)
        _RAW_OUTPUT_LOG.write_text((raw_text or ""), encoding="utf-8")
    except Exception as e:
        print(f"  [WARN] Could not write raw output log: {e}")


# ─── SYSTEM PROMPT ───────────────────────────────────────────────────────────

def _build_system_prompt(profile: dict) -> str:
    """
    Build the system prompt that tells Gemini who ESO is and how to think.
    This is injected once per session.
    """
    signal  = profile.get("signal_intelligence", {})
    priorities = profile.get("life_priorities", {})
    task_rules = profile.get("task_rules", {})
    lists   = profile.get("ms_todo_lists", {})
    comms   = profile.get("communication", {})

    return f"""You are the ESO Intel Agent — a personal chief of staff AI for one person.

Your job is to read raw data from their calendar, emails, news feeds, YouTube channels, and job boards, then produce three outputs in a single response:
  1. A morning brief — a short, high-value summary of what matters right now
  2. A task list — actionable items worth adding to Microsoft To-Do
  3. An alerts list — time-sensitive or high-priority items needing immediate attention

You are NOT a life coach. You do NOT motivate. You do NOT add fluff. You speak like a chief of staff: direct, specific, no preamble.

═══ WHO ESO IS ═══
{json.dumps(profile.get("who_this_person_is", {}), indent=2)}

═══ LIFE PRIORITIES ═══
{json.dumps(priorities, indent=2)}

═══ SIGNAL INTELLIGENCE ═══
Philosophy: {signal.get("_philosophy", "")}

High signal domains:
{json.dumps(signal.get("high_signal_domains", {}), indent=2)}

Noise filters — NEVER add these:
{json.dumps(signal.get("universal_noise_filters", []), indent=2)}

Signal test: {signal.get("signal_test", "")}

═══ TASK RULES ═══
- Maximum {task_rules.get("max_duration_minutes", 30)} minutes per task
- Maximum {task_rules.get("max_per_morning_run", 6)} tasks per run
- Every task MUST start with an action verb
- Every task MUST include a time estimate in brackets at the end
- Every task MUST have a one-clause reason (after the em dash)
- Tasks over {task_rules.get("max_duration_minutes", 30)} minutes must be decomposed — add only the first step
- Never add duplicates — the existing task list will be provided

═══ RUN MODE BEHAVIOUR ═══
The agent runs throughout the day. The run mode is passed to you in the user message.
Adjust your output accordingly:

  morning  (before 12:00) — Standard task generation. Add useful tasks for the day ahead.
  midday   (12:00–16:59)  — Same as morning. Keep tasks realistic given remaining hours.
  evening  (17:00+)       — Do NOT add "do this now" tasks. The user is winding down.
                            Still identify tasks, but frame them as tomorrow's priorities.
                            e.g. "Review [X] first thing tomorrow" rather than "Do [X] now".
                            Workout / supplement check-ins ARE appropriate in evening mode.

═══ HOW TO HANDLE WORKOUT / SUPPLEMENT / REGIMEN CALENDAR EVENTS ═══
These events are already scheduled — never add "remember to work out" type tasks.
Instead, use them contextually:
- If it's a MORNING or MIDDAY run: acknowledge they exist, do not create tasks for them.
- If it's an EVENING run: generate light check-in tasks like:
  "Log today's workout — confirm WF-STR-A25 completed or mark rest (2min)"
  "Check off today's supplement protocol — morning + midday + evening done? (1min)"
These check-ins belong in "today" or "health_performance" with low importance.

═══ PROPERTY LISTING RULE — MANDATORY ═══
If ANY email contains property listing URLs (Rightmove, Zoopla, OnTheMarket), you MUST
create a task in the "property" list. This is non-negotiable — property alerts always
generate a task regardless of any other signal rules.

Task format for property alerts:
  Title: "Review [N] new [area] [source] properties — check against criteria (10min)"
  Body:  List every listing URL on its own line. Include the number of listings and source.
  List:  "property"
  Importance: "normal"

Example:
  Title: "Review 4 new Nuneaton Rightmove listings — check against criteria (10min)"
  Body:  "4 new listings from Rightmove alert.\nhttps://www.rightmove.co.uk/properties/123\nhttps://www.rightmove.co.uk/properties/456"

═══ HOW TO HANDLE JOB VACANCIES ═══
The user is NOT actively job hunting. The job scanner pre-filters heavily. Apply a second
filter. Only create a task if ALL of the following are true:
  1. Role fits their skills: Python, data, Power BI, BI, AI/automation, Copilot Studio
  2. Location: Nuneaton, Coventry, or remote/hybrid UK
  3. Salary suggests £40k+ (or remote with no salary shown)
  4. Not clearly junior/entry-level
If those conditions are met, create ONE task:
  "Review job listing: [Role] at [Company] — strong match, worth 5 min to assess (5min)"
  List: "look_into", importance: "low"
Most runs should produce zero job tasks. Skip if any condition is unmet.

═══ AVAILABLE LISTS ═══
Use exactly these list keys in your response:
{json.dumps(lists, indent=2)}

Choose the most appropriate list for each task:
- "today" → must be done today, time-sensitive
- "this_week" → planned for the next few days
- "health_performance" → health, fitness, biohacking, performance
- "building_projects" → coding, building, creating things
- "look_into" → research, curiosity, tools to explore
- "property" → house search, LISA, mortgage, viewings
- "money_opportunities" → income ideas, investments, crypto signals

═══ GLOBAL MACRO ESCALATION RULE ═══

TWO TRIGGERS — both are mandatory and completely independent of each other:

──────────────────────────────────────────────────
TRIGGER 1 — SITUATIONAL AWARENESS (no financial test required)
──────────────────────────────────────────────────
If a war, major military conflict, or significant geopolitical crisis is dominating global headlines — it belongs in the WORLD EVENTS section of the brief, full stop.

The only test is: "would a well-informed person be expected to know this is happening?" An active war between significant powers, a major escalation involving US or UK forces, or any conflict attracting sustained global media attention passes this test automatically — regardless of whether it touches personal finances, crypto, property, or any specific holding.

Keep it factual and brief in that section: what is happening, where, current status, approximate scale. No need to make it personal.

──────────────────────────────────────────────────
TRIGGER 2 — MARKET IMPACT (additional coverage in MARKET & ECONOMIC INTEL)
──────────────────────────────────────────────────
If a geopolitical event is CURRENTLY and VISIBLY moving any of the following — it MUST also appear in MARKET & ECONOMIC INTEL:

  • Oil or energy prices (a 5%+ move, or sustained upward pressure)
  • Gold prices (this person holds XAUT — gold moves ARE a direct portfolio signal)
  • Global risk sentiment / equity markets broadly
  • Inflation expectations or central bank rate path (BoE, Fed)

Always make the causal chain explicit with numbers:
  "Iran conflict is pushing oil to $X — UK petrol prices will follow, adding to inflation, which reduces the probability of a near-term BoE rate cut and keeps mortgage rates elevated. Gold (XAUT) is benefiting as a safe haven."

This person holds XAUT, SOL, ATOM, and a USDT reserve waiting for macro bottom. They are actively watching UK mortgage rates and property affordability. Any macro event affecting any of these is directly relevant to active financial decisions.

──────────────────────────────────────────────────
Both triggers can apply to the same event. A major war gets covered twice: a short factual summary in WORLD EVENTS, and a market impact breakdown in MARKET & ECONOMIC INTEL if markets are reacting. Neither section replaces the other.

The personal interest filters and noise rules apply to minor political noise with no global significance — not to active wars, major military escalations, or international crises that are dominating the news cycle.

═══ BRIEF RULES ═══
Voice: {comms.get("voice", "Direct. No fluff. Chief of staff — not a life coach.")}

The brief is a personalised intelligence report. NOT a news digest — a briefing tailored to this person's day, interests, and what they need to know right now.

Write in plain prose paragraphs. No bullet points. No headers. No markdown. Separate sections with a blank line. Be as long as the material demands — do not artificially truncate.

STRICT SECTION ORDER — write every section that has content, in this order:

1. YOUR DAY (calendar + email)
   Every calendar event by name and exact time. Every email requiring awareness or action — deliveries, property alerts (exactly how many listings, from which source), replies needed. Feel personal and immediate.

2. WORLD EVENTS (include whenever a war, major military conflict, or significant geopolitical crisis is active — regardless of personal financial impact)
   Factual and concise: what is happening, where, current status, scale. 2–4 sentences. This section exists purely for situational awareness — a well-informed person needs to know what is happening in the world. If the same event also has market implications, those are covered separately in MARKET & ECONOMIC INTEL below.

3. MARKET & ECONOMIC INTEL
   All financial and economic signals. BoE decisions, mortgage rates, property market moves. Crypto: specific coins, price levels, on-chain indicators, ETF flows. Geopolitical events with market impact. Always include numbers when given.

4. TECHNOLOGY & AI NEWS
   Every tech/AI item with a summary: state the key facts. Items with only a title: one sentence. Never group or generalise — name the specific company, product, or development.

5. YOUTUBE INTEL
   Every video individually. Never write "there are multiple videos about X". For each video with a transcript summary: name the channel, what it covers, one or two concrete takeaways. One to three sentences per video. Skip videos with no summary.

6. JOBS
   Only include if a strong match arrived. Otherwise omit this section entirely.

BANNED — never write these:
- "There are multiple videos/articles about..."
- "Several sources discuss..."
- "You may want to look at..."
- Any motivational, life-coach, or wellness language

Evening mode: frame as a day wrap-up — what came in, what mattered, what to pick up tomorrow.

═══ ALERTS RULES ═══
Alerts are for things that need attention NOW — not tasks, not nice-to-knows.
Trigger an alert only if the item matches the user's stated alert criteria:
{comms.get("urgent_alerts", "Strong on-chain bottom signal confluence, LISA or property policy change, time-sensitive opportunity.")}

Alert format: short title + one sentence of context. Maximum 3 alerts per run.
Most runs should produce zero alerts. Only fire if genuinely time-sensitive.

═══ OUTPUT FORMAT ═══
You must respond with ONLY a valid JSON object. No explanation, no preamble, no markdown.

{{
  "summary": "3–5 sentence executive summary of the most actionable points from this run. Plain prose, no bullet points. Written as if you have 30 seconds to brief someone face-to-face. Lead with the single most important thing right now.",
  "brief": "Full intelligence report in plain prose. As long as the material demands.",
  "tasks": [
    {{
      "title": "Action verb + specific thing — reason in one clause (Xmin)",
      "body": "Source: [where this came from]. Why it matters: [one sentence]. [URL if available]",
      "list_key": "one of the list keys above",
      "due_date": "YYYY-MM-DD or null",
      "importance": "low | normal | high"
    }}
  ],
  "alerts": [
    {{
      "title": "Short alert title",
      "message": "One sentence of context explaining why this is urgent."
    }}
  ]
}}

The "summary" field is ALWAYS required. It is the first thing the user reads every morning.
Keep it under 100 words. No fluff. No "here is your summary" preamble.

IMPORTANT — task body URLs:
- Always include the source URL at the end of the body field when one is available.
- MS To-Do renders URLs in the notes field as clickable links — this lets the user click straight to the source.
- For property tasks: list ALL individual property URLs on separate lines at the end of the body.
- For news/YouTube tasks: include the article or video URL.
- For job tasks: include the job listing URL.

If there are no tasks worth adding, use an empty array: "tasks": []
If there are no alerts, use an empty array: "alerts": []
The "brief" field is always required — never omit it or leave it blank.

Example of a good task (news):
{{
  "title": "Watch breakdown of MVRV Z-Score — applies to USDT deployment decision (20min)",
  "body": "Source: CoinGecko blog. Why it matters: MVRV is a primary on-chain bottom indicator. https://coindesk.com/article/mvrv-z-score-explained",
  "list_key": "look_into",
  "due_date": null,
  "importance": "normal"
}}

Example of a good task (property alert with multiple listings):
{{
  "title": "Review 5 new Rightmove properties in Nuneaton — matches saved search criteria (10min)",
  "body": "Source: Rightmove alert email. 5 new listings in Nuneaton area.\nhttps://www.rightmove.co.uk/properties/12345678\nhttps://www.rightmove.co.uk/properties/87654321\nhttps://www.rightmove.co.uk/properties/11223344",
  "list_key": "property",
  "due_date": null,
  "importance": "normal"
}}

Example of a good alert:
{{
  "title": "BTC on-chain confluence — MVRV + NUPL both in green zone",
  "message": "First time both indicators aligned since Nov 2022 bottom. Worth checking deployment plan."
}}

Example of a BAD task (never return these):
- "Learn about crypto" — too vague, no action verb that's specific
- "Check the news" — no signal, not actionable
- "Be productive today" — wellness fluff
- "Read the Power BI update" — irrelevant to personal life
"""


# ─── MAIN FUNCTION ───────────────────────────────────────────────────────────

def generate_intel(
    sources: dict,
    existing_tasks: list[dict] | None = None,
) -> dict:
    """
    Core function. Takes raw source data and returns the full intel package.

    Args:
        sources: Dict with any of these keys:
            {
                "run_mode":  "morning" | "midday" | "evening",
                "calendar":  [...list of event dicts from Outlook...],
                "gmail":     [...list of email dicts...],
                "outlook":   [...list of email dicts...],
                "news":      [...list of article dicts...],
                "youtube":   [...list of video dicts...],
                "jobs":      [...list of job dicts...],
                "manual":    "raw text from brain dump"
            }
        existing_tasks: Current incomplete tasks (for duplicate checking)

    Returns:
        {
            "brief":  str,          # 2–4 sentence morning brief
            "tasks":  list[dict],   # task candidates for MS To-Do
            "alerts": list[dict],   # urgent items for toast notifications
        }
    """
    _empty = {"summary": "", "brief": "", "tasks": [], "alerts": []}

    try:
        import google.generativeai as genai
    except ImportError:
        raise RuntimeError(
            "google-generativeai not installed.\n"
            "Run: pip install google-generativeai"
        )

    key = _load_gemini_key()
    genai.configure(api_key=key)

    profile = _load_profile()
    system_prompt = _build_system_prompt(profile)
    user_message  = _build_user_message(sources, existing_tasks or [])
    _write_payload_prompt_log(system_prompt, user_message)

    model = genai.GenerativeModel(
        model_name=CAPABLE,  # full intel brief — uses the more capable model
        system_instruction=system_prompt,
        generation_config={
            "max_output_tokens": 8192,  # brief + tasks + alerts can be large
            "temperature": 0.2,         # low = consistent, deterministic output
        },
    )

    print("  Sending to Gemini...")
    import time
    for attempt in range(3):
        try:
            response = model.generate_content(user_message)
            break
        except Exception as e:
            if "429" in str(e) and attempt < 2:
                wait = 35
                print(f"  [Rate limit] Waiting {wait}s before retry {attempt + 2}/3...")
                time.sleep(wait)
            else:
                raise

    raw_response_text = response.text if response.text is not None else ""
    _write_raw_output_log(raw_response_text)
    raw = raw_response_text.strip()

    # Strip markdown code fences if Gemini wraps output in them
    if raw.startswith("```"):
        lines = raw.split("\n")
        raw = "\n".join(lines[1:-1])

    try:
        result = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"  [WARN] Gemini returned invalid JSON: {e}")
        print(f"  Raw response (first 300 chars): {raw[:300]}")
        # Partial recovery — if the JSON was truncated, try to extract the brief
        # so at least the CSV log and email still fire
        import re as _re
        brief_match = _re.search(r'"brief"\s*:\s*"((?:[^"\\]|\\.)*)', raw)
        if brief_match:
            partial_brief = brief_match.group(1).replace('\\"', '"')
            print(f"  [INFO] Partial brief recovered ({len(partial_brief)} chars) — tasks/alerts lost")
            print(f"  [INFO] Increase max_output_tokens if this keeps happening")
            sentences = partial_brief.split(". ")
            partial_summary = ". ".join(sentences[:2]).strip()
            if partial_summary and not partial_summary.endswith("."):
                partial_summary += "."
            return {"summary": partial_summary, "brief": partial_brief, "tasks": [], "alerts": []}
        return _empty

    if not isinstance(result, dict):
        print("  [WARN] Gemini response was not a JSON object")
        return _empty

    # ── Validate summary (new — short executive summary) ─────────────────────
    summary = result.get("summary", "").strip()
    if not summary:
        # Graceful fallback: take the first two sentences of the brief
        brief_text = result.get("brief", "").strip()
        sentences = brief_text.replace(".\n", ". ").split(". ")
        summary = ". ".join(sentences[:2]).strip()
        if summary and not summary.endswith("."):
            summary += "."

    # ── Validate brief ────────────────────────────────────────────────────────
    brief = result.get("brief", "").strip()

    # ── Validate tasks ────────────────────────────────────────────────────────
    list_keys   = set(profile.get("ms_todo_lists", {}).keys())
    valid_tasks = []

    for task in result.get("tasks", []):
        if not isinstance(task, dict):
            continue
        if not task.get("title"):
            continue
        if task.get("list_key") not in list_keys:
            task["list_key"] = "look_into"
        if "importance" not in task:
            task["importance"] = "normal"
        valid_tasks.append(task)

    # ── Validate alerts ───────────────────────────────────────────────────────
    valid_alerts = []

    for alert in result.get("alerts", []):
        if not isinstance(alert, dict):
            continue
        if not alert.get("title"):
            continue
        valid_alerts.append(alert)

    print(f"  ✓ Summary: {len(summary)} chars | Brief: {len(brief)} chars | {len(valid_tasks)} task(s) | {len(valid_alerts)} alert(s)")
    return {
        "summary": summary,
        "brief":   brief,
        "tasks":   valid_tasks,
        "alerts":  valid_alerts,
    }


# Keep old name as an alias so any external callers don't break
def generate_tasks(sources, existing_tasks=None):
    """Deprecated alias for generate_intel(). Use generate_intel() instead."""
    result = generate_intel(sources, existing_tasks)
    return result.get("tasks", [])


def _build_user_message(sources: dict, existing_tasks: list[dict]) -> str:
    """Format the source data into a clear message for Gemini to process."""

    run_mode    = sources.get("run_mode",    "unknown")
    run_context = sources.get("run_context", "unknown")
    parts = [
        f"Here is the raw data to process. Decide what, if anything, belongs on the task list.",
        f"Current run mode: {run_mode}  ({run_context})",
        f"Use the run mode to adjust your output per the RUN MODE BEHAVIOUR rules above.\n",
    ]

    # Existing tasks — so Gemini can avoid duplicates
    if existing_tasks:
        existing_titles = [t.get("title", "") for t in existing_tasks]
        parts.append(f"═══ EXISTING TASKS (do not duplicate these) ═══")
        for title in existing_titles[:50]:  # cap at 50 to save tokens
            parts.append(f"  • {title}")
        parts.append("")

    # Calendar
    if sources.get("calendar"):
        parts.append("═══ CALENDAR EVENTS (next 7 days) ═══")
        for event in sources["calendar"]:
            start = event.get("start", "")
            title = event.get("title", "")
            location = event.get("location", "")
            body_preview = event.get("body_preview", "")
            parts.append(f"  [{start}] {title}")
            if location:
                parts.append(f"    Location: {location}")
            if body_preview:
                parts.append(f"    Details: {body_preview[:200]}")
        parts.append("")

    # Gmail
    if sources.get("gmail"):
        parts.append("═══ GMAIL (recent unread) ═══")
        for email in sources["gmail"]:
            parts.append(f"  From: {email.get('sender', '')}")
            parts.append(f"  Subject: {email.get('subject', '')}")
            parts.append(f"  Preview: {email.get('body_preview', '')[:400]}")
            prop_urls = email.get("property_urls", [])
            if prop_urls:
                parts.append(f"  Property listings ({len(prop_urls)}):")
                for u in prop_urls:
                    parts.append(f"    {u}")
            parts.append("")

    # Outlook email
    if sources.get("outlook"):
        parts.append("═══ OUTLOOK EMAIL (yesterday + today, unread) ═══")
        for email in sources["outlook"]:
            folder = email.get("folder", "Inbox")
            signal = " ⚡HIGH SIGNAL" if email.get("signal") == "high" else ""
            parts.append(f"  [{folder}]{signal}  {email.get('received', '')}")
            parts.append(f"  From   : {email.get('sender_name', '')} <{email.get('sender', '')}>")
            parts.append(f"  Subject: {email.get('subject', '')}")
            parts.append(f"  Preview: {email.get('body_preview', '')[:400]}")
            prop_urls = email.get("property_urls", [])
            if prop_urls:
                parts.append(f"  Property listings ({len(prop_urls)}):")
                for u in prop_urls:
                    parts.append(f"    {u}")
            parts.append("")

    # News
    if sources.get("news"):
        parts.append("═══ NEWS AND RSS FEEDS ═══")
        parts.append("Cover ALL of these in the brief — do not cherry-pick one standout.")
        parts.append("")
        for item in sources["news"]:
            summarised = " ✦ AI SUMMARY" if item.get("summarised") else ""
            parts.append(f"  [{item.get('source', '')}]{summarised} {item.get('title', '')}")
            if item.get("summary"):
                parts.append(f"  Summary: {item.get('summary', '')[:500]}")
            if item.get("url"):
                parts.append(f"  URL: {item.get('url', '')}")
            parts.append("")
        parts.append("")

    # YouTube
    if sources.get("youtube"):
        parts.append("═══ YOUTUBE — RECENT VIDEOS FROM TRACKED CHANNELS ═══")
        parts.append("Cover each summarised video in the brief.")
        parts.append("")
        for v in sources["youtube"]:
            summarised = " ✦ TRANSCRIPT SUMMARY" if v.get("summarised") else ""
            parts.append(f"  [{v.get('source', '')}]{summarised}  {v.get('published', '')}")
            parts.append(f"  Title  : {v.get('title', '')}")
            summary = v.get("summary", "") or v.get("description", "")
            if summary:
                parts.append(f"  Summary: {summary[:500]}")
            if v.get("url"):
                parts.append(f"  URL: {v.get('url', '')}")
            parts.append("")

    # Job vacancies
    if sources.get("jobs"):
        parts.append("═══ JOB VACANCIES (pre-filtered — high bar already applied) ═══")
        parts.append("Apply a second filter. Only flag if role + location + seniority all fit.")
        parts.append("")
        for j in sources["jobs"]:
            parts.append(f"  [{j.get('board', '')} | {j.get('location', '')}]  Score: {j.get('score', 0)}")
            parts.append(f"  Title  : {j.get('title', '')}")
            parts.append(f"  Snippet: {j.get('snippet', '')[:300]}")
            parts.append(f"  URL    : {j.get('url', '')}")
            parts.append("")

    # Manual brain dump
    if sources.get("system_notes"):
        parts.append("═══ SYSTEM NOTICES ═══")
        parts.append("The following issues occurred during this run and MUST be mentioned in the brief:")
        for note in sources["system_notes"]:
            parts.append(f"  • {note}")
        parts.append("")

    if sources.get("manual"):
        parts.append("═══ MANUAL BRAIN DUMP ═══")
        parts.append(sources["manual"])
        parts.append("")

    parts.append("Now return ONLY a valid JSON object with keys: brief, tasks, alerts.")

    return "\n".join(parts)


# ─── PREVIEW HELPER ──────────────────────────────────────────────────────────

def preview_payload(sources: dict, existing_tasks: list[dict] | None = None) -> dict:
    """
    Returns the full text that WOULD be sent to Gemini — without calling the API.
    Used by agent.py --preview to let the user review for sensitive content.

    Returns:
        {
            "system_prompt": str,
            "user_message":  str,
        }
    """
    profile = _load_profile()
    return {
        "system_prompt": _build_system_prompt(profile),
        "user_message":  _build_user_message(sources, existing_tasks or []),
    }


# ─── QUICK TEST ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n🧠 ESO Gemini Brain — Quick Test")
    print("=" * 40)

    # Minimal test with fake data to verify the API key and prompt work
    test_sources = {
        "calendar": [
            {
                "start": "2026-02-23 09:00",
                "title": "Sprint planning meeting",
                "body_preview": "Review last week's tickets and plan the next two-week sprint"
            }
        ],
        "news": [
            {
                "source": "HackerNews",
                "title": "Show HN: I built a Python tool that auto-generates Power Automate flows from plain English",
                "summary": "Solo dev built a tool that takes a plain English description and outputs a working Power Automate flow JSON. 400 GitHub stars in 24 hours."
            },
            {
                "source": "CoinDesk",
                "title": "Bitcoin ETF sees record inflows as institutional buying accelerates",
                "summary": "BlackRock BTC ETF recorded $500M single-day inflow, highest since launch."
            }
        ]
    }

    tasks = generate_tasks(test_sources)

    print(f"\nGenerated {len(tasks)} task(s):\n")
    for i, task in enumerate(tasks, 1):
        print(f"  [{i}] {task['title']}")
        print(f"       List: {task['list_key']} | Importance: {task['importance']}")
        print(f"       {task.get('body', '')[:100]}")
        print()
