"""
youtube.py — YouTube channel tracker for ESO Agent
====================================================
Tracks configured YouTube channels via their public RSS feeds (no API key
needed), pre-scores new videos against interest keywords, then fetches
and summarises transcripts of high-scoring videos using a lightweight
Gemini call — the same two-stage architecture as news_feeds.py.

Architecture:
    YouTube RSS feeds (free, no API key)
        → keyword pre-score (no AI, < 1 second)
        → transcript fetch for high-scoring videos (youtube-transcript-api)
        → Gemini summariser (one small call per transcript)
        → main brain receives clean enriched summaries

── ADDING A NEW CHANNEL ────────────────────────────────────────────────────
1. Find the channel ID:
   - Go to the channel page in a browser
   - Right-click → "View Page Source" → Ctrl+F "channelId"
   - It looks like: "channelId":"UCxxxxxxxxxxxxxxxxxxxxxxx"
   - Or: youtube.com/channel/UCxxxxx — the part after /channel/ IS the ID
   - Some tools: https://www.streamweasels.com/tools/youtube-channel-id-finder/

2. Add a tuple ("Display Name", "CHANNEL_ID") to the relevant category in
   CHANNELS below.

3. That's it — the RSS feed URL is constructed automatically.

── TRANSCRIPT SUPPORT ───────────────────────────────────────────────────────
Requires: pip install youtube-transcript-api
Only fetches transcripts for videos scoring ≥ SUMMARISE_THRESHOLD.
If a video has no transcript, falls back to title + description only.
Many auto-generated English captions work fine.
────────────────────────────────────────────────────────────────────────────
"""

import os
import sys
import json
import re
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.shared.eso_config import get_creds_dir
from agent_tools.shared.eso_models import FLASH
_CREDS_DIR   = get_creds_dir()
_GEMINI_PATH = _CREDS_DIR / "gemini.json"

import requests


# ══════════════════════════════════════════════════════════════════════════════
#  CHANNELS
#
#  Organised by category. Add/remove freely — missing or broken feeds just
#  get skipped with a warning.
#
#  To find a channel ID:
#    → View page source on the channel page → search for "channelId"
#    → Or use: https://www.streamweasels.com/tools/youtube-channel-id-finder/
# ══════════════════════════════════════════════════════════════════════════════

