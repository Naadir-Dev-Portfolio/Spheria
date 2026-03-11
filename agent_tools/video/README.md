# agent_tools/video

YouTube channel tracker for ESO. Monitors configured channels via their public RSS feeds (no YouTube Data API key needed), scores new videos against your interest profile, and enriches high-scoring videos with transcript summaries.

---

## Files

| File | Purpose |
|------|---------|
| `youtube.py` | YouTube channel tracker with keyword scoring and Gemini transcript summaries |

---

## youtube.py

### Standalone run

```bash
# Full run — fetch, score, and summarise (prints results to terminal)
python agent_tools/video/youtube.py
```

### Key function

```python
from tools.video.youtube import get_youtube_items

items = get_youtube_items(
    days_back=3,        # how far back to look
    max_items=15,       # cap on items passed to scoring
    max_summaries=5,    # max Gemini summary calls per run
)

# Each item dict:
# {
#     "title":       "How I built a personal AI OS",
#     "url":         "https://youtube.com/watch?v=...",
#     "channel":     "Fireship",
#     "published":   "2026-02-22 18:00",
#     "score":       9,
#     "summary":     "This video covers...",   # only present if score >= threshold
# }
```

---

## Architecture

Same two-stage design as news_feeds.py:

```
YouTube public RSS feeds (no API key needed)
    → fetch latest videos from all tracked channels
    → keyword pre-score against interest profile (no AI, instant)
    → videos scoring ≥ 7: fetch transcript → Gemini summary
    → videos scoring < 7: passed as title-only
```

Transcript fetching uses `youtube-transcript-api` (must be installed). If a video has no transcript, the tool falls back to title + description only. Many auto-generated English captions work fine.

---

## Configuring Channels

Channels are organised by category in the `CHANNELS` dict:

```python
CHANNELS = {
    "tech": [
        ("Fireship",   "UCsBjURrPoezykLs9EqgamOA"),
        ("Theo - t3.gg", "UCbRP3rAe-2B3rOJwfjBUeRQ"),
        # add more here
    ],
    "finance": [
        ("Graham Stephan", "UCV6KDgJskWaEckne5aPA0aQ"),
        # ...
    ],
}
```

### Finding a channel ID

1. Go to the channel page in a browser
2. Right-click → "View Page Source" → Ctrl+F `channelId`
3. Or: the part after `/channel/` in the URL IS the ID
4. Tool: https://www.streamweasels.com/tools/youtube-channel-id-finder/

The RSS URL is constructed automatically from the channel ID. No API key or quota needed.

---

## Interest Keywords

Uses the same keyword scoring as news_feeds.py — driven by `agents/intel_agent/profile.json`. Videos with keyword-rich titles score higher and are more likely to get summaries.

---

## Cost

Zero cost for data fetching (public RSS feeds). Gemini is called only for transcript summaries:
- Default max: 5 summaries per run
- Model: `gemini-2.0-flash`
- Cost: fractions of a penny per run

Transcripts can be large — this is the one tool where Gemini input tokens are higher per call. Still negligible in absolute terms.

---

## Dependencies

```bash
pip install youtube-transcript-api
```

Without this, the tool still runs but all videos are passed as title-only (no transcripts fetched).

---

## How It Fits Into ESO

```
Todo Agent
    → get_youtube_items(days_back=3, max_items=15, max_summaries=5)
    → scored/summarised videos sent to Gemini brain
    → Gemini creates "📺 Watch" tasks for genuinely relevant videos
```

---

## Credentials

| File | Purpose |
|------|---------|
| `Creds/gemini.json` | `{"api_key": "..."}` — used for transcript summaries |
