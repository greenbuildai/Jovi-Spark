"""Workspace agent — Layer 3 'what matters today'.

Reads sovereign tasks (our Notion replacement), surfaces overdue + due-today +
high-priority items, and proposes an ordered focus list. Conscientiousness band
nudges how aggressively it batches.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from spark.database import repository as repo


def workspace_node(state: dict[str, Any]) -> dict[str, Any]:
    uid = state["user_id"]
    profile = state.get("profile", {})
    tasks = repo.list_tasks(uid)

    today = date.today().isoformat()
    soon = (date.today() + timedelta(days=2)).isoformat()

    overdue, due_today, upcoming, prioritised = [], [], [], []
    for t in tasks:
        if t["status"] == "done":
            continue
        due = t.get("due_date")
        if due and due < today:
            overdue.append(t)
        elif due and due == today:
            due_today.append(t)
        elif due and due <= soon:
            upcoming.append(t)
        if t["priority"] <= 2:
            prioritised.append(t)

    # "today" = overdue first, then due-today, then high-priority undated.
    ranked: list[dict] = []
    seen = set()
    for bucket in (overdue, due_today, prioritised, upcoming):
        for t in bucket:
            if t["id"] not in seen:
                ranked.append(_slim(t))
                seen.add(t["id"])

    cons = profile.get("conscientiousness", "moderate")
    batch_hint = (
        "Batch similar small tasks together; protect one long maker block."
        if cons in {"high", "moderate"}
        else "Pick the single most important task and start with a 25-minute timer."
    )

    open_count = sum(1 for t in tasks if t["status"] != "done")
    return {
        "workspace": {
            "today": ranked[:6],
            "overdue_count": len(overdue),
            "due_today_count": len(due_today),
            "open_count": open_count,
            "batch_hint": batch_hint,
            "generated_at": datetime.utcnow().isoformat(),
        },
        "log": [f"workspace: {open_count} open, {len(overdue)} overdue, {len(due_today)} due today"],
    }


def _slim(t: dict) -> dict:
    return {
        "id": t["id"],
        "title": t["title"],
        "priority": t["priority"],
        "due_date": t.get("due_date"),
        "effort_min": t.get("effort_min"),
        "status": t["status"],
    }
