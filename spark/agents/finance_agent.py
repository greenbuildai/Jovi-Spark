"""Finance agent — Layer 3 planning & scenario analysis (NOT advice).

Summarises spending, computes a runway, and runs an illustrative SIP projection
sized to the user's risk band. Every output carries the non-advice disclaimer and
keeps trading in a separate, explicitly high-risk bucket.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from spark.compliance import guardrails
from spark.database import repository as repo
from spark.finance import calculators as calc


# Illustrative assumed annual return by risk band (NOT a forecast).
_RATE_BY_BAND = {"conservative": 7.0, "balanced": 10.0, "aggressive": 12.0}


def finance_node(state: dict[str, Any]) -> dict[str, Any]:
    uid = state["user_id"]
    profile = state.get("profile", {})
    band = profile.get("risk_tolerance", "balanced")
    rate = _RATE_BY_BAND.get(band, 10.0)

    # ---- spending summary (last 30 days) ----
    since = (date.today() - timedelta(days=30)).isoformat()
    by_cat = repo.spending_by_category(uid, since)
    total_30d = round(sum(c["total"] for c in by_cat), 2)
    avg_monthly = total_30d  # 30d window ≈ one month

    # ---- runway from cash holdings ----
    holdings = repo.list_holdings(uid)
    cash = sum(h["units"] * (h["avg_price"] or 1) for h in holdings if h["asset_type"] == "cash")
    runway = calc.spending_runway(cash, avg_monthly)

    # ---- illustrative SIP sized to risk band ----
    suggested_sip = max(2000, round(avg_monthly * 0.2, -2)) if avg_monthly else 5000
    sip = calc.sip_future_value(suggested_sip, rate, years=10)

    scenarios = {
        "sip_10y": {
            "monthly": suggested_sip,
            "assumed_annual_rate_pct": rate,
            "risk_band": band,
            "invested": sip.invested,
            "projected_value": sip.future_value,
            "projected_gain": sip.gain,
        }
    }

    return {
        "finance": {
            "spending_30d_total": total_30d,
            "spending_by_category": by_cat,
            "runway": runway,
            "scenarios": scenarios,
            "bucket": "planning",
            "disclaimer": guardrails.finance_disclaimer(),
            "education": (
                f"As a {band} profile, this illustration assumes ~{rate:.0f}% p.a. "
                "Real returns vary and can be negative. This is planning, not advice."
            ),
        },
        "log": [
            f"finance: ₹{total_30d} spent/30d, illustrative SIP ₹{suggested_sip}/mo "
            f"@ {rate:.0f}% ({band})"
        ],
    }
