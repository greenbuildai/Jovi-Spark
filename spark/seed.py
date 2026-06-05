"""Demo data so the dashboard is alive on first run.

Idempotent-ish: only seeds when the DB has no watchlist items. Grants consent for
the categories the demo touches (finance/health/psychometrics) so the prototype
shows the full loop; the user can revoke any of them immediately in the UI.
"""
from __future__ import annotations

from datetime import date, timedelta

from spark.database import repository as repo


def is_empty() -> bool:
    uid = repo.default_user_id()
    return len(repo.list_watchlist(uid, active_only=False)) == 0 and len(repo.list_tasks(uid)) == 0


def seed_demo() -> int:
    uid = repo.default_user_id()
    n = 0

    repo.update_user(uid, name="Jovi", email="greenbuildai2724@gmail.com")

    # consent for demo categories
    for cat in ("finance", "health", "psychometrics", "calendar"):
        repo.set_consent(uid, cat, True, "demo seed")

    # --- baseline profile traits (so personalisation is visible immediately) ---
    for inst, trait, val, band in [
        ("meq", "chronotype", 0.72, "morning type"),
        ("risk", "risk_tolerance", 0.45, "balanced"),
        ("who5", "wellbeing", 0.64, "moderate"),
        ("tipi", "conscientiousness", 0.78, "high"),
        ("tipi", "openness", 0.8, "high"),
    ]:
        repo.upsert_trait(uid, inst, trait, val, band)
        n += 1

    # --- watchlist: topics, employer, competitor, holding, launch category ---
    watch = [
        ("topic", "AI agents", {"query": "AI agents enterprise"}, 1.5),
        ("topic", "RBI policy & markets", {"query": "RBI repo rate inflation"}, 1.0),
        ("topic", "Health & sleep", {"query": "sleep nutrition"}, 0.6),
        ("employer", "Anthropic", {"greenhouse": "anthropic"}, 1.2),
        ("employer", "Stripe", {"greenhouse": "stripe"}, 1.0),
        ("competitor", "Notion", {"lever": "notion"}, 0.8),
        ("launch_category", "AI / productivity launches", {}, 0.9),
        ("holding", "Reliance (NSE)", {"ticker": "RELIANCE.NS"}, 1.0),
    ]
    for kind, label, cfg, weight in watch:
        repo.add_watchlist_item(uid, kind, label, cfg, weight)
        n += 1

    # --- tasks ---
    today = date.today()
    tasks = [
        ("Finalise investor one-pager", 1, today.isoformat(), 90),
        ("Reply to design contractor", 2, (today - timedelta(days=1)).isoformat(), 20),
        ("Draft Q3 product roadmap", 2, (today + timedelta(days=2)).isoformat(), 120),
        ("Review competitor launch notes", 3, None, 30),
        ("Book dentist appointment", 4, (today + timedelta(days=5)).isoformat(), 10),
    ]
    for title, pr, due, eff in tasks:
        repo.add_task(uid, title=title, priority=pr, due_date=due, effort_min=eff)
        n += 1

    # --- holdings (incl. cash for runway) ---
    holdings = [
        ("etf", "Nifty BeES", "NIFTYBEES.NS", 200, 250, "INR"),
        ("etf", "Gold ETF", "GOLDBEES.NS", 100, 60, "INR"),
        ("cash", "Liquid fund / cash", None, 150000, 1, "INR"),
    ]
    for at, label, ticker, units, price, cur in holdings:
        repo.add_holding(uid, asset_type=at, label=label, ticker=ticker,
                         units=units, avg_price=price, currency=cur)
        n += 1

    # --- spending (last few weeks) ---
    spend = [
        (2, "Blue Tokai", "food", 450),
        (4, "BigBasket", "groceries", 2300),
        (6, "Uber", "travel", 380),
        (9, "Indian Oil", "fuel", 2000),
        (12, "Amazon", "shopping", 1599),
        (15, "Electricity board", "utilities", 1850),
        (20, "Apollo Pharmacy", "health", 640),
    ]
    for days_ago, merchant, cat, amt in spend:
        repo.add_transaction(
            uid,
            occurred_on=(today - timedelta(days=days_ago)).isoformat(),
            merchant=merchant, category=cat, amount=amt, currency="INR", source="manual",
        )
        n += 1

    # --- a couple of health logs ---
    repo.add_health_log(uid, food_item="Idli (3)", calories=174, protein_g=6,
                        carbs_g=36, fat_g=1.2, portion="3 pieces", confidence=0.8, source="manual")
    repo.add_health_log(uid, food_item="Paneer tikka", calories=320, protein_g=18,
                        carbs_g=9, fat_g=23, portion="1 plate", confidence=0.7, source="manual")
    n += 2

    repo.audit(uid, "seed", "demo", f"seeded {n} demo records")
    return n
