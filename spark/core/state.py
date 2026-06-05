"""The shared state object that flows through the daily orchestration graph.

Each specialist agent reads what it needs and writes its slice. The final
``compose`` node assembles everything into the single "daily object" that gets
persisted and surfaced in the UI.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, TypedDict


class BriefingState(TypedDict, total=False):
    # --- inputs / context ---
    user_id: int
    for_date: str
    user: Dict[str, Any]
    profile: Dict[str, Any]          # derived user model (traits + bands)
    capabilities: Dict[str, bool]

    # --- layer 1: global context ---
    global_context: Dict[str, Any]   # world / business / markets

    # --- layer 2: watchlists ---
    watchlist: Dict[str, Any]        # competitors / employers / jobs / launches / holdings

    # --- layer 3: personal action ---
    workspace: Dict[str, Any]        # tasks / deadlines / "what matters today"
    finance: Dict[str, Any]          # projections, spending, scenario notes
    health: Dict[str, Any]           # nutrition summary, gentle nudges
    routines: Dict[str, Any]         # focus blocks, recovery, reminders

    # --- assembled output ---
    daily_object: Dict[str, Any]
    approvals: List[Dict[str, Any]]  # proposed outward actions awaiting consent
    log: List[str]                   # human-readable execution trace


def new_state(user_id: int, user: Dict[str, Any], profile: Dict[str, Any],
              capabilities: Dict[str, bool], for_date: str | None = None) -> BriefingState:
    return BriefingState(
        user_id=user_id,
        for_date=for_date or date.today().isoformat(),
        user=user,
        profile=profile,
        capabilities=capabilities,
        global_context={},
        watchlist={},
        workspace={},
        finance={},
        health={},
        routines={},
        daily_object={},
        approvals=[],
        log=[],
    )
