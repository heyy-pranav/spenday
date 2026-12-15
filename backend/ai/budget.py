"""Deterministic budget status, pace-based overshoot projection, and threshold alerts."""

from __future__ import annotations

import calendar
from datetime import datetime
from typing import Any


def compute_budget_status(
    expenses: list[dict[str, Any]],
    budgets: list[dict[str, Any]],
    month: str | None = None,
    as_of_day: int | None = None,
) -> dict[str, Any]:
    now = datetime.now()
    mk = month or now.strftime("%Y-%m")
    y, m = map(int, mk.split("-"))
    days_in_month = calendar.monthrange(y, m)[1]
    if as_of_day is not None:
        day_num = max(1, min(int(as_of_day), days_in_month))
    elif mk == now.strftime("%Y-%m"):
        day_num = max(1, now.day)
    else:
        day_num = days_in_month

    spent_by_cat: dict[str, float] = {}
    for e in expenses:
        if int(e.get("is_synthetic") or 0) == 1:
            continue
        d = str(e.get("date") or "")
        if d.startswith(mk):
            cat = str(e.get("category") or "Other")
            spent_by_cat[cat] = spent_by_cat.get(cat, 0.0) + float(e.get("amount") or 0.0)

    items: list[dict[str, Any]] = []
    alerts: list[dict[str, Any]] = []
    total_limit = 0.0
    total_spent = 0.0
    total_projected = 0.0

    for b in budgets:
        cat = str(b["category"])
        limit = float(b.get("limit_amount") or 0.0)
        threshold_pct = float(b.get("alert_threshold_pct") or 80.0)
        spent = round(spent_by_cat.get(cat, 0.0), 2)
        daily_pace = spent / day_num if day_num > 0 else 0.0
        projected = round(daily_pace * days_in_month, 2) if mk == now.strftime("%Y-%m") else spent

        pct = round((spent / limit) * 100.0, 2) if limit > 0 else 0.0
        proj_pct = round((projected / limit) * 100.0, 2) if limit > 0 else 0.0

        if limit > 0 and pct >= 100.0:
            state = "exceeded"
        elif limit > 0 and pct >= threshold_pct:
            state = "warning"
        elif limit > 0 and projected > limit:
            state = "projected_overshoot"
        else:
            state = "healthy"

        overshoot_amt = round(max(0.0, projected - limit), 2)
        overshoot_day = None
        if limit > 0 and daily_pace > 0 and projected > limit:
            overshoot_day = int(min(days_in_month, max(day_num, round(limit / daily_pace))))
            alerts.append(
                {
                    "category": cat,
                    "month": mk,
                    "spent": spent,
                    "limit_amount": round(limit, 2),
                    "projected_spend": projected,
                    "overshoot_amount": overshoot_amt,
                    "overshoot_day": overshoot_day,
                    "pct_used": pct,
                    "severity": "high" if pct >= 100.0 else "medium",
                }
            )
        elif limit > 0 and pct >= threshold_pct:
            alerts.append(
                {
                    "category": cat,
                    "month": mk,
                    "spent": spent,
                    "limit_amount": round(limit, 2),
                    "projected_spend": projected,
                    "overshoot_amount": overshoot_amt,
                    "overshoot_day": None,
                    "pct_used": pct,
                    "severity": "medium",
                }
            )

        total_limit += limit
        total_spent += spent
        total_projected += projected

        items.append(
            {
                "category": cat,
                "month": mk,
                "limit_amount": round(limit, 2),
                "alert_threshold_pct": threshold_pct,
                "spent": spent,
                "remaining": round(limit - spent, 2),
                "pct_used": pct,
                "projected_spend": projected,
                "projected_pct": proj_pct,
                "overshoot_amount": overshoot_amt,
                "overshoot_day": overshoot_day,
                "state": state,
            }
        )

    items.sort(key=lambda x: x["pct_used"], reverse=True)
    return {
        "month": mk,
        "day_of_month": day_num,
        "days_in_month": days_in_month,
        "total_limit": round(total_limit, 2),
        "total_spent": round(total_spent, 2),
        "total_projected": round(total_projected, 2),
        "overall_pct": round((total_spent / total_limit) * 100.0, 2) if total_limit > 0 else 0.0,
        "categories": items,
        "alerts": alerts,
    }
