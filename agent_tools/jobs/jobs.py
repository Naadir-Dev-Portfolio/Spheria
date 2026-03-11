"""
jobs.py — UK Job Vacancy Scanner for ESO Agent
===============================================
Scans UK job boards for relevant vacancies near Nuneaton (and remote).
Designed to be a passive background watch — it should NOT spam you with
every listing. Only genuinely compelling opportunities surface as tasks.

Philosophy:
    You are NOT actively job hunting. But if a strong data/tech role appears
    that fits your skills and pays 40k+, you'd want to know about it.
    This tool applies a very high bar: most runs should return nothing.

Architecture:
    Job board RSS feeds (free, no API key)
        → keyword pre-score (role fit + location + salary signals)
        → only items clearing the bar are passed to the main brain
        → Gemini makes the final decision: is this worth a task?

── ADDING A NEW JOB BOARD ──────────────────────────────────────────────────
Add entries to JOB_SEARCHES below. Each tuple is:
    (job_title_for_url, location_for_url, board_name, rss_url_template)

Use {query} and {location} as placeholders in the URL template.
────────────────────────────────────────────────────────────────────────────
"""

import re
import sys
import os
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

import requests


# ══════════════════════════════════════════════════════════════════════════════
#  JOB SEARCH QUERIES
#
#  Each entry: (search_query, location_label, radius_note)
#  The same query is run across all configured job boards.
#
#  Searches include both Nuneaton-local and UK-remote roles — remote is
#  often better paid and equally applicable.
# ══════════════════════════════════════════════════════════════════════════════

JOB_SEARCHES = [
    # ── Tech / data roles near Nuneaton ──────────────────────────────────────
    ("data analyst",              "Nuneaton"),
    ("data engineer",             "Nuneaton"),
    ("python developer",          "Nuneaton"),
    ("business intelligence",     "Nuneaton"),
    ("power bi developer",        "Nuneaton"),
    ("ai developer",              "Nuneaton"),
    ("automation developer",      "Nuneaton"),
    ("data scientist",            "Nuneaton"),
    ("software developer",        "Nuneaton"),
    ("business analyst",          "Nuneaton"),
    ("vba developer",             "Nuneaton"),
    ("excel developer",           "Nuneaton"),

    # ── Coventry / Birmingham catchment ──────────────────────────────────────
    ("data analyst",              "Coventry"),
    ("python developer",          "Coventry"),
    ("data engineer",             "Coventry"),

    # ── Remote roles (location = UK-wide) ────────────────────────────────────
    ("remote data analyst",       "UK"),
    ("remote python developer",   "UK"),
    ("remote data engineer",      "UK"),
    ("remote power bi developer", "UK"),
]


# ══════════════════════════════════════════════════════════════════════════════
#  JOB BOARDS
#
#  RSS feeds that require no API key. Just URL templates.
# ══════════════════════════════════════════════════════════════════════════════

def _build_indeed_url(query: str, location: str) -> str:
    """Indeed UK job search RSS."""
    q = query.replace(" ", "+")
    l = location.replace(" ", "+")
    if location.upper() == "UK":
        return f"https://www.indeed.co.uk/rss?q={q}&sort=date&fromage=7"
    return f"https://www.indeed.co.uk/rss?q={q}&l={l}&radius=20&sort=date&fromage=7"


def _build_cv_library_url(query: str, location: str) -> str:
    """CV-Library job search RSS."""
    q = query.replace(" ", "-")
    l = location.lower().replace(" ", "-")
    if location.upper() == "UK":
        return f"https://www.cv-library.co.uk/{q}-jobs/rss.xml"
    return f"https://www.cv-library.co.uk/{q}-jobs-in-{l}/rss.xml"


def _build_totaljobs_url(query: str, location: str) -> str:
    """Totaljobs RSS feed."""
    q = query.replace(" ", "-").lower()
    l = location.lower().replace(" ", "-")
    if location.upper() == "UK":
        return f"https://www.totaljobs.com/jobs/{q}/rss"
    return f"https://www.totaljobs.com/jobs/{q}/in-{l}/rss"


# ══════════════════════════════════════════════════════════════════════════════
#  KEYWORD SCORING
#
#  Two-axis scoring:
#    1. Role fit  — does this match the user's skills?
#    2. Red flags — signs to filter out (junior roles, unrelated domains)
#
#  Salary signals are extracted separately since they appear in snippets.
# ══════════════════════════════════════════════════════════════════════════════

