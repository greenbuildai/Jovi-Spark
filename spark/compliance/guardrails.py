"""Guardrails: disclaimers, risk bucketing, and the approval gate.

Posture from the brief:
  * Finance defaults to planning/education/scenario analysis. Active trading is a
    separate, explicitly high-risk bucket. Never market trading as a safe default.
  * Health supports awareness, not diagnosis; always show confidence + keep edits.
  * Outward-facing actions (send/spend/schedule) require explicit human approval.
"""
from __future__ import annotations

FINANCE_DISCLAIMER = (
    "Educational & illustrative only — not investment advice. Projections assume a "
    "fixed rate and are not predictions; market returns are not fixed or predictable. "
    "Consider your goals, time horizon and a registered adviser before acting."
)

HEALTH_DISCLAIMER = (
    "Estimates for awareness only — not medical or clinical advice. Photo-based "
    "nutrition is approximate; please correct portions and ingredients. Consult a "
    "qualified professional for dietary or health decisions."
)

# Actions that must never auto-execute without a human pressing "approve".
_APPROVAL_ACTIONS = {"send_email", "calendar_block", "finance_action", "health_advice"}

# Verbs that flip a finance request into the high-risk trading bucket.
_HIGH_RISK_TERMS = {
    "trade", "trading", "buy", "sell", "short", "leverage", "margin", "option",
    "options", "futures", "intraday", "day trade", "f&o", "derivative",
}


def finance_disclaimer() -> str:
    return FINANCE_DISCLAIMER


def health_disclaimer() -> str:
    return HEALTH_DISCLAIMER


def classify_finance_action(text: str) -> dict:
    """Bucket a finance request as 'planning' or 'high_risk_trading'."""
    t = (text or "").lower()
    high = any(term in t for term in _HIGH_RISK_TERMS)
    return {
        "bucket": "high_risk_trading" if high else "planning",
        "high_risk": high,
        "disclaimer": FINANCE_DISCLAIMER,
        "note": (
            "This looks like active trading. Spark keeps trading in a separate, "
            "explicitly high-risk bucket and will not present it as a safe baseline. "
            "Any execution would require a separate, regulated workflow + your approval."
            if high
            else "Planning / scenario mode — safe to explore illustratively."
        ),
    }


def requires_approval(action_type: str) -> bool:
    return action_type in _APPROVAL_ACTIONS