CHANNELS = {

    # ── AI & Machine Learning ─────────────────────────────────────────────────
    "ai_ml": [
        ("Matt Wolfe",        "UChpleBmo18P08aKCIgti38g"),   # AI tools & workflows (user-confirmed)
        ("The AI Advantage",  "UCHhYXsLBEVVnbvsq57n1MTQ"),   # AI tools deep dives
        ("Yannic Kilcher",    "UCZHmQk67mSJgfCCTn7xBfew"),   # ML paper breakdowns
        ("Two Minute Papers", "UCbfYPyITQ-7l4upoX8nvctg"),   # AI research summaries
        ("AI Explained",      "UCNJ1Ymd5yFuUPtn21xtRbbw"),   # AI news + analysis
    ],

    # ── Tech & Building ───────────────────────────────────────────────────────
    "tech_building": [
        ("NetworkChuck",      "UC9x0AN7BWHpCDHSm9NiJFJQ"),   # geeky nerd stuff (user-confirmed)
        ("Fireship",          "UCsBjURrPoezykLs9EqgamOA"),   # quick tech explainers
        ("Theo - t3.gg",      "UCbRP3c757lWg9M-U7TyEkXA"),   # web dev + TypeScript
        ("ThePrimeagen",      "UC8ENHE5xdFSwx71u3fDH5Xw"),   # dev culture + tools
        ("Y Combinator",      "UCcefcZRL2oaA_uBNeo5UOWg"),   # startup talks
        ("Lex Fridman",       "UCSHZKyawb77ixDdsGog4iWA"),   # long-form tech/science
    ],

    # ── Crypto & Finance ──────────────────────────────────────────────────────
    "crypto_finance": [
        ("Coin Bureau",       "UCqK_GSMbpiV8spgD3ZGloSw"),   # crypto research + macro
        ("CryptosRUs",        "UCI7M65p3A-D3P4v5qW8POxQ"),   # crypto news + analysis
        ("Benjamin Cowen",    "UCRvqjQPSeaWn-uEx-w0XOIg"),   # crypto on-chain analysis
        ("InvestAnswers",     "UClgJyzwGs-GyaNxUHcLZrkg"),   # data-driven crypto
        ("Real Vision",       "UCBH5VZE_Y4F3CMcPIzPEB5A"),   # macro finance + crypto
    ],

    # ── UK Property ───────────────────────────────────────────────────────────
    # To add @propertyaccelerator and @MovingHomewithCharlie:
    # 1. Go to the channel page in YouTube
    # 2. View source → search for "channelId" → paste the UCxxxxxx ID below
    "uk_property": [
        ("Samuel Leeds",            "UCS6SES6btXx2tVFzWy4oToA"),   # UK property investing
        # ("Property Hub",          "PASTE_CHANNEL_ID_HERE"),       # @PropertyHubUK — ID not confirmed
        # ("Property Accelerator",  "PASTE_CHANNEL_ID_HERE"),       # @propertyaccelerator
        # ("Moving Home w/ Charlie","PASTE_CHANNEL_ID_HERE"),       # @MovingHomewithCharlie
    ],

    # ── Health & Performance ──────────────────────────────────────────────────
    "health_performance": [
        ("Huberman Lab",      "UC2D2CMWXMOVWx7giW1n3LIg"),   # science-based health
        ("Peter Attia MD",    "UC8kGsMa0LygSX9nkBcBH1Sg"),   # longevity + performance
        ("Jeff Nippard",      "UC68TLK0mAEzUyHx5x5k-S1Q"),   # evidence-based fitness
        ("RP Strength",       "UCfQgsKhHjSyRLOp9mnffqVg"),   # hypertrophy science
        ("Bryan Johnson",     "UCnRVL1-HJnXWB_Xi2dAoTcg"),   # Blueprint anti-aging protocol
    ],

    # ── Indie Building & Side Projects ────────────────────────────────────────
    "indie_building": [
        ("Marc Lou",          "UC12JO2IPlEViR-o6SLXKx1A"),   # ship fast, earn online
        # ("Levels.io",       "PASTE_CHANNEL_ID_HERE"),        # @levelsio — no active YT channel found
    ],
}


# ── HOW TO FIND A CHANNEL ID ─────────────────────────────────────────────────
# Method 1 (easiest): Go to https://www.youtube.com/@channelhandle/about
#                     View source → Ctrl+F "channelId" → copy the UCxxxxxx value
# Method 2: Use https://www.streamweasels.com/tools/youtube-channel-id-finder/
# Method 3: Go to channel page, view source, search for "externalId"
# ─────────────────────────────────────────────────────────────────────────────


# ══════════════════════════════════════════════════════════════════════════════
#  KEYWORD SCORING
#  Same scoring logic as news_feeds.py — reuses the same interest profile.
# ══════════════════════════════════════════════════════════════════════════════

