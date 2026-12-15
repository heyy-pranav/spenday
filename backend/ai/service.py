"""Service layer orchestrating ML models, insights, Simulation Lab, and retraining jobs."""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from .anomaly import (
    AnomalyDetectorBundle,
    amount_band,
    check_drift,
    score_transactions,
    train_anomaly_detector,
    train_feedback_reranker,
)
from .budget import compute_budget_status
from .categorize import CategoryClassifier, categorize_transaction, train_and_evaluate_categorizer
from .config import get_settings
from .features import normalize_merchant
from .forecast import compute_forecasts
from .insights import (
    build_anomaly_facts,
    build_budget_facts,
    build_forecast_facts,
    build_health_facts,
)
from .llm import phrase_facts
from .registry import load_latest_model, save_model
from .repo import AIRepository
from .synth.inject import generate_injection
from .synth.normal import generate_normal_transactions

_RETRAIN_JOBS: dict[str, dict[str, Any]] = {}
_JOBS_LOCK = threading.Lock()


def _distinct_months(rows: list[dict[str, Any]]) -> int:
    return len({str(r.get("date") or "")[:7] for r in rows if r.get("date")})


def prepare_training_rows(repo: AIRepository, user_id: str) -> tuple[list[dict[str, Any]], bool, bool]:
    """Return (normal_rows, cold_start, allow_normal_persona) strictly excluding anomalies & synthetic injections."""
    settings = get_settings()
    real = repo.list_real_expenses(user_id, sort_key="date_asc")
    # Exclude any user-confirmed real anomalies
    confirmed_real_ids = {
        a["txn_id"] for a in repo.list_alerts(user_id, status="real", include_synthetic=False, limit=200)
    }
    clean_real = [
        r for r in real
        if r.get("txn_id") not in confirmed_real_ids
        and int(r.get("is_synthetic") or 0) != 1
        and not r.get("injection_run_id")
        and int(r.get("anomaly_label") or 0) != 1
    ]
    if len(clean_real) >= settings.cold_start_min_txns and _distinct_months(clean_real) >= settings.cold_start_min_months:
        return clean_real, False, False

    persona_rows = generate_normal_transactions(persona="early_career", months=14, seed=42, user_id=user_id)
    return persona_rows, True, True


def train_user_models(repo: AIRepository, user_id: str = "global") -> dict[str, Any]:
    """Train categorizer + normal-only anomaly detector and persist artifacts in model_registry."""
    rows, cold_start, allow_persona = prepare_training_rows(repo, user_id if user_id != "global" else "guest")
    n = len(rows)
    s1 = max(1, int(n * 0.6))
    train_rows = rows[:s1]
    val_rows = rows[s1:max(s1 + 1, int(n * 0.8))]

    # Inject small synthetic validation anomalies ONLY into a copy of val_rows for cutoff tuning
    val_eval = list(val_rows)
    if val_rows:
        anchor = str(val_rows[-1]["date"])
        for t in ("I1", "I2", "I4", "I5", "I7"):
            val_eval.extend(generate_injection(t, intensity=1.0, anchor_date=anchor, seed=200 + ord(t[1]), user_id=user_id))

    bundle, anom_meta = train_anomaly_detector(
        train_rows,
        val_rows=val_eval,
        cold_start=cold_start,
        allow_normal_persona=allow_persona,
    )

    # Fit feedback reranker if >= 30 feedback rows exist for this user
    feedback_rows = repo.list_feedback(user_id)
    if len(feedback_rows) >= 30:
        alerts = {a["alert_id"]: a for a in repo.list_alerts(user_id, limit=200)}
        samples = []
        for fb in feedback_rows:
            al = alerts.get(fb["alert_id"])
            if al:
                samples.append(
                    {
                        "ml_score": al.get("ml_score", 0.0),
                        "personal_score": al.get("personal_score", 0.0),
                        "max_rule_weight": 0.7 if al.get("rules_fired") else 0.0,
                        "context_boost": 20.0,
                        "amount": al.get("amount", 0.0),
                        "label": fb["label"],
                    }
                )
        bundle.feedback_reranker = train_feedback_reranker(samples)

    version = datetime.now(timezone.utc).strftime("v%Y%m%d%H%M%S")
    real_cnt, real_hash = repo.compute_real_expenses_hash(user_id if user_id != "global" else "guest")

    anom_saved = save_model(
        repo=repo,
        user_id=user_id,
        name="anomaly_if",
        version=version,
        train_row_count=anom_meta["train_row_count"],
        train_data_hash=anom_meta["train_data_hash"],
        params=anom_meta["best_params"] or {},
        metrics={
            "val_pr_auc": anom_meta["val_pr_auc"],
            "cutoffs": anom_meta["cutoffs"],
            "cold_start": cold_start,
            "real_expenses_count": real_cnt,
            "real_expenses_hash": real_hash,
        },
        artifact_obj=bundle,
    )

    cat_model, cat_report = train_and_evaluate_categorizer(rows)
    cat_saved = save_model(
        repo=repo,
        user_id=user_id,
        name="categorizer_tfidf_lr",
        version=version,
        train_row_count=cat_report["train_count"],
        train_data_hash=cat_report["data_hash"],
        params={"ngram_word": [1, 2], "ngram_char": [3, 5], "classifier": "LogisticRegression"},
        metrics={
            "accuracy": cat_report["accuracy"],
            "macro_f1": cat_report["macro_f1"],
            "test_count": cat_report["test_count"],
        },
        artifact_obj=cat_model,
    )
    return {"version": version, "cold_start": cold_start, "anomaly": anom_saved, "categorizer": cat_saved}