_ROLE_FIT_KEYWORDS = {
    # ── Strong matches (user's core skills) ──────────────────────────────────
    "python":                  8,
    "data analyst":            8,
    "data analysis":           7,
    "data engineer":           8,
    "power bi":                8,
    "sql":                     6,
    "business intelligence":   8,
    "bi developer":            8,
    "analytics":               6,
    "machine learning":        7,
    "ai developer":            7,
    "automation":              6,
    "etl":                     6,
    "azure":                   6,
    "microsoft fabric":        7,
    "databricks":              6,
    "dbt":                     5,
    "pandas":                  7,
    "numpy":                   5,
    "tableau":                 5,

    # ── Adjacent / good fit ───────────────────────────────────────────────────
    "software developer":      5,
    "software engineer":       5,
    "backend developer":       5,
    "api developer":           5,
    "data platform":           6,
    "reporting analyst":       6,
    "insights analyst":        6,
    "technical analyst":       5,
    "business analyst":        7,
    "llm":                     6,
    "generative ai":           7,
    "prompt engineering":      6,
    "microsoft graph":         6,
    "power automate":          5,
    "power platform":          6,
    "vba":                     7,
    "excel":                   5,
    "tech support":            3,
    "it support":              3,
    "data":                    2,   # broad signal — low weight to avoid noise

    # ── Location bonuses ─────────────────────────────────────────────────────
    "nuneaton":                5,
    "coventry":                4,
    "warwickshire":            4,
    "remote":                  4,
    "hybrid":                  3,
    "birmingham":              2,

    # ── Salary signals ────────────────────────────────────────────────────────
    "£40":                     5,   # £40,000+
    "£45":                     6,
    "£50":                     7,
    "£55":                     7,
    "£60":                     8,
    "40k":                     5,
    "45k":                     6,
    "50k":                     7,
    "55k":                     7,
    "60k":                     8,
    "competitive salary":      2,
}

_HARD_REJECT_KEYWORDS = [
    # Completely unrelated domains
    "nurse", "nursing", "care worker", "retail", "warehouse", "driver",
    "cleaner", "chef", "cook", "sales executive", "estate agent",
    "customer service", "call centre", "electrician", "plumber",
    "teaching assistant", "teaching", "teacher", "solicitor",
    "accountant", "finance manager", "marketing manager",
    # Junior roles when title explicitly says so
    "junior developer",
    "apprentice",
    "graduate scheme",  # unless specifically data
]


# ── Thresholds ────────────────────────────────────────────────────────────────
_MIN_SCORE   = 10   # must clear this to be included — high bar by design
_RECENCY_DAYS        = 7   # default recency window in days
_MAX_JOBS            = 10  # cap jobs returned to main brain per run
_STANDALONE_DAYS     = 7   # days back when running this tool standalone
_STANDALONE_MAX_JOBS = 10  # max jobs returned standalone


# ══════════════════════════════════════════════════════════════════════════════
#  RSS FETCH
# ══════════════════════════════════════════════════════════════════════════════

_FEED_TIMEOUT = 8   # seconds — feedparser.parse(url) has no timeout, so we fetch ourselves

def _fetch_job_rss(board_name: str, url: str, query: str, location: str, days_back: int | None = None) -> list[dict]:
    """Fetch a single job board RSS and parse into job dicts.

    Uses requests with an explicit timeout instead of letting feedparser open
    the URL via urllib (which has no timeout and can hang for 60+ seconds on
    refused/stalled connections like Totaljobs).
    """
    try:
        import feedparser
    except ImportError:
        raise RuntimeError("feedparser not installed. Run: pip install feedparser")

    try:
        resp = requests.get(
            url,
            timeout=_FEED_TIMEOUT,
            headers={"User-Agent": "Mozilla/5.0 (compatible; ESO-Bot/1.0)"},
        )
        if not resp.ok:
            return []
        feed = feedparser.parse(resp.content)
    except requests.exceptions.Timeout:
        # Silent — Totaljobs routinely times out, no need to spam the log
        return []
    except Exception as e:
        print(f"    [WARN] Job RSS failed ({board_name} / {query} / {location}): {e}")
        return []

    recency = days_back if days_back is not None else _RECENCY_DAYS
    cutoff  = datetime.now(timezone.utc) - timedelta(days=recency)
    jobs   = []

    for entry in feed.entries[:20]:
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

        title   = getattr(entry, "title", "").strip()
        summary = getattr(entry, "summary", "") or getattr(entry, "description", "") or ""
        link    = getattr(entry, "link", "")

        summary = re.sub(r"<[^>]+>", " ", summary)
        summary = re.sub(r"\s+", " ", summary).strip()[:600]

        if not title:
            continue

        jobs.append({
            "board":     board_name,
            "query":     query,
            "location":  location,
            "title":     title,
            "snippet":   summary,
            "url":       link,
            "published": published.strftime("%Y-%m-%d") if published else "",
            "score":     0,
        })

    return jobs


