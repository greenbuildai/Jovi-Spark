"""Deterministic finance calculators (planning / education / scenarios).

These are standard time-value-of-money formulas. They never call a broker and
never recommend a trade. Outputs feed the finance agent, which wraps them in a
non-advice disclaimer.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SIPResult:
    invested: float
    future_value: float
    gain: float
    months: int
    monthly: float
    annual_rate_pct: float


def sip_future_value(monthly: float, annual_rate_pct: float, years: float) -> SIPResult:
    """Future value of a Systematic Investment Plan (annuity-due, contributions at start).

    FV = P * [((1+i)^n - 1) / i] * (1+i)
    """
    n = int(round(years * 12))
    i = (annual_rate_pct / 100.0) / 12.0
    if i == 0:
        fv = monthly * n
    else:
        fv = monthly * (((1 + i) ** n - 1) / i) * (1 + i)
    invested = monthly * n
    return SIPResult(
        invested=round(invested, 2),
        future_value=round(fv, 2),
        gain=round(fv - invested, 2),
        months=n,
        monthly=monthly,
        annual_rate_pct=annual_rate_pct,
    )


def lumpsum_future_value(principal: float, annual_rate_pct: float, years: float) -> float:
    return round(principal * (1 + annual_rate_pct / 100.0) ** years, 2)


@dataclass
class SWPResult:
    starting_corpus: float
    monthly_withdrawal: float
    months_lasted: int
    depleted: bool
    ending_balance: float
    schedule: list[dict]


def swp_projection(
    corpus: float, monthly_withdrawal: float, annual_rate_pct: float, years: float
) -> SWPResult:
    """Systematic Withdrawal Plan: how a corpus draws down while still earning a return."""
    i = (annual_rate_pct / 100.0) / 12.0
    n = int(round(years * 12))
    balance = corpus
    schedule: list[dict] = []
    depleted = False
    months_lasted = 0
    for m in range(1, n + 1):
        balance = balance * (1 + i) - monthly_withdrawal
        months_lasted = m
        if m % 12 == 0 or balance <= 0:
            schedule.append({"month": m, "balance": round(max(balance, 0), 2)})
        if balance <= 0:
            depleted = True
            balance = 0
            break
    return SWPResult(
        starting_corpus=round(corpus, 2),
        monthly_withdrawal=round(monthly_withdrawal, 2),
        months_lasted=months_lasted,
        depleted=depleted,
        ending_balance=round(balance, 2),
        schedule=schedule,
    )


def bond_current_yield(face_value: float, coupon_rate_pct: float, price: float) -> float:
    """Current yield = annual coupon / market price."""
    annual_coupon = face_value * coupon_rate_pct / 100.0
    if price <= 0:
        return 0.0
    return round(annual_coupon / price * 100.0, 3)


def bond_ytm_approx(
    face_value: float, coupon_rate_pct: float, price: float, years_to_maturity: float
) -> float:
    """Approximate yield-to-maturity (standard textbook approximation)."""
    c = face_value * coupon_rate_pct / 100.0
    if years_to_maturity <= 0:
        return bond_current_yield(face_value, coupon_rate_pct, price)
    ytm = (c + (face_value - price) / years_to_maturity) / ((face_value + price) / 2.0)
    return round(ytm * 100.0, 3)


def goal_required_sip(target: float, annual_rate_pct: float, years: float) -> float:
    """Monthly SIP required to reach a target corpus (inverse of sip_future_value)."""
    n = int(round(years * 12))
    i = (annual_rate_pct / 100.0) / 12.0
    if n == 0:
        return target
    if i == 0:
        return round(target / n, 2)
    factor = (((1 + i) ** n - 1) / i) * (1 + i)
    return round(target / factor, 2)


def spending_runway(cash_balance: float, avg_monthly_spend: float) -> dict:
    """How many months current cash covers average spending (emergency-fund lens)."""
    if avg_monthly_spend <= 0:
        return {"months": None, "note": "No spending recorded yet."}
    months = cash_balance / avg_monthly_spend
    return {
        "months": round(months, 1),
        "cash_balance": round(cash_balance, 2),
        "avg_monthly_spend": round(avg_monthly_spend, 2),
    }