_INTEREST_KEYWORDS = {

    # ── Crypto & on-chain ─────────────────────────────────────────────────────
    "mvrv":                  10,
    "sopr":                  10,
    "pi cycle":              10,
    "puell multiple":        10,
    "on-chain":               8,
    "bitcoin etf":            8,
    "fear and greed":         7,
    "btc dominance":          7,
    "xaut":                   8,
    "defi tvl":               7,
    "glassnode":              8,
    "solana":                 6,
    "bitcoin":                4,
    "btc":                    4,
    "crypto":                 4,
    "eth":                    4,
    "ethereum":               4,
    "altcoin":                4,
    "defi":                   4,
    "layer 2":                4,
    "blockchain":             2,

    # ── UK property ───────────────────────────────────────────────────────────
    "nuneaton":              10,
    "warwickshire":           8,
    "coventry":               6,
    "lisa":                  10,
    "lifetime isa":          10,
    "first-time buyer":       9,
    "first time buyer":       9,
    "stamp duty":             8,
    "mortgage rate":          9,
    "bank of england rate":   9,
    "base rate":              8,
    "house prices":           6,
    "uk housing":             6,
    "rightmove":              7,
    "help to buy":            5,
    "buy to let":             6,
    "property market":        6,

    # ── UK economy ────────────────────────────────────────────────────────────
    "bank of england":        8,
    "interest rate":          8,
    "uk inflation":           8,
    "cpi":                    6,
    "uk recession":           7,
    "uk gdp":                 6,
    "isa allowance":          8,
    "chancellor":             5,
    "ftse 100":               5,

    # ── US economy ────────────────────────────────────────────────────────────
    "federal reserve":        8,
    "fed rate":               8,
    "us inflation":           7,
    "us recession":           7,
    "powell":                 6,

    # ── AI & tech ─────────────────────────────────────────────────────────────
    "llm":                    7,
    "large language model":   7,
    "gemini":                 6,
    "openai":                 6,
    "claude":                 6,
    "gpt":                    5,
    "mistral":                5,
    "llama":                  5,
    "deepseek":               8,
    "ai agent":               7,
    "agentic":                7,
    "rag":                    6,
    "fine-tuning":            6,
    "open source model":      7,
    "model release":          7,
    "frontier model":         7,
    "ai regulation":          6,
    "china ai":               7,

    # ── Building & tools ──────────────────────────────────────────────────────
    "python":                 5,
    "chrome extension":       7,
    "react native":           6,
    "github actions":         5,
    "automation":             4,
    "microsoft graph":        6,
    "indie hacker":           4,
    "side project":           4,
    "saas":                   4,
    "bootstrapped":           4,
    "solopreneur":            4,

    # ── Health & performance ──────────────────────────────────────────────────
    "creatine":               7,
    "vo2 max":                7,
    "zone 2":                 7,
    "strength training":      5,
    "progressive overload":   6,
    "sleep":                  4,
    "circadian":              6,
    "cortisol":               5,
    "cognitive performance":  7,
    "longevity":              6,
    "omega-3":                5,
    "vitamin d":              5,
    "hrv":                    6,
    "periodisation":          6,
}


# ── Thresholds & limits ───────────────────────────────────────────────────────
_SUMMARISE_THRESHOLD = 7    # score needed to trigger transcript fetch + Gemini summary
_MAX_SUMMARIES       = 5    # max transcripts to summarise per run
_MAX_VIDEOS          = 15   # max total videos returned to main brain
_RECENCY_HOURS            = 72   # default recency window used when no cutoff is passed
_STANDALONE_DAYS          = 7   # days back when running this tool standalone
_STANDALONE_MAX_VIDEOS    = 15  # max videos returned standalone
_STANDALONE_MAX_SUMMARIES = 5   # max Gemini transcript summaries standalone
_TRANSCRIPT_CHARS    = 4000 # max transcript chars to send to Gemini


# ══════════════════════════════════════════════════════════════════════════════
#  RSS FETCH (YouTube provides per-channel RSS — no API key needed)
# ══════════════════════════════════════════════════════════════════════════════

def _channel_rss_url(channel_id: str) -> str:
    return f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"


