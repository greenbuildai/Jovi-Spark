"""World / business news.

Hybrid layer per the brief: NewsAPI for keyworded retrieval, GDELT (open, no key)
for near-real-time global coverage. Topic queries come from the user's watchlist.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from spark.config import settings
from .base import Feed, http_get_json

_SAMPLE = [
    {
        "title": "Central banks hold rates as inflation cools; focus shifts to growth",
        "source": "sample-wire",
        "url": "",
        "published_at": datetime.utcnow().isoformat(),
        "summary": "Policy makers signalled patience, keeping benchmark rates steady.",
    },
    {
        "title": "AI agents move to the centre of enterprise software strategy",
        "source": "sample-wire",
        "url": "",
        "published_at": datetime.utcnow().isoformat(),
        "summary": "Major platforms reposition around action-taking, connected agents.",
    },
    {
        "title": "Markets steady; technology and energy lead sector moves",
        "source": "sample-wire",
        "url": "",
        "published_at": datetime.utcnow().isoformat(),
        "summary": "Breadth improved as cyclical sectors outperformed.",
    },
]


def _newsapi(query: str, page_size: int) -> list[dict] | None:
    data = http_get_json(
        "https://newsapi.org/v2/everything",
        params={
            "q": query or "world business markets",
            "language": "en",
            "sortBy": "publishedAt",
            "pageSize": page_size,
            "from": (datetime.utcnow() - timedelta(days=2)).date().isoformat(),
            "apiKey": settings.newsapi_key,
        },
    )
    if not data or data.get("status") != "ok":
        return None
    return [
        {
            "title": a.get("title"),
            "source": (a.get("source") or {}).get("name", "newsapi"),
            "url": a.get("url", ""),
            "published_at": a.get("publishedAt", ""),
            "summary": a.get("description") or "",
        }
        for a in data.get("articles", [])
        if a.get("title")
    ]


def _gdelt(query: str, max_records: int) -> list[dict] | None:
    data = http_get_json(
        "https://api.gdeltproject.org/api/v2/doc/doc",
        params={
            "query": query or "world business markets",
            "mode": "ArtList",
            "maxrecords": max_records,
            "format": "json",
            "sort": "DateDesc",
        },
    )
    if not data or "articles" not in data:
        return None
    return [
        {
            "title": a.get("title"),
            "source": a.get("domain", "gdelt"),
            "url": a.get("url", ""),
            "published_at": a.get("seendate", ""),
            "summary": "",
        }
        for a in data.get("articles", [])
        if a.get("title")
    ]


def fetch_news(query: str = "", limit: int = 8) -> Feed:
    if settings.newsapi_key:
        items = _newsapi(query, limit)
        if items:
            return Feed("newsapi", items[:limit], live=True)
    if settings.gdelt_enabled:
        items = _gdelt(query, limit)
        if items:
            return Feed("gdelt", items[:limit], live=True)
    return Feed(
        "sample",
        _SAMPLE[:limit],
        live=False,
        note="Sample headlines — add NEWSAPI_KEY (or keep GDELT_ENABLED=true) for live news.",
    )
