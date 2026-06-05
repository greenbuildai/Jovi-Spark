"""The daily orchestration graph.

Wires the specialist agents into one directed state graph and runs it to produce
(and persist) the daily object. Proposed outward actions are written to the
approval queue rather than executed — the human-in-the-loop gate.

    load_profile → global_context → watchlists → workspace
        → finance → health → routines → compose → persist
"""
from __future__ import annotations

from datetime import date
from typing import Any

from spark.agents import (
    briefing_agent,
    finance_agent,
    health_agent,
    routine_agent,
    watchlist_agent,
    workspace_agent,
)
from spark.config import detect_capabilities
from spark.core.graph import END, StateGraph
from spark.core.state import new_state
from spark.database import repository as repo
from spark.personalization.profile import build_profile


def _persist_node(state: dict[str, Any]) -> dict[str, Any]:
    """Terminal node: save the briefing + enqueue proposed approvals."""
    uid = state["user_id"]
    daily = state.get("daily_object", {})
    briefing_id = repo.save_briefing(uid, state["for_date"], daily)

    # Enqueue any proposed outward actions for human go/no-go (dedup by summary/day).
    existing = {a["summary"] for a in repo.list_approvals(uid, "pending")}
    queued = 0
    for action in state.get("approvals", []):
        if action.get("summary") in existing:
            continue
        repo.add_approval(uid, action["action_type"], action["summary"], action.get("payload", {}))
        queued += 1

    repo.audit(uid, "briefing_generated", "briefings", f"briefing#{briefing_id}, {queued} approvals queued")
    return {"briefing_id": briefing_id, "log": [f"persisted briefing#{briefing_id}, queued {queued} approvals"]}


def build_graph() -> Any:
    g = StateGraph()
    g.add_node("load_profile", briefing_agent.load_profile_node)
    g.add_node("global_context", briefing_agent.global_context_node)
    g.add_node("watchlists", watchlist_agent.watchlist_node)
    g.add_node("workspace", workspace_agent.workspace_node)
    g.add_node("finance", finance_agent.finance_node)
    g.add_node("health", health_agent.health_node)
    g.add_node("routines", routine_agent.routine_node)
    g.add_node("compose", briefing_agent.compose_node)
    g.add_node("persist", _persist_node)

    g.set_entry_point("load_profile")
    g.add_edge("load_profile", "global_context")
    g.add_edge("global_context", "watchlists")
    g.add_edge("watchlists", "workspace")
    g.add_edge("workspace", "finance")
    g.add_edge("finance", "health")
    g.add_edge("health", "routines")
    g.add_edge("routines", "compose")
    g.add_edge("compose", "persist")
    g.add_edge("persist", END)
    return g.compile()


_graph = None


def get_graph() -> Any:
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


def run_daily_briefing(user_id: int, for_date: str | None = None) -> dict[str, Any]:
    user = repo.get_user(user_id)
    profile = build_profile(user_id)
    caps = detect_capabilities().as_dict()
    state = new_state(user_id, user, profile, caps, for_date or date.today().isoformat())
    result = get_graph().invoke(state)
    return {
        "daily_object": result.get("daily_object", {}),
        "trace": result.get("log", []),
        "errors": result.get("_errors", []),
        "briefing_id": result.get("briefing_id"),
    }
