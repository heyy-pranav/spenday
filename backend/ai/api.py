"""FastAPI router for Spendora AI Personal Finance Guardian (/api/ai)."""

from __future__ import annotations

import csv
import io
import time
from collections import defaultdict, deque
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .advisor import advise_purchase
from .anomaly import amount_band, check_drift
from .assistant import answer_question
from .budget import compute_budget_status
from .categorize import categorize_transaction
from .config import get_settings
from .features import normalize_merchant
from .forecast import compute_forecasts
from .goals import evaluate_all_goals
from .health import compute_health_score
from .insights import sanitize_untrusted_text
from .repo import AIRepository
from .service import (
    get_or_load_anomaly_bundle,
    get_or_load_categorizer,
    get_retrain_job,
    run_simulation_injection,
    scan_real_alerts,
    start_retrain_job,
    generate_and_store_insights,
)

# Per-user in-memory sliding window rate limits
_RATE_BUCKETS: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def _check_rate_limit(bucket: str, user_id: str, max_calls: int, window_s: float = 60.0) -> None:
    now = time.monotonic()
    q = _RATE_BUCKETS[(bucket, user_id)]
    while q and (now - q[0]) > window_s:
        q.popleft()
    if len(q) >= max_calls:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Please wait a moment and try again.")
    q.append(now)


# ---------- Pydantic Schemas ----------


class CategorizeRequest(BaseModel):
    description: str = Field(..., min_length=1, max_length=200)
    amount: float | None = Field(default=None, ge=0)
    txn_id: str | None = Field(default=None, max_length=64)
    user_override: str | None = Field(default=None, max_length=40)


class FeedbackRequest(BaseModel):
    label: str = Field(..., pattern="^(false_positive|real|dismissed)$")


class BudgetUpsertRequest(BaseModel):
    category: str = Field(..., min_length=1, max_length=40)
    month: str = Field(..., pattern=r"^\d{4}-\d{2}$")
    limit_amount: float = Field(..., ge=0, le=10000000)
    alert_threshold_pct: float = Field(default=80.0, ge=10.0, le=100.0)


class GoalCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    target_amount: float = Field(..., gt=0, le=100000000)
    current_amount: float = Field(default=0.0, ge=0, le=100000000)
    deadline: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")


class GoalUpdateRequest(BaseModel):
    current_amount: float | None = Field(default=None, ge=0, le=100000000)
    target_amount: float | None = Field(default=None, gt=0, le=100000000)
    deadline: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class PurchaseAdvisorRequest(BaseModel):
    item_name: str = Field(default="Planned purchase", max_length=80)
    price: float = Field(..., gt=0, le=100000000)
    emi_months: int = Field(default=1, ge=1, le=60)
    monthly_income: float = Field(default=75000.0, gt=0, le=100000000)
    emergency_savings: float = Field(default=150000.0, ge=0, le=1000000000)


class AssistantChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=300)


class InjectRequest(BaseModel):
    anomaly_type: str = Field(..., pattern="^I[1-9]$")
    intensity: float = Field(default=1.0, ge=0.5, le=2.5)
    category: str = Field(default="Food", max_length=40)
    anchor_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    persona: str = Field(default="early_career", pattern="^(early_career|student|freelancer)$")


class PurgeRequest(BaseModel):
    run_id: str | None = Field(default=None, max_length=64)
    purge_all: bool = Field(default=False)


# ---------- Dependencies ----------


def get_auth_context(
    x_spendora_user_id: str | None = Header(default=None),
    x_spendora_authenticated: str | None = Header(default=None),
    x_spendora_role: str | None = Header(default="user"),
) -> dict[str, Any]:
    uid = sanitize_untrusted_text(x_spendora_user_id or "guest", 64) or "guest"
    is_auth = str(x_spendora_authenticated or "").lower() == "true" and uid != "guest"
    return {"user_id": uid, "authenticated": is_auth, "role": x_spendora_role or "user"}


def require_authenticated(ctx: dict[str, Any] = Depends(get_auth_context)) -> dict[str, Any]:
    if not ctx["authenticated"]:
        raise HTTPException(status_code=401, detail="Authentication required for this operation.")
    return ctx