def _fetch_channel(name: str, channel_id: str, cutoff=None) -> list[dict]:
    url = _channel_rss_url(channel_id)
    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if not resp.ok:
            print(f"    [WARN] YouTube RSS failed for '{name}': HTTP {resp.status_code}")
            return []
    except Exception as e:
        print(f"    [WARN] YouTube RSS failed for '{name}': {e}")
        return []

    # YouTube RSS is Atom format — parse with feedparser
    try:
        import feedparser
        feed = feedparser.parse(resp.text)
    except ImportError:
        raise RuntimeError("feedparser not installed. Run: pip install feedparser")

    if cutoff is None:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=_RECENCY_HOURS)
    videos   = []

    for entry in feed.entries[:15]:
        # Published date
        published = None
        for field in ["published_parsed", "updated_parsed"]:
            t = getattr(entry, field, None)
            if t:
                try:
                    published = datetime(*t[:6], tzinfo=timezone.utc)
                    break
                except Exception:
                    pass

        if published and published < cutoff:
            continue

        title       = getattr(entry, "title", "").strip()
        description = ""

        # YouTube Atom entries use media:group/media:description
        media_group = getattr(entry, "media_group", None)
        if media_group and isinstance(media_group, dict):
            description = media_group.get("media_description", "") or ""

        # Fallback: summary field
        if not description:
            description = getattr(entry, "summary", "") or ""

        description = re.sub(r"<[^>]+>", " ", description)
        description = re.sub(r"\s+", " ", description).strip()[:400]

        link = getattr(entry, "link", "")

        # Extract video ID from link (for transcript API)
        video_id = ""
        m = re.search(r"v=([A-Za-z0-9_-]{11})", link)
        if m:
            video_id = m.group(1)

        if not title:
            continue

        videos.append({
            "source":      name,
            "category":    "",
            "channel_id":  channel_id,
            "video_id":    video_id,
            "title":       title,
            "description": description,
            "url":         link,
            "published":   published.strftime("%Y-%m-%d %H:%M") if published else "",
            "score":       0,
            "summarised":  False,
            "summary":     description,  # will be replaced if transcript is fetched
        })

    return videos


# ══════════════════════════════════════════════════════════════════════════════
#  PRE-SCORER
# ══════════════════════════════════════════════════════════════════════════════

def _pre_score(video: dict) -> int:
    """Fast keyword match — no AI."""
    text  = (video["title"] + " " + video["description"]).lower()
    score = 0
    for keyword, weight in _INTEREST_KEYWORDS.items():
        if keyword in text:
            score += weight
    return score


# ══════════════════════════════════════════════════════════════════════════════
#  TRANSCRIPT FETCH
# ══════════════════════════════════════════════════════════════════════════════

def _fetch_transcript(video_id: str) -> str:
    """
    Fetch the transcript (captions) for a YouTube video.
    Requires: pip install youtube-transcript-api  (tested with v1.2.4)
    Returns plain text transcript, or "" if unavailable.
    """
    if not video_id:
        return ""

    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        from youtube_transcript_api._errors import (
            TranscriptsDisabled, NoTranscriptFound, RequestBlocked, IpBlocked
        )
    except ImportError:
        return ""

    try:
        api    = YouTubeTranscriptApi()
        data   = api.fetch(video_id, languages=["en", "en-GB", "en-US"])
        chunks = [snippet.text for snippet in data]
        text   = " ".join(chunks)
        text   = re.sub(r"\s+", " ", text).strip()
        return text[:_TRANSCRIPT_CHARS]

    except (NoTranscriptFound, TranscriptsDisabled, RequestBlocked, IpBlocked):
        return ""
    except Exception:
        return ""


# ══════════════════════════════════════════════════════════════════════════════
#  GEMINI SUMMARISER
# ══════════════════════════════════════════════════════════════════════════════

def _summarise_video(title: str, transcript: str, api_key: str | None = None) -> str:
    """
    Lightweight Gemini call — no profile injected, just: summarise the video.
    Returns a 3-sentence summary or "" on failure.

    api_key: if provided, use directly. If None, reads from gemini.json.
    """
    try:
        import google.generativeai as genai
        if not api_key:
            with open(_GEMINI_PATH, encoding="utf-8") as f:
                api_key = json.load(f).get("api_key", "")
        genai.configure(api_key=api_key)
    except Exception:
        return ""

    prompt = f"""Summarise this YouTube video transcript in exactly 3 sentences for a busy reader.
Be specific. Include concrete numbers, names, timestamps, or findings where present.
Do not use filler phrases like "the video discusses" or "this video covers".
Focus on the most actionable or interesting insights.

Video title: {title}
Transcript: {transcript[:3500]}

Return only the 3-sentence summary. Nothing else."""

    try:
        model    = genai.GenerativeModel(FLASH)
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception:
        return ""


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN FUNCTION
# ══════════════════════════════════════════════════════════════════════════════

