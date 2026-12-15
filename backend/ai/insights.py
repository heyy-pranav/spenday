"""Builds verified, PII-minimized JSON facts payloads for GenAI & deterministic templates."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]+")


def sanitize_untrusted_text(value: str | None, max_len: int = 80) -> str:
    """Strip control chars/newlines and truncate untrusted merchant/description text."""
    text = CONTROL_CHARS_RE.sub(" ", str(value or "")).strip()
    text = re.sub(r"\s+", " ", text)
    return text[:max_len]


def format_date_short(date_str: str) -> str:
    try:
        dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
        return dt.strftime("%d %b %Y")
    except ValueError:
        return date_str[:10]


def build_anomaly_facts(alert: dict[str, Any], cat_median: float | None = None) -> dict[str, Any]:
    amt = round(float(alert.get("amount") or 0.0), 2)
    med = round(float(cat_median or alert.get("cat_90d_median") or 400.0), 2)
    ratio = round(amt / max(med, 1.0), 1)
    return {
        "kind": "warning",
        "severity": str(alert.get("severity") or "medium"),
        "category": sanitize_untrusted_text(alert.get("category") or "Other", 40),
        "merchant": sanitize_untrusted_text(alert.get("description") or "Merchant", 80),
        "date": str(alert.get("date") or "")[:10],
        "date_label": format_date_short(str(alert.get("date") or "")),
        "amount": amt,
        "usual_median": med,
        "ratio_x": ratio,
        "score": int(round(float(alert.get("score") or 0))),
        "rules_fired": list(alert.get("rules_fired") or []),
    }


def build_budget_facts(budget_alert: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": "budget",
        "severity": str(budget_alert.get("severity") or "medium"),
        "category": sanitize_untrusted_text(budget_alert.get("category") or "Other", 40),
        "month": str(budget_alert.get("month") or ""),
        "spent": round(float(budget_alert.get("spent") or 0.0), 2),
        "limit_amount": round(float(budget_alert.get("limit_amount") or 0.0), 2),
        "projected_spend": round(float(budget_alert.get("projected_spend") or 0.0), 2),
        "overshoot_amount": round(float(budget_alert.get("overshoot_amount") or 0.0), 2),
        "overshoot_day": budget_alert.get("overshoot_day"),
        "pct_used": round(float(budget_alert.get("pct_used") or 0.0), 1),
    }


def build_forecast_facts(forecast_data: dict[str, Any], recurring_total: float = 0.0) -> dict[str, Any]:
    tf = forecast_data.get("total_forecast") or {}
    return {
        "kind": "forecast",
        "severity": "info",
        "target_month": str(tf.get("target_month") or ""),
        "p50": round(float(tf.get("p50") or 0.0), 2),
        "p10": round(float(tf.get("p10") or 0.0), 2),
        "p90": round(float(tf.get("p90") or 0.0), 2),
        "recurring_total": round(float(recurring_total), 2),
        "model_name": str(tf.get("model_name") or "robust_run_rate"),
    }


def build_health_facts(health_data: dict[str, Any], prev_score: int | None = None) -> dict[str, Any]:
    score = int(round(float(health_data.get("score") or 0)))
    delta = score - int(prev_score) if prev_score is not None else 0
    return {
        "kind": "insight",
        "severity": "medium" if score < 55 else "info",
        "month": str(health_data.get("month") or ""),
        "score": score,
        "prev_score": int(prev_score) if prev_score is not None else score,
        "delta": delta,
        "free_cash_flow": round(float(health_data.get("free_cash_flow") or 0.0), 2),
        "emergency_fund_months": round(float(health_data.get("emergency_fund_months") or 0.0), 1),
    }


def build_goal_facts(goal_eval: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": "insight",
        "severity": "medium" if goal_eval.get("status") != "on_track" else "info",
        "goal_name": sanitize_untrusted_text(goal_eval.get("name") or "Savings Goal", 60),
        "status": str(goal_eval.get("status") or "at_risk"),
        "required_monthly_saving": round(float(goal_eval.get("required_monthly_saving") or 0.0), 2),
        "forecasted_free_cash": round(float(goal_eval.get("forecasted_free_cash") or 0.0), 2),
        "deadline": str(goal_eval.get("deadline") or "")[:10],
    }
