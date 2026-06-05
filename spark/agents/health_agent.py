"""Health agent — Layer 3 nutrition awareness (NOT diagnosis).

Summarises today's logged food, totals macros, and offers a gentle nudge tuned to
the user's well-being band: low well-being → gentler 'be kind to yourself'
framing, not 'optimise harder'. Always shows confidence + keeps entries editable.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from spark.compliance import guardrails
from spark.database import repository as repo


def health_node(state: dict[str, Any]) -> dict[str, Any]:
    uid = state["user_id"]
    profile = state.get("profile", {})
    wellbeing = profile.get("wellbeing", "unknown")

    logs = repo.list_health_logs(uid, limit=50)
    today = date.today().isoformat()
    todays = [l for l in logs if (l.get("logged_at") or "").startswith(today)]

    cals = round(sum(l.get("calories") or 0 for l in todays), 0)
    protein = round(sum(l.get("protein_g") or 0 for l in todays), 1)
    low_conf = [l for l in todays if (l.get("confidence") or 1) < 0.5]

    nudge = _nudge(wellbeing, cals, protein, len(todays))

    return {
        "health": {
            "logged_today": len(todays),
            "calories_today": cals,
            "protein_today_g": protein,
            "low_confidence_entries": len(low_conf),
            "recent": [_slim(l) for l in todays[:5]],
            "nudge": nudge,
            "disclaimer": guardrails.health_disclaimer(),
        },
        "log": [f"health: {len(todays)} item(s) today ≈ {cals:.0f} kcal, {protein:.0f} g protein"],
    }


def _nudge(wellbeing: str, cals: float, protein: float, count: int) -> str:
    if wellbeing == "low":
        return (
            "Keep it gentle today — a steady meal and some water is a win. "
            "No optimisation pressure."
        )
    if count == 0:
        return "No meals logged yet. Snap a photo of your next meal to start a light log."
    if protein < 30:
        return "Protein is running low so far — a simple protein source at the next meal helps."
    return "Nicely balanced so far. Stay hydrated and keep portions intuitive."


def _slim(l: dict) -> dict:
    return {
        "id": l["id"],
        "food_item": l.get("food_item"),
        "calories": l.get("calories"),
        "protein_g": l.get("protein_g"),
        "portion": l.get("portion"),
        "confidence": l.get("confidence"),
        "editable": bool(l.get("editable", 1)),
    }