def get_youtube_items(days_back: int | None = None, max_items: int | None = None,
                      max_summaries: int | None = None, api_key: str | None = None) -> list[dict]:
    """
    Fetch recent videos from all configured channels, score them, and
    enrich high-scoring ones with Gemini transcript summaries.

    Args:
        days_back:     How many days back to include videos (default: _STANDALONE_DAYS).
        max_items:     Cap on videos returned to the caller (default: _STANDALONE_MAX_VIDEOS).
        max_summaries: Max Gemini transcript summaries per run (default: _STANDALONE_MAX_SUMMARIES).
        api_key:       Optional Gemini API key. If None, reads from gemini.json.

    Returns list of dicts with keys:
        source, category, title, description, summary, url,
        published, score, summarised, video_id
    """
    days_back     = days_back     if days_back     is not None else _STANDALONE_DAYS
    max_items     = max_items     if max_items     is not None else _STANDALONE_MAX_VIDEOS
    max_summaries = max_summaries if max_summaries is not None else _STANDALONE_MAX_SUMMARIES
    cutoff        = datetime.now(timezone.utc) - timedelta(days=days_back)

    try:
        import feedparser  # noqa
    except ImportError:
        raise RuntimeError("feedparser not installed. Run: pip install feedparser")

    total_channels = sum(len(v) for v in CHANNELS.values())
    print(f"  Fetching {total_channels} channels ({len(CHANNELS)} categories, last {days_back}d)...")

    all_videos     = []
    seen_ids_global = set()

    for category, channels in CHANNELS.items():
        for name, channel_id in channels:
            if channel_id in seen_ids_global:
                continue
            seen_ids_global.add(channel_id)

            videos = _fetch_channel(name, channel_id, cutoff)
            for v in videos:
                v["category"] = category
                v["score"]    = _pre_score(v)

            if videos:
                scored = sum(1 for v in videos if v["score"] > 0)
                print(f"    ✓ {name:<30} {len(videos)} video(s)  ({scored} scored)")
            # silent for empty channels — too noisy
            all_videos.extend(videos)

    if not all_videos:
        print("  No videos found in this time window.\n")
        return []

    # Deduplicate by video URL
    seen_urls = set()
    unique_videos = []
    for v in all_videos:
        if v["url"] not in seen_urls:
            seen_urls.add(v["url"])
            unique_videos.append(v)

    unique_videos.sort(key=lambda v: v["score"], reverse=True)
    unique_videos = [v for v in unique_videos if v["score"] > 0]

    above_threshold = [v for v in unique_videos if v["score"] >= _SUMMARISE_THRESHOLD]
    print(f"\n  {len(all_videos)} raw → {len(unique_videos)} scored → "
          f"{len(above_threshold)} above transcript threshold (≥{_SUMMARISE_THRESHOLD})\n")

    # Enrich top-scoring videos with transcript summaries.
    # Build a candidate queue: above-threshold videos first, then below-threshold
    # as fallback. If a transcript is unavailable or summary fails, move to the
    # next candidate so no summary slots are wasted.
    below_threshold = [v for v in unique_videos if 0 < v["score"] < _SUMMARISE_THRESHOLD]
    candidates = (
        [v for v in above_threshold if v.get("video_id")] +
        [v for v in below_threshold  if v.get("video_id")]
    )

    if candidates:
        print(f"  Fetching transcripts + summarising up to {max_summaries} videos "
              f"({len(above_threshold)} above threshold + {len(below_threshold)} fallback)...")
    summaries_done = 0
    attempts       = 0

    for video in candidates:
        if summaries_done >= max_summaries:
            break
        attempts += 1
        short_title = video["title"][:55] + ("…" if len(video["title"]) > 55 else "")
        fallback_tag = "" if video["score"] >= _SUMMARISE_THRESHOLD else " [fallback]"
        print(f"    [{summaries_done + 1}/{max_summaries}] {video['source']}{fallback_tag}: {short_title}")

        transcript = _fetch_transcript(video["video_id"])
        if transcript:
            print(f"           transcript fetched ({len(transcript)} chars) — summarising...")
            summary = _summarise_video(video["title"], transcript, api_key=api_key)
            if summary:
                video["summary"]    = summary
                video["summarised"] = True
                summaries_done += 1
                print(f"           ✓ summarised")
            else:
                print(f"           — summary failed, trying next")
        else:
            print(f"           — no transcript available, trying next")
        time.sleep(0.5)

    if candidates:
        print(f"\n  ✓ {summaries_done}/{max_summaries} transcripts summarised\n")

    return unique_videos[:max_items]


