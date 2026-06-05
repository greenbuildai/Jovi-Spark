"""Builds the derived user model from stored traits + watchlist.

The model is intentionally interpretable (named traits + bands), not an opaque
embedding — but it also exposes a numeric ``vector`` so relevance scoring can do
a dot product when ranking news/jobs/launches against what the user cares about.
"""
from __future__ import annotations

from typing import Any

from spark.database import repository as repo


# Canonical feature axes used for relevance scoring.
FEATURE_AXES = [
    "ai_ml",
    "finance_markets",
    "career_jobs",
    "startups_launches",
    "health_wellbeing",
    "world_business",
]


def build_profile(user_id: int) -> dict[str, Any]:
    traits = repo.list_traits(user_id)
    watch = repo.list_watchlist(user_id)

    trait_map: dict[str, dict[str, Any]] = {}
    for t in traits:
        trait_map[t["trait"]] = {"value": t["value"], "band": t["band"], "instrument": t["instrument"]}

    # Derive interest weights along the canonical axes from the watchlist.
    interests = {axis: 0.0 for axis in FEATURE_AXES}
    for item in watch:
        axis = _kind_to_axis(item["kind"], item["label"])
        if axis:
            interests[axis] += float(item.get("weight", 1.0))
    # Normalise to 0..1
    mx = max(interests.values()) or 1.0
    interests = {k: round(v / mx, 3) for k, v in interests.items()}

    profile = {
        "traits": trait_map,
        "interests": interests,
        "vector": [interests[a] for a in FEATURE_AXES],
        "summary": _summarise(trait_map, interests),
        # convenience flags consumed by agents
        "chronotype": trait_map.get("chronotype", {}).get("band", "intermediate"),
        "risk_tolerance": trait_map.get("risk_tolerance", {}).get("band", "balanced"),
        "wellbeing": trait_map.get("wellbeing", {}).get("band", "unknown"),
        "conscientiousness": trait_map.get("conscientiousness", {}).get("band", "moderate"),
    }
    return profile


def _kind_to_axis(kind: str, label: str) -> str | None:
    label_l = label.lower()
    if kind in {"holding"}:
        return "finance_markets"
    if kind in {"employer", "role"}:
        return "career_jobs"
    if kind in {"competitor", "launch_category"}:
        return "startups_launches"
    if kind == "topic":
        if any(k in label_l for k in ("ai", "ml", "machine learning", "llm", "agent")):
            return "ai_ml"
        if any(k in label_l for k in ("market", "stock", "rbi", "sebi", "rate", "inflation")):
            return "finance_markets"
        if any(k in label_l for k in ("health", "fitness", "diet", "sleep")):
            return "health_wellbeing"
        return "world_business"
    return None


def _summarise(traits: dict, interests: dict) -> str:
    parts = []
    chrono = traits.get("chronotype", {}).get("band")
    if chrono:
        parts.append(f"{chrono}")
    risk = traits.get("risk_tolerance", {}).get("band")
    if risk:
        parts.append(f"{risk} risk comfort")
    wb = traits.get("wellbeing", {}).get("band")
    if wb and wb != "unknown":
        parts.append(f"{wb} current well-being")
    top = sorted(interests.items(), key=lambda kv: kv[1], reverse=True)
    top_axes = [a.replace("_", "/") for a, v in top[:2] if v > 0]
    if top_axes:
        parts.append("focus: " + ", ".join(top_axes))
    return "; ".join(parts) or "No profile yet — complete onboarding to personalise."
