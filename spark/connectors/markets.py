"""Market data — quotes for the user's holdings + a few index benchmarks.

Provider order: Finnhub, then Alpha Vantage, then sample. The watchlist/finance
agents consume this; nothing here gives investment advice (see guardrails).
"""
from __future__ import annotations

from spark.config import settings
from .base import Feed, http_get_json

# Indicative benchmarks shown when offline so the markets card is never blank.
_SAMPLE_INDICES = [
    {"symbol": "NIFTY 50", "price": 23200.0, "change_pct": 0.6, "note": "sample"},
    {"symbol": "SENSEX", "price": 76300.0, "change_pct": 0.5, "note": "sample"},
    {"symbol": "S&P 500", "price": 5400.0, "change_pct": 0.3, "note": "sample"},
]


def _finnhub_quote(symbol: str) -> dict | None:
    data = http_get_json(
        "https://finnhub.io/api/v1/quote",
        params={"symbol": symbol, "token": settings.finnhub_key},
    )
    if not data or "c" not in data or not data.get("c"):
        return None
    cur = data["c"]
    prev = data.get("pc") or cur
    change_pct = ((cur - prev) / prev * 100) if prev else 0.0
    return {"symbol": symbol, "price": round(cur, 2), "change_pct": round(change_pct, 2)}


def _alpha_quote(symbol: str) -> dict | None:
    data = http_get_json(
        "https://www.alphavantage.co/query",
        params={
            "function": "GLOBAL_QUOTE",
            "symbol": symbol,
            "apikey": settings.alphavantage_key,
        },
    )
    q = (data or {}).get("Global Quote") or {}
    price = q.get("05. price")
    if not price:
        return None
    change_pct = q.get("10. change percent", "0%").replace("%", "")
    try:
        return {
            "symbol": symbol,
            "price": round(float(price), 2),
            "change_pct": round(float(change_pct), 2),
        }
    except ValueError:
        return None


def quote(symbol: str) -> dict | None:
    if settings.finnhub_key:
        q = _finnhub_quote(symbol)
        if q:
            return q
    if settings.alphavantage_key:
        q = _alpha_quote(symbol)
        if q:
            return q
    return None


def fetch_market_snapshot(symbols: list[str] | None = None) -> Feed:
    symbols = symbols or []
    live_items: list[dict] = []
    any_live = False
    for sym in symbols:
        q = quote(sym)
        if q:
            any_live = True
            live_items.append(q)
        else:
            live_items.append({"symbol": sym, "price": None, "change_pct": None, "note": "unavailable"})

    if any_live:
        return Feed("markets", live_items, live=True)
    return Feed(
        "sample",
        _SAMPLE_INDICES + live_items,
        live=False,
        note="Indicative/sample market levels — add FINNHUB_KEY or ALPHAVANTAGE_KEY for live quotes.",
    )
