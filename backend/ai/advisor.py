"""Deterministic Smart Purchase Advisor (calculates affordability and exact goal delay days)."""

from __future__ import annotations

import math
from typing import Any


def advise_purchase(
    item_name: str,
    price: float,
    emi_months: int,
    monthly_income: float,
    forecasted_monthly_spend: float,
    remaining_budget: float,
    emergency_savings: float,
    goals: list[dict[str, Any]],
) -> dict[str, Any]:
    price_val = max(0.0, float(price))
    emi_n = max(1, int(emi_months or 1))
    monthly_hit = price_val / emi_n

    free_cash_before = max(0.0, float(monthly_income) - float(forecasted_monthly_spend))
    free_cash_after = round(free_cash_before - monthly_hit, 2)
    avg_burn = max(float(forecasted_monthly_spend), 1.0)
    ef_before = round(float(emergency_savings) / avg_burn, 2)
    ef_after = round(max(0.0, float(emergency_savings) - price_val) / avg_burn, 2) if emi_n == 1 else ef_before

    remaining_budget_after = round(float(remaining_budget) - monthly_hit, 2)

    # Goal delay in days: how many extra days of saving does this purchase cost each active goal?
    goal_impacts: list[dict[str, Any]] = []
    max_delay_days = 0
    for g in goals:
        rem = max(0.0, float(g.get("target_amount") or 0.0) - float(g.get("current_amount") or 0.0))
        if rem <= 0:
            continue
        daily_save = max(free_cash_before / 30.0, 1.0)
        delay_days = int(math.ceil(monthly_hit / daily_save)) if free_cash_before > 0 else 999
        max_delay_days = max(max_delay_days, delay_days)
        goal_impacts.append(
            {
                "goal_id": g.get("goal_id"),
                "name": g.get("name"),
                "delay_days": delay_days,
            }
        )

    # Deterministic verdict rules
    if price_val <= 0:
        verdict = "can_afford"
    elif free_cash_after < 0 or (emi_n == 1 and price_val > emergency_savings * 0.5 and ef_after < 1.5):
        verdict = "avoid_now"
    elif remaining_budget_after < 0 or max_delay_days > 14 or (free_cash_after < free_cash_before * 0.25):
        verdict = "affordable_with_trade_offs"
    else:
        verdict = "can_afford"

    return {
        "item_name": item_name.strip() or "Planned purchase",
        "price": round(price_val, 2),
        "emi_months": emi_n,
        "monthly_outflow": round(monthly_hit, 2),
        "verdict": verdict,
        "free_cash_before": round(free_cash_before, 2),
        "free_cash_after": free_cash_after,
        "remaining_budget_before": round(float(remaining_budget), 2),
        "remaining_budget_after": remaining_budget_after,
        "emergency_fund_months_before": ef_before,
        "emergency_fund_months_after": ef_after,
        "max_goal_delay_days": max_delay_days,
        "goal_impacts": goal_impacts,
    }
