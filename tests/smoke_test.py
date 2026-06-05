"""Offline smoke test — exercises the whole stack without any API keys/network.

Run:  python tests/smoke_test.py
It uses a throwaway DB and disables network connectors so it is fast + hermetic.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# --- isolate: throwaway DB + no network connectors BEFORE importing spark ---
_tmp = Path(tempfile.mkdtemp())
os.environ["GDELT_ENABLED"] = "false"          # avoid network during the test
os.environ.setdefault("SPARK_ENV", "development")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import spark.config as config  # noqa: E402

# point the DB at the temp dir
config.settings.db_path  # touch
object.__setattr__(config.settings, "db_path", _tmp / "smoke.db")

from spark.database import init_db  # noqa: E402
from spark.database import repository as repo  # noqa: E402
from spark.personalization import questionnaires  # noqa: E402
from spark.finance import calculators as calc  # noqa: E402
from spark.compliance import guardrails, privacy  # noqa: E402
from spark.core.orchestrator import run_daily_briefing  # noqa: E402

PASS, FAIL = 0, 0


def check(name: str, cond: bool, extra: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name}  {extra}")


def main() -> int:
    print("Spark smoke test (offline)\n")
    init_db()
    uid = repo.default_user_id()
    check("db init + default user", uid is not None)

    # --- consent + audit ---
    privacy.record_consent(uid, "finance", True, "test")
    privacy.record_consent(uid, "health", True, "test")
    privacy.record_consent(uid, "psychometrics", True, "test")
    check("consent recorded", repo.has_consent(uid, "finance"))

    # --- questionnaires ---
    tipi = questionnaires.score_instrument("tipi", {f"q{i}": 5 for i in range(1, 11)})
    check("TIPI scores five traits", len(tipi) == 5, str(list(tipi)))
    meq = questionnaires.score_instrument("meq", {f"q{i}": 5 for i in range(1, 6)})
    check("MEQ → morning type at max", meq["chronotype"]["band"] == "morning type")
    risk = questionnaires.score_instrument("risk", {f"q{i}": 1 for i in range(1, 6)})
    check("RISK → conservative at min", risk["risk_tolerance"]["band"] == "conservative")
    for inst, scored in (("tipi", tipi), ("meq", meq), ("risk", risk)):
        for trait, d in scored.items():
            repo.upsert_trait(uid, inst, trait, d["value"], d.get("band", ""))
    check("traits persisted", len(repo.list_traits(uid)) >= 7)

    # --- finance math ---
    sip = calc.sip_future_value(10000, 12, 10)
    check("SIP FV > invested", sip.future_value > sip.invested, f"{sip.future_value}")
    check("SIP invested = 12L", sip.invested == 1200000.0, str(sip.invested))
    swp = calc.swp_projection(1000000, 9000, 8, 20)
    check("SWP returns schedule", len(swp.schedule) > 0)
    cy = calc.bond_current_yield(1000, 7, 950)
    check("bond current yield ~7.37%", abs(cy - 7.368) < 0.01, str(cy))

    # --- guardrails ---
    cls = guardrails.classify_finance_action("I want to do intraday options trading")
    check("trading flagged high risk", cls["high_risk"] is True)
    cls2 = guardrails.classify_finance_action("plan a SIP for retirement")
    check("planning not high risk", cls2["high_risk"] is False)

    # --- watchlist + tasks + holdings for the briefing ---
    repo.add_watchlist_item(uid, "topic", "AI agents", {"query": "ai agents"}, 1.5)
    repo.add_watchlist_item(uid, "holding", "Reliance", {"ticker": "RELIANCE.NS"}, 1.0)
    repo.add_task(uid, title="Top task", priority=1)
    repo.add_holding(uid, asset_type="cash", label="Cash", units=100000, avg_price=1)
    repo.add_transaction(uid, merchant="Cafe", category="food", amount=450)

    # --- run the whole orchestration graph ---
    result = run_daily_briefing(uid)
    daily = result["daily_object"]
    check("briefing produced", bool(daily), str(result.get("errors")))
    check("no node errors", not result.get("errors"), str(result.get("errors")))
    check("has 3 layers", set(daily.get("layers", {})) ==
          {"global_context", "watchlist", "personal_action"}, str(list(daily.get("layers", {}))))
    check("narrative present", bool(daily.get("narrative")))
    check("global headlines present", len(daily["layers"]["global_context"].get("headlines", [])) > 0)
    check("workspace surfaced top task",
          any(t["title"] == "Top task" for t in daily["layers"]["personal_action"]["workspace"].get("today", [])))
    check("finance disclaimer attached",
          "advice" in daily["layers"]["personal_action"]["finance"].get("disclaimer", "").lower())
    check("routine blocks proposed",
          len(daily["layers"]["personal_action"]["routines"].get("blocks", [])) > 0)
    check("approval queued (calendar block)", len(repo.list_approvals(uid)) > 0)
    check("execution trace recorded", len(result["trace"]) >= 8, str(len(result["trace"])))

    # --- erasure ---
    deleted = repo.purge_category(uid, "finance")
    check("erasure purges finance rows", deleted >= 1, str(deleted))
    check("audit logged erasure",
          any(a["event_type"] == "erasure" for a in repo.list_audit(uid)))

    print(f"\n{PASS} passed, {FAIL} failed")
    print("Trace from briefing:")
    for line in result["trace"]:
        print("   ", line)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
