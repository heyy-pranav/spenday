"""Deterministic financial goal tracking and feasibility evaluation."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any


def months_until(deadline_str: str, today: date | None = None) -> int:
    ref = today or datetime.now().date()
    try:
        dl = datetime.strptime(deadline_str[:10], "%Y-%m-%d").date()
    except ValueError:
        return 12
    months = (dl.year - ref.year) * 12 + (dl.month - ref.month)
    if dl.day > ref.day:
        months += 0
    return max(1, months)


def evaluate_goal(
    goal: dict[str, Any],
    forecasted_free_cash: float,
    today: date | None = None,
) -> dict[str, Any]:
    target = float(goal.get("target_amount") or 0.0)
    current = float(goal.get("current_amount") or 0.0)
    remaining = max(0.0, target - current)
    m_rem = months_until(str(goal.get("deadline") or ""), today=today)
    req_monthly = round(remaining / m_rem, 2) if remaining > 0 else 0.0
    pct_complete = round(min(100.0, (current / target) * 100.0), 2) if target > 0 else 100.0

    if remaining <= 0:
        status = "completed"
    elif forecasted_free_cash >= req_monthly * 1.1:
        status = "on_track"
    elif forecasted_free_cash >= req_monthly * 0.7:
        status = "at_risk"
    else:
        status = "off_track"

    projected_months = round(remaining / forecasted_free_cash, 1) if forecasted_free_cash > 0 and remaining > 0 else (0.0 if remaining <= 0 else 999.0)

    return {
        "goal_id": goal.get("goal_id"),
        "name": goal.get("name"),
        "target_amount": round(target, 2),
        "current_amount": round(current, 2),
        "remaining_amount": round(remaining, 2),
        "pct_complete": pct_complete,
        "deadline": str(goal.get("deadline") or "")[:10],
        "months_remaining": m_rem,
        "required_monthly_saving": req_monthly,
        "forecasted_free_cash": round(forecasted_free_cash, 2),
        "projected_months_at_current_cashflow": projected_months,
        "status": status,
    }


def evaluate_all_goals(
    goals: list[dict[str, Any]],
    forecasted_free_cash: float,
    today: date | None = None,
) -> list[dict[str, Any]]:
    return [evaluate_goal(g, forecasted_free_cash=forecasted_free_cash, today=today) for g in goals]
