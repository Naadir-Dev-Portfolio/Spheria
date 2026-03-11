# agent_tools/news

News and RSS reader for ESO. Fetches articles from curated RSS feeds and HackerNews, scores them against your interest profile, then enriches high-scoring items with Gemini summaries.

---

## Files

| File | Purpose |
|------|---------|
| `news_feeds.py` | RSS + HackerNews reader with keyword scoring and Gemini enrichment |

---

## news_feeds.py

### Standalone run

```bash
# Full run — fetch, score, and summarise (prints scored items to terminal)
python agent_tools/news/news_feeds.py
```

### Key function

```python
from tools.news.news_feeds import get_news_items

items = get_news_items(
    days_back=2,        # how far back to look
    max_items=40,       # cap on items passed to scoring
    max_summaries=15,   # max Gemini summary calls per run
)

# Each item dict:
# {
#     "title":       "OpenAI releases new model",
#     "url":         "https://...",
#     "source":      "The Verge",
#     "published":   "2026-02-23 14:30",
#     "score":       12,
#     "summary":     "OpenAI announced...",   # only present if score >= threshold
# }
```

---

## Architecture

The two-stage design keeps costs near zero while still enriching the things that matter:

```
RSS feeds + HackerNews API
    → fetch all articles (parallel, ThreadPoolExecutor)
    → keyword pre-score against interest profile (no AI, instant)
    → items scoring ≥ 8: fetch full article → Gemini summary
    → items scoring < 8: passed as title-only (no Gemini call)
```

Gemini is called at most `max_summaries` times (default: 15). There's a 5-second delay between Gemini calls to avoid rate limits. On a typical daily run this means ~60–75 seconds total for the news step.

---

## Configuring Feeds

Feeds are organised by category in the `FEEDS` dict at the top of the file:

```python
FEEDS = {
    "world_news": [
        ("Sky News", "https://feeds.skynews.com/feeds/rss/home.xml"),
        ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
        # add more here
    ],
    "tech": [
        ("The Verge", "https://www.theverge.com/rss/index.xml"),
        # ...
    ],
    # add new categories freely
}
```

HackerNews is handled via `"hn_api"` as the URL — it uses the HackerNews JSON API rather than RSS.

Broken or slow feeds are skipped with a warning. Nothing crashes.

---

## Interest Keywords

The scoring uses keyword lists defined in `agents/intel_agent/profile.json`. A higher keyword density in the title/description → higher score. Items above the threshold get Gemini summaries; the rest are passed as title-only context.

---

## Cost

Zero cost for data fetching (all RSS + public APIs). Gemini is called only for summaries:
- Default max: 15 summaries per run
- Model: `gemini-2.0-flash`
- Cost: fractions of a penny per run

---

## How It Fits Into ESO

```
Todo Agent
    → get_news_items(days_back=2, max_items=40, max_summaries=15)
    → enriched items sent to Gemini brain
    → Gemini decides which items warrant a "look into" task
```

---

## Credentials

| File | Purpose |
|------|---------|
| `Creds/gemini.json` | `{"api_key": "..."}` — used for article summaries |
