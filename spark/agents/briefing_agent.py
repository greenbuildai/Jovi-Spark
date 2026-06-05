"""Briefing agent — owns Layer 1 (global context) and the final compose step.

Layer 1 merges world/business news with a market snapshot, prioritised against
the user model. ``compose_node`` assembles every agent's slice into the single
daily object, optionally polishing the narrative with the LLM (falling back to a
deterministic synthesiser when offline).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from spark.connectors import news as news_conn
from spark.connectors import markets as markets_conn
from spark.core.llm import get_llm
from spark.database import repository as repo
from spark.personalization.relevance import rank_items


def load_profile_node(state: dict[str, Any]) -> dict[str, Any]:
    """Entry node — refreshes the user model into state (already set by caller,
    but re-derive so a long-running graph picks up onboarding changes)."""
    from spark.personalization.profile import build_profile

    uid = state["user_id"]
    return {
        "user": repo.get_user(uid),
        "profile": build_profile(uid),
        "log": ["loaded user profile + interest model"],
    }


def global_context_node(state: dict[str, Any]) -> dict[str, Any]:
    profile = state.get("profile", {})

    # Build a topic query from the user's enabled topic watchlist.
    topics = [
        w["label"]
        for w in repo.list_watchlist(state["user_id"])
        if w["kind"] == "topic"
    ]
    query = " OR ".join(topics) if topics else ""

    news_feed = news_conn.fetch_news(query=query, limit=10)
    ranked = rank_items(profile, news_feed.items, text_key="title", limit=6)

    # Market snapshot from holdings tickers (+ default indices when offline).
    holdings = repo.list_holdings(state["user_id"])
    symbols = [h["ticker"] for h in holdings if h.get("ticker")]
    market_feed = markets_conn.fetch_market_snapshot(symbols)

    return {
        "global_context": {
            "headlines": ranked,
            "headlines_live": news_feed.live,
            "headlines_note": news_feed.note,
            "markets": market_feed.items,
            "markets_live": market_feed.live,
            "markets_note": market_feed.note,
            "generated_at": datetime.utcnow().isoformat(),
        },
        "log": [
            f"global context: {len(ranked)} ranked headlines "
            f"({'live' if news_feed.live else 'sample'}), "
            f"{len(market_feed.items)} market rows"
        ],
    }


def compose_node(state: dict[str, Any]) -> dict[str, Any]:
    """Assemble the daily object and write a short executive narrative."""
    user = state.get("user", {})
    profile = state.get("profile", {})
    gc = state.get("global_context", {})
    workspace = state.get("workspace", {})
    finance = state.get("finance", {})
    health = state.get("health", {})
    routines = state.get("routines", {})
    watch = state.get("watchlist", {})

    narrative = _narrative(user, profile, gc, workspace, watch, routines)

    daily = {
        "for_date": state["for_date"],
        "greeting": _greeting(user.get("name", "there")),
        "narrative": narrative,
        "profile_summary": profile.get("summary", ""),
        "layers": {
            "global_context": gc,
            "watchlist": watch,
            "personal_action": {
                "workspace": workspace,
                "finance": finance,
                "health": health,
                "routines": routines,
            },
        },
        "approvals": state.get("approvals", []),
        "capabilities": state.get("capabilities", {}),
    }
    return {"daily_object": daily, "log": ["composed daily object"]}


def _greeting(name: str) -> str:
    hour = datetime.now().hour
    part = "Good morning" if hour < 12 else ("Good afternoon" if hour < 17 else "Good evening")
    return f"{part}, {name}."


def _narrative(user, profile, gc, workspace, watch, routines) -> str:
    headlines = gc.get("headlines", [])[:3]
    top_task = (workspace.get("today") or [{}])[0].get("title") if workspace.get("today") else None
    focus = routines.get("blocks", [])
    jobs = watch.get("jobs", [])

    llm = get_llm()
    if llm.enabled:
        bullets = [f"World/markets: {h.get('title')}" for h in headlines]
        if jobs:
            bullets.append(f"Watchlist: {len(jobs)} relevant role(s)/launch(es) flagged")
        if top_task:
            bullets.append(f"Top priority today: {top_task}")
        if focus:
            bullets.append(f"First focus block: {focus[0].get('label')} at {focus[0].get('start')}")
        system = (
            "You are Spark, a calm, concise personal chief-of-staff. Write a 3-4 sentence "
            "morning brief that connects world/market context to the user's own day. Be "
            "specific, never hype, never give investment or medical advice."
        )
        user_msg = "Source points:\n" + "\n".join(bullets) + f"\nUser profile: {profile.get('summary','')}"
        return llm.complete(system, user_msg, max_tokens=220, temperature=0.5)

    # Offline: compose a clean, human-readable brief deterministically.
    name = (user.get("name") or "there").split()[0]
    parts: list[str] = []
    if headlines:
        lead = headlines[0].get("title", "").rstrip(".")
        if len(headlines) > 1:
            parts.append(f"On the world stage, the standout is “{lead}”, alongside {len(headlines) - 1} other story(ies) matched to your interests.")
        else:
            parts.append(f"On the world stage, the standout is “{lead}”.")
    if jobs:
        parts.append(f"Your watchlist flagged {len(jobs)} relevant role/launch signal(s) worth a glance.")
    if top_task:
        parts.append(f"Closer to home, your top priority is “{top_task}”.")
    if focus:
        f0 = focus[0]
        parts.append(f"I've blocked “{f0.get('label')}” at {f0.get('start')} to protect your best energy.")
    if not parts:
        parts.append(f"Quiet day, {name} — no urgent signals. A good window to do focused, proactive work.")
    parts.append("Nothing was sent or scheduled on your behalf — proposed actions are waiting in Approvals.")
    return " ".join(parts)