# ══════════════════════════════════════════════════════════════════════════════
#  SCORING
# ══════════════════════════════════════════════════════════════════════════════

def _score_job(job: dict) -> int:
    """Score a job posting. Higher = better fit."""
    text = (job["title"] + " " + job["snippet"]).lower()

    # Hard reject — return -1 so this job is immediately dropped
    for kw in _HARD_REJECT_KEYWORDS:
        if kw in text and kw not in ("data",):  # 'data' is too common to hard-reject
            return -1

    score = 0
    for kw, weight in _ROLE_FIT_KEYWORDS.items():
        if kw in text:
            score += weight

    return score


# ══════════════════════════════════════════════════════════════════════════════
#  PARALLEL WORKER
# ══════════════════════════════════════════════════════════════════════════════

def _search_worker(query: str, location: str, days_back: int | None = None) -> list[dict]:
    """Run one search query across all job boards. Called in a thread pool."""
    results = []

    boards = [
        ("Indeed UK",   _build_indeed_url(query, location)),
        ("CV-Library",  _build_cv_library_url(query, location)),
        ("Totaljobs",   _build_totaljobs_url(query, location)),
    ]

    for board_name, url in boards:
        try:
            jobs = _fetch_job_rss(board_name, url, query, location, days_back)
            results.extend(jobs)
        except Exception:
            pass
        time.sleep(0.1)  # polite gap between same-query board hits

    return results


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN FUNCTION
# ══════════════════════════════════════════════════════════════════════════════

def get_job_items(days_back: int | None = None, max_items: int | None = None) -> list[dict]:
    """
    Search UK job boards for relevant vacancies and return only the best
    matches — the bar is intentionally high.

    Args:
        days_back: How many days back to include job postings (default: _STANDALONE_DAYS).
        max_items: Cap on jobs returned to the caller (default: _STANDALONE_MAX_JOBS).

    Returns a list of job dicts with keys:
        board, query, location, title, snippet, url, published, score
    """
    days_back = days_back if days_back is not None else _STANDALONE_DAYS
    max_items = max_items if max_items is not None else _STANDALONE_MAX_JOBS
    try:
        import feedparser  # noqa
    except ImportError:
        raise RuntimeError("feedparser not installed. Run: pip install feedparser")

    total_searches = len(JOB_SEARCHES)
    print(f"  Running {total_searches} searches across 3 job boards in parallel...")

    # ── Parallel search across all queries ───────────────────────────────────
    all_jobs     = []
    searches_ok  = 0
    searches_err = 0

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {
            executor.submit(_search_worker, query, location, days_back): (query, location)
            for query, location in JOB_SEARCHES
        }
        for future in as_completed(futures):
            q, l = futures[future]
            try:
                results = future.result(timeout=30)  # hard cap per search worker
                if results:
                    print(f"    ✓ {q:<35} {l:<12} → {len(results)} listing(s)")
                all_jobs.extend(results)
                searches_ok += 1
            except Exception as e:
                print(f"    ✗ {q} / {l}: {e}")
                searches_err += 1

    raw_count = len(all_jobs)
    print(f"\n  Searches: {searches_ok} ok  |  {searches_err} failed  |  {raw_count} raw listings")

    if not all_jobs:
        print("  No listings returned.\n")
        return []

    # ── Score and filter ──────────────────────────────────────────────────────
    for job in all_jobs:
        job["score"] = _score_job(job)

    # Deduplicate by URL
    seen_urls = set()
    unique = []
    for job in all_jobs:
        if job["url"] and job["url"] not in seen_urls:
            seen_urls.add(job["url"])
            unique.append(job)

    hard_rejected = sum(1 for j in unique if j["score"] < 0)
    below_bar     = sum(1 for j in unique if 0 <= j["score"] < _MIN_SCORE)
    above_bar     = [j for j in unique if j["score"] >= _MIN_SCORE]

    print(f"  {raw_count} raw → {len(unique)} unique → "
          f"{hard_rejected} hard-rejected  |  {below_bar} below bar  |  "
          f"{len(above_bar)} above bar (score ≥{_MIN_SCORE})\n")

    above_bar.sort(key=lambda j: j["score"], reverse=True)

    if above_bar:
        print(f"  Jobs cleared the bar:")
        for j in above_bar[:max_items]:
            print(f"    [{j['score']:>2}] {j['board']:<12} {j['title'][:60]}")
        print()

    return above_bar[:max_items]


