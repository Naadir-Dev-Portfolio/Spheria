# agent_tools/jobs

Job board scraper for ESO. Scans Indeed, CV-Library, and Totaljobs via their RSS feeds (no API key needed), scores listings against your job search criteria, and returns only the ones worth looking at.

---

## Files

| File | Purpose |
|------|---------|
| `jobs.py` | Job board scraper with keyword scoring and hard-reject filters |

---

## jobs.py

### Standalone run

```bash
# Full run — fetch all boards, score, print results
python agent_tools/jobs/jobs.py
```

On a normal run you'll likely see "nothing above the bar this run" — the scoring threshold is intentionally high (score ≥ 10). This is by design: you only want to see genuinely relevant roles.

### Key function

```python
from tools.jobs.jobs import get_job_items

items = get_job_items(
    days_back=7,    # how far back to look
    max_items=10,   # cap on items returned
)

# Each item dict (only returned if score >= MIN_SCORE):
# {
#     "title":     "Senior Python Developer — Remote",
#     "company":   "TechCorp Ltd",
#     "url":       "https://...",
#     "source":    "Indeed",
#     "published": "2026-02-22",
#     "score":     12,
# }
```

---

## Architecture

Pure RSS — no API costs, no Gemini:

```
Search queries × job boards
    → RSS feeds fetched in parallel (ThreadPoolExecutor)
    → listings deduplicated by URL
    → keyword scoring (positive keywords + hard-reject list)
    → items scoring ≥ MIN_SCORE (10) returned
```

The parallel fetch uses an 8-second timeout per feed. Totaljobs in particular can be slow — it times out silently rather than hanging.

---

## Configuring Your Search

All job search settings are in `agents/intel_agent/profile.json`. The key fields:

```json
{
    "job_search": {
        "titles":    ["Python Developer", "Backend Engineer", "Data Engineer"],
        "keywords":  ["Python", "FastAPI", "AWS", "remote"],
        "reject":    ["senior director", "head of", "C++", "Java only"],
        "location":  "UK"
    }
}
```

- `titles` — used to construct search queries
- `keywords` — positive scoring words in job descriptions
- `reject` — hard-reject list: any listing containing these strings is dropped immediately regardless of other scores
- `location` — appended to each search query

---

## Job Boards

| Board | Feed type | Notes |
|-------|-----------|-------|
| Indeed | RSS | Reliable, fast |
| CV-Library | RSS | UK-focused |
| Totaljobs | RSS | Sometimes slow (8s timeout) |

The tool runs 20 search queries × 3 boards = up to 60 RSS fetches per run. At ~0.5s per fetch in parallel, this takes 5–15 seconds total.

---

## Cost

Zero. No API keys, no Gemini calls. Pure RSS scraping.

---

## How It Fits Into ESO

```
Todo Agent
    → get_job_items(days_back=7, max_items=10)
    → high-scoring jobs sent to Gemini brain
    → Gemini creates "💼 Apply" tasks for strong matches
```

The job tool is the only source tool with NO Gemini calls — the keyword scoring alone is good enough to filter down to genuinely relevant roles before the Gemini brain sees them.

---

## Tuning

If you're seeing too many irrelevant jobs: add more terms to the `reject` list in `profile.json`.

If you're missing jobs you'd expect to see: lower `_MIN_SCORE` at the top of `jobs.py` (default: 10), or add more positive keywords to the profile.

---

## Credentials

None required. No API keys.