def create_ai_app(repo_override: AIRepository | None = None) -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Spenday AI Personal Finance Guardian API",
        version="1.0.0",
        docs_url="/api/ai/docs",
        openapi_url="/api/ai/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.cors_origin, "http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next: Any) -> Response:
        try:
            response = await call_next(request)
        except Exception:
            # Never leak stack traces
            response = JSONResponse(status_code=500, content={"detail": "Internal server error"})
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    def get_repo() -> AIRepository:
        if repo_override is not None:
            return repo_override
        if not hasattr(app.state, "repo"):
            app.state.repo = AIRepository.from_env()
        return app.state.repo

    router = APIRouter(prefix="/api/ai")

    @router.get("/health")
    def health_check() -> dict[str, Any]:
        return {"status": "ok", "service": "spendora-ai"}

    @router.post("/transactions/categorize")
    def api_categorize(
        payload: CategorizeRequest,
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        _check_rate_limit("categorize", ctx["user_id"], max_calls=120)
        model, _ = get_or_load_categorizer(repo, ctx["user_id"])
        return categorize_transaction(
            description=payload.description,
            model=model,
            user_override=payload.user_override,
            repo=repo if payload.txn_id else None,
            user_id=ctx["user_id"],
            txn_id=payload.txn_id,
        )

    @router.get("/alerts")
    def api_list_alerts(
        status: str | None = Query(default=None),
        severity: str | None = Query(default=None),
        category: str | None = Query(default=None),
        start_date: str | None = Query(default=None),
        end_date: str | None = Query(default=None),
        include_synthetic: bool = Query(default=True),
        refresh: bool = Query(default=False),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        if refresh:
            scan_real_alerts(repo, ctx["user_id"])
        alerts = repo.list_alerts(
            user_id=ctx["user_id"],
            status=status,
            severity=severity,
            category=category,
            start_date=start_date,
            end_date=end_date,
            include_synthetic=include_synthetic,
            limit=limit,
            offset=offset,
        )
        bundle, _ = get_or_load_anomaly_bundle(repo, ctx["user_id"])
        fb_count = len(repo.list_feedback(ctx["user_id"]))
        return {
            "alerts": alerts,
            "count": len(alerts),
            "cold_start": bundle.cold_start,
            "feedback_count": fb_count,
            "category_baselines": bundle.persona_cat_stats,
        }

    @router.post("/alerts/{alert_id}/feedback")
    def api_alert_feedback(
        alert_id: str,
        payload: FeedbackRequest,
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        alert = repo.get_alert(ctx["user_id"], alert_id)
        if not alert:
            raise HTTPException(status_code=404, detail="Alert not found")
        updated = repo.record_alert_feedback(
            user_id=ctx["user_id"],
            alert_id=alert_id,
            label=payload.label,
            merchant_norm=normalize_merchant(alert.get("description")),
            category=str(alert.get("category") or "Other"),
            amount_band=amount_band(float(alert.get("amount") or 0.0)),
        )
        return {"success": True, "alert": updated}

    @router.get("/budgets/status")
    def api_budgets_status(
        month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        mk = month or datetime.now().strftime("%Y-%m")
        expenses = repo.list_real_expenses(ctx["user_id"])
        budgets = repo.get_budgets(ctx["user_id"], mk)
        return compute_budget_status(expenses, budgets, month=mk)

    @router.post("/budgets")
    def api_upsert_budget(
        payload: BudgetUpsertRequest,
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        saved = repo.upsert_budget(
            user_id=ctx["user_id"],
            category=payload.category,
            month=payload.month,
            limit_amount=payload.limit_amount,
            alert_threshold_pct=payload.alert_threshold_pct,
        )
        return {"success": True, "budget": saved}

    @router.get("/forecast")
    def api_forecast(
        month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        expenses = repo.list_real_expenses(ctx["user_id"])
        cats = [c["name"] for c in repo.list_default_categories()]
        res = compute_forecasts(expenses, cats, current_month=month)
        repo.save_forecasts(ctx["user_id"], res["by_category"])
        return res

    @router.get("/health-score")
    def api_health_score(
        month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
        monthly_income: float = Query(default=75000.0, gt=0),
        emergency_savings: float = Query(default=150000.0, ge=0),
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        mk = month or datetime.now().strftime("%Y-%m")
        expenses = repo.list_real_expenses(ctx["user_id"])
        budgets = repo.get_budgets(ctx["user_id"], mk)
        b_stat = compute_budget_status(expenses, budgets, month=mk)
        score_data = compute_health_score(
            expenses, b_stat, monthly_income=monthly_income, emergency_savings=emergency_savings, month=mk
        )
        repo.save_health_score(ctx["user_id"], mk, score_data["score"], score_data["components"])
        history = repo.list_health_scores(ctx["user_id"], limit=6)
        return {**score_data, "history": history}

    @router.get("/goals")
    def api_list_goals(
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        expenses = repo.list_real_expenses(ctx["user_id"])
        mk = datetime.now().strftime("%Y-%m")
        budgets = repo.get_budgets(ctx["user_id"], mk)
        b_stat = compute_budget_status(expenses, budgets, month=mk)
        health = compute_health_score(expenses, b_stat, month=mk)
        goals = repo.list_goals(ctx["user_id"])
        evaluated = evaluate_all_goals(goals, forecasted_free_cash=health["free_cash_flow"])
        return {"goals": evaluated, "free_cash_flow": health["free_cash_flow"]}

    @router.post("/goals")
    def api_create_goal(
        payload: GoalCreateRequest,
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        expenses = repo.list_real_expenses(ctx["user_id"])
        mk = datetime.now().strftime("%Y-%m")
        budgets = repo.get_budgets(ctx["user_id"], mk)
        b_stat = compute_budget_status(expenses, budgets, month=mk)
        health = compute_health_score(expenses, b_stat, month=mk)
        eval_res = evaluate_all_goals([payload.model_dump()], forecasted_free_cash=health["free_cash_flow"])[0]
        created = repo.create_goal(
            user_id=ctx["user_id"],
            name=payload.name,
            target_amount=payload.target_amount,
            current_amount=payload.current_amount,
            deadline=payload.deadline,
            status=eval_res["status"],
        )
        return {"success": True, "goal": created}

    @router.patch("/goals/{goal_id}")
    def api_update_goal(
        goal_id: str,
        payload: GoalUpdateRequest,
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        patch = {k: v for k, v in payload.model_dump().items() if v is not None}
        updated = repo.update_goal(ctx["user_id"], goal_id, patch)
        if not updated:
            raise HTTPException(status_code=404, detail="Goal not found")
        return {"success": True, "goal": updated}

    @router.delete("/goals/{goal_id}")
    def api_delete_goal(
        goal_id: str,
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        ok = repo.delete_goal(ctx["user_id"], goal_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Goal not found")
        return {"success": True}

    @router.post("/advisor/purchase")
    def api_advisor_purchase(
        payload: PurchaseAdvisorRequest,
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        expenses = repo.list_real_expenses(ctx["user_id"])
        mk = datetime.now().strftime("%Y-%m")
        budgets = repo.get_budgets(ctx["user_id"], mk)
        b_stat = compute_budget_status(expenses, budgets, month=mk)
        cats = [c["name"] for c in repo.list_default_categories()]
        fc = compute_forecasts(expenses, cats, current_month=mk)
        pred_spend = float(fc["total_forecast"]["p50"])
        remaining_b = max(0.0, float(b_stat["total_limit"]) - float(b_stat["total_spent"]))
        goals = repo.list_goals(ctx["user_id"])
        return advise_purchase(
            item_name=payload.item_name,
            price=payload.price,
            emi_months=payload.emi_months,
            monthly_income=payload.monthly_income,
            forecasted_monthly_spend=pred_spend,
            remaining_budget=remaining_b,
            emergency_savings=payload.emergency_savings,
            goals=goals,
        )

    @router.get("/messages")
    def api_list_messages(
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        msgs = repo.list_messages(ctx["user_id"], limit=limit, offset=offset)
        if not msgs:
            msgs = generate_and_store_insights(repo, ctx["user_id"])
        return {"messages": msgs, "count": len(msgs)}

    @router.post("/messages/refresh")
    def api_refresh_messages(
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        msgs = generate_and_store_insights(repo, ctx["user_id"])
        return {"messages": msgs, "count": len(msgs)}

    @router.post("/messages/{message_id}/read")
    def api_read_message(
        message_id: str,
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        updated = repo.mark_message_read(ctx["user_id"], message_id)
        if not updated:
            raise HTTPException(status_code=404, detail="Message not found")
        return {"success": True, "message": updated}

    @router.post("/assistant/chat")
    def api_assistant_chat(
        payload: AssistantChatRequest,
        ctx: dict[str, Any] = Depends(require_authenticated),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        _check_rate_limit("assistant", ctx["user_id"], max_calls=15)
        return answer_question(repo, ctx["user_id"], payload.question)

    @router.post("/lab/inject")
    def api_lab_inject(
        payload: InjectRequest,
        ctx: dict[str, Any] = Depends(require_authenticated),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        if not get_settings().enable_simulation_lab:
            raise HTTPException(status_code=403, detail="Simulation Lab is disabled.")
        _check_rate_limit("lab_inject", ctx["user_id"], max_calls=12)
        return run_simulation_injection(
            repo=repo,
            user_id=ctx["user_id"],
            anomaly_type=payload.anomaly_type,
            intensity=payload.intensity,
            category=payload.category,
            anchor_date=payload.anchor_date,
            persona=payload.persona,
        )

    @router.post("/lab/purge")
    def api_lab_purge(
        payload: PurgeRequest,
        ctx: dict[str, Any] = Depends(require_authenticated),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        if payload.purge_all:
            res = repo.purge_all_synthetic(ctx["user_id"])
            return {"success": True, "mode": "all", **res}
        if not payload.run_id:
            raise HTTPException(status_code=400, detail="Provide run_id or purge_all=true.")
        res = repo.purge_injection_run(ctx["user_id"], payload.run_id)
        if res.get("found", 0) == 0:
            raise HTTPException(status_code=404, detail="Injection run not found")
        return {"success": True, "mode": "single", **res}

    @router.get("/lab/runs")
    def api_lab_runs(
        ctx: dict[str, Any] = Depends(require_authenticated),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        runs = repo.list_injection_runs(ctx["user_id"])
        return {"runs": runs, "count": len(runs)}

    @router.get("/lab/runs/{run_id}/export")
    def api_lab_export_csv(
        run_id: str,
        ctx: dict[str, Any] = Depends(require_authenticated),
        repo: AIRepository = Depends(get_repo),
    ) -> Response:
        run = repo.get_injection_run(ctx["user_id"], run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Injection run not found")
        rows = repo.list_synthetic_expenses(ctx["user_id"], run_id=run_id)
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf,
            fieldnames=["txn_id", "date", "description", "category", "amount", "paymentMethod", "anomaly_type", "injection_run_id"],
        )
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in writer.fieldnames})
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="simulation_{run_id}.csv"'},
        )

    @router.get("/models")
    def api_list_models(
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        get_or_load_anomaly_bundle(repo, ctx["user_id"])
        models = repo.list_models(ctx["user_id"])
        return {"models": models, "count": len(models)}

    @router.post("/models/retrain")
    def api_retrain_models(
        ctx: dict[str, Any] = Depends(require_authenticated),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        if ctx.get("role") not in ("admin", "user"):
            raise HTTPException(status_code=403, detail="Unauthorized")
        _check_rate_limit("retrain", ctx["user_id"], max_calls=3)
        job_id = start_retrain_job(repo, ctx["user_id"])
        return {"job_id": job_id, "status": "running"}

    @router.get("/models/retrain/{job_id}")
    def api_retrain_status(
        job_id: str,
        ctx: dict[str, Any] = Depends(require_authenticated),
    ) -> dict[str, Any]:
        job = get_retrain_job(job_id, ctx["user_id"])
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    @router.get("/drift")
    def api_drift(
        ctx: dict[str, Any] = Depends(get_auth_context),
        repo: AIRepository = Depends(get_repo),
    ) -> dict[str, Any]:
        bundle, _ = get_or_load_anomaly_bundle(repo, ctx["user_id"])
        real = repo.list_real_expenses(ctx["user_id"], sort_key="date_asc")
        # In cold-start mode, evaluate against latest persona slice + real rows
        if len(real) < 20:
            from .synth.normal import generate_normal_transactions
            persona = generate_normal_transactions(persona="early_career", months=3, seed=99, user_id=ctx["user_id"])
            res = check_drift(bundle, persona[-45:] + real)
            res["cold_start_note"] = "Evaluated against latest demo window (real transactions < 20)."
            return res
        return check_drift(bundle, real[-60:])

    app.include_router(router)
    return app


app = create_ai_app()