# ══════════════════════════════════════════════════════════════════════════════
#  PREVIEW / STANDALONE RUN
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import subprocess

    PREVIEW_FILE = ROOT / "agents" / "intel_agent" / "jobs_preview.txt"

    # ── Standalone / Preview mode — always writes a preview file ─────────────
    print("\n💼 ESO Jobs Scanner — Preview")
    print("=" * 40)
    print(f"Searches  : {len(JOB_SEARCHES)} queries across 3 boards")
    print(f"Min score : {_MIN_SCORE}  |  Recency: last {_RECENCY_DAYS} days\n")
    print("Scanning...\n")

    # For preview, lower the bar so we can see what's coming in
    original_min = _MIN_SCORE

    all_jobs_raw = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {
            executor.submit(_search_worker, q, l): (q, l)
            for q, l in JOB_SEARCHES
        }
        for future in as_completed(futures):
            try:
                all_jobs_raw.extend(future.result(timeout=30))
            except Exception:
                pass

    for job in all_jobs_raw:
        job["score"] = _score_job(job)

    # Deduplicate
    seen = set()
    unique = []
    for j in all_jobs_raw:
        if j["url"] and j["url"] not in seen:
            seen.add(j["url"])
            unique.append(j)

    unique.sort(key=lambda j: j["score"], reverse=True)

    above_bar = [j for j in unique if j["score"] >= _MIN_SCORE]
    below_bar = [j for j in unique if 0 < j["score"] < _MIN_SCORE]
    rejected  = [j for j in unique if j["score"] < 0]

    divider = "═" * 70
    lines   = [
        "JOBS SCANNER PREVIEW",
        f"Generated  : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Searches   : {len(JOB_SEARCHES)} queries × 3 job boards",
        f"Recency    : last {_RECENCY_DAYS} days",
        f"Min score  : {_MIN_SCORE} (jobs below this are dropped)",
        "",
        "WHAT THIS SCANS FOR:",
        "  Data analyst, data engineer, python developer, BI developer,",
        "  AI developer, automation — in Nuneaton, Coventry, and remote UK.",
        "  Only flags roles with strong skill fit and ideally £40k+ signals.",
        "",
        divider,
        f"ABOVE BAR — WOULD BE SENT TO GEMINI ({len(above_bar)} jobs)",
        divider,
        "",
    ]

    if above_bar:
        for j in above_bar:
            lines.append(f"  Score {j['score']:>2} | {j['board']} | {j['location']}")
            lines.append(f"  Posted : {j['published']}")
            lines.append(f"  Title  : {j['title']}")
            lines.append(f"  Snippet: {j['snippet'][:300]}")
            lines.append(f"  URL    : {j['url']}")
            lines.append("")
    else:
        lines.append("  (none — passive scan returned nothing above the bar)\n")

    lines += [
        divider,
        f"BELOW BAR — FILTERED OUT ({len(below_bar)} jobs)",
        f"Score > 0 but < {_MIN_SCORE}. Not passed to Gemini.",
        divider,
        "",
    ]

    for j in below_bar[:10]:
        lines.append(f"  Score {j['score']:>2} | {j['board']} | {j['title'][:70]}")
    if not below_bar:
        lines.append("  (none)")
    lines.append("")

    lines += [
        divider,
        f"HARD REJECTED — {len(rejected)} jobs (unrelated domain/role)",
        divider,
        "",
    ]

    for j in rejected[:5]:
        lines.append(f"  {j['board']} | {j['title'][:70]}")
    if not rejected:
        lines.append("  (none)")
    lines.append("")

    lines += [divider, "END OF PREVIEW", divider]

    with open(PREVIEW_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"  ✓ {len(above_bar)} above bar | {len(below_bar)} below bar | {len(rejected)} rejected")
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
