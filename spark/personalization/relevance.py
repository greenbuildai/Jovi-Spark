"""Relevance scoring: rank external items against the user model.

r = dot(p_u, q_i) — the user's interest vector against an item feature vector,
with a light keyword overlap bonus. Pure-python (numpy optional) so it always
runs. Used to prioritise which headlines/jobs/launches reach the briefing.
"""
from __future__ import annotations

from typing import Any

from .profile import FEATURE_AXES

_AXIS_KEYWORDS = {
    "ai_ml": ["ai", "ml", "machine learning", "llm", "agent", "model", "neural", "genai"],
    "finance_markets": ["market", "stock", "equity", "rate", "inflation", "rbi", "sebi",
                         "fund", "nifty", "sensex", "bond", "yield", "earnings"],
    "career_jobs": ["hiring", "job", "role", "engineer", "career", "layoff", "recruit"],
    "startups_launches": ["startup", "launch", "funding", "seed", "series", "product", "raises"],
    "health_wellbeing": ["health", "diet", "calorie", "sleep", "fitness", "nutrition", "wellbeing"],
    "world_business": ["economy", "policy", "trade", "government", "business", "global"],
}


def _item_vector(text: str) -> list[float]:
    text_l = (text or "").lower()
    vec = []
    for axis in FEATURE_AXES:
        hits = sum(1 for kw in _AXIS_KEYWORDS[axis] if kw in text_l)
        vec.append(min(hits / 2.0, 1.0))
    return vec


def relevance_score(profile: dict[str, Any], text: str) -> float:
    p = profile.get("vector") or [0.0] * len(FEATURE_AXES)
    q = _item_vector(text)
    dot = sum(a * b for a, b in zip(p, q))
    # small base so items aren't all zero before onboarding
    return round(dot + 0.05 * sum(q), 4)


def rank_items(profile: dict[str, Any], items: list[dict], text_key: str = "title",
               limit: int | None = None) -> list[dict]:
    scored = []
    for it in items:
        text = " ".join(str(it.get(k, "")) for k in (text_key, "summary", "tagline", "company"))
        it = {**it, "_relevance": relevance_score(profile, text)}
        scored.append(it)
    scored.sort(key=lambda x: x["_relevance"], reverse=True)
    return scored[:limit] if limit else scored
