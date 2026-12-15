"""Deterministic 0-100 Financial Health Score with explicit weighted components."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

import numpy as np

ESSENTIAL_CATEGORIES = {"Food", "Bills", "Health", "Transport"}

WEIGHTS = {
    "savings_rate": 30,
    "budget_adherence": 25,
    "spending_stability": 15,
    "essential_ratio": 15,
    "emergency_fund": 15,
}


def compute_health_score(
    expenses: list[dict[str, Any]],
    budget_status: dict[str, Any],
    monthly_income: float = 75000.0,
    emergency_savings: float = 150000.0,
    month: str | None = None,
) -> dict[str, Any]:
    mk = month or datetime.now().strftime("%Y-%m")
    real = [e for e in expenses if int(e.get("is_synthetic") or 0) != 1]

    monthly_totals: dict[str, float] = defaultdict(float)
    cur_essential = 0.0
    cur_total = 0.0
    for e in real:
        d = str(e.get("date") or "")
        if len(d) < 7:
            continue
        amt = float(e.get("amount") or 0.0)
        monthly_totals[d[:7]] += amt
        if d[:7] == mk:
            cur_total += amt
            if str(e.get("category") or "Other") in ESSENTIAL_CATEGORIES:
                cur_essential += amt

    # If current month has 0 expenses yet, fall back to latest active month for realistic scoring
    active_month = mk
    if cur_total == 0.0 and monthly_totals:
        active_month = sorted(monthly_totals.keys())[-1]
        cur_total = monthly_totals[active_month]
        cur_essential = sum(
            float(e.get("amount") or 0.0)
            for e in real
            if str(e.get("date") or "").startswith(active_month)
            and str(e.get("category") or "Other") in ESSENTIAL_CATEGORIES
        )

    # 1. Savings rate (0-100, target >= 25% saved)
    income = max(1.0, float(monthly_income))
    savings_rate = max(0.0, (income - cur_total) / income)
    savings_score = int(round(np.clip((savings_rate / 0.30) * 100.0, 0.0, 100.0)))
    savings_reason = f"Saving {savings_rate * 100:.1f}% of monthly income (INR {max(0.0, income - cur_total):.0f} free cash)."

    # 2. Budget adherence (0-100)
    cats = budget_status.get("categories", [])
    if cats:
        over_penalties = [max(0.0, (c["pct_used"] - 100.0)) for c in cats]
        exceeded_cnt = sum(1 for c in cats if c["pct_used"] > 100.0)
        adherence_raw = 100.0 - (exceeded_cnt * 12.0) - (sum(over_penalties) * 0.25)
        adherence_score = int(round(np.clip(adherence_raw, 0.0, 100.0)))
        adherence_reason = (
            "All category budgets are currently within limits."
            if exceeded_cnt == 0
            else f"{exceeded_cnt} category budget(s) exceeded limit."
        )
    else:
        adherence_score = 75
        adherence_reason = "Default baseline adherence (no custom category budgets hit)."

    # 3. Spending stability via coefficient of variation across recent months
    recent_vals = [v for _, v in sorted(monthly_totals.items())[-6:] if v > 0]
    if len(recent_vals) >= 2:
        mean_v = float(np.mean(recent_vals))
        cv = float(np.std(recent_vals) / max(mean_v, 1.0))
        stability_score = int(round(np.clip(100.0 * (1.0 - min(cv, 1.0)), 15.0, 100.0)))
        stability_reason = f"Monthly spending CV is {cv:.2f} across {len(recent_vals)} months."
    else:
        stability_score = 70
        stability_reason = "Limited multi-month history; baseline stability assigned."

    # 4. Essential vs discretionary ratio (healthy when >= 55% of spend is essential or total spend is low)
    if cur_total > 0:
        ess_share = cur_essential / cur_total
        ess_score = int(round(np.clip((ess_share / 0.65) * 100.0, 25.0, 100.0)))
        ess_reason = f"{ess_share * 100:.1f}% of spending is essential (Food, Bills, Health, Transport)."
    else:
        ess_score = 85
        ess_reason = "No discretionary overspend recorded this month."

    # 5. Emergency fund months (target >= 6 months of avg monthly spend)
    avg_burn = float(np.mean(recent_vals)) if recent_vals else max(cur_total, income * 0.6)
    ef_months = float(emergency_savings) / max(avg_burn, 1.0)
    ef_score = int(round(np.clip((ef_months / 6.0) * 100.0, 0.0, 100.0)))
    ef_reason = f"Emergency reserve covers {ef_months:.1f} months of average spending (target: 6.0 months)."

    components = [
        {"key": "savings_rate", "label": "Savings Rate", "weight": WEIGHTS["savings_rate"], "score": savings_score, "reason": savings_reason},
        {"key": "budget_adherence", "label": "Budget Adherence", "weight": WEIGHTS["budget_adherence"], "score": adherence_score, "reason": adherence_reason},
        {"key": "spending_stability", "label": "Spending Stability", "weight": WEIGHTS["spending_stability"], "score": stability_score, "reason": stability_reason},
        {"key": "essential_ratio", "label": "Essential vs Discretionary", "weight": WEIGHTS["essential_ratio"], "score": ess_score, "reason": ess_reason},
        {"key": "emergency_fund", "label": "Emergency Fund Runway", "weight": WEIGHTS["emergency_fund"], "score": ef_score, "reason": ef_reason},
    ]

    total_score = int(round(sum((c["score"] * c["weight"]) / 100.0 for c in components)))
    return {
        "month": mk,
        "evaluated_month": active_month,
        "score": int(np.clip(total_score, 0, 100)),
        "monthly_income": round(income, 2),
        "monthly_spend": round(cur_total, 2),
        "free_cash_flow": round(max(0.0, income - cur_total), 2),
        "emergency_fund_months": round(ef_months, 2),
        "components": components,
    }
