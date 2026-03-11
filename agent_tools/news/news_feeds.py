"""
news_feeds.py — News & RSS reader for ESO Agent
================================================
Fetches articles from curated RSS feeds and HackerNews, pre-scores them
against the user's interest profile, then enriches high-scoring items
by fetching the full article and summarising it with a lightweight Gemini call.

Architecture:
    RSS feeds + HackerNews API
        → keyword pre-score (no AI, fast, < 1 second)
        → fetch full content for items scoring above threshold
        → Gemini summariser (one small call per article)
        → main brain receives clean enriched summaries

── ADDING A NEW FEED ────────────────────────────────────────────────────────
Add a tuple ("Display Name", "rss_url") to the relevant category in FEEDS.
Use "hn_api" as the URL for HackerNews — it's handled via JSON API.
If a feed URL breaks, it logs a warning and continues — nothing crashes.
─────────────────────────────────────────────────────────────────────────────
"""

import os
import sys
import time
import json
import re
from pathlib import Path
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools.shared.eso_config import get_creds_dir
from agent_tools.shared.eso_models import FLASH
_CREDS_DIR   = get_creds_dir()
_GEMINI_PATH = _CREDS_DIR / "gemini.json"

import requests


# ══════════════════════════════════════════════════════════════════════════════
#  FEEDS
#  Organised by category. Add/remove freely — broken feeds just get skipped.
# ══════════════════════════════════════════════════════════════════════════════

