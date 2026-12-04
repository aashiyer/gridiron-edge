"""Real-time NFL & NBA breaking news feed backed by Bluesky's public XRPC API.

Fetches recent posts from curated insider-mirror accounts (no auth, no API key,
no database egress) and caches them in memory for CACHE_TTL_SECONDS.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import requests

BSKY_AUTHOR_FEED_URL = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
CACHE_TTL_SECONDS = 60
REQUEST_TIMEOUT_SECONDS = 8

BLUESKY_SOURCES: dict[str, list[str]] = {
    "nfl": ["insidenflnews.bsky.social"],
    "nba": ["insidenbanews.bsky.social"],
}

_CACHE: dict[tuple[str, int], tuple[float, list[dict]]] = {}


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
        if not text:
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
    """Return cached breaking-news items for 'nfl', 'nba', or 'all'."""
    normalized = sport if sport in ("nfl", "nba", "all") else "all"
    clamped_limit = max(1, min(limit, 50))
    cache_key = (normalized, clamped_limit)

    now = time.time()
    cached = _CACHE.get(cache_key)
    if cached and now - cached[0] < CACHE_TTL_SECONDS:
        return {
            "items": cached[1],
            "updated_at": datetime.fromtimestamp(cached[0], tz=timezone.utc).isoformat(),
        }

    sports_to_fetch = ("nfl", "nba") if normalized == "all" else (normalized,)
    per_source_limit = clamped_limit if len(sports_to_fetch) == 1 else max(10, clamped_limit // 2 + 5)

    combined: list[dict] = []
    for sp in sports_to_fetch:
        for handle in BLUESKY_SOURCES[sp]:
            combined.extend(_fetch_handle(sp, handle, per_source_limit))

    combined.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    items = combined[:clamped_limit]

    if items or not cached:
        _CACHE[cache_key] = (now, items)
        ts = now
    else:
        items = cached[1]
        ts = cached[0]

    return {
        "items": items,
        "updated_at": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
    }