def get_or_load_anomaly_bundle(repo: AIRepository, user_id: str) -> tuple[AnomalyDetectorBundle, dict[str, Any]]:
    bundle, meta = load_latest_model(repo, user_id, "anomaly_if")
    if bundle is not None and meta is not None:
        return bundle, meta
    trained = train_user_models(repo, "global")
    bundle, meta = load_latest_model(repo, user_id, "anomaly_if")
    assert bundle is not None and meta is not None
    return bundle, meta


def get_or_load_categorizer(repo: AIRepository, user_id: str) -> tuple[CategoryClassifier, dict[str, Any]]:
    model, meta = load_latest_model(repo, user_id, "categorizer_tfidf_lr")
    if model is not None and meta is not None:
        return model, meta
    train_user_models(repo, "global")
    model, meta = load_latest_model(repo, user_id, "categorizer_tfidf_lr")
    assert model is not None and meta is not None
    return model, meta


def start_retrain_job(repo: AIRepository, user_id: str) -> str:
    job_id = f"job_{uuid.uuid4().hex[:12]}"
    with _JOBS_LOCK:
        _RETRAIN_JOBS[job_id] = {"job_id": job_id, "user_id": user_id, "status": "running", "result": None, "error": None}

    def _run() -> None:
        try:
            res = train_user_models(repo, user_id)
            with _JOBS_LOCK:
                _RETRAIN_JOBS[job_id]["status"] = "completed"
                _RETRAIN_JOBS[job_id]["result"] = res
        except Exception as exc:
            with _JOBS_LOCK:
                _RETRAIN_JOBS[job_id]["status"] = "failed"
                _RETRAIN_JOBS[job_id]["error"] = str(exc)

    threading.Thread(target=_run, daemon=True).start()
    return job_id


def get_retrain_job(job_id: str, user_id: str) -> dict[str, Any] | None:
    with _JOBS_LOCK:
        job = _RETRAIN_JOBS.get(job_id)
        if not job or job["user_id"] != user_id:
            return None
        return dict(job)


def scan_real_alerts(repo: AIRepository, user_id: str) -> list[dict[str, Any]]:
    """Score non-synthetic transactions for the user and store any new alerts."""
    bundle, _ = get_or_load_anomaly_bundle(repo, user_id)
    real = repo.list_real_expenses(user_id, sort_key="date_asc")
    history = list(real)
    if bundle.cold_start:
        persona_base = generate_normal_transactions(persona="early_career", months=12, seed=42, end_date="2026-02-28", user_id=user_id)
        history = persona_base + real

    real_ids = {r["txn_id"] for r in real}
    feedback_rows = repo.list_feedback(user_id)
    scored = score_transactions(bundle, history, target_txn_ids=real_ids, feedback_rows=feedback_rows)
    saved: list[dict[str, Any]] = []
    for item in scored:
        if item["flagged"]:
            saved.append(repo.save_alert(user_id, item))
    return saved


