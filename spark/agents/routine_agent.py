"""Routine coach — Layer 3 focus blocks + recovery.

Builds a suggested day shape from chronotype (deep-work earlier for morning
types, later for evening types), task load, and well-being. These are proposed
calendar blocks: writing them to a real calendar is an approval-gated action.
"""
from __future__ import annotations

from typing import Any

from spark.database import repository as repo


def routine_node(state: dict[str, Any]) -> dict[str, Any]:
    uid = state["user_id"]
    profile = state.get("profile", {})
    chrono = profile.get("chronotype", "intermediate")
    wellbeing = profile.get("wellbeing", "unknown")
    workspace = state.get("workspace", {})

    open_tasks = workspace.get("open_count", 0)
    overdue = workspace.get("overdue_count", 0)

    # Deep-work anchor time by chronotype.
    deep_start = {"morning type": "08:30", "intermediate": "10:00", "evening type": "14:00"}.get(
        chrono, "10:00"
    )

    blocks = [
        {"label": "Deep work (highest-priority task)", "start": deep_start, "minutes": 90,
         "type": "focus"},
        {"label": "Triage: email, messages, quick wins", "start": _plus(deep_start, 100),
         "minutes": 30, "type": "admin"},
    ]

    # Protect recovery if well-being is low or load is heavy.
    if wellbeing == "low" or overdue >= 3:
        blocks.append({"label": "Recovery / short walk", "start": _plus(deep_start, 140),
                       "minutes": 20, "type": "recovery"})
    else:
        blocks.append({"label": "Second focus block", "start": _plus(deep_start, 140),
                       "minutes": 60, "type": "focus"})

    blocks.append({"label": "Wind-down + plan tomorrow", "start": "18:30", "minutes": 15,
                   "type": "review"})

    advice = _advice(chrono, wellbeing, open_tasks, overdue)

    # Propose a calendar write as an approval (never auto-write).
    approvals = [{
        "action_type": "calendar_block",
        "summary": f"Block '{blocks[0]['label']}' at {blocks[0]['start']} ({blocks[0]['minutes']} min)",
        "payload": {"blocks": blocks},
    }]

    return {
        "routines": {
            "chronotype": chrono,
            "blocks": blocks,
            "advice": advice,
        },
        "approvals": approvals,
        "log": [f"routines: {len(blocks)} suggested blocks (chronotype={chrono})"],
    }


def _plus(hhmm: str, minutes: int) -> str:
    h, m = map(int, hhmm.split(":"))
    total = h * 60 + m + minutes
    return f"{(total // 60) % 24:02d}:{total % 60:02d}"


def _advice(chrono: str, wellbeing: str, open_tasks: int, overdue: int) -> str:
    if wellbeing == "low":
        return "Lighter day recommended — fewer high-stress meetings, more breaks."
    if overdue >= 3:
        return "Clear overdue items first in one focused sweep before new work."
    if chrono == "morning type":
        return "Front-load your hardest task — your peak is early."
    if chrono == "evening type":
        return "Save deep work for the afternoon; use the morning for admin."
    return "Protect one long focus block; keep meetings clustered."