# ══════════════════════════════════════════════════════════════════════════════
#  PREVIEW / STANDALONE RUN
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import subprocess

    PREVIEW_FILE = ROOT / "agents" / "intel_agent" / "youtube_preview.txt"

    # ── Standalone / Preview mode — always writes a preview file ─────────────
    print("\n📺 ESO YouTube Tracker — Preview")
    print("=" * 40)
    total_channels = sum(len(v) for v in CHANNELS.values())
    print(f"Channels : {total_channels} across {len(CHANNELS)} categories")
    print(f"Window   : last {_RECENCY_HOURS}h  |  summarise threshold: {_SUMMARISE_THRESHOLD}\n")
    print("Fetching...\n")

    videos = get_youtube_items(max_items=40)

    high   = [v for v in videos if v["score"] >= _SUMMARISE_THRESHOLD]
    medium = [v for v in videos if 0 < v["score"] < _SUMMARISE_THRESHOLD]

    divider = "═" * 70
    lines   = [
        "YOUTUBE TRACKER PREVIEW",
        f"Generated  : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Window     : last {_RECENCY_HOURS} hours",
        f"Categories : {', '.join(CHANNELS.keys())}",
        "",
        "HOW SCORING WORKS:",
        f"  0          → dropped, never sent to Gemini",
        f"  1–{_SUMMARISE_THRESHOLD - 1:<2}       → sent as title + description only",
        f"  {_SUMMARISE_THRESHOLD}+         → transcript fetched and AI-summarised",
        "",
        divider,
        f"HIGH SIGNAL ({len(high)} videos, score ≥ {_SUMMARISE_THRESHOLD})",
        divider,
        "",
    ]

    if high:
        for v in high:
            tag = " ✦ AI SUMMARY" if v.get("summarised") else " [no transcript or capped]"
            lines.append(f"  Score {v['score']:>2} | [{v['category']}] {v['source']}{tag}")
            lines.append(f"  Published : {v['published']}")
            lines.append(f"  Title     : {v['title']}")
            lines.append(f"  Summary   : {v['summary'][:400]}")
            lines.append(f"  URL       : {v['url']}")
            lines.append("")
    else:
        lines.append("  (none above threshold in this time window)\n")

    lines += [
        divider,
        f"MEDIUM SIGNAL ({len(medium)} videos, score 1–{_SUMMARISE_THRESHOLD - 1})",
        "These are sent to Gemini as title + description only.",
        divider,
        "",
    ]

    if medium:
        for v in medium:
            lines.append(f"  Score {v['score']:>2} | [{v['category']}] {v['source']}")
            lines.append(f"  {v['published']}  {v['title']}")
            if v["description"]:
                lines.append(f"  {v['description'][:120]}")
            lines.append("")
    else:
        lines.append("  (none)\n")

    lines += [
        divider,
        "CHANNEL STATUS",
        divider,
        "",
    ]

    for category, channels in CHANNELS.items():
        lines.append(f"  [{category}]")
        for name, channel_id in channels:
            matched = [v for v in videos if v["source"] == name]
            lines.append(f"    {name:30s}  {len(matched)} video(s) in window")
        lines.append("")

    lines += [divider, "END OF PREVIEW", divider]

    with open(PREVIEW_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"  ✓ {len(high)} high-signal | {len(medium)} medium-signal")
    print(f"  Opening preview...\n")

    try:
        if sys.platform == "win32":
            os.startfile(PREVIEW_FILE)
        elif sys.platform == "darwin":
            subprocess.run(["open", str(PREVIEW_FILE)])
        else:
            subprocess.run(["xdg-open", str(PREVIEW_FILE)])
    except Exception as ex:
        print(f"  Could not auto-open: {ex}")
        print(f"  File at: {PREVIEW_FILE}")
