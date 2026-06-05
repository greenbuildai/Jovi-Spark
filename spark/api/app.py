"""FastAPI application — the orchestration layer's HTTP surface.

Single local user for the prototype (resolved via ``repo.default_user_id()``).
Routes are grouped by domain. Outward actions never auto-execute: they land in
the approval queue. Sensitive reads/writes pass through the compliance layer.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import os

from spark import __product__, __version__
from spark.config import WEB_DIR, detect_capabilities, settings
from spark.compliance import guardrails, privacy
from spark.core.orchestrator import run_daily_briefing
from spark.database import init_db
from spark.database import repository as repo
from spark.seed import is_empty, seed_demo
from spark.finance import calculators as calc
from spark.personalization import questionnaires
from spark.personalization.profile import build_profile
from spark.agents import image_intake_agent

from .schemas import (
    ApprovalResolve,
    ConsentUpdate,
    EraseRequest,
    FinanceCalcRequest,
    HealthLogCreate,
    HealthLogUpdate,
    HoldingCreate,
    InstrumentSubmit,
    TaskCreate,
    TaskUpdate,
    TransactionCreate,
    UserUpdate,
    WatchlistCreate,
)


def _uid() -> int:
    return repo.default_user_id()


def create_app() -> FastAPI:
    init_db()
    # On serverless (Vercel) the filesystem is ephemeral — always seed demo data
    # on cold start so the dashboard is never empty.
    if is_empty() or os.environ.get("VERCEL"):
        try:
            seed_demo()
        except Exception:
            pass
    app = FastAPI(title=f"{__product__} API", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ------------------------------------------------------------------ #
    # status
    # ------------------------------------------------------------------ #
    @app.get("/api/health")
    def health():
        caps = detect_capabilities()
        return {
            "product": __product__,
            "version": __version__,
            "status": "ok",
            "currency": settings.currency,
            "currency_symbol": settings.currency_symbol,
            "capabilities": caps.as_dict(),
            "live_integrations": caps.live_count,
            "llm": caps.llm,
        }

    # ------------------------------------------------------------------ #
    # profile / user
    # ------------------------------------------------------------------ #
    @app.get("/api/profile")
    def get_profile():
        uid = _uid()
        return {
            "user": repo.get_user(uid),
            "profile": build_profile(uid),
            "traits": repo.list_traits(uid),
        }

    @app.post("/api/profile")
    def update_profile(body: UserUpdate):
        return repo.update_user(_uid(), **body.model_dump(exclude_none=True))

    # ------------------------------------------------------------------ #
    # onboarding / questionnaires
    # ------------------------------------------------------------------ #
    @app.get("/api/onboarding/instruments")
    def instruments():
        return {"instruments": list(questionnaires.INSTRUMENTS.values())}

    @app.post("/api/onboarding/{instrument_id}")
    def submit_instrument(instrument_id: str, body: InstrumentSubmit):
        uid = _uid()
        if instrument_id not in questionnaires.INSTRUMENTS:
            raise HTTPException(404, "Unknown instrument")
        # opt-in psychometrics consent is implied by submitting; record it.
        if not repo.has_consent(uid, "psychometrics"):
            privacy.record_consent(uid, "psychometrics", True, "onboarding questionnaire")
        try:
            scored = questionnaires.score_instrument(instrument_id, body.answers)
        except ValueError as e:
            raise HTTPException(400, str(e))
        for trait, data in scored.items():
            repo.upsert_trait(uid, instrument_id, trait, data["value"], data.get("band", ""))
        repo.audit(uid, "write", "psychometrics", f"{instrument_id} scored")
        return {"instrument": instrument_id, "scored": scored, "profile": build_profile(uid)}

    # ------------------------------------------------------------------ #
    # consent / privacy
    # ------------------------------------------------------------------ #
    @app.get("/api/consents")
    def consents():
        return {"consents": privacy.consent_state(_uid())}

    @app.post("/api/consents")
    def set_consent(body: ConsentUpdate):
        return privacy.record_consent(_uid(), body.category, body.granted, body.purpose)

    @app.get("/api/privacy")
    def privacy_info():
        uid = _uid()
        return {
            "notice": privacy.privacy_notice(),
            "consents": privacy.consent_state(uid),
            "audit_tail": repo.list_audit(uid, limit=20),
        }

    @app.post("/api/privacy/erase")
    def erase(body: EraseRequest):
        try:
            return privacy.erase_category(_uid(), body.category)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/audit")
    def audit():
        return {"audit": repo.list_audit(_uid(), limit=100)}

    # ------------------------------------------------------------------ #
    # watchlist
    # ------------------------------------------------------------------ #
    @app.get("/api/watchlist")
    def list_watchlist():
        return {"items": repo.list_watchlist(_uid())}

    @app.post("/api/watchlist")
    def add_watchlist(body: WatchlistCreate):
        return repo.add_watchlist_item(_uid(), body.kind, body.label, body.config, body.weight)

    @app.delete("/api/watchlist/{item_id}")
    def del_watchlist(item_id: int):
        repo.delete_watchlist_item(_uid(), item_id)
        return {"deleted": item_id}

    # ------------------------------------------------------------------ #
    # tasks
    # ------------------------------------------------------------------ #
    @app.get("/api/tasks")
    def list_tasks(status: str | None = None):
        return {"tasks": repo.list_tasks(_uid(), status)}

    @app.post("/api/tasks")
    def add_task(body: TaskCreate):
        return repo.add_task(_uid(), **body.model_dump(exclude_none=True))

    @app.patch("/api/tasks/{task_id}")
    def update_task(task_id: int, body: TaskUpdate):
        row = repo.update_task(_uid(), task_id, **body.model_dump(exclude_none=True))
        if not row:
            raise HTTPException(404, "Task not found")
        return row

    # ------------------------------------------------------------------ #
    # finance: transactions, holdings, calculators
    # ------------------------------------------------------------------ #
    @app.get("/api/transactions")
    def transactions():
        return {"transactions": repo.list_transactions(_uid())}

    @app.post("/api/transactions")
    def add_transaction(body: TransactionCreate):
        uid = _uid()
        if not repo.has_consent(uid, "finance"):
            raise HTTPException(403, "Enable the 'finance' data category first.")
        data = body.model_dump(exclude_none=True)
        data.setdefault("currency", settings.currency)
        return repo.add_transaction(uid, source="manual", **data)

    @app.get("/api/holdings")
    def holdings():
        return {"holdings": repo.list_holdings(_uid())}

    @app.post("/api/holdings")
    def add_holding(body: HoldingCreate):
        uid = _uid()
        if not repo.has_consent(uid, "finance"):
            raise HTTPException(403, "Enable the 'finance' data category first.")
        data = body.model_dump(exclude_none=True)
        data.setdefault("currency", settings.currency)
        return repo.add_holding(uid, **data)

    @app.post("/api/finance/calculate")
    def finance_calculate(body: FinanceCalcRequest):
        k = body.kind
        disc = guardrails.finance_disclaimer()
        if k == "sip":
            r = calc.sip_future_value(body.monthly, body.annual_rate_pct, body.years)
            return {"result": r.__dict__, "disclaimer": disc}
        if k == "lumpsum":
            return {"result": {"future_value": calc.lumpsum_future_value(
                body.principal, body.annual_rate_pct, body.years)}, "disclaimer": disc}
        if k == "swp":
            r = calc.swp_projection(body.corpus, body.withdrawal, body.annual_rate_pct, body.years)
            return {"result": r.__dict__, "disclaimer": disc}
        if k == "bond_current":
            return {"result": {"current_yield_pct": calc.bond_current_yield(
                body.face_value, body.coupon_rate_pct, body.price)}, "disclaimer": disc}
        if k == "bond_ytm":
            return {"result": {"ytm_pct": calc.bond_ytm_approx(
                body.face_value, body.coupon_rate_pct, body.price, body.years_to_maturity)},
                "disclaimer": disc}
        if k == "goal_sip":
            return {"result": {"required_monthly_sip": calc.goal_required_sip(
                body.target, body.annual_rate_pct, body.years)}, "disclaimer": disc}
        raise HTTPException(400, f"Unknown calculator kind: {k}")

    @app.post("/api/finance/classify")
    def finance_classify(payload: dict):
        return guardrails.classify_finance_action(payload.get("text", ""))

    # ------------------------------------------------------------------ #
    # health logs
    # ------------------------------------------------------------------ #
    @app.get("/api/health-logs")
    def health_logs():
        return {"logs": repo.list_health_logs(_uid())}

    @app.post("/api/health-logs")
    def add_health_log(body: HealthLogCreate):
        uid = _uid()
        if not repo.has_consent(uid, "health"):
            raise HTTPException(403, "Enable the 'health' data category first.")
        return repo.add_health_log(uid, source="manual", **body.model_dump(exclude_none=True))

    @app.patch("/api/health-logs/{log_id}")
    def update_health_log(log_id: int, body: HealthLogUpdate):
        row = repo.update_health_log(_uid(), log_id, **body.model_dump(exclude_none=True))
        if not row:
            raise HTTPException(404, "Log not found or nothing to update")
        return row

    # ------------------------------------------------------------------ #
    # image intake (multipart)
    # ------------------------------------------------------------------ #
    @app.post("/api/intake/receipt")
    async def intake_receipt(file: UploadFile = File(...)):
        data = await file.read()
        suffix = (file.filename or "x.jpg").rsplit(".", 1)[-1].lower()
        result = image_intake_agent.ingest_receipt(_uid(), data, suffix)
        if result.get("error") == "consent_required":
            return JSONResponse(status_code=403, content=result)
        return result

    @app.post("/api/intake/meal")
    async def intake_meal(file: UploadFile = File(...), name_hint: str | None = Form(None)):
        data = await file.read()
        suffix = (file.filename or "x.jpg").rsplit(".", 1)[-1].lower()
        result = image_intake_agent.ingest_meal(_uid(), data, suffix, name_hint)
        if result.get("error") == "consent_required":
            return JSONResponse(status_code=403, content=result)
        return result

    # ------------------------------------------------------------------ #
    # briefing + approvals
    # ------------------------------------------------------------------ #
    @app.post("/api/briefing/run")
    def briefing_run():
        return run_daily_briefing(_uid())

    @app.get("/api/briefing/latest")
    def briefing_latest():
        b = repo.latest_briefing(_uid())
        if not b:
            return {"briefing": None, "message": "No briefing yet — run one."}
        return {"briefing": b}

    @app.get("/api/approvals")
    def list_approvals(status: str = "pending"):
        return {"approvals": repo.list_approvals(_uid(), status)}

    @app.post("/api/approvals/{approval_id}/resolve")
    def resolve_approval(approval_id: int, body: ApprovalResolve):
        if body.status not in {"approved", "rejected"}:
            raise HTTPException(400, "status must be approved|rejected")
        uid = _uid()
        row = repo.resolve_approval(uid, approval_id, body.status)
        if not row:
            raise HTTPException(404, "Approval not found")
        repo.audit(uid, f"approval_{body.status}", "approvals", row["summary"])
        # NOTE: actual execution (send email / write calendar) would happen here
        # behind the relevant provider integration once connected + approved.
        if body.status == "approved":
            repo.resolve_approval(uid, approval_id, "executed")
            row["status"] = "executed (simulated — connect a provider to send for real)"
        return row

    # ------------------------------------------------------------------ #
    # static web app
    # ------------------------------------------------------------------ #
    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

        @app.get("/")
        def index():
            idx = WEB_DIR / "index.html"
            if idx.exists():
                return FileResponse(str(idx))
            return JSONResponse({"message": f"{__product__} API running. UI not found."})

        # serve uploaded images so the UI can show receipts/meals
        from spark.config import UPLOAD_DIR

        @app.get("/uploads/{name}")
        def serve_upload(name: str):
            p = UPLOAD_DIR / Path(name).name
            if p.exists():
                return FileResponse(str(p))
            raise HTTPException(404, "Not found")

    return app


app = create_app()
