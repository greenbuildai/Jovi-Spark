"""Watchlist agent — Layer 2 'enabled concepts'.

One engine powers founder-mode and job-seeker-mode: it walks the user's enabled
items (topics, competitors, employers, holdings, launch categories, target roles)
and pulls the matching signal — jobs via Greenhouse/Lever, launches via Product
Hunt, holdings via the market snapshot. Everything is ranked against the user
model so only what matters surfaces.
"""
from __future__ import annotations

from typing import Any

from spark.connectors import jobs as jobs_conn
from spark.connectors import products as products_conn
from spark.connectors import markets as markets_conn
from spark.database import repository as repo
from spark.personalization.relevance import rank_items


def watchlist_node(state: dict[str, Any]) -> dict[str, Any]:
    uid = state["user_id"]
    profile = state.get("profile", {})
    items = repo.list_watchlist(uid)

    job_results: list[dict] = []
    jobs_live = False
    launch_results: list[dict] = []
    launches_live = False
    holding_quotes: list[dict] = []
    notes: list[str] = []

    for item in items:
        kind = item["kind"]
        cfg = item.get("config", {})
        if kind in {"employer", "competitor", "role"}:
            feed = jobs_conn.fetch_jobs_for_item(cfg)
            jobs_live = jobs_live or feed.live
            for j in feed.items:
                j["watch_label"] = item["label"]
                j["watch_kind"] = kind
            job_results.extend(feed.items)
            if not feed.live and feed.note:
                notes.append(feed.note)
        elif kind == "launch_category":
            feed = products_conn.fetch_launches()
            launches_live = launches_live or feed.live
            for p in feed.items:
                p["watch_label"] = item["label"]
            launch_results.extend(feed.items)
        elif kind == "holding" and cfg.get("ticker"):
            q = markets_conn.quote(cfg["ticker"])
            if q:
                q["label"] = item["label"]
                holding_quotes.append(q)

    ranked_jobs = rank_items(profile, job_results, text_key="title", limit=8)
    ranked_launches = rank_items(profile, launch_results, text_key="name", limit=6)

    return {
        "watchlist": {
            "jobs": ranked_jobs,
            "jobs_live": jobs_live,
            "launches": ranked_launches,
            "launches_live": launches_live,
            "holdings": holding_quotes,
            "enabled_count": len([i for i in items]),
            "notes": list(dict.fromkeys(notes))[:3],
        },
        "log": [
            f"watchlist: {len(ranked_jobs)} roles, {len(ranked_launches)} launches, "
            f"{len(holding_quotes)} live holdings from {len(items)} enabled concepts"
        ],
    }
