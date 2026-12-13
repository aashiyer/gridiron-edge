"""Real-time NFL & NBA news & injury feed backed by Bluesky's public XRPC API.

Fetches recent posts from curated insider-mirror accounts (no auth, no API key,
no database egress), filters out in-game play-by-play/highlights, and caches in
memory for CACHE_TTL_SECONDS.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone

import requests

BSKY_AUTHOR_FEED_URL = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
CACHE_TTL_SECONDS = 60
REQUEST_TIMEOUT_SECONDS = 8

BLUESKY_SOURCES: dict[str, list[str]] = {
    "nfl": ["insidenflnews.bsky.social"],
    "nba": ["insidenbanews.bsky.social", "shamsbot.bsky.social"],
    "soccer": ["david-ornstein.bsky.social", "plnews.publishers.blue"],
}

_CACHE: dict[tuple[str, int], tuple[float, list[dict]]] = {}

_INGAME_EXCLUDE_RE = re.compile(
    r"("
    r"\bmisses the \d+-yard\b|\bmakes the \d+-yard\b|\bfield goal\b|\bextra point\b|"
    r"\btouchdown\b|\b4-point play\b|\b3-pointer\b|\bbuzzer beater\b|\bcelly\b|"
    r"\bhalftime\b|\bfinal score\b|\binterception\b|\bfumble\b|"
    r"^(?:HT|FT|GOAL)\s*:|"
    r"\breturned to (?:today's|tonight's|sunday's|monday's|tuesday's|wednesday's|thursday's|friday's|saturday's) game\b|"
    r"\bexited (?:today's|tonight's|sunday's|monday's|tuesday's|wednesday's|thursday's|friday's|saturday's) game\b|"
    r"\blimped off\b|\bhappy thanksgiving\b|\bmerry christmas\b|\bhappy new year\b|"
    r"🔁\s*reposted\s*@|details for nba today"
    r")",
    re.IGNORECASE,
)

_NEWS_INJURY_RE = re.compile(
    r"\b("
    r"injur(?:y|ies|ed)|out|ir|injured reserve|pup|nfi|questionable|doubtful|probable|"
    r"inactive|cleared|protocol|concussion|surgery|surgeries|fractur(?:e|ed|ing)|"
    r"sprain(?:ed)?|strain(?:ed)?|tear(?:s|ing)?|torn|acl|mcl|pcl|meniscus|achilles|"
    r"hamstring|ankle|knee|shoulder|hip|wrist|thumb|finger|elbow|rib|ribs|back|calf|quad|groin|"
    r"illness|personal|splint|day[- ]to[- ]day|week[- ]to[- ]week|out indefinitely|shut down|"
    r"practice|travel|activated|designated to return|return to action|"
    r"expected to return|expected to miss|ruled out|will start|won't play|sidelined|"
    r"trad(?:e|ed|ing)|acquir(?:e|ed|ing)|transfer|loan|bid|deal|agreement|"
    r"sign(?:s|ed|ing)?|extension|contract|waiv(?:e|ed|ing)|claim(?:ed|ing)?|releas(?:e|ed|ing)|cut|"
    r"activate option|leaves role|"
    r"suspend(?:ed|s)?|suspension|ban|fined|fine|fired|hired|sacked|appointed|manager|coach|coaching|gm|"
    r"director of football|approached|talks|appeal|sanctions|charges|"
    r"schefter|rapoport|rap:|pelissero|garafolo|russini|shams|stein|haynes|ornstein|"
    r"breaking|excl|exclusive|status alert|just in:|sources:"
    r")\b",
    re.IGNORECASE,
)


def is_news_or_injury(text: str) -> bool:
    """Return True for off-field news, transactions, and injury updates; False for in-game plays."""
    if not text:
        return False
    if text[0].islower():
        return False
    if text.isupper() and len(text) < 40:
        return False
    if _INGAME_EXCLUDE_RE.search(text):
        return False
    return bool(_NEWS_INJURY_RE.search(text))


def _post_web_url(handle: str, uri: str) -> str:
    rkey = uri.rsplit("/", 1)[-1] if "/" in uri else ""
    if not rkey:
        return f"https://bsky.app/profile/{handle}"
    return f"https://bsky.app/profile/{handle}/post/{rkey}"


def _fetch_handle(sport: str, handle: str, limit: int) -> list[dict]:
    try:
        resp = requests.get(
            BSKY_AUTHOR_FEED_URL,
            params={"actor": handle, "limit": limit, "filter": "posts_no_replies"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        feed = resp.json().get("feed", [])
    except requests.RequestException:
        return []

    items: list[dict] = []
    for entry in feed:
        post = entry.get("post") or {}
        record = post.get("record") or {}
        if record.get("reply"):
            continue
        text = " ".join((record.get("text") or "").split()).strip()
        if not is_news_or_injury(text):
            continue
        uri = post.get("uri") or ""
        author_handle = (post.get("author") or {}).get("handle") or handle
        created_at = record.get("createdAt") or post.get("indexedAt") or ""
        items.append(
            {
                "id": uri or f"{handle}:{created_at}:{text[:24]}",
                "sport": sport,
                "source": author_handle,
                "text": text,
                "created_at": created_at,
                "url": _post_web_url(author_handle, uri),
            }
        )
    return items


def get_ticker_news(sport: str = "all", limit: int = 20) -> dict:
    """Return cached news & injury items for 'nfl', 'nba', 'soccer', or 'all'."""
    normalized = sport if sport in ("nfl", "nba", "soccer", "all") else "all"
    clamped_limit = max(1, min(limit, 50))
    cache_key = (normalized, clamped_limit)

    now = time.time()
    cached = _CACHE.get(cache_key)
    if cached and now - cached[0] < CACHE_TTL_SECONDS:
        return {
            "items": cached[1],
            "updated_at": datetime.fromtimestamp(cached[0], tz=timezone.utc).isoformat(),
        }

    sports_to_fetch = ("nfl", "nba", "soccer") if normalized == "all" else (normalized,)
    fetch_per_source = max(25, clamped_limit * 2)

    combined: list[dict] = []
    if normalized == "all":
        per_sport_cap = max(5, clamped_limit // len(sports_to_fetch) + 2)
        for sp in sports_to_fetch:
            sp_items: list[dict] = []
            for handle in BLUESKY_SOURCES[sp]:
                sp_items.extend(_fetch_handle(sp, handle, fetch_per_source))
            sp_items.sort(key=lambda item: item.get("created_at") or "", reverse=True)
            combined.extend(sp_items[:per_sport_cap])
    else:
        for sp in sports_to_fetch:
            for handle in BLUESKY_SOURCES[sp]:
                combined.extend(_fetch_handle(sp, handle, fetch_per_source))

    combined.sort(key=lambda item: item.get("created_at") or "", reverse=True)

    deduped: list[dict] = []
    seen_prefixes: set[str] = set()
    for item in combined:
        prefix = re.sub(r"\W+", "", item["text"].lower())[:64]
        if prefix in seen_prefixes:
            continue
        seen_prefixes.add(prefix)
        deduped.append(item)
        if len(deduped) >= clamped_limit:
            break

    if deduped or not cached:
        _CACHE[cache_key] = (now, deduped)
        ts = now
    else:
        deduped = cached[1]
        ts = cached[0]

    return {
        "items": deduped,
        "updated_at": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
    }