FEEDS = {

    # ── World News ────────────────────────────────────────────────────────────
    "world_news": [
        ("Sky News",          "https://feeds.skynews.com/feeds/rss/home.xml"),
        ("Al Jazeera",        "https://www.aljazeera.com/xml/rss/all.xml"),
        ("BBC News",          "http://feeds.bbci.co.uk/news/rss.xml"),
        ("Reuters",           "https://feeds.reuters.com/reuters/topNews"),
    ],

    # ── UK News & Economy ─────────────────────────────────────────────────────
    "uk_news_economy": [
        ("BBC UK",            "http://feeds.bbci.co.uk/news/uk/rss.xml"),
        ("BBC Business",      "http://feeds.bbci.co.uk/news/business/rss.xml"),
        ("The Guardian UK",   "https://www.theguardian.com/uk/rss"),
        ("The Guardian Econ", "https://www.theguardian.com/business/economics/rss"),
        ("Sky News Business", "https://feeds.skynews.com/feeds/rss/business.xml"),
        ("MoneySavingExpert", "https://www.moneysavingexpert.com/news/rss/"),
        ("This is Money",     "https://www.thisismoney.co.uk/money/index.rss"),
        ("Bank of England",   "https://www.bankofengland.co.uk/rss/news"),
    ],

    # ── US Economy ────────────────────────────────────────────────────────────
    "us_economy": [
        ("Reuters Business",  "https://feeds.reuters.com/reuters/businessNews"),
        ("Yahoo Finance",     "https://finance.yahoo.com/news/rssindex"),
        ("MarketWatch",       "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
        ("CNBC Economy",      "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    ],

    # ── Global Economy (Japan, China, Asia) ───────────────────────────────────
    "global_economy": [
        ("Japan Times",       "https://www.japantimes.co.jp/feed/"),
        ("South China Morning Post", "https://www.scmp.com/rss/91/feed"),
        ("Reuters Asia",      "https://feeds.reuters.com/reuters/AsianTopNews"),
        ("Nikkei Asia",       "https://asia.nikkei.com/rss/feed/nar"),
    ],

    # ── Crypto & Web3 ─────────────────────────────────────────────────────────
    "crypto_web3": [
        ("The Block",         "https://www.theblock.co/rss.xml"),
        ("Decrypt",           "https://decrypt.co/feed"),
        ("CoinDesk",          "https://www.coindesk.com/arc/outboundfeeds/rss/"),
        ("Glassnode Insights","https://insights.glassnode.com/feed"),
        ("CoinTelegraph",     "https://cointelegraph.com/rss"),
    ],

    # ── AI, Tech & New Tools ──────────────────────────────────────────────────
    "ai_tech": [
        ("HackerNews",        "hn_api"),
        ("Simon Willison",    "https://simonwillison.net/atom/entries/"),
        ("The Verge AI",      "https://www.theverge.com/ai-artificial-intelligence/rss/index.xml"),
        ("VentureBeat AI",    "https://venturebeat.com/category/ai/feed/"),
        ("MIT Tech Review",   "https://www.technologyreview.com/feed/"),
        ("Ars Technica",      "https://feeds.arstechnica.com/arstechnica/technology-lab"),
        ("TechCrunch AI",     "https://techcrunch.com/category/artificial-intelligence/feed/"),
    ],

    # ── UK Property ───────────────────────────────────────────────────────────
    "uk_property": [
        ("Property Industry Eye", "https://propertyindustryeye.com/feed/"),
        ("This is Money Property","https://www.thisismoney.co.uk/home/property/index.rss"),
        ("The Negotiator",    "https://thenegotiator.co.uk/feed/"),
        ("Property Wire",     "https://www.propertywire.com/feed/"),
        ("BBC Property",      "http://feeds.bbci.co.uk/news/business/market-data/rss.xml"),
    ],

    # ── Health & Performance ──────────────────────────────────────────────────
    "health_performance": [
        ("Examine.com",       "https://examine.com/feed/"),
        ("FoundMyFitness",    "https://www.foundmyfitness.com/feed"),
    ],

    # ── Indie Building & Side Projects ────────────────────────────────────────
    # Lower priority — dip in occasionally but not a core focus
    "indie_building": [
        ("Indie Hackers",     "https://www.indiehackers.com/feed.rss"),
        ("r/SideProject",     "https://www.reddit.com/r/SideProject/.rss"),
    ],

    # ── Reddit Tech & AI ─────────────────────────────────────────────────────
    # Community signals — what people are actually talking about
    "reddit_tech": [
        ("r/technology",             "https://www.reddit.com/r/technology/.rss"),
        ("r/gadgets",                "https://www.reddit.com/r/gadgets/.rss"),
        ("r/ArtificialIntelligence", "https://www.reddit.com/r/ArtificialIntelligence/.rss"),
        ("r/OpenAI",                 "https://www.reddit.com/r/OpenAI/.rss"),
    ],
}


# ══════════════════════════════════════════════════════════════════════════════
#  KEYWORD SCORING
#
#  How it works:
#    Every article title + description is scanned for these keywords.
#    Each match adds its weight to the article's total score.
#    Multiple matches stack — an article about MVRV + Bitcoin ETF scores 18.
#
#  Score → action:
#    0         : dropped before Gemini sees it
#    1–7       : passed to Gemini as title + description only (cheap)
#    8+        : full article fetched and summarised by Gemini (thorough)
#
#  Weights:
#    10 = Direct personal relevance (your specific situation)
#     8 = Very high interest domain
#     6 = Strong interest
#     4 = Moderate / background interest
#     2 = Weak signal — only useful if combined with other keywords
# ══════════════════════════════════════════════════════════════════════════════

_INTEREST_KEYWORDS = {

    # ── Crypto on-chain signals — highest priority ────────────────────────────
    # These are the specific indicators you use for deployment decisions
    "mvrv":                  10,
    "sopr":                  10,
    "pi cycle":              10,
    "puell multiple":        10,
    "glassnode":              9,
    "on-chain":               8,
    "fear and greed":         7,
    "bitcoin etf":            8,
    "btc dominance":          7,
    "sats":                   5,
    "btc":                    4,
    "bitcoin":                4,
    "solana":                 6,
    "sol":                    4,
    "cosmos":                 5,
    "atom":                   5,
    "xaut":                   8,   # gold-backed token you hold
    "defi tvl":               7,
    "defi":                   4,
    "altcoin":                4,
    "crypto":                 3,
    "blockchain":             2,
    "layer 2":                4,
    "eth":                    4,
    "ethereum":               4,

    # ── UK property — your active search ─────────────────────────────────────
    "nuneaton":              10,   # your target area
    "warwickshire":           8,
    "coventry":               6,   # nearby market indicator
    "lisa":                  10,   # lifetime ISA — directly relevant
    "lifetime isa":          10,
    "first-time buyer":       9,
    "first time buyer":       9,
    "stamp duty":             8,
    "mortgage rate":          9,
    "base rate":              8,
    "bank of england rate":   9,
    "house prices":           6,
    "uk housing":             6,
    "rightmove":              7,
    "zoopla":                 6,
    "help to buy":            5,
    "leasehold":              5,
    "conveyancing":           6,
    "survey":                 4,
    "property market":        6,

    # ── UK economy ───────────────────────────────────────────────────────────
    "bank of england":        8,
    "interest rate":          8,
    "uk inflation":           8,
    "cpi":                    6,
    "rpi":                    5,
    "uk recession":           7,
    "uk gdp":                 6,
    "chancellor":             5,
    "autumn statement":       7,
    "spring budget":          7,
    "hmrc":                   7,
    "isa allowance":          8,
    "ns&i":                   7,
    "premium bond":           6,
    "ftse":                   5,
    "ftse 100":               5,
    "uk etf":                 6,
    "oeic":                   5,

    # ── UK unemployment & labour market ──────────────────────────────────────
    "uk unemployment":        7,
    "unemployment rate":      7,
    "claimant count":         7,   # UK-specific unemployment measure
    "uk jobs":                5,
    "uk labour market":       6,
    "redundancies":           6,
    "uk payrolls":            5,
    "job vacancies uk":       5,

    # ── US unemployment & labour market ──────────────────────────────────────
    "us unemployment":        7,
    "non-farm payrolls":      7,   # the big monthly US jobs report
    "nfp":                    6,
    "jobless claims":         6,
    "initial claims":         5,
    "jobs report":            6,
    "us labor market":        6,
    "us labour market":       6,
    "layoffs":                5,
    "tech layoffs":           6,

    # ── US economy ───────────────────────────────────────────────────────────
    "federal reserve":        8,
    "fed rate":               8,
    "us inflation":           7,
    "us gdp":                 6,
    "s&p 500":                5,
    "us recession":           7,
    "nasdaq":                 5,
    "powell":                 6,   # Jerome Powell — Fed chair
    "us treasury":            6,
    "us debt":                5,
    "tariff":                 5,
    "dollar":                 4,

    # ── Japan & China — AI + economic watch ──────────────────────────────────
    "japan":                  4,
    "bank of japan":          6,
    "yen":                    5,
    "nikkei":                 5,
    "china":                  4,
    "beijing":                4,
    "xi jinping":             4,
    "china ai":               7,
    "deepseek":               8,   # Chinese AI model — important to track
    "baidu":                  5,
    "alibaba ai":             6,
    "huawei":                 6,
    "china tech":             6,
    "china economy":          6,
    "yuan":                   5,
    "brics":                  5,

    # ── AI race & new tools ───────────────────────────────────────────────────
    "llm":                    7,
    "large language model":   7,
    "gemini":                 6,
    "openai":                 6,
    "gpt":                    5,
    "claude":                 6,
    "mistral":                5,
    "llama":                  5,
    "open source model":      7,
    "ai agent":               7,
    "agentic":                7,
    "rag":                    6,
    "fine-tuning":            6,
    "ai regulation":          6,
    "ai act":                 6,
    "frontier model":         7,
    "model release":          7,
    "benchmark":              5,
    "copilot":                5,
    "show hn":                6,   # HackerNews "Show HN" = new tool demos

    # ── Building & tools (your stack) ────────────────────────────────────────
    "python":                 5,
    "chrome extension":       7,
    "react native":           6,
    "github actions":         5,
    "api":                    3,
    "automation":             4,
    "microsoft graph":        6,
    "power automate":         4,
    "copilot studio":         5,
    "no-code":                4,
    "low-code":               4,
    "indie hacker":           4,
    "side project":           4,
    "solopreneur":            4,
    "saas":                   4,
    "bootstrapped":           4,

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
    "nootropic":              5,
    "longevity":              6,
    "omega-3":                5,
    "vitamin d":              5,
    "gut health":             5,
    "hrv":                    6,   # heart rate variability
    "rpe":                    5,   # rate of perceived exertion
    "periodisation":          6,
}


# ── Thresholds & limits ───────────────────────────────────────────────────────
_SUMMARISE_THRESHOLD = 8   # score needed to trigger full article fetch + Gemini summary
_MAX_SUMMARIES       = 15  # max articles to get full Gemini summaries per run
                           # Gemini free tier ≈ 10 RPM → 6s gap → 15 summaries ≈ 90s
                           # Articles below this cap still go to the main brain as title+description
_MAX_ARTICLES        = 40  # max total articles returned to main brain (raised to match wider feed list)
_RECENCY_HOURS           = 48  # default recency window used when no cutoff is passed
_STANDALONE_DAYS         = 3   # days back when running this tool standalone
_STANDALONE_MAX_ARTICLES  = 30  # max articles returned standalone
_STANDALONE_MAX_SUMMARIES = 10  # max Gemini summaries standalone
_SUMMARISE_DELAY     = 5   # seconds between Gemini calls — safe for 15 RPM


# ══════════════════════════════════════════════════════════════════════════════
#  RSS FETCH
# ══════════════════════════════════════════════════════════════════════════════

def _fetch_rss(name: str, url: str, cutoff=None) -> list[dict]:
    try:
        import feedparser
    except ImportError:
        raise RuntimeError("feedparser not installed. Run: pip install feedparser")

    try:
        feed = feedparser.parse(url)
    except Exception as e:
        print(f"    [WARN] RSS failed '{name}': {e}")
        return []

    if cutoff is None:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=_RECENCY_HOURS)
    articles = []

    for entry in feed.entries[:30]:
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

        title   = getattr(entry, "title", "").strip()
        summary = getattr(entry, "summary", "") or getattr(entry, "description", "")
        link    = getattr(entry, "link", "")

        summary = re.sub(r"<[^>]+>", " ", summary)
        summary = re.sub(r"\s+", " ", summary).strip()[:500]

        if not title:
            continue

        articles.append({
            "source":     name,
            "category":   "",
            "title":      title,
            "summary":    summary,
            "url":        link,
            "published":  published.strftime("%Y-%m-%d %H:%M") if published else "",
            "score":      0,
            "summarised": False,
        })

    return articles


# ══════════════════════════════════════════════════════════════════════════════
#  HACKERNEWS FETCH
# ══════════════════════════════════════════════════════════════════════════════

def _fetch_hackernews(min_score: int = 50, max_items: int = 30, cutoff=None) -> list[dict]:
    try:
        resp = requests.get(
            "https://hacker-news.firebaseio.com/v0/topstories.json",
            timeout=10,
        )
        if not resp.ok:
            return []
        story_ids = resp.json()[:100]
    except Exception as e:
        print(f"    [WARN] HackerNews: {e}")
        return []

    articles = []
    if cutoff is None:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=_RECENCY_HOURS)

    for story_id in story_ids:
        if len(articles) >= max_items:
            break
        try:
            r    = requests.get(f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json", timeout=5)
            item = r.json() if r.ok else None
        except Exception:
            continue

        if not item or item.get("type") != "story":
            continue
        if item.get("score", 0) < min_score:
            continue

        ts        = item.get("time", 0)
        published = datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None
        if published and published < cutoff:
            continue

        hn_score = item.get("score", 0)
        comments = item.get("descendants", 0)

        articles.append({
            "source":     "HackerNews",
            "category":   "ai_tech",
            "title":      item.get("title", "").strip(),
            "summary":    f"HN score: {hn_score} points | {comments} comments",
            "url":        item.get("url", f"https://news.ycombinator.com/item?id={story_id}"),
            "published":  published.strftime("%Y-%m-%d %H:%M") if published else "",
            "score":      0,
            "hn_score":   hn_score,
            "summarised": False,
        })
        time.sleep(0.05)

    return articles


# ══════════════════════════════════════════════════════════════════════════════
#  PRE-SCORER
# ══════════════════════════════════════════════════════════════════════════════

def _pre_score(article: dict) -> int:
    """Fast keyword match — no AI, runs in microseconds."""
    text  = (article["title"] + " " + article["summary"]).lower()
    score = 0

    for keyword, weight in _INTEREST_KEYWORDS.items():
        if keyword in text:
            score += weight

    # HackerNews community signal bonus
    hn = article.get("hn_score", 0)
    if hn > 500:   score += 5
    elif hn > 200: score += 3
    elif hn > 100: score += 1

    return score


# ══════════════════════════════════════════════════════════════════════════════
#  ARTICLE SUMMARISER (lightweight Gemini call)
# ══════════════════════════════════════════════════════════════════════════════

def _fetch_article_text(url: str) -> str:
    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        if not resp.ok:
            return ""
        text = re.sub(r"<script[^>]*>.*?</script>", " ", resp.text, flags=re.DOTALL)
        text = re.sub(r"<style[^>]*>.*?</style>",  " ", text,      flags=re.DOTALL)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+",     " ", text).strip()
        return text[:3000]
    except Exception:
        return ""


def _summarise_article(title: str, body: str, api_key: str | None = None) -> str:
    """
    Summarise an article in 3 sentences using Gemini.
    Retries up to 3 times with exponential backoff on rate-limit (429) errors.

    api_key: if provided, use directly. If None, reads from gemini.json.
    This makes the function usable by external programs without touching the
    local credentials file.
    """
    try:
        import google.generativeai as genai
        if not api_key:
            with open(_GEMINI_PATH, encoding="utf-8") as f:
                api_key = json.load(f).get("api_key", "")
        genai.configure(api_key=api_key)
    except Exception:
        return ""

    prompt = f"""Summarise this article in exactly 3 sentences for a busy reader.
Be specific. Include concrete numbers, names, or findings where present.
Do not use filler phrases like "the article discusses" or "this piece covers".

Title: {title}
Content: {body[:2000]}

Return only the 3-sentence summary. Nothing else."""

    model = genai.GenerativeModel(FLASH)

    # Retry with exponential backoff on rate-limit errors
    # Free tier is ~10 RPM — backoff windows: 15s, 30s, 60s
    retry_delays = [15, 30, 60]
    for attempt, wait in enumerate([0] + retry_delays, 0):
        if wait:
            print(f"           ⏳ rate limit — waiting {wait}s before retry {attempt}/{len(retry_delays)}...")
            time.sleep(wait)
        try:
            response = model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            err = str(e).lower()
            if "429" in err or "quota" in err or "rate" in err or "resource exhausted" in err:
                if attempt < len(retry_delays):
                    continue   # will retry with backoff
                print(f"           ✗ rate limit — all retries exhausted")
                return ""
            # Non-rate-limit error — don't retry
            print(f"           ✗ error: {type(e).__name__}: {str(e)[:80]}")
            return ""

    return ""


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN FUNCTION
# ══════════════════════════════════════════════════════════════════════════════

def _fetch_feed_worker(category: str, name: str, url: str, cutoff=None) -> tuple[str, list[dict]]:
    """Worker function for parallel feed fetching. Returns (name, articles)."""
    if url == "hn_api":
        articles = _fetch_hackernews(min_score=50, max_items=20, cutoff=cutoff)
    else:
        articles = _fetch_rss(name, url, cutoff)

    for a in articles:
        a["category"] = category
        a["score"]    = _pre_score(a)

    return name, articles


def get_news_items(days_back: int | None = None, max_items: int | None = None,
                   max_summaries: int | None = None, api_key: str | None = None) -> list[dict]:
    """
    Fetch, score, and enrich news from all configured feeds.

    Feeds are fetched in parallel (ThreadPoolExecutor) — typically 5–10x faster
    than sequential fetching when you have 30+ sources.

    Args:
        days_back:     How many days back to include articles (default: _STANDALONE_DAYS).
        max_items:     Cap on articles returned to the caller (default: _STANDALONE_MAX_ARTICLES).
        max_summaries: Max Gemini summaries per run (default: _STANDALONE_MAX_SUMMARIES).
        api_key:       Optional Gemini API key. If None, reads from gemini.json.

    Returns list of article dicts with keys:
        source, category, title, summary, url, published, score, summarised
    """
    days_back     = days_back     if days_back     is not None else _STANDALONE_DAYS
    max_items     = max_items     if max_items     is not None else _STANDALONE_MAX_ARTICLES
    max_summaries = max_summaries if max_summaries is not None else _STANDALONE_MAX_SUMMARIES
    cutoff        = datetime.now(timezone.utc) - timedelta(days=days_back)

    try:
        import feedparser  # noqa
    except ImportError:
        raise RuntimeError("feedparser not installed. Run: pip install feedparser")

    # ── Build task list ───────────────────────────────────────────────────────
    tasks = [
        (category, name, url)
        for category, feeds in FEEDS.items()
        for name, url in feeds
    ]
    total_feeds = len(tasks)
    print(f"  Fetching {total_feeds} feeds in parallel (last {days_back}d)...")

    # ── Parallel fetch ────────────────────────────────────────────────────────
    all_articles   = []
    feeds_active   = 0
    feeds_empty    = 0
    feeds_failed   = 0

    with ThreadPoolExecutor(max_workers=12) as executor:
        futures = {
            executor.submit(_fetch_feed_worker, cat, name, url, cutoff): name
            for cat, name, url in tasks
        }
        for future in as_completed(futures):
            feed_name = futures[future]
            try:
                returned_name, articles = future.result()
                if articles:
                    print(f"    ✓ {returned_name:<32} {len(articles)} article(s)")
                    all_articles.extend(articles)
                    feeds_active += 1
                else:
                    feeds_empty += 1
            except Exception as e:
                print(f"    ✗ {feed_name}: {e}")
                feeds_failed += 1

    print(f"\n  Feeds: {feeds_active} active  |  {feeds_empty} empty  |  {feeds_failed} failed")

    if not all_articles:
        print("  No articles found.\n")
        return []

    # Deduplicate by URL (same article can appear in multiple feeds)
    raw_count = len(all_articles)
    seen_urls = set()
    unique = []
    for a in all_articles:
        if a["url"] not in seen_urls:
            seen_urls.add(a["url"])
            unique.append(a)
    all_articles = unique

    all_articles.sort(key=lambda a: a["score"], reverse=True)
    all_articles = [a for a in all_articles if a["score"] > 0]

    above_threshold = [a for a in all_articles if a["score"] >= _SUMMARISE_THRESHOLD]
    print(f"  {raw_count} raw → {len(unique)} unique → {len(all_articles)} scored → "
          f"{len(above_threshold)} above Gemini threshold (≥{_SUMMARISE_THRESHOLD})\n")

    # ── Enrich top-scoring articles with Gemini summaries ────────────────────
    # Build a candidate queue: above-threshold articles first (sorted by score),
    # then below-threshold articles as fallback. If a summary fails for any reason
    # (fetch error, Gemini failure), we just move to the next candidate so no
    # summary slots are wasted.
    below_threshold = [a for a in all_articles if 0 < a["score"] < _SUMMARISE_THRESHOLD]
    candidates = (
        [a for a in above_threshold if a.get("url")] +
        [a for a in below_threshold  if a.get("url")]
    )

    if candidates:
        print(f"  Summarising up to {max_summaries} articles with Gemini "
              f"({len(above_threshold)} above threshold + {len(below_threshold)} fallback)...")
    else:
        print("  No articles to summarise — skipping Gemini summariser.\n")

    summaries_done = 0
    attempts       = 0
    for article in candidates:
        if summaries_done >= max_summaries:
            break
        attempts += 1
        short_title = article["title"][:55] + ("…" if len(article["title"]) > 55 else "")
        fallback_tag = "" if article["score"] >= _SUMMARISE_THRESHOLD else " [fallback]"
        print(f"    [{summaries_done + 1}/{max_summaries}] {article['source']}{fallback_tag}: {short_title}")

        body = _fetch_article_text(article["url"])
        if body:
            summary = _summarise_article(article["title"], body, api_key=api_key)
            if summary:
                article["summary"]    = summary
                article["summarised"] = True
                summaries_done += 1
                print(f"           ✓ summarised")
            else:
                print(f"           — summary failed, trying next")
        else:
            print(f"           — could not fetch article text, trying next")

        if summaries_done < max_summaries and attempts < len(candidates):
            time.sleep(_SUMMARISE_DELAY)

    if candidates:
        print(f"\n  ✓ {summaries_done}/{max_summaries} summaries complete\n")

    return all_articles[:max_items]


# ══════════════════════════════════════════════════════════════════════════════
#  PREVIEW / STANDALONE RUN
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import subprocess

    PREVIEW_FILE = ROOT / "agents" / "intel_agent" / "news_preview.txt"

    # ── Standalone / Preview mode — always writes a preview file ─────────────
    print("\n📰 ESO News Feeds — Preview")
    print("=" * 40)

    total_feeds = sum(len(v) for v in FEEDS.items())
    print(f"Fetching from {len(FEEDS)} categories | last {_RECENCY_HOURS}h | "
          f"summarise threshold: {_SUMMARISE_THRESHOLD}\n")

    items = get_news_items(max_items=60)

    high   = [a for a in items if a["score"] >= _SUMMARISE_THRESHOLD]
    medium = [a for a in items if 0 < a["score"] < _SUMMARISE_THRESHOLD]

    divider = "═" * 70
    lines   = [
        "NEWS FEEDS PREVIEW",
        f"Generated  : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Window     : last {_RECENCY_HOURS} hours",
        f"Categories : {', '.join(FEEDS.keys())}",
        "",
        "HOW SCORING WORKS:",
        f"  0          → dropped, never sent to Gemini",
        f"  1–{_SUMMARISE_THRESHOLD - 1:<2}       → sent as title + description only",
        f"  {_SUMMARISE_THRESHOLD}+         → full article fetched and AI-summarised",
        "",
        divider,
        f"HIGH SIGNAL ({len(high)} articles, score ≥ {_SUMMARISE_THRESHOLD})",
        divider,
        "",
    ]

    if high:
        for a in high:
            tag = " ✦ AI SUMMARY" if a.get("summarised") else " [title+desc — summarise failed or capped]"
            lines.append(f"  Score {a['score']:>2} | [{a['category']}] {a['source']}{tag}")
            lines.append(f"  Published : {a['published']}")
            lines.append(f"  Title     : {a['title']}")
            lines.append(f"  Summary   : {a['summary'][:400]}")
            lines.append(f"  URL       : {a['url']}")
            lines.append("")
    else:
        lines.append("  (none above threshold in this time window)\n")

    lines += [
        divider,
        f"MEDIUM SIGNAL ({len(medium)} articles, score 1–{_SUMMARISE_THRESHOLD - 1})",
        "These are sent to Gemini as title + short description only.",
        divider,
        "",
    ]

    if medium:
        for a in medium:
            lines.append(f"  Score {a['score']:>2} | [{a['category']}] {a['source']}")
            lines.append(f"  {a['published']}  {a['title']}")
            if a["summary"]:
                lines.append(f"  {a['summary'][:150]}")
            lines.append("")
    else:
        lines.append("  (none)\n")

    lines += [
        divider,
        "KEYWORD REFERENCE — what triggered the high-signal scores",
        divider,
        "",
    ]

    # Show which keywords matched for the top 5 articles
    for a in high[:5]:
        text    = (a["title"] + " " + a["summary"]).lower()
        matched = {kw: w for kw, w in _INTEREST_KEYWORDS.items() if kw in text}
        if matched:
            lines.append(f"  '{a['title'][:60]}'")
            for kw, w in sorted(matched.items(), key=lambda x: -x[1]):
                lines.append(f"    +{w:>2}  {kw}")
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
