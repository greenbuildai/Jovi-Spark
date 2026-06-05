"""Employer / job-opening monitoring via public job-board APIs.

Greenhouse and Lever both expose *public* board endpoints that need only a
company's board token (configured per watchlist item) — no global API key, no
brittle scraping. The same engine powers founder-mode (watch competitors hiring)
and job-seeker-mode (watch target employers).
"""
from __future__ import annotations

from .base import Feed, http_get_json

_SAMPLE = [
    {
        "title": "Senior ML Engineer",
        "company": "ExampleCo",
        "location": "Bengaluru (Remote)",
        "url": "",
        "board": "sample",
    },
    {
        "title": "Founding Product Designer",
        "company": "ExampleCo",
        "location": "Remote",
        "url": "",
        "board": "sample",
    },
]


def greenhouse_jobs(board_token: str) -> list[dict] | None:
    data = http_get_json(
        f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs",
        params={"content": "false"},
    )
    if not data or "jobs" not in data:
        return None
    return [
        {
            "title": j.get("title"),
            "company": board_token,
            "location": (j.get("location") or {}).get("name", ""),
            "url": j.get("absolute_url", ""),
            "board": "greenhouse",
        }
        for j in data.get("jobs", [])
    ]


def lever_jobs(board_token: str) -> list[dict] | None:
    data = http_get_json(f"https://api.lever.co/v0/postings/{board_token}", params={"mode": "json"})
    if not isinstance(data, list):
        return None
    return [
        {
            "title": p.get("text"),
            "company": board_token,
            "location": (p.get("categories") or {}).get("location", ""),
            "url": p.get("hostedUrl", ""),
            "board": "lever",
        }
        for p in data
    ]


def fetch_jobs_for_item(config: dict, limit: int = 6) -> Feed:
    """``config`` may carry {"greenhouse": token} and/or {"lever": token}."""
    items: list[dict] = []
    live = False
    if config.get("greenhouse"):
        gh = greenhouse_jobs(config["greenhouse"])
        if gh:
            live = True
            items.extend(gh)
    if config.get("lever"):
        lv = lever_jobs(config["lever"])
        if lv:
            live = True
            items.extend(lv)
    if live:
        return Feed("jobs", items[:limit], live=True)
    return Feed(
        "sample",
        _SAMPLE[:limit],
        live=False,
        note="Sample roles — set a greenhouse/lever board token on the employer watchlist item.",
    )