def run_simulation_injection(
    repo: AIRepository,
    user_id: str,
    anomaly_type: str,
    intensity: float = 1.0,
    category: str = "Food",
    anchor_date: str | None = None,
    persona: str = "early_career",
) -> dict[str, Any]:
    """Inject synthetic I1-I9 transactions, immediately detect, and record time-to-detect."""
    bundle, _ = get_or_load_anomaly_bundle(repo, user_id)
    real = repo.list_real_expenses(user_id, sort_key="date_asc")
    cat_stats = bundle.persona_cat_stats.get(category, {})
    med = float(cat_stats.get("median", 400.0))

    raw_rows = generate_injection(
        anomaly_type=anomaly_type,
        intensity=intensity,
        anchor_date=anchor_date,
        category=category,
        baseline_median=med,
        seed=int(time.time() * 1000) % 100000,
        user_id=user_id,
    )

    t0 = time.perf_counter()
    run_id, inserted = repo.insert_synthetic_run(
        user_id=user_id,
        anomaly_type=anomaly_type.upper(),
        params={"intensity": intensity, "category": category, "persona": persona, "anchor_date": anchor_date},
        rows=raw_rows,
    )

    persona_base = generate_normal_transactions(persona=persona, months=12, seed=42, end_date="2026-02-28", user_id=user_id)
    history = persona_base + real + inserted
    target_ids = {r["txn_id"] for r in inserted}
    feedback_rows = repo.list_feedback(user_id)
    scored = score_transactions(bundle, history, target_txn_ids=target_ids, feedback_rows=feedback_rows)

    alerts_created: list[dict[str, Any]] = []
    for item in scored:
        if item["flagged"] or item["score"] >= 35.0:
            alerts_created.append(repo.save_alert(user_id, item))

    detected = any(item["flagged"] for item in scored)
    ttd = round(max(0.001, time.perf_counter() - t0), 4)
    repo.update_injection_run_detection(user_id, run_id, detected=detected, time_to_detect_s=ttd)

    return {
        "run_id": run_id,
        "anomaly_type": anomaly_type.upper(),
        "n_rows": len(inserted),
        "detected": detected,
        "time_to_detect_s": ttd,
        "rows": scored,
        "alerts": alerts_created,
    }


def generate_and_store_insights(repo: AIRepository, user_id: str, month: str | None = None) -> list[dict[str, Any]]:
    """Build deterministic facts for alerts, budgets, forecast, and health score, then store deduplicated messages."""
    mk = month or datetime.now().strftime("%Y-%m")
    expenses = repo.list_real_expenses(user_id)
    cats = [c["name"] for c in repo.list_default_categories()]
    budgets = repo.get_budgets(user_id, mk)
    b_stat = compute_budget_status(expenses, budgets, month=mk)
    fc = compute_forecasts(expenses, cats, current_month=mk)

    alerts = repo.list_alerts(user_id, status="open", include_synthetic=False, limit=3)
    if not alerts:
        alerts = scan_real_alerts(repo, user_id)[:3]

    for al in alerts[:2]:
        facts = build_anomaly_facts(al)
        msg = phrase_facts(facts, user_id=user_id)
        msg["dedupe_key"] = f"warn:{al['txn_id']}"
        repo.save_message(user_id, msg)

    for ba in b_stat.get("alerts", [])[:2]:
        facts = build_budget_facts(ba)
        msg = phrase_facts(facts, user_id=user_id)
        msg["dedupe_key"] = f"budget:{mk}:{ba['category']}"
        repo.save_message(user_id, msg)

    recurring_est = sum(float(e.get("amount") or 0.0) for e in expenses if str(e.get("category")) == "Bills") / max(1, fc["history_months"])
    fc_facts = build_forecast_facts(fc, recurring_total=recurring_est)
    fc_msg = phrase_facts(fc_facts, user_id=user_id)
    fc_msg["dedupe_key"] = f"forecast:{fc['target_month']}"
    repo.save_message(user_id, fc_msg)

    return repo.list_messages(user_id, limit=20)
