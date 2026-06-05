"""Short-form, opt-in instruments + scoring.

Implemented per their published structure:
  * TIPI  — Ten-Item Personality Inventory (Big Five), 7-point, with reverse items.
  * WHO-5 — five-item well-being index, 0..5 each, raw→percentage (×4).
  * MEQ-5 — reduced Morningness–Eveningness (chronotype) screen.
  * RISK  — a small risk-*tolerance* screen kept SEPARATE from time-horizon /
            cash-flow questions (the CFA caution: don't conflate them).

These power safer personalization (morning types get earlier deep-work; low
risk-tolerance gets conservative, scenario-based finance prompts; low current
well-being gets gentler routines). Nothing here is a clinical instrument.
"""
from __future__ import annotations

from typing import Any

# --------------------------------------------------------------------------- #
# Instrument definitions (id, prompt, scale, reverse?)
# --------------------------------------------------------------------------- #
TIPI = {
    "id": "tipi",
    "title": "Work-style snapshot (TIPI / Big Five)",
    "scale": {"min": 1, "max": 7, "labels": ["Disagree strongly", "Agree strongly"]},
    "intro": "Rate how each pair of traits applies to you, even if one fits more than the other.",
    "items": [
        {"id": "q1", "text": "Extraverted, enthusiastic", "trait": "extraversion", "reverse": False},
        {"id": "q2", "text": "Critical, quarrelsome", "trait": "agreeableness", "reverse": True},
        {"id": "q3", "text": "Dependable, self-disciplined", "trait": "conscientiousness", "reverse": False},
        {"id": "q4", "text": "Anxious, easily upset", "trait": "emotional_stability", "reverse": True},
        {"id": "q5", "text": "Open to new experiences, complex", "trait": "openness", "reverse": False},
        {"id": "q6", "text": "Reserved, quiet", "trait": "extraversion", "reverse": True},
        {"id": "q7", "text": "Sympathetic, warm", "trait": "agreeableness", "reverse": False},
        {"id": "q8", "text": "Disorganized, careless", "trait": "conscientiousness", "reverse": True},
        {"id": "q9", "text": "Calm, emotionally stable", "trait": "emotional_stability", "reverse": False},
        {"id": "q10", "text": "Conventional, uncreative", "trait": "openness", "reverse": True},
    ],
}

WHO5 = {
    "id": "who5",
    "title": "Well-being check (WHO-5, last two weeks) — optional",
    "scale": {"min": 0, "max": 5, "labels": ["At no time", "All of the time"]},
    "intro": "Over the last two weeks… (optional, private, and deletable any time).",
    "optional": True,
    "items": [
        {"id": "q1", "text": "I have felt cheerful and in good spirits"},
        {"id": "q2", "text": "I have felt calm and relaxed"},
        {"id": "q3", "text": "I have felt active and vigorous"},
        {"id": "q4", "text": "I woke up feeling fresh and rested"},
        {"id": "q5", "text": "My daily life has been filled with things that interest me"},
    ],
}

MEQ = {
    "id": "meq",
    "title": "Chronotype (when are you at your best?)",
    "scale": {"min": 1, "max": 5, "labels": ["Very much an evening type", "Very much a morning type"]},
    "intro": "Your energy rhythm shapes when Spark schedules deep work.",
    "items": [
        {"id": "q1", "text": "If free to plan your day, how early would you get up?"},
        {"id": "q2", "text": "How alert do you feel in the first half hour after waking?"},
        {"id": "q3", "text": "At what time of day do you feel your mental peak?"},
        {"id": "q4", "text": "How easy is it for you to get up in the morning?"},
        {"id": "q5", "text": "You'd rather do demanding work in the (morning=5 … evening=1)?"},
    ],
}

RISK = {
    "id": "risk",
    "title": "Comfort with investment ups-and-downs (risk tolerance only)",
    "scale": {"min": 1, "max": 5, "labels": ["Very uncomfortable", "Very comfortable"]},
    "intro": (
        "This measures emotional comfort with volatility ONLY — not your time "
        "horizon or income needs, which Spark asks separately. Educational, not advice."
    ),
    "items": [
        {"id": "q1", "text": "If your portfolio fell 20% in a month, you'd stay invested"},
        {"id": "q2", "text": "You prefer a chance of high gains even with a chance of loss"},
        {"id": "q3", "text": "Short-term swings in value don't bother you"},
        {"id": "q4", "text": "You're comfortable holding assets that move a lot day to day"},
        {"id": "q5", "text": "You would add money after a market drop rather than sell"},
    ],
}

INSTRUMENTS: dict[str, dict] = {i["id"]: i for i in (TIPI, WHO5, MEQ, RISK)}


# --------------------------------------------------------------------------- #
# scoring
# --------------------------------------------------------------------------- #
def _reverse(value: int, scale: dict) -> int:
    return scale["max"] + scale["min"] - value


def score_instrument(instrument_id: str, answers: dict[str, int]) -> dict[str, Any]:
    """Return {trait: {value, band}} for an instrument given raw answers."""
    inst = INSTRUMENTS.get(instrument_id)
    if not inst:
        raise ValueError(f"Unknown instrument {instrument_id}")
    scale = inst["scale"]

    if instrument_id == "tipi":
        # average the two items per trait (one reversed)
        buckets: dict[str, list[int]] = {}
        for item in inst["items"]:
            raw = int(answers.get(item["id"], (scale["max"] + scale["min"]) / 2))
            val = _reverse(raw, scale) if item["reverse"] else raw
            buckets.setdefault(item["trait"], []).append(val)
        out: dict[str, Any] = {}
        for trait, vals in buckets.items():
            avg = sum(vals) / len(vals)
            norm = (avg - scale["min"]) / (scale["max"] - scale["min"])  # 0..1
            out[trait] = {"value": round(norm, 3), "band": _band(norm)}
        return out

    if instrument_id == "who5":
        raw = sum(int(answers.get(it["id"], 0)) for it in inst["items"])  # 0..25
        pct = raw * 4  # 0..100
        band = "low" if pct < 50 else ("moderate" if pct < 70 else "good")
        return {"wellbeing": {"value": round(pct / 100, 3), "band": band, "raw_percent": pct}}

    if instrument_id == "meq":
        avg = sum(int(answers.get(it["id"], 3)) for it in inst["items"]) / len(inst["items"])
        norm = (avg - scale["min"]) / (scale["max"] - scale["min"])  # 0..1, 1 = strong morning
        band = "evening type" if norm < 0.4 else ("intermediate" if norm < 0.6 else "morning type")
        return {"chronotype": {"value": round(norm, 3), "band": band}}

    if instrument_id == "risk":
        avg = sum(int(answers.get(it["id"], 3)) for it in inst["items"]) / len(inst["items"])
        norm = (avg - scale["min"]) / (scale["max"] - scale["min"])
        band = "conservative" if norm < 0.4 else ("balanced" if norm < 0.7 else "aggressive")
        return {"risk_tolerance": {"value": round(norm, 3), "band": band}}

    return {}


def _band(norm: float) -> str:
    return "low" if norm < 0.4 else ("moderate" if norm < 0.7 else "high")
