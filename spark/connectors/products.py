"""Launch / competitor monitoring via Product Hunt's official GraphQL API."""
from __future__ import annotations

from spark.config import settings
from .base import Feed, http_post_json

_SAMPLE = [
    {"name": "Agentic Briefing Tool", "tagline": "Your day, summarised by agents", "votes": 420, "url": ""},
    {"name": "Receipt-to-Ledger AI", "tagline": "Snap a receipt, get a tidy ledger", "votes": 310, "url": ""},
]

_QUERY = """
query($first:Int!){
  posts(order: VOTES, first:$first){
    edges{ node{ name tagline votesCount url } }
  }
}
"""


def fetch_launches(limit: int = 6) -> Feed:
    if settings.producthunt_token:
        data = http_post_json(
            "https://api.producthunt.com/v2/api/graphql",
            json_body={"query": _QUERY, "variables": {"first": limit}},
            headers={"Authorization": f"Bearer {settings.producthunt_token}"},
        )
        edges = (((data or {}).get("data") or {}).get("posts") or {}).get("edges")
        if edges:
            items = [
                {
                    "name": e["node"]["name"],
                    "tagline": e["node"].get("tagline", ""),
                    "votes": e["node"].get("votesCount", 0),
                    "url": e["node"].get("url", ""),
                }
                for e in edges
            ]
            return Feed("producthunt", items, live=True)
    return Feed(
        "sample",
        _SAMPLE[:limit],
        live=False,
        note="Sample launches — add PRODUCTHUNT_TOKEN for live launch monitoring.",
    )
